"""HTTP client for the catalog service.

Every outbound call is bounded: a connect/read timeout plus a small number of
retries on transient failures. Without this, a single degraded catalog pod can
exhaust the orders service's worker pool and cascade the outage upstream.
"""

from __future__ import annotations

import asyncio
import logging

import httpx

log = logging.getLogger("orders.catalog_client")

DEFAULT_TIMEOUT = httpx.Timeout(connect=2.0, read=3.0, write=3.0, pool=2.0)
MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 0.1


class CatalogUnavailable(RuntimeError):
    """Raised when catalog cannot be reached after exhausting retries."""


class CatalogClient:
    def __init__(self, base_url: str, timeout: httpx.Timeout | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout or DEFAULT_TIMEOUT

    async def _request(self, method: str, path: str) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    return await client.request(method, f"{self.base_url}{path}")
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                last_exc = exc
                if attempt < MAX_ATTEMPTS:
                    # Exponential backoff. Jitter omitted for test determinism;
                    # add it before running many replicas against one dependency.
                    await asyncio.sleep(BACKOFF_BASE_SECONDS * (2 ** (attempt - 1)))
                log.warning("catalog call failed attempt=%s err=%s", attempt, exc)
        raise CatalogUnavailable(str(last_exc))

    async def ping(self) -> None:
        resp = await self._request("GET", "/healthz")
        if resp.status_code != 200:
            raise CatalogUnavailable(f"healthz returned {resp.status_code}")

    async def get_product(self, product_id: str) -> dict | None:
        resp = await self._request("GET", f"/products/{product_id}")
        if resp.status_code == 404:
            return None
        if resp.status_code >= 500:
            raise CatalogUnavailable(f"catalog returned {resp.status_code}")
        return resp.json()
