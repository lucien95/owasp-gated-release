# Fresh-cluster reproduction on the maintainer's laptop

**Date:** 2026-12-29 (UTC). **What:** README "Run it", every step in order, from `make down` (an empty kind cluster) to `make dast`. **Result:** runs 1–5 failed and each failure led to one fix; run 6 passed every step in 380 s. Run 7 (same day) passed every step in 372 s with `make vulnerable`, the new `make dast` output path, and the hardened db probe from PR #14 verified on the live cluster.

What this is and is not:

- The **cluster** was new each run: `make down`, then `make up`.
- The **laptop** was not clean. Host caches were reused: Docker's build cache (every layer of `claims-api:vulnerable` was `CACHED`), images already on the host (ZAP), and the kube-prometheus-stack chart archive already in `infrastructure/k8s/monitoring/upstream/` (git-ignored; still checksum-checked by `make monitoring`). Argo CD's manifest was downloaded again and checksum-checked.
- Runs 1–6 ran from the working tree of branch `fix/make-policies` (base commit `cdad153`); run 7 from branch `feat/make-vulnerable` (base commit `0e6a014`). In both cases the changes under test were not yet committed; each log's header lists the changed files. They were committed in the pull request that added each run's log.
- One person, one machine. Not reproduced by anyone else, and not a clean clone.
- Tools: kind v0.33.0, kubectl v1.38.0, Helm v4.3.3, Docker 28.5.1 (macOS, arm64).
- Lab only: a local kind cluster, the attacks are simulated, and the DAST scan ran against the lab apps.

## The verified order (README "Run it")

1. `make up` · `make kyverno` · `make policies` · `make argocd` · `make release` · `make hardened` · `make monitoring`
2. `make vulnerable`: the Chapter 1 deploy as one target: `docker build` · `kind load` · namespace · `make secrets` · the rest of `infrastructure/k8s/vulnerable/` · both `rollout status` · wait for Postgres over TCP (at most 180 s) · seed. Runs 1–6 used the same steps typed out in README step 2.
3. `make dast` (reports to `build/dast/`, git-ignored, since run 7)

## Run 7: passed, and PR #14 verified

