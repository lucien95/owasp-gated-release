# Changelog

Each chapter is a tag. Every claim below links to evidence in [`docs/evidence/`](docs/evidence/) through its chapter page in [`docs/learn/`](docs/learn/). Independent lab, local kind cluster, $0.

## v1.0 — unreleased

The flagship as a whole: a deliberately vulnerable expense-claims API, eleven planted flaws across all ten OWASP Top 10:2025 categories, and a release path that refuses to ship them.

Before tagging: reproduce from a clean clone (D-019) and record the result as evidence.

- `make policies`: applies the four admission policies and the one scoped exception. It retries only while Kyverno's webhook times out right after `make kyverno`; a real deny fails at once. Before this, README "Run it" built a cluster with no admission policies.
- `make hardened` waits for each Deployment Argo CD creates (`kubectl wait --for=create`), then for Postgres over TCP, before seeding.
- Hardened db readiness probe checks TCP (127.0.0.1), not the Unix socket, so 'ready' means the app can connect.
- The vulnerable db is waited for over TCP before seeding (first in README step 2, now inside `make vulnerable`). That db deliberately has no readiness probe (Chapter 1).
- Prerequisite: kubectl v1.31.0 or newer (`wait --for=create`; CHANGELOG-1.31, PR #125868).
- `make vulnerable`: the Chapter 1 deploy of the vulnerable app as one target (build, kind load, namespace, `make secrets`, apply, wait for Postgres over TCP, seed); README step 2 is now this one command. The fixture in `infrastructure/k8s/vulnerable/` and `apps/vulnerable/` is unchanged.
- `make dast` writes its reports to `build/dast/` (git-ignored) instead of `docs/evidence/ch-08/zap/`, so a local scan no longer rewrites the committed Chapter 8 evidence.
- Architecture diagram drawn in Lucidchart: `docs/architecture/img/architecture.svg` on GitHub, `architecture@2x.png` (rendered from it with `make diagrams`) for Medium and LinkedIn. The four Mermaid views stay as a collapsed text version; the old mermaid-cli PNGs are removed. Diagram standard (Lucid style, SVG first, 2x PNG only where SVG is not accepted) in CLAUDE.md.
- Chapter 0 correction (line 17, note added, original sentence kept): kind's default network plugin does not enforce NetworkPolicy, so kind does not behave like Kubernetes there; Chapter 4 deferred NetworkPolicy for that reason.
- Fresh-cluster reproduction on the maintainer's laptop, in [`docs/evidence/release/`](docs/evidence/release/fresh-cluster-summary.md): 6 runs from `make down`, 5 failures with their causes and fixes (webhook not serving yet; Deployment not created yet; `wait --for=create` with two names; vulnerable db not listening yet; hardened readiness probe passing before TCP), then every step passed, including the DAST gate. Run 7 passed with `make vulnerable` and verified the hardened db probe on the live cluster. Not yet the clean-clone reproduction above.

## ch-10 — Observe and operate (2026-12-28)

- Prometheus, Alertmanager and Grafana (kube-prometheus-stack 96.2.2, checksum-checked), every pod within the cluster's own policies.
- Three alerts for "Kyverno goes dark", read from outside Kyverno (kube-state-metrics, `absent()`).
- Drills: alert in 91–131 s (admission controller to zero) and 110 s (signature policy deleted); runbook.
- Limits: detection, not prevention; no receiver; manual restore.

## ch-09 — Attack the pipeline (2026-12-28)

- An image signed on another branch: refused by the cluster.
- One direct push to `main`: a SQL-injectable image signed and admitted; then `main` locked by a ruleset (no bypass, required `gates`, `secrets`, `zizmor`) and the same push refused.
- Every action pinned to a commit SHA; zizmor 33 findings → 0.
- Limit: a single maintainer can still merge a pull request that weakens the pipeline.

## ch-08 — Test the running app (2026-12-27)

- Authenticated OWASP ZAP scan in CI and against the cluster; the release waits for it.
- The first scan was green on a known SQL injection (reduced default policy); fixed by using the full policy.
- ZAP found four crash paths in the hardened app; fixed and turned into tests.

## ch-07 — Release decision and GitOps (2026-12-26)

- Argo CD deploys the hardened app from Git only; the pipeline proposes each release as a one-line pull request.
- The cluster refuses direct changes to the app, even from an admin.

## ch-06 — Sign and prove (2026-12-26)

- Multi-architecture image (Intel, ARM) in GHCR, signed keylessly (Cosign, GitHub OIDC) after every gate.
- The cluster admits only images signed by this repository's workflow on `main`.

## ch-05 — Fix it (2026-12-21)

- Hardened app fixing all eleven flaws; every Chapter 1 attack replayed as a test: fails against the hardened app, still works against the vulnerable one.

## ch-04 — Harden the cluster (2026-12-16)

- Kyverno refuses root, privileged and unbounded pods; policies tested in CI; database password out of Git.
- Found: Kyverno scaled to zero fails open, silently (detected since ch-10).

## ch-03 — Dependencies, images and SBOM (2026-12-07)

- Trivy (pinned, checksum-verified): dependency, image and Dockerfile scans, SBOM per build.

## ch-02 — Secrets and code gates (2026-12-07)

- Gitleaks on every commit and every push; Semgrep detects 7 of 11 planted flaws, re-proved on every run.

## ch-01 — Meet the vulnerable app (2026-12-06)

- Eleven planted flaws, each attacked by hand with evidence; `VULNERABILITIES.md`.

## ch-00 — Setup and threat model (2026-10-22)

- Protected repository, local three-node kind cluster, threat model v0.1.
