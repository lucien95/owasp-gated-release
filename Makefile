# One-command start and stop for the course environment.
# Run `make help` to see every target.

CLUSTER      := owasp-gated-release
KIND_CONFIG  := infrastructure/kind/cluster.yaml
KYVERNO_VERSION := v1.20.0
# Argo CD (Chapter 7, ADR-0010): pinned patch of the 3.6 line. The checksum is of the
# tag's manifests/install.yaml, recorded when it was first downloaded (2026-12-26).
ARGOCD_VERSION := v3.6.7
ARGOCD_INSTALL_SHA256 := d66136c93d0bb5af563e5dc784dfdf1276e13a2e2dbcd559454c84ebebcfbb04
ARGOCD_DIR := infrastructure/k8s/argocd/install
KPS_VERSION := 96.2.2
# SHA-256 of kube-prometheus-stack-96.2.2.tgz, equal to the digest in the chart repository's index.
KPS_CHART_SHA256 := 7a77015553da1cf6167136a58873d3d421886eedfc97bc36e764f94cbe638089
MON_DIR := infrastructure/k8s/monitoring

.DEFAULT_GOAL := help
.PHONY: help up down status kyverno policies argocd monitoring release secrets vulnerable hardened dast alerts docs-venv medium diagrams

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

policies: ## Apply the Kyverno admission policies and their one scoped exception (ADR-0008, 0009, 0010)
	@# Without this, Kyverno runs with no policies: no no-root rule, no signature check,
	@# no Argo-CD-only rule. Not recursive: policies/tests/ holds CLI test fixtures only.
	@# Retries only while Kyverno's webhook is not answering yet (run 1, docs/evidence/release/).
	./scripts/apply_with_webhook_retry.sh kind-$(CLUSTER) infrastructure/k8s/policies/
	@$(KUBECTL) get validatingpolicies,imagevalidatingpolicies
	@$(KUBECTL) get policyexceptions.policies.kyverno.io -A

argocd: ## Install Argo CD (pinned, checksum-checked, with resource limits; ADR-0010)
	@mkdir -p $(ARGOCD_DIR)/upstream
	curl -sSfL -o $(ARGOCD_DIR)/upstream/install.yaml https://raw.githubusercontent.com/argoproj/argo-cd/$(ARGOCD_VERSION)/manifests/install.yaml
	@echo "$(ARGOCD_INSTALL_SHA256)  $(ARGOCD_DIR)/upstream/install.yaml" | shasum -a 256 -c -
	$(KUBECTL) create namespace argocd --dry-run=client -o yaml | $(KUBECTL) apply -f -
	@# Server-side apply: Argo CD's CRDs are too large for client-side apply annotations.
	$(KUBECTL) apply --server-side --force-conflicts -k $(ARGOCD_DIR)
	$(KUBECTL) rollout status statefulset/argocd-application-controller -n argocd --timeout=300s
	$(KUBECTL) wait --for=condition=Available deployment --all -n argocd --timeout=300s

monitoring: ## Install Prometheus, Alertmanager and Grafana (pinned, checksum-checked) plus the Kyverno alerts (Chapter 10, ADR-0013)
	@mkdir -p $(MON_DIR)/upstream
	@test -f $(MON_DIR)/upstream/kube-prometheus-stack-$(KPS_VERSION).tgz || \
		helm pull kube-prometheus-stack --repo https://prometheus-community.github.io/helm-charts --version $(KPS_VERSION) -d $(MON_DIR)/upstream
	@echo "$(KPS_CHART_SHA256)  $(MON_DIR)/upstream/kube-prometheus-stack-$(KPS_VERSION).tgz" | shasum -a 256 -c -
	$(KUBECTL) create namespace monitoring --dry-run=client -o yaml | $(KUBECTL) apply -f -
	@# Grafana's admin password: random, generated once, never in Git (D-043).
	@$(KUBECTL) get secret grafana-admin -n monitoring >/dev/null 2>&1 || \
		$(KUBECTL) create secret generic grafana-admin -n monitoring \
			--from-literal=admin-user=admin --from-literal=admin-password="$$(openssl rand -hex 16)"
	helm upgrade --install monitoring $(MON_DIR)/upstream/kube-prometheus-stack-$(KPS_VERSION).tgz \
		--kube-context kind-$(CLUSTER) -n monitoring -f $(MON_DIR)/values.yaml --wait --timeout 10m
	$(KUBECTL) apply -f $(MON_DIR)/kyverno-goes-dark.yaml -f $(MON_DIR)/kyverno-goes-dark-dashboard.yaml

