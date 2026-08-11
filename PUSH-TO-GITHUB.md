# Getting this onto GitHub

The project already has git initialized with one commit, so you only need to
create the remote and push.

## Option A — GitHub CLI (one command)

```bash
cd cicd-eks-microservices
gh repo create cicd-eks-microservices --public --source=. --remote=origin --push
```

## Option B — web UI

1. Create a new **empty** repository at https://github.com/new named
   `cicd-eks-microservices`. Do **not** add a README, .gitignore, or license —
   the project already has all three, and adding them causes a push conflict.
2. Then:

```bash
cd cicd-eks-microservices
git remote add origin https://github.com/YOUR_USERNAME/cicd-eks-microservices.git
git push -u origin main
```

## Right after pushing

**1. Run `terraform fmt` once.** The CI workflow gates on
`terraform fmt -check`. The files were hand-aligned to match, but the real
binary is authoritative and I could not run it in this environment:

```bash
cd terraform && terraform fmt -recursive
cd .. && git commit -am "chore: terraform fmt" && git push
```

**2. Expect the CI workflow to run and the CD workflow to fail.** That is
correct behaviour — CD needs the AWS variables described in the README, which
do not exist until you run Terraform. If you do not plan to deploy to AWS yet,
disable the CD workflow under *Actions → CD → ⋯ → Disable workflow* so the
repository does not show a red X.

**3. Update your resume bullet.** The current entry lists a goal and a tool
list. Something closer to the evidence:

> **Automated CI/CD Pipeline with Kubernetes on AWS** — Built a three-service
> FastAPI application deployed to AWS EKS through a GitHub Actions pipeline
> with path-filtered matrix testing, Trivy image scanning, and SHA-pinned
> immutable releases. Provisioned a 3-AZ VPC, EKS cluster, and ECR with
> Terraform, authenticating CI via GitHub OIDC federation instead of static
> credentials. Deployments run a post-deploy smoke test that verifies the
> serving version matches the commit and roll back automatically on failure.
> *Terraform, AWS EKS/ECR/IAM, Kubernetes, Kustomize, Docker, GitHub Actions,
> Prometheus, Grafana*

**4. Add repository topics** so it surfaces in searches: `devops`, `kubernetes`,
`terraform`, `aws-eks`, `cicd`, `github-actions`, `docker`, `microservices`.

## Before an interview

Run it locally so you can speak from experience rather than from the README:

```bash
make up      # Docker Compose
make smoke   # end-to-end check
make kind-up # the same manifests on a real local Kubernetes cluster
```

The `## Known limitations` section of the README is deliberate — being able to
say "state is in memory, here is exactly where Postgres would go, and here is
why I left it out" is a stronger answer than pretending the design is finished.
