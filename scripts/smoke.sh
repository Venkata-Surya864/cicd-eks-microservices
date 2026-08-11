#!/usr/bin/env bash
# End-to-end check against a running gateway.
# Usage: scripts/smoke.sh [base_url]
set -euo pipefail

BASE="${1:-http://localhost:8080}"

echo "==> /status"
status=$(curl -fsS --retry 10 --retry-delay 2 --retry-all-errors "$BASE/status")
echo "$status"
echo "$status" | grep -q '"healthy":true' || { echo "dependencies unhealthy"; exit 1; }

echo "==> list products"
products=$(curl -fsS "$BASE/api/products")
pid=$(echo "$products" | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
echo "first product: $pid"

echo "==> place an order"
order=$(curl -fsS -X POST "$BASE/api/orders" \
  -H 'content-type: application/json' \
  -d "{\"product_id\":\"$pid\",\"quantity\":2}")
echo "$order"
echo "$order" | grep -q '"status":"confirmed"' || { echo "order not confirmed"; exit 1; }

echo "==> rejects over-ordering"
code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$BASE/api/orders" \
  -H 'content-type: application/json' \
  -d "{\"product_id\":\"$pid\",\"quantity\":100}")
[ "$code" = "409" ] || { echo "expected 409 for excess quantity, got $code"; exit 1; }

echo "==> rejects unknown product"
code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$BASE/api/orders" \
  -H 'content-type: application/json' \
  -d '{"product_id":"does-not-exist","quantity":1}')
[ "$code" = "404" ] || { echo "expected 404 for unknown product, got $code"; exit 1; }

echo ""
echo "smoke tests passed"