secrets: ## Create the database password as a Secret in the cluster (random, never in Git; D-043)
	@if kubectl get secret db-credentials -n claims-vulnerable --context kind-$(CLUSTER) >/dev/null 2>&1; then \
		echo "Secret db-credentials already exists. Nothing to do."; \
	else \
		kubectl create secret generic db-credentials -n claims-vulnerable --context kind-$(CLUSTER) \
			--from-literal=password="$$(openssl rand -hex 24)"; \
	fi

VULN_DIR := infrastructure/k8s/vulnerable

vulnerable: ## Build, load, deploy and seed the vulnerable app, as Chapter 1 does by hand (Steps 4a, 4b)
	@# The fixture itself (apps/vulnerable, $(VULN_DIR)) stays exactly as Chapter 1 documents it.
	docker build -t claims-api:vulnerable apps/vulnerable
	kind load docker-image claims-api:vulnerable --name $(CLUSTER)
	@# Namespace first, then the database password (make secrets), then the workloads that read it.
	$(KUBECTL) apply -f $(VULN_DIR)/00-namespace.yaml
	@$(MAKE) --no-print-directory secrets
	$(KUBECTL) apply -f $(VULN_DIR)/
	$(KUBECTL) rollout status deploy/db -n claims-vulnerable --timeout=120s
	$(KUBECTL) rollout status deploy/claims-api -n claims-vulnerable --timeout=120s
	@# The vulnerable db deliberately has no readiness probe (Chapter 1), so "rolled out" does not
	@# mean Postgres accepts connections (fresh-cluster run 4). Wait for it over TCP, at most 180 s.
	end=$$(( $$(date +%s) + 180 )); until $(KUBECTL) exec -n claims-vulnerable deploy/db -- pg_isready -h 127.0.0.1 -U claims -d claims; do [ "$$(date +%s)" -lt "$$end" ] || { echo "Postgres not ready after 180 s"; exit 1; }; sleep 2; done
	$(KUBECTL) exec -n claims-vulnerable deploy/claims-api -- python -m app.seed

HARDENED_DIR := infrastructure/k8s/hardened
KUBECTL      := kubectl --context kind-$(CLUSTER)

release: ## Hand the hardened app to Argo CD: it deploys from Git from now on (Chapter 7, ADR-0010)
	$(KUBECTL) apply -f infrastructure/k8s/argocd/apps/

hardened: ## Create the hardened app's generated secrets and seed it; Argo CD deploys it (Chapters 5-7)
	@# No local build since Chapter 6, no kubectl apply since Chapter 7: Argo CD applies
	@# infrastructure/k8s/hardened/ from Git. Only the Secrets (never in Git) are made here.
	$(KUBECTL) apply -f $(HARDENED_DIR)/00-namespace.yaml
	@# Two generated secrets, never in Git: the database password and the token-signing key (F02 fix).
	@$(KUBECTL) get secret db-credentials -n claims-hardened >/dev/null 2>&1 || \
		$(KUBECTL) create secret generic db-credentials -n claims-hardened --from-literal=password="$$(openssl rand -hex 24)"
	@$(KUBECTL) get secret app-secrets -n claims-hardened >/dev/null 2>&1 || \
		$(KUBECTL) create secret generic app-secrets -n claims-hardened --from-literal=jwt-secret="$$(openssl rand -hex 32)"
	@# Argo CD creates the Deployments a few seconds after `make release`; rollout status fails
	@# at once on a Deployment that does not exist yet (fresh-cluster run 2, docs/evidence/release/).
	@# One resource per call: with two names, kubectl v1.38 fails at once with NotFound instead of
	@# waiting (run 3). Needs kubectl >= v1.31.0.
	$(KUBECTL) wait --for=create deployment/db -n claims-hardened --timeout=180s
	$(KUBECTL) wait --for=create deployment/claims-api -n claims-hardened --timeout=180s
	$(KUBECTL) rollout status deployment/db -n claims-hardened --timeout=180s
	$(KUBECTL) rollout status deployment/claims-api -n claims-hardened --timeout=180s
	@# The db's readiness probe (pg_isready over the Unix socket) can pass while Postgres's first-start
	@# setup server is up, before it listens on TCP (fresh-cluster run 5). Wait for TCP, at most 180 s.
	end=$$(( $$(date +%s) + 180 )); until $(KUBECTL) exec -n claims-hardened deploy/db -- pg_isready -h 127.0.0.1 -U claims -d claims; do [ "$$(date +%s)" -lt "$$end" ] || { echo "Postgres not ready over TCP after 180 s"; exit 1; }; sleep 2; done
	$(KUBECTL) exec -n claims-hardened deploy/claims-api -- python -m app.seed

