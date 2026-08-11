"""In-memory product repository.

Kept behind a small interface so the persistence layer can be replaced without
touching the HTTP handlers. For a portfolio deployment this avoids running a
database in the cluster while still exercising the full CI/CD path.
"""

from __future__ import annotations

from .models import Product

_SEED = [
    Product(id="p-1001", name="Mechanical Keyboard", price_cents=899_00, stock=12),
    Product(id="p-1002", name="27in 4K Monitor", price_cents=3499_00, stock=5),
    Product(id="p-1003", name="USB-C Dock", price_cents=1299_00, stock=27),
    Product(id="p-1004", name="Noise Cancelling Headphones", price_cents=2499_00, stock=8),
    Product(id="p-1005", name="Ergonomic Mouse", price_cents=549_00, stock=41),
]


class CatalogStore:
    def __init__(self) -> None:
        self._items: dict[str, Product] = {p.id: p for p in _SEED}

    def ready(self) -> bool:
        return len(self._items) > 0

    def count(self) -> int:
        return len(self._items)

    def list(self, limit: int = 50) -> list[Product]:
        return list(self._items.values())[:limit]

    def get(self, product_id: str) -> Product | None:
        return self._items.get(product_id)

    def decrement_stock(self, product_id: str, qty: int) -> bool:
        item = self._items.get(product_id)
        if item is None or item.stock < qty:
            return False
        item.stock -= qty
        return True
