# One-command start and stop for the course environment.
# Run `make help` to see every target.

CLUSTER      := owasp-gated-release
KIND_CONFIG  := infrastructure/kind/cluster.yaml
KYVERNO_VERSION := v1.20.0

.DEFAULT_GOAL := help
.PHONY: help up down status kyverno secrets

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  make %-8s %s\n", $$1, $$2}'

up: ## Create the local cluster (does nothing if it already exists)
	@if kind get clusters 2>/dev/null | grep -qx "$(CLUSTER)"; then \
		echo "Cluster '$(CLUSTER)' already exists. Nothing to do."; \
	else \
		kind create cluster --config $(KIND_CONFIG); \
	fi
	@kubectl wait --for=condition=Ready nodes --all --timeout=120s --context kind-$(CLUSTER)

down: ## Delete the local cluster and everything in it
	kind delete cluster --name $(CLUSTER)

status: ## Show the cluster's nodes
	@kubectl get nodes -o wide --context kind-$(CLUSTER)

kyverno: ## Install Kyverno, the admission policy engine (pinned version, ADR-0008)
	@if kubectl get namespace kyverno --context kind-$(CLUSTER) >/dev/null 2>&1; then \
		echo "Kyverno is already installed. Nothing to do."; \
	else \
		kubectl create --context kind-$(CLUSTER) -f https://github.com/kyverno/kyverno/releases/download/$(KYVERNO_VERSION)/install.yaml; \
	fi
	kubectl wait --for=condition=Available deployment --all -n kyverno --timeout=180s --context kind-$(CLUSTER)
	@./scripts/kyverno-enable-exceptions.sh $(CLUSTER)

secrets: ## Create the database password as a Secret in the cluster (random, never in Git; D-043)
	@if kubectl get secret db-credentials -n claims-vulnerable --context kind-$(CLUSTER) >/dev/null 2>&1; then \
		echo "Secret db-credentials already exists. Nothing to do."; \
	else \
		kubectl create secret generic db-credentials -n claims-vulnerable --context kind-$(CLUSTER) \
			--from-literal=password="$$(openssl rand -hex 24)"; \
	fi
