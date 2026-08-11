.DEFAULT_GOAL := help
SERVICES := gateway catalog orders
KIND_CLUSTER := shopdemo

.PHONY: help
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

.PHONY: install
install: ## Install dev dependencies for every service
	@for s in $(SERVICES); do \
		echo "--> $$s"; \
		python3 -m pip install -q -r services/$$s/requirements-dev.txt; \
	done

.PHONY: test
test: ## Run all unit tests
	@for s in $(SERVICES); do \
		echo "==> $$s"; \
		(cd services/$$s && python3 -m pytest -q) || exit 1; \
	done

.PHONY: lint
lint: ## Lint and format-check all services
	@for s in $(SERVICES); do \
		(cd services/$$s && ruff check app tests && ruff format --check app tests) || exit 1; \
	done

.PHONY: fmt
fmt: ## Auto-fix formatting
	@for s in $(SERVICES); do (cd services/$$s && ruff check --fix app tests && ruff format app tests); done
	@cd terraform && terraform fmt -recursive

.PHONY: up
up: ## Run the whole stack locally with Docker Compose
	docker compose up --build

.PHONY: down
down: ## Tear down the local stack
	docker compose down -v

.PHONY: smoke
smoke: ## Hit the local stack end-to-end
	@bash scripts/smoke.sh http://localhost:8080

.PHONY: kind-up
kind-up: ## Create a local kind cluster and deploy the dev overlay
	@bash scripts/kind-up.sh $(KIND_CLUSTER)

.PHONY: kind-down
kind-down: ## Delete the local kind cluster
	kind delete cluster --name $(KIND_CLUSTER)

.PHONY: manifests
manifests: ## Render the dev and prod overlays
	kustomize build k8s/overlays/dev
	kustomize build k8s/overlays/prod

.PHONY: tf-plan
tf-plan: ## Plan the AWS infrastructure
	cd terraform && terraform init && terraform plan

.PHONY: tf-apply
tf-apply: ## Provision the AWS infrastructure (creates billable resources)
	cd terraform && terraform apply
