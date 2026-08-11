"""Gateway: the single ingress-facing entrypoint.

Fans out to catalog and orders so that only one service needs to be exposed
through the ALB. Also exposes an aggregate /status used by the smoke test that
gates production rollout in the CD workflow.
"""

from __future__ import annotations

import asyncio
import logging
import os

import httpx
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.requests import Request

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format='{"ts":"%(asctime)s","level":"%(levelname)s","svc":"gateway","msg":"%(message)s"}',
)
log = logging.getLogger("gateway")

SERVICE_VERSION = os.getenv("SERVICE_VERSION", "dev")
CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:8000").rstrip("/")
ORDERS_URL = os.getenv("ORDERS_URL", "http://orders:8000").rstrip("/")
TIMEOUT = httpx.Timeout(connect=2.0, read=5.0, write=5.0, pool=2.0)

REQUESTS = Counter(
    "http_requests_total", "Total HTTP requests", ["service", "method", "path", "status"]
)
LATENCY = Histogram("http_request_duration_seconds", "HTTP request latency", ["service", "path"])

app = FastAPI(title="gateway", version=SERVICE_VERSION)


@app.middleware("http")
async def observe(request: Request, call_next):
    path = request.url.path
    with LATENCY.labels("gateway", path).time():
        response = await call_next(request)
    REQUESTS.labels("gateway", request.method, path, str(response.status_code)).inc()
    return response


async def _proxy(method: str, url: str, json_body: dict | None = None) -> tuple[int, dict]:
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp = await client.request(method, url, json=json_body)
    except (httpx.TransportError, httpx.TimeoutException) as exc:
        log.warning("upstream failure url=%s err=%s", url, exc)
        raise HTTPException(status_code=502, detail=f"upstream unreachable: {url}") from exc
    try:
        return resp.status_code, resp.json()
    except ValueError:
        return resp.status_code, {"detail": resp.text}


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "service": "gateway", "version": SERVICE_VERSION}


@app.get("/readyz")
def readyz() -> dict:
    """Gateway readiness is intentionally shallow: it must not flap when a
    downstream is briefly unavailable, or ingress loses its only entrypoint."""
    return {"status": "ready"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/status")
async def status() -> dict:
    """Aggregate dependency view. Used as the post-deploy smoke check."""

    async def probe(name: str, base: str) -> tuple[str, str]:
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                r = await client.get(f"{base}/healthz")
            return name, "up" if r.status_code == 200 else f"degraded({r.status_code})"
        except Exception:
            return name, "down"

    results = dict(await asyncio.gather(probe("catalog", CATALOG_URL), probe("orders", ORDERS_URL)))
    healthy = all(v == "up" for v in results.values())
    return {
        "gateway": "up",
        "dependencies": results,
        "healthy": healthy,
        "version": SERVICE_VERSION,
    }


@app.get("/api/products")
async def products(limit: int = 50):
    code, body = await _proxy("GET", f"{CATALOG_URL}/products?limit={limit}")
    if code >= 400:
        raise HTTPException(status_code=code, detail=body.get("detail", "catalog error"))
    return body


@app.post("/api/orders", status_code=201)
async def create_order(payload: dict):
    code, body = await _proxy("POST", f"{ORDERS_URL}/orders", json_body=payload)
    if code >= 400:
        raise HTTPException(status_code=code, detail=body.get("detail", "orders error"))
    return body


@app.get("/api/orders")
async def list_orders():
    code, body = await _proxy("GET", f"{ORDERS_URL}/orders")
    if code >= 400:
        raise HTTPException(status_code=code, detail=body.get("detail", "orders error"))
    return body
