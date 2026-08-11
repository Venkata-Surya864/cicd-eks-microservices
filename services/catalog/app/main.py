"""Catalog service: owns the product inventory.

Deliberately stateless apart from an in-memory seed store so the service can be
scaled horizontally on Kubernetes without a database dependency. Swapping the
repository for Postgres/DynamoDB is a contained change (see `store.py`).
"""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.requests import Request

from .models import Product
from .store import CatalogStore

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format='{"ts":"%(asctime)s","level":"%(levelname)s","svc":"catalog","msg":"%(message)s"}',
)
log = logging.getLogger("catalog")

SERVICE_VERSION = os.getenv("SERVICE_VERSION", "dev")

REQUESTS = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["service", "method", "path", "status"],
)
LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency",
    ["service", "path"],
)

app = FastAPI(title="catalog", version=SERVICE_VERSION)
store = CatalogStore()


@app.middleware("http")
async def observe(request: Request, call_next):
    path = request.url.path
    with LATENCY.labels("catalog", path).time():
        response = await call_next(request)
    REQUESTS.labels("catalog", request.method, path, str(response.status_code)).inc()
    return response


@app.get("/healthz")
def healthz() -> dict:
    """Liveness: process is up. Never touches dependencies."""
    return {"status": "ok", "service": "catalog", "version": SERVICE_VERSION}


@app.get("/readyz")
def readyz() -> dict:
    """Readiness: the store is populated and able to serve traffic."""
    if not store.ready():
        raise HTTPException(status_code=503, detail="store not ready")
    return {"status": "ready", "products": store.count()}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/products", response_model=list[Product])
def list_products(limit: int = 50) -> list[Product]:
    return store.list(limit=limit)


@app.get("/products/{product_id}", response_model=Product)
def get_product(product_id: str) -> Product:
    product = store.get(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail=f"no product {product_id}")
    return product
