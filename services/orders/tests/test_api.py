"""Orders tests.

The catalog dependency is replaced with a fake so these stay hermetic — no
network, no sleeps, no flakes in CI. The retry/timeout logic in the real client
is covered separately in test_catalog_client.py.
"""

from fastapi.testclient import TestClient

from app.catalog_client import CatalogUnavailable
from app.main import app, get_catalog

client = TestClient(app)

PRODUCT = {"id": "p-1001", "name": "Mechanical Keyboard", "price_cents": 89900, "stock": 12}


class FakeCatalog:
    def __init__(self, product=PRODUCT, available=True):
        self._product = product
        self._available = available

    async def ping(self):
        if not self._available:
            raise CatalogUnavailable("boom")

    async def get_product(self, product_id):
        if not self._available:
            raise CatalogUnavailable("boom")
        if self._product is None or product_id != self._product["id"]:
            return None
        return self._product


def use(catalog):
    app.dependency_overrides[get_catalog] = lambda: catalog


def teardown_function():
    app.dependency_overrides.clear()


def test_healthz_ok():
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["service"] == "orders"


def test_readyz_ok_when_catalog_reachable():
    use(FakeCatalog())
    assert client.get("/readyz").status_code == 200


def test_readyz_503_when_catalog_down():
    use(FakeCatalog(available=False))
    assert client.get("/readyz").status_code == 503


def test_create_order_computes_total():
    use(FakeCatalog())
    r = client.post("/orders", json={"product_id": "p-1001", "quantity": 2})
    assert r.status_code == 201
    body = r.json()
    assert body["total_cents"] == 89900 * 2
    assert body["status"] == "confirmed"
    assert body["id"].startswith("o-")


def test_order_for_unknown_product_is_404():
    use(FakeCatalog())
    r = client.post("/orders", json={"product_id": "ghost", "quantity": 1})
    assert r.status_code == 404


def test_order_exceeding_stock_is_409():
    use(FakeCatalog())
    r = client.post("/orders", json={"product_id": "p-1001", "quantity": 99})
    assert r.status_code == 409
    assert "insufficient stock" in r.json()["detail"]


def test_order_when_catalog_down_is_503():
    use(FakeCatalog(available=False))
    r = client.post("/orders", json={"product_id": "p-1001", "quantity": 1})
    assert r.status_code == 503


def test_quantity_must_be_positive():
    use(FakeCatalog())
    r = client.post("/orders", json={"product_id": "p-1001", "quantity": 0})
    assert r.status_code == 422


def test_created_order_is_retrievable():
    use(FakeCatalog())
    created = client.post("/orders", json={"product_id": "p-1001", "quantity": 1}).json()
    r = client.get(f"/orders/{created['id']}")
    assert r.status_code == 200
    assert r.json()["id"] == created["id"]
