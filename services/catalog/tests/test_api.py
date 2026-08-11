from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_healthz_reports_service_identity():
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["service"] == "catalog"


def test_readyz_true_when_seeded():
    r = client.get("/readyz")
    assert r.status_code == 200
    assert r.json()["products"] > 0


def test_list_products_respects_limit():
    r = client.get("/products?limit=2")
    assert r.status_code == 200
    assert len(r.json()) == 2


def test_get_known_product():
    r = client.get("/products/p-1001")
    assert r.status_code == 200
    assert r.json()["name"] == "Mechanical Keyboard"


def test_unknown_product_is_404():
    assert client.get("/products/nope").status_code == 404


def test_metrics_endpoint_exposes_prometheus_format():
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "http_requests_total" in r.text
