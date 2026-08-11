import httpx
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _patch(monkeypatch, handler):
    original_init = httpx.AsyncClient.__init__

    def patched_init(self, *args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", patched_init)


def test_healthz():
    assert client.get("/healthz").json()["service"] == "gateway"


def test_readyz_is_shallow_and_always_ok():
    assert client.get("/readyz").status_code == 200


def test_status_reports_all_up(monkeypatch):
    async def handler(request):
        return httpx.Response(200, json={"status": "ok"})

    _patch(monkeypatch, handler)
    body = client.get("/status").json()
    assert body["healthy"] is True
    assert body["dependencies"] == {"catalog": "up", "orders": "up"}


def test_status_marks_down_dependency(monkeypatch):
    async def handler(request):
        raise httpx.ConnectError("refused", request=request)

    _patch(monkeypatch, handler)
    body = client.get("/status").json()
    assert body["healthy"] is False
    assert body["dependencies"]["catalog"] == "down"


def test_products_proxied(monkeypatch):
    async def handler(request):
        return httpx.Response(200, json=[{"id": "p-1001"}])

    _patch(monkeypatch, handler)
    r = client.get("/api/products")
    assert r.status_code == 200
    assert r.json()[0]["id"] == "p-1001"


def test_upstream_down_surfaces_502(monkeypatch):
    async def handler(request):
        raise httpx.ConnectError("refused", request=request)

    _patch(monkeypatch, handler)
    assert client.get("/api/products").status_code == 502


def test_upstream_error_code_is_propagated(monkeypatch):
    async def handler(request):
        return httpx.Response(409, json={"detail": "insufficient stock"})

    _patch(monkeypatch, handler)
    r = client.post("/api/orders", json={"product_id": "p-1001", "quantity": 999})
    assert r.status_code == 409
