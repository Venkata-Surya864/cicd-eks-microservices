"""Covers the retry/timeout behaviour of CatalogClient against a mock transport."""

import httpx
import pytest

from app.catalog_client import CatalogClient, CatalogUnavailable


@pytest.mark.asyncio
async def test_returns_none_on_404(monkeypatch):
    async def handler(request):
        return httpx.Response(404)

    _patch_transport(monkeypatch, handler)
    c = CatalogClient("http://catalog:8000")
    assert await c.get_product("ghost") is None


@pytest.mark.asyncio
async def test_raises_on_5xx(monkeypatch):
    async def handler(request):
        return httpx.Response(500)

    _patch_transport(monkeypatch, handler)
    c = CatalogClient("http://catalog:8000")
    with pytest.raises(CatalogUnavailable):
        await c.get_product("p-1001")


@pytest.mark.asyncio
async def test_retries_then_gives_up_on_transport_error(monkeypatch):
    calls = {"n": 0}

    async def handler(request):
        calls["n"] += 1
        raise httpx.ConnectError("refused", request=request)

    _patch_transport(monkeypatch, handler)
    c = CatalogClient("http://catalog:8000")
    with pytest.raises(CatalogUnavailable):
        await c.get_product("p-1001")
    assert calls["n"] == 3, "should attempt exactly MAX_ATTEMPTS times"


@pytest.mark.asyncio
async def test_recovers_if_a_later_attempt_succeeds(monkeypatch):
    calls = {"n": 0}

    async def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, json={"id": "p-1001", "price_cents": 100, "stock": 3})

    _patch_transport(monkeypatch, handler)
    c = CatalogClient("http://catalog:8000")
    product = await c.get_product("p-1001")
    assert product["stock"] == 3
    assert calls["n"] == 2


def _patch_transport(monkeypatch, handler):
    """Force AsyncClient to use an in-process mock transport."""
    original_init = httpx.AsyncClient.__init__

    def patched_init(self, *args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", patched_init)
