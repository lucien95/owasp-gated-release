# OWASP-Gated Release

[![app-ci](https://github.com/lucien95/owasp-gated-release/actions/workflows/app-ci.yml/badge.svg)](https://github.com/lucien95/owasp-gated-release/actions/workflows/app-ci.yml)
[![platform-ci](https://github.com/lucien95/owasp-gated-release/actions/workflows/platform-ci.yml/badge.svg)](https://github.com/lucien95/owasp-gated-release/actions/workflows/platform-ci.yml)

A learning-first DevSecOps reference lab. A deliberately vulnerable service is stopped by OWASP-aligned gates; the hardened version is signed, policy-approved, and deployed; and the cluster refuses anything without signed evidence, including attempts to bypass the pipeline itself.

> **Status: Chapters 0 to 10 are done.** A vulnerable expense-claims API runs in a local three-node cluster, and all 11 planted flaws (all ten OWASP Top 10:2025 categories) have been attacked by hand, with evidence. The pipeline scans every push for secrets, scans the code (Semgrep) and the dependencies, image and Dockerfile (Trivy), produces an SBOM, and detects 8 of the 11 flaws, a result it re-proves on every run. See [VULNERABILITIES.md](VULNERABILITIES.md). The cluster itself now refuses root, privileged and unbounded pods (Kyverno), the same policies are tested in CI, and the database password is no longer in Git. A hardened version fixes all 11 flaws: every Chapter 1 attack, replayed as a test, fails against it and still works against the vulnerable app. The pipeline pushes the hardened image (built natively for Intel and ARM) to GHCR and signs it with no private key (keyless Cosign, GitHub's identity), and the cluster refuses any image from that repository that this pipeline did not sign on `main`. Argo CD now deploys the hardened app from Git only: the pipeline proposes each release as a one-line pull request, merging it is the release decision, and the cluster refuses direct changes to the app, even from an admin. OWASP ZAP now attacks both running apps, logged in, before anything is signed: it finds the planted SQL injection, and it found four crash paths in the hardened app that every earlier gate missed (fixed). Then the pipeline itself was attacked: an image signed on another branch was refused by the cluster, but one direct push to `main` got a SQL-injectable image signed and admitted. `main` is now locked by a ruleset with no bypass and three required checks, the same push is refused, and every workflow is pinned and linted (zizmor). Known limit: a single maintainer can still merge a pull request that weakens the pipeline. Prometheus, Alertmanager and Grafana now watch the policy engine from outside it: switching Kyverno off or deleting the signature policy raises an alert within about two minutes (91 to 131 s over three drills; target: under 3 minutes), with a runbook. Next: Chapter 11 (optional), runtime detection.

## The problem

Most pipelines scan code. Far fewer can prove that what runs in the cluster is exactly what passed those scans, and fewer still defend the pipeline itself against attack. This lab builds both, in small chapters anyone can follow.

## The application

An **expense-claims API**: employees submit claims, managers approve them, finance pays them. It was chosen because every OWASP Top 10:2025 category arises naturally from its features. Money gives attackers an obvious motive, and anyone can understand why approving your own claim is a problem ([ADR-0005](docs/adr/0005-expense-claims-api-as-the-workload.md)).

## What it demonstrates

1. **The vulnerable service is caught and never released.** The gates detect 8 of its 11 planted OWASP Top 10:2025 flaws (the other 3 are logic and design flaws that only tests catch, [VULNERABILITIES.md](VULNERABILITIES.md)). It is never signed, so the release path cannot deploy it. It runs in the cluster only as a hand-deployed attack-lab fixture, through one reviewed policy exception, so later chapters can attack it live ([ADR-0010](docs/adr/0010-gitops-release-path-with-argo-cd.md)).
2. **The hardened service is released through Git only.** It passes every gate, the pipeline signs it, and Argo CD deploys it from Git. The cluster refuses images the pipeline did not sign, and refuses direct changes to the app, even from an admin.
3. **The pipeline itself is attacked** (Chapter 9): an image signed on another branch (refused by the cluster) and a direct push to `main` (signed and admitted, then closed with a ruleset and replayed: refused), mapped to the OWASP Top 10 CI/CD Security Risks. Lesson: a signature proves where an image was built, not that its gates passed.

## Chapters

| Chapter | Topic | Status |
| --- | --- | --- |
| 0 | Setup and threat model | **Done** (`ch-00`) |
| 1 | Meet the vulnerable app | **Done** (`ch-01`) |
| 2 | Secrets and code gates | **Done** (`ch-02`) |
| 3 | Dependencies, images, SBOM | **Done** (`ch-03`) |
| 4 | Harden the cluster | **Done** (`ch-04`) |
| 5 | Fix it: the hardened app | **Done** (`ch-05`) |
| 6 | Sign and prove | **Done** (`ch-06`) |
| 7 | The release decision and GitOps | **Done** (`ch-07`) |
| 8 | Test the running app (DAST) | **Done** (`ch-08`) |
| 9 | Attack the pipeline | **Done** (`ch-09`) |
| 10 | Observe and operate | **Done** (`ch-10`) |
| 11 | Runtime detection (optional) | Planned |

Each finished chapter becomes a Git tag (`ch-00` … `ch-11`) that you can check out and run on its own.

## How this project is documented

- [Documentation standard](docs/DOCUMENTATION_STANDARD.md): how every step, decision, and screenshot is recorded
- [Architecture Decision Records](docs/adr/): every significant decision, with the rejected alternatives
- [Threat model](docs/threat-model.md): what we protect, from whom, and the chapter that addresses each threat
- [Build log](docs/BUILD_LOG.md): what happened in each working session, including what broke
- [The course](docs/learn/README.md): the story and step-by-step chapter pages, written as each chapter is built

## Run it

Local kind cluster on your laptop: no cloud account, no cost. Run `make help` to list every target.

Prerequisites: Docker, [kind](https://kind.sigs.k8s.io/), Helm, Python 3, and **kubectl v1.31.0 or newer**: `make hardened` uses `kubectl wait --for=create`, added in v1.31.0 ([CHANGELOG-1.31](https://github.com/kubernetes/kubernetes/blob/master/CHANGELOG/CHANGELOG-1.31.md), [PR #125868](https://github.com/kubernetes/kubernetes/pull/125868)). Last run end to end on a fresh cluster with kind v0.33.0, kubectl v1.38.0, Helm v4.3.3 and Docker 28.5.1 ([fresh-cluster reproduction](docs/evidence/release/fresh-cluster-summary.md)).

1. Cluster, admission policies, platform and the hardened app:

   ```sh
   make up          # create the three-node kind cluster
   make kyverno     # admission policy engine (pinned)
   make policies    # the admission policies and their one scoped exception
   make argocd      # Argo CD (pinned, checksum-checked)
   make release     # hand the hardened app to Argo CD
   make hardened    # its generated secrets and seed data
   make monitoring  # Prometheus, Alertmanager, Grafana and the Kyverno alerts
   ```

2. The vulnerable app, by hand as in [Chapter 1](docs/learn/ch-01-meet-the-vulnerable-app.md) (Steps 4a and 4b), with its database password created before the pods can start:

   ```sh
   docker build -t claims-api:vulnerable apps/vulnerable
   kind load docker-image claims-api:vulnerable --name owasp-gated-release
   kubectl apply -f infrastructure/k8s/vulnerable --context kind-owasp-gated-release
   make secrets
   kubectl rollout status deploy/db -n claims-vulnerable --context kind-owasp-gated-release --timeout=120s
   kubectl rollout status deploy/claims-api -n claims-vulnerable --context kind-owasp-gated-release --timeout=120s
   # The vulnerable db deliberately has no readiness probe (see Chapter 1), so "rolled out" does not
   # mean Postgres is accepting connections. Wait for Postgres itself over TCP, for at most 180 s:
   sh -c 'end=$(( $(date +%s) + 180 )); until kubectl --context kind-owasp-gated-release exec -n claims-vulnerable deploy/db -- pg_isready -h 127.0.0.1 -U claims -d claims; do [ "$(date +%s)" -lt "$end" ] || { echo "Postgres not ready after 180 s"; exit 1; }; sleep 2; done'
   kubectl exec deploy/claims-api -n claims-vulnerable --context kind-owasp-gated-release -- python -m app.seed
   ```

3. Scan both apps with OWASP ZAP, logged in. This needs both apps running:

   ```sh
   make dast
   ```

`make status` shows the nodes, `make alerts` lists active alerts, and `make down` deletes everything.

## Scope and honesty

- An independent laboratory on a local kind cluster. No production users, no real traffic, and no employer code or information.
- Measurements are labelled as lab results. Simulated incidents and synthetic traffic are labelled as such.
- Planted vulnerabilities are illustrative. Real applications fail in messier ways.

## License

[MIT](LICENSE)
