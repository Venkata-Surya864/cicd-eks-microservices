# shopdemo — Automated CI/CD Pipeline with Kubernetes on AWS

A microservices application deployed to **AWS EKS** through a fully automated
pipeline: tested and scanned on every pull request, built into immutable
images, deployed with a smoke test, and **rolled back automatically** if that
smoke test fails.

The application itself is deliberately small. The point of this repository is
everything around it — the infrastructure, the pipeline, and the operational
behaviour under failure.

---

## Architecture

```
                      Internet
                          │
                    ┌─────▼─────┐
                    │    ALB    │  (AWS Load Balancer Controller, from Ingress)
                    └─────┬─────┘
                          │
        ┌─────────────────▼─────────────────┐   EKS cluster, namespace: shopdemo
        │             gateway               │   • only public-facing service
        │  /api/products   /api/orders      │   • HPA 2→10 on 70% CPU
        └───────┬───────────────────┬───────┘
                │                   │
        ┌───────▼───────┐   ┌───────▼───────┐
        │    catalog    │◄──│    orders     │   orders validates stock against
        │   products    │   │  order flow   │   catalog before confirming
        └───────────────┘   └───────────────┘
                │                   │
                └─────────┬─────────┘
                          │ /metrics
                  ┌───────▼────────┐
                  │   Prometheus   │──► Grafana dashboards + alert rules
                  └────────────────┘
```

| Service   | Responsibility                                    | Notable behaviour |
|-----------|---------------------------------------------------|-------------------|
| `gateway` | Single entrypoint, fans out to the other services | `/readyz` is shallow so a downstream blip never removes the only ingress target |
| `catalog` | Product inventory                                 | Stateless; `/readyz` fails if the store is empty |
| `orders`  | Order creation, validates against `catalog`       | Bounded timeouts + 3 retries; a dead dependency yields `503`, never a hang |

---

## Tech stack

**Infrastructure** Terraform · AWS VPC · EKS · ECR · IAM (OIDC federation)
**Orchestration** Kubernetes · Kustomize (dev/prod overlays) · HPA · PodDisruptionBudgets
**Pipeline** GitHub Actions · Docker Buildx · Trivy · kubeconform
**Application** Python 3.12 · FastAPI · pytest
**Observability** Prometheus · Grafana · alert rules

---

## Quickstart

### Run locally (Docker Compose)

```bash
make up          # builds and starts all services + Prometheus + Grafana
make smoke       # end-to-end check through the gateway
```

| Endpoint | URL |
|---|---|
| Gateway API | http://localhost:8080 |
| Interactive docs | http://localhost:8080/docs |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 (anonymous access enabled) |

Try it:

```bash
curl localhost:8080/status
curl localhost:8080/api/products
curl -X POST localhost:8080/api/orders \
  -H 'content-type: application/json' \
  -d '{"product_id":"p-1001","quantity":2}'
```

### Run on Kubernetes locally (kind)

No AWS account needed — this exercises the same manifests that run in production.

```bash
make kind-up
kubectl -n shopdemo-dev port-forward svc/gateway 8080:8000
make smoke
```

### Run the tests

```bash
make install
make test      # 26 tests across the three services
make lint      # ruff check + format check, same gates as CI
```

---

## Deploying to AWS

> **Costs money.** An EKS control plane, NAT gateway, and two `t3.medium` nodes
> run roughly **$150–200/month** if left up. Run `terraform destroy` when done.

**1. Provision the infrastructure**

```bash
cd terraform
terraform init
terraform apply -var 'github_repo=YOUR_USER/cicd-eks-microservices'
```

This creates a VPC across three AZs, an EKS cluster, one ECR repository per
service, and an IAM role that GitHub Actions assumes via OIDC.

**2. Wire up GitHub**

Take the values from `terraform output` and add them under
*Settings → Secrets and variables → Actions → Variables*:

| Variable | Source |
|---|---|
| `AWS_REGION` | `terraform output region` |
| `EKS_CLUSTER_NAME` | `terraform output cluster_name` |
| `AWS_DEPLOY_ROLE_ARN` | `terraform output github_deploy_role_arn` |

There are **no AWS access keys anywhere** — the workflow federates into the
role using GitHub's OIDC token, scoped to this repository's `main` branch.

**3. Install the ALB controller** (needed for the `Ingress` to provision a load balancer)

