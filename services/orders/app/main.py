"""Orders service: accepts orders after validating them against catalog.

This is the service that proves the mesh actually works — it makes a real
in-cluster call to `catalog` via its Kubernetes Service DNS name. Timeouts and
bounded retries are set explicitly so a slow dependency degrades into a 503
instead of piling up connections until the pod is OOM-killed.
"""

from __future__ import annotations

import logging
import os
import uuid

from fastapi import Depends, FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.requests import Request

from .catalog_client import CatalogClient, CatalogUnavailable
from .models import Order, OrderRequest

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format='{"ts":"%(asctime)s","level":"%(levelname)s","svc":"orders","msg":"%(message)s"}',
)
log = logging.getLogger("orders")

SERVICE_VERSION = os.getenv("SERVICE_VERSION", "dev")
CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:8000")

REQUESTS = Counter(
    "http_requests_total", "Total HTTP requests", ["service", "method", "path", "status"]
)
LATENCY = Histogram("http_request_duration_seconds", "HTTP request latency", ["service", "path"])
ORDERS_CREATED = Counter("orders_created_total", "Orders successfully created")
ORDERS_REJECTED = Counter("orders_rejected_total", "Orders rejected", ["reason"])

app = FastAPI(title="orders", version=SERVICE_VERSION)
_orders: dict[str, Order] = {}


def get_catalog() -> CatalogClient:
    """Overridable in tests via app.dependency_overrides."""
    return CatalogClient(base_url=CATALOG_URL)


@app.middleware("http")
async def observe(request: Request, call_next):
    path = request.url.path
    with LATENCY.labels("orders", path).time():
        response = await call_next(request)
    REQUESTS.labels("orders", request.method, path, str(response.status_code)).inc()
    return response


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "service": "orders", "version": SERVICE_VERSION}


@app.get("/readyz")
async def readyz(catalog: CatalogClient = Depends(get_catalog)) -> dict:
    """Readiness depends on catalog: an orders pod that cannot reach its
    dependency should be pulled from the Service endpoints, not serve errors."""
    try:
        await catalog.ping()
    except CatalogUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"catalog unreachable: {exc}") from exc
    return {"status": "ready"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/orders", response_model=Order, status_code=201)
async def create_order(req: OrderRequest, catalog: CatalogClient = Depends(get_catalog)) -> Order:
    try:
        product = await catalog.get_product(req.product_id)
    except CatalogUnavailable as exc:
        ORDERS_REJECTED.labels("catalog_unavailable").inc()
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if product is None:
        ORDERS_REJECTED.labels("unknown_product").inc()
        raise HTTPException(status_code=404, detail=f"unknown product {req.product_id}")

    if product["stock"] < req.quantity:
        ORDERS_REJECTED.labels("insufficient_stock").inc()
        raise HTTPException(
            status_code=409,
            detail=f"insufficient stock: requested {req.quantity}, available {product['stock']}",
        )

    order = Order(
        id=f"o-{uuid.uuid4().hex[:12]}",
        product_id=req.product_id,
        quantity=req.quantity,
        total_cents=product["price_cents"] * req.quantity,
        status="confirmed",
    )
    _orders[order.id] = order
    ORDERS_CREATED.inc()
    log.info("order created id=%s product=%s qty=%s", order.id, order.product_id, order.quantity)
    return order


@app.get("/orders/{order_id}", response_model=Order)
def get_order(order_id: str) -> Order:
    order = _orders.get(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail=f"no order {order_id}")
    return order


@app.get("/orders", response_model=list[Order])
def list_orders() -> list[Order]:
    return list(_orders.values())