Log: [`fresh-cluster-run-7.txt`](fresh-cluster-run-7.txt). Started 2026-12-29T16:57:34Z. README "Run it" exactly as written on branch `feat/make-vulnerable`; Argo CD deployed the hardened app from `main` at `0e6a014` (the merge of PR #14).

| Step | Command | Result | Duration |
|---|---|---|---|
| 0 | `make down` | pass | 2 s |
| 1.1 | `make up` | pass | 29 s |
| 1.2 | `make kyverno` | pass | 56 s |
| 1.3 | `make policies` | pass (1 webhook retry, as in every run since run 2) | 16 s |
| 1.4 | `make argocd` | pass | 46 s |
| 1.5 | `make release` | pass | 0 s |
| 1.6 | `make hardened` | pass (`Seeded 3 users and 3 claims.`) | 62 s |
| 1.7 | `make monitoring` | pass | 50 s |
| 2 | `make vulnerable` | pass: namespace, then `secret/db-credentials created`, then the workloads; TCP wait `no response` once, then accepting; `Seeded 3 users and 3 claims.` | 13 s |
| 3 | `make dast` | pass: "DAST gate passed: the planted SQL injection is found in the vulnerable app; the hardened app has no High, no server errors, nothing unaccepted." | 98 s |

**PR #14 on the live cluster:**

- Readiness probe of the running `claims-hardened/db` Deployment: `{"exec":{"command":["pg_isready","-h","127.0.0.1","-U","claims","-d","claims"]},"failureThreshold":3,"periodSeconds":5,"successThreshold":1,"timeoutSeconds":1}`.
- Argo CD: `Synced Healthy 0e6a01423e1d21c5b03f5de0ddfbbba6802affc1`.

**The TCP wait in `make hardened`** looped **0 times**: Postgres answered on the first `pg_isready` (`127.0.0.1:5432 - accepting connections`). It also looped 0 times in run 6, under the old Unix-socket probe. Only run 5, before the wait existed, hit the race. The window is short (about 150 ms in run 5: socket-only from 03:33:18.215 to .372, per the db's own log, see the run 5 row below), so two zero-loop runs show the wait cost nothing; they do not show the probe change alone removes the race.

**No tracked file modified by the run:** `git status` after the run listed only the branch's own uncommitted edits (`.gitignore`, `Makefile`, `README.md`) and the untracked `docs/RETROSPECTIVE.md`, the same as before the run. `make dast` wrote `hardened.html`, `hardened.json`, `rules.conf`, `vulnerable.html` and `vulnerable.json` to `build/dast/`; `docs/evidence/ch-08/zap/` was not touched.

**End state:** 33 pods, all Running; hardened image `sha256:bd0ef5b131082f0af5bfa6febd401bf9a0c94b2d550443d99203fa537166b8f7` (unchanged); all four policies Ready; the one exception in place. The vulnerable image build was again fully cached.

## Run 6: passed

Log: [`fresh-cluster-run-6.txt`](fresh-cluster-run-6.txt). Started 2026-12-29T03:37:51Z.

| Step | Command | Result | Duration |
|---|---|---|---|
| 0 | `make down` | pass | 1 s |
| 1.1 | `make up` | pass | 32 s |
| 1.2 | `make kyverno` | pass | 46 s |
| 1.3 | `make policies` | pass (1 webhook retry, see run 1) | 16 s |
| 1.4 | `make argocd` | pass | 47 s |
| 1.5 | `make release` | pass | 0 s |
| 1.6 | `make hardened` | pass (both Deployments waited for; Postgres TCP wait; `Seeded 3 users and 3 claims.`) | 61 s |
| 1.7 | `make monitoring` | pass | 49 s |
| 2.1 | `docker build -t claims-api:vulnerable apps/vulnerable` | pass (cached) | 0 s |
| 2.2 | `kind load docker-image claims-api:vulnerable --name owasp-gated-release` | pass | 4 s |
| 2.3 | `kubectl apply -f infrastructure/k8s/vulnerable` | pass | 0 s |
| 2.4 | `make secrets` | pass | 0 s |
| 2.5 | `kubectl rollout status deploy/db -n claims-vulnerable` | pass | 5 s |
| 2.6 | `kubectl rollout status deploy/claims-api -n claims-vulnerable` | pass | 0 s |
| 2.7 | Wait for Postgres over TCP (README step 2) | pass: first try `no response`, accepting 3 s later | 3 s |
| 2.8 | Seed the vulnerable app | pass (`Seeded 3 users and 3 claims.`) | 0 s |
| 3 | `make dast` | pass: "DAST gate passed: the planted SQL injection is found in the vulnerable app; the hardened app has no High, no server errors, nothing unaccepted." | 116 s |

Step 2.7 caught the race of run 4 in the act: Postgres was not yet listening on TCP when the rollout reported done.

In run 6, `make dast` still wrote its reports to `docs/evidence/ch-08/zap/`. Those four files were restored from Git after the run, so the Chapter 8 evidence is unchanged; the console summary of this scan is in the run 6 log. Since run 7 the reports go to `build/dast/`.

**Hardened image (spec and running pod):** `ghcr.io/lucien95/owasp-gated-release/claims-api@sha256:bd0ef5b131082f0af5bfa6febd401bf9a0c94b2d550443d99203fa537166b8f7`, the same digest as before `make down` ([`before-make-down.txt`](before-make-down.txt)). Kyverno's signature policy admitted it on the new cluster.

**Policies at the end:** `disallow-root-and-privileged`, `require-requests-and-memory-limit`, `only-argocd-changes-hardened-app`, `verify-hardened-image-signature` (all Ready), and one exception, `policy-exceptions/vulnerable-fixture`.

**Final pods (33, all Running; 33 before `make down` too):**

| Namespace | Pod | Ready | Status |
|---|---|---|---|
| argocd | argocd-application-controller-0 | 1/1 | Running |
| argocd | argocd-applicationset-controller-7fc94bb4dc-94kzc | 1/1 | Running |
| argocd | argocd-dex-server-5fdbff7ccd-ks4k9 | 1/1 | Running |
| argocd | argocd-notifications-controller-84ccb4fc7d-7hfmx | 1/1 | Running |
| argocd | argocd-redis-7898f4449f-l44x8 | 1/1 | Running |
| argocd | argocd-repo-server-7444dd69d5-w6sf6 | 1/1 | Running |
| argocd | argocd-server-75c5b8c6d8-bmlw9 | 1/1 | Running |
| claims-hardened | claims-api-7794f9bd84-rwzl7 | 1/1 | Running |
| claims-hardened | db-686794b9f4-hq28w | 1/1 | Running |
| claims-vulnerable | claims-api-79cd97865d-6m59d | 1/1 | Running |
| claims-vulnerable | db-7cbdd6df68-f85fg | 1/1 | Running |
| kube-system | coredns-559f6c778d-22zv4 | 1/1 | Running |
| kube-system | coredns-559f6c778d-qjdsl | 1/1 | Running |
| kube-system | etcd-owasp-gated-release-control-plane | 1/1 | Running |
| kube-system | kindnet-c77n6 | 1/1 | Running |
| kube-system | kindnet-hqpvz | 1/1 | Running |
| kube-system | kindnet-mgmd2 | 1/1 | Running |
| kube-system | kube-apiserver-owasp-gated-release-control-plane | 1/1 | Running |
| kube-system | kube-controller-manager-owasp-gated-release-control-plane | 1/1 | Running |
| kube-system | kube-proxy-4qcpv | 1/1 | Running |
| kube-system | kube-proxy-nv9zs | 1/1 | Running |
| kube-system | kube-proxy-sgbt2 | 1/1 | Running |
| kube-system | kube-scheduler-owasp-gated-release-control-plane | 1/1 | Running |
| kyverno | kyverno-admission-controller-8447fbd4d4-z6h4g | 1/1 | Running |
| kyverno | kyverno-background-controller-7489fd7988-zlj7v | 1/1 | Running |
| kyverno | kyverno-cleanup-controller-5b99ccbbb5-67t8g | 1/1 | Running |
| kyverno | kyverno-reports-controller-594d5d588c-ctkh9 | 1/1 | Running |
| local-path-storage | local-path-provisioner-75f7fc7dc5-gj6sg | 1/1 | Running |
| monitoring | alertmanager-kps-alertmanager-0 | 2/2 | Running |
| monitoring | kps-operator-7d45dbb6b6-4prwn | 1/1 | Running |
| monitoring | monitoring-grafana-64d788776c-b9lrv | 3/3 | Running |
| monitoring | monitoring-kube-state-metrics-6d96cdfc79-8khkt | 1/1 | Running |
| monitoring | prometheus-kps-prometheus-0 | 2/2 | Running |

## Runs 1–5: failures, causes, fixes

No failure was a policy deny. Each was a step that started before the thing it needed was actually serving.

| Run | Started (UTC) | Failed at | Error | Cause | Fix |
|---|---|---|---|---|---|
| [1](fresh-cluster-run-1-failed.txt) | 02:46:01 | 1.3 `make policies` (plain `kubectl apply`) | `failed calling webhook "kyverno-svc.kyverno.svc" … /celexception/validate … context deadline exceeded` | `make kyverno` restarts Kyverno's admission controller to enable exceptions. **Rollout complete is not the same as webhook serving**: the apply ran in the same second and Kyverno did not answer within 10 s. | `scripts/apply_with_webhook_retry.sh`, used by `make policies`: retries only errors containing "failed calling webhook", every 5 s, gives up after 90 s; any other error (a real deny) fails at once. It was needed once in every later run (runs 2–6, one retry each). |
| [2](fresh-cluster-run-2-failed.txt) | 02:53:47 | 1.6 `make hardened` | `rollout status deployment/db` → `deployments.apps "db" not found` | `make hardened` ran in the same second `make release` created the Argo CD Application; `rollout status` fails at once on a Deployment that does not exist yet. Argo CD had synced it (Synced, Healthy) by 02:57:16, within a minute. | `kubectl wait --for=create` before the rollouts. |
| [3](fresh-cluster-run-3-failed.txt) | 03:00:14 | 1.6 `make hardened` | `wait --for=create deployment/db deployment/claims-api` → `NotFound` for both | With **two** names in one call, kubectl v1.38 fails at once instead of waiting. | One `wait --for=create` per Deployment (proven in isolation first, below). |
| [4](fresh-cluster-run-4-failed.txt) | 03:17:21 | 2.7 vulnerable seed | `connection to server … port 5432 failed: Connection refused` | The vulnerable db has no readiness probe, by design (Chapter 1 lists it as a weakness), so "rolled out" meant "container started". The seed ran about 1 s before Postgres listened on TCP. | README step 2 waits for Postgres over TCP (`pg_isready -h 127.0.0.1`, at most 180 s) before the seed. The manifests and Chapter 1 are unchanged (see "Decisions"). |
| [5](fresh-cluster-run-5-failed.txt) | 03:30:20 | 1.6 `make hardened` (seed) | `connection to server … port 5432 failed: Connection refused` | The hardened db's readiness probe, `pg_isready` without `-h`, checks the Unix socket. On a fresh volume the postgres image first runs a setup server on the socket only (03:33:18.215–.372); the probe passed in that window, the seed connected over TCP before the real server listened (03:33:18.458). Run 4 passed this step by timing luck. | `make hardened` waits for Postgres over TCP (`pg_isready -h 127.0.0.1`, at most 180 s) before the seed. The probe itself is a follow-up. |

## Isolated tests of `kubectl wait --for=create` (before run 4)

On the run-3 cluster, kubectl v1.38.0:

| Test | Result |
|---|---|
| 1. `wait --for=create deployment/wait-probe -n default --timeout=10s`, nothing created | Waited, then `timed out waiting for the condition` after 10.2 s (rc 1). No instant `NotFound`. |
| 2a. Same wait (30 s) in the background; after 3 s, `kubectl create deployment wait-probe --image=registry.k8s.io/pause:3.10 -n default` | Create **denied by Kyverno** in `default`: `disallow-root-and-privileged` ("Containers must not run as root…") and `require-requests-and-memory-limit` ("Every container must set resources.requests.cpu and resources.requests.memory."). Evidence that the policies apply beyond the app namespaces, including `default`. They are not cluster-wide: both exclude `kube-system`, `kube-public`, `kube-node-lease`, `local-path-storage` and `kyverno` (`namespaceSelector` NotIn). The wait timed out at 30 s because nothing was created. |
| 2b. Same as 2a with a policy-compliant probe (same name and image, `runAsNonRoot`, `runAsUser: 65535`, requests and a memory limit) | Created at 3.0 s; the wait returned `condition met` at 3.6 s (rc 0). Probe deleted afterwards. |

`kubectl wait --for=create` was added in kubectl **v1.31.0** ([CHANGELOG-1.31](https://github.com/kubernetes/kubernetes/blob/master/CHANGELOG/CHANGELOG-1.31.md), "Add --for=create option to kubectl wait", [PR #125868](https://github.com/kubernetes/kubernetes/pull/125868)), hence the README prerequisite.

The two Postgres TCP waits were each tested before use: on a running db they return at once (`accepting connections`, rc 0); against a Deployment that does not exist they give up at the limit (rc 1).

## Decisions

- **No readiness probe added to the vulnerable db.** It would have fixed run 4 more simply, and it changed no published number: `trivy config infrastructure/k8s/vulnerable` (Trivy 0.76.2, the pipeline's version) gave the same 32 findings (6 high, 6 medium, 20 low) before and after, and `kyverno test infrastructure/k8s/policies/tests` gave the same 28 passing results. But Chapter 1 states that these manifests have "no readiness check", so the wait went into README step 2 instead and the fixture stays as Chapter 1 describes it.
- **Policies before Argo CD and monitoring.** `make policies` runs right after `make kyverno`, so Argo CD, the monitoring stack, the hardened app and the vulnerable app all had to pass admission. `only-argocd-changes-hardened-app` did not block `make hardened`: the namespace apply, both Secret creations and the seed `exec` were allowed.

## Follow-ups

- Done in run 7: `make vulnerable` target (absorbs the step-2 wait).
- Done in run 7: hardened db probe → `pg_isready -h 127.0.0.1` (PR #14), verified on the live cluster after merge. Decided: the `make hardened` TCP wait stays as defence in depth. It costs nothing, and zero loops in runs 6 and 7 do not prove the probe change alone removes a race of about 150 ms (see run 7).
- Done in run 7: `make dast` writes to `build/dast/` (git-ignored) instead of the committed Chapter 8 evidence.

## Files

- [`before-make-down.txt`](before-make-down.txt): pods, hardened image digest, policies and exceptions of the previous cluster, saved before the first `make down`.
- `fresh-cluster-run-1-failed.txt` … `fresh-cluster-run-5-failed.txt`, [`fresh-cluster-run-6.txt`](fresh-cluster-run-6.txt), [`fresh-cluster-run-7.txt`](fresh-cluster-run-7.txt): full console output of each run.