Follow the [AWS Load Balancer Controller install guide](https://kubernetes-sigs.github.io/aws-load-balancer-controller/latest/deploy/installation/).

**4. Push to `main`** — the CD workflow takes it from there.

**5. Tear down**

```bash
kubectl delete -k k8s/overlays/prod   # release the ALB before destroying the VPC
cd terraform && terraform destroy
```

---

## The pipeline

### CI — every pull request

```
paths-filter ──► test (matrix, changed services only)
                   ├─ ruff lint + format check
                   └─ pytest
             ──► validate-manifests   kustomize build + kubeconform schema check
             ──► terraform            fmt -check, init, validate
             ──► build-and-scan       docker buildx ──► Trivy ──► SARIF to Security tab
                                       └─ fails the build on fixable CRITICALs
```

Only services whose files changed get tested and built. Results land in the
repository's Security tab rather than scrolling past in a log.

### CD — merge to `main`

```
push-images ──► build + push to ECR, tagged with the git SHA
     │
     ▼
  deploy  (gated on a GitHub Environment approval)
     ├─ record currently-running images        ← rollback target
     ├─ kustomize set image + kubectl apply
     ├─ rollout status, dependency order: catalog ──► orders ──► gateway
     ├─ smoke test: /status healthy, version matches the commit,
     │              real order placed through the gateway
     └─ on any failure ──► restore the previous images and fail the run
```

Design decisions worth calling out:

- **Images are tagged with the commit SHA, never `latest`.** ECR repositories
  are set to `IMMUTABLE`, so a tag always refers to the same bytes and a
  rollback target is unambiguous.
- **The smoke test asserts the reported version equals the deployed SHA.** A
  green rollout only proves pods started; this proves the *new* code is serving.
- **Rollback captures the previous image explicitly** rather than relying on
  `kubectl rollout undo`, whose history depth is a cluster-level setting.
- **`concurrency: cd-production` with `cancel-in-progress: false`.** Two deploys
  never overlap, and an in-flight rollout is never interrupted halfway.
- **Deployments roll with `maxUnavailable: 0`**, so capacity never dips during
  a release.

---

## Operational behaviour

Failure modes are handled deliberately, and each is covered by a test:

| Scenario | Behaviour |
|---|---|
| `catalog` becomes unreachable | `orders` retries 3× with backoff, then returns `503`; its `/readyz` fails and Kubernetes removes the pod from Service endpoints |
| A downstream is briefly down | `gateway /readyz` stays `200` — ingress must not lose its only target over a transient blip |
| Order exceeds available stock | `409` with the available quantity in the message |
| Unknown product | `404`, distinct from the dependency-failure `503` |
| Node or AZ loss | PodDisruptionBudgets keep one replica up; prod spreads pods across AZs |

### Metrics

Every service exposes `/metrics`:

- `http_requests_total{service,method,path,status}`
- `http_request_duration_seconds` (histogram, for p95)
- `orders_created_total`, `orders_rejected_total{reason}`

Alert rules in `monitoring/alerts.yml` cover error rate above 5%, p95 latency
above 1s, catalog-unavailable order failures, and crash-looping pods.

---

## Security

- **No long-lived cloud credentials.** GitHub Actions federates into AWS via
  OIDC; the trust policy is pinned to this repository and to `refs/heads/main`,
  so a fork's pull request cannot assume the role.
- **Least-privilege IAM.** The deploy role can push to these ECR repositories
  and describe the cluster — nothing else. Kubernetes permissions come from an
  EKS access entry scoped to the `shopdemo` namespace.
- **Containers run as non-root** (UID 10001) with a read-only root filesystem,
  all capabilities dropped, no privilege escalation, and `RuntimeDefault`
  seccomp.
- **Images are scanned before they are pushed.** Trivy runs against the locally
  built image; a fixable CRITICAL fails the build.
- Nodes sit in **private subnets** with egress via NAT.

---

## Repository layout

```
services/{gateway,catalog,orders}/   FastAPI service, tests, multi-stage Dockerfile
k8s/base/                            Deployments, Services, HPA, PDBs, Ingress
k8s/overlays/{dev,prod}              kind-friendly dev; SHA-pinned, AZ-spread prod
terraform/                           VPC, EKS, ECR, GitHub OIDC role
.github/workflows/{ci,cd}.yml        the pipeline
monitoring/                          Prometheus config, Grafana dashboard, alerts
scripts/                             kind bootstrap, smoke test
```

---

## Known limitations

Called out deliberately rather than left for a reviewer to find:

- **State is in memory.** Restarting a pod loses orders. A real system needs
  Postgres or DynamoDB; the repository interface in `catalog/app/store.py` is
  where that swap belongs.
- **Terraform state is local by default.** The S3 backend is written but
  commented out — uncomment it before more than one person runs `apply`.
- **`single_nat_gateway = true`** saves roughly $65/month but makes one AZ a
  single point of failure for egress. Set it to `false` for real production.
- **Deployment is rolling, not blue/green.** For zero-risk cutovers, Argo
  Rollouts or Flagger would be the next step.
- **No end-to-end tests against a live cluster in CI.** The smoke test runs
  post-deploy; catching regressions earlier would mean an ephemeral kind
  cluster in the PR pipeline.

## License

MIT — see [LICENSE](LICENSE).
