#!/usr/bin/env bash
# Spin up a local kind cluster, build the images, load them, deploy dev overlay.
# Lets you exercise the full Kubernetes path without an AWS bill.
set -euo pipefail

CLUSTER="${1:-shopdemo}"
SERVICES=(gateway catalog orders)

command -v kind >/dev/null || { echo "kind is required: https://kind.sigs.k8s.io"; exit 1; }
command -v kubectl >/dev/null || { echo "kubectl is required"; exit 1; }
command -v kustomize >/dev/null || { echo "kustomize is required"; exit 1; }

if ! kind get clusters | grep -qx "$CLUSTER"; then
  echo "==> creating kind cluster '$CLUSTER'"
  kind create cluster --name "$CLUSTER"
fi

for svc in "${SERVICES[@]}"; do
  echo "==> building $svc"
  docker build -t "${svc}:dev" --build-arg SERVICE_VERSION=dev "services/$svc"
  # kind nodes have their own image store; images must be loaded explicitly.
  kind load docker-image "${svc}:dev" --name "$CLUSTER"
done

echo "==> applying dev overlay"
kustomize build k8s/overlays/dev | kubectl apply -f -

echo "==> waiting for rollout"
for svc in catalog orders gateway; do
  kubectl -n shopdemo-dev rollout status "deploy/$svc" --timeout=3m
done

echo ""
echo "Cluster ready. Port-forward the gateway with:"
echo "  kubectl -n shopdemo-dev port-forward svc/gateway 8080:8000"
echo "Then run: make smoke"