DAST_OUT := build/dast

dast: ## Scan both running apps with OWASP ZAP, logged in (Chapter 8, ADR-0011)
	@# Reports go to $(DAST_OUT)/ (git-ignored), so a local scan never rewrites the committed
	@# Chapter 8 evidence in docs/evidence/ch-08/zap/. CI sets its own OUT.
	@# The port-forward is restarted in a loop: kubectl port-forward exits after some
	@# upstream errors, which happened mid-scan on the vulnerable app (run #2).
	@for app in vulnerable hardened; do \
		if [ $$app = vulnerable ]; then port=18001; else port=18002; fi; \
		echo "=== $$app: reseed, port-forward :$$port, scan"; \
		$(KUBECTL) -n claims-$$app exec deploy/claims-api -- python -m app.seed >/dev/null; \
		( while true; do $(KUBECTL) -n claims-$$app port-forward svc/claims-api $$port:8000 >/dev/null 2>&1; sleep 1; done ) & pf=$$!; \
		sleep 3; \
		OUT=$(DAST_OUT) ./scripts/dast.sh $$app http://127.0.0.1:$$port http://host.docker.internal:$$port || { kill $$pf; pkill -f "port-forward svc/claims-api $$port:8000"; exit 1; }; \
		kill $$pf; pkill -f "port-forward svc/claims-api $$port:8000" || true; \
		$(KUBECTL) -n claims-$$app exec deploy/claims-api -- python -m app.seed >/dev/null; \
	done
	OUT=$(DAST_OUT) python3 scripts/dast_report.py vulnerable hardened
	OUT=$(DAST_OUT) python3 scripts/dast_gate.py

alerts: ## List the alerts Alertmanager holds right now (Chapter 10)
	@./scripts/alerts.sh

# Docs tooling: local, git-ignored .venv only, no global installs. Exact versions and hashes
# (scripts/requirements-docs.txt, --require-hashes). CairoSVG loads the cairo C library;
# on macOS that is Homebrew's, found through DYLD_FALLBACK_LIBRARY_PATH.
DOCS_PY := DYLD_FALLBACK_LIBRARY_PATH="$$(brew --prefix 2>/dev/null)/lib" .venv/bin/python -I

docs-venv:
	@test -x .venv/bin/python || python3 -m venv .venv
	@.venv/bin/python -m pip install -q --disable-pip-version-check --require-hashes -r scripts/requirements-docs.txt

medium: docs-venv ## Build a paste-ready Medium page: make medium CH=<page> [PIN=<commit>] -> build/medium/<page>.html
	@test -n "$(CH)" || { echo "usage: make medium CH=<page>, e.g. make medium CH=01-overview"; exit 1; }
	@# PIN=<pushed commit> previews an unmerged branch (PREVIEW banner); publish only from a build without PIN.
	MEDIUM_PIN="$(PIN)" $(DOCS_PY) scripts/medium_build.py $(CH)

diagrams: docs-venv ## Render every docs/architecture/img/*.svg to <name>@2x.png on white, for Medium/LinkedIn (CLAUDE.md, Diagrams)
	@for f in docs/architecture/img/*.svg; do \
	  out="$${f%.svg}@2x.png"; \
	  $(DOCS_PY) -c 'import sys, cairosvg; cairosvg.svg2png(url=sys.argv[1], write_to=sys.argv[2], scale=2, background_color="white")' "$$f" "$$out" && echo "$$f -> $$out"; \
	done
