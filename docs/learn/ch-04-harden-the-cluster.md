# Chapter 4: Harden the cluster

> **Status:** Done (tag `ch-04`)
> **Time:** about 4 hours · **Cost:** $0 · **You will need:** the repository at tag `ch-03`, the kind cluster from Chapter 0 with the vulnerable app deployed (Chapter 1)

## Goal

By the end of this chapter, the cluster itself refuses pods that run as root, run privileged, or do not declare their CPU and memory needs. The same rules run in CI against every manifest change. The database password is no longer in Git.

## Why this matters

Chapters 2 and 3 scan code, dependencies and images before anything runs. Nothing yet stops an unsafe *workload* from running: anyone with `kubectl` access can start a root container, and a pod with no memory limit can starve a whole node. Chapter 3 *detected* the root container in the pipeline. A pipeline can be skipped; the cluster's front door cannot.

Maps to: OWASP Top 10:2025 **A02 Security Misconfiguration** (root and privileged containers, missing resource limits, a password in plain text in Git).

## Concepts first

- **Admission control.** Every request to create or change something in Kubernetes goes through the API server, which can ask an **admission webhook** "may this be created?" before saving it. A webhook that says no stops the object from existing. Think of a bouncer at the door: it checks people coming in, not people already inside.
- **Kyverno** is a policy engine that runs as such a webhook. Policies are Kubernetes resources, so they are reviewed and applied like any other manifest ([ADR-0008](../adr/0008-kyverno-admission-policies.md)).
- **`ValidatingPolicy`** is Kyverno's current policy type. Each rule is a **CEL** expression (Common Expression Language, the same language Kubernetes uses for its own built-in admission policies) that must be true, or the request is denied with the rule's message.
- **Autogen.** Policies are written for Pods, but you usually create Deployments. Autogen makes Kyverno check the Deployment's pod template too, so `kubectl apply` fails immediately instead of the Deployment being accepted and its pods silently never starting.
- **Fail closed vs fail open.** If the webhook cannot be reached, the API server either refuses the request (fail closed: safe, but nobody can deploy) or lets it through unchecked (fail open: available, but unprotected). The app's own flaw **F04** fails open. Kyverno fails closed when it crashes, and open when it is switched off (Step 9).
- **A PolicyException** lets a named workload bypass a policy, without editing the policy. The exception is a separate, reviewable file.
- **A Kubernetes Secret** holds sensitive values for pods. It is only base64-encoded, not encrypted: a Secret committed to Git is as exposed as plain text.

## Before you start

- Starting point: `git checkout ch-03`
- `make up` reports the cluster exists and all three nodes are Ready.
- `kubectl get pods -n claims-vulnerable` shows `db` and `claims-api` Running.

## Steps

### Step 1: Check the cluster against the tool

Why: an admission controller sits in the path of every request. Running it on an untested Kubernetes version is how a cluster ends up refusing everything.

The Kyverno release page lists **v1.20 (November 2026)** as the supported release, tested on **Kubernetes v1.34 to v1.37** (checked 2026-12-16).

```bash
kubectl version | grep Server
```

```text
Server Version: v1.37.0
```

Supported, but at the very top of the tested range: if Kyverno behaves strangely, the version pairing is the first suspect.

### Step 2: Install Kyverno, pinned

Why: same rule as Gitleaks and Trivy. Everyone who runs this repository gets the version this chapter was tested with.

```bash
make kyverno
```

The [`Makefile`](../../Makefile) target pins `KYVERNO_VERSION := v1.20.0` (published in November 2026, about a month before this chapter: the same cooldown as Trivy in Chapter 3), installs the release's own `install.yaml`, and waits until every Kyverno controller is Available. It uses `kubectl create`, not `apply`: Kyverno's CustomResourceDefinitions are too large for `apply`'s bookkeeping annotation. Because `create` fails on a second run, the target checks first and prints "Kyverno is already installed. Nothing to do."

Result: four controllers Running (admission, background, cleanup, reports). Evidence: [`04-02-kyverno-install.txt`](../evidence/ch-04/04-02-kyverno-install.txt).

**The release notes and the cluster disagreed.** Kyverno's 1.19 announcement said 1.20 would *remove* the legacy `ClusterPolicy` type. The v1.20.0 install still created it:

```bash
kubectl get crd clusterpolicies.kyverno.io \
  -o jsonpath='{range .spec.versions[*]}{.name} served={.served} deprecated={.deprecated}{"\n"}{end}'
```

```text
v1 served=true deprecated=true
v2beta1 served=true deprecated=true
```

Deprecated, still served. This lab uses the new type either way, but the leftover type comes back as a trap in Step 4.

### Step 3: Refuse root and privileged pods

Why: a privileged container can do almost anything its node can. A container running as root turns any code-execution bug into root on the container: Chapter 1's attack 9 ran `id` through F10 and got `uid=0(root)`.

[`disallow-root-and-privileged.yaml`](../../infrastructure/k8s/policies/disallow-root-and-privileged.yaml) has three rules, checked on every container (normal, init and ephemeral debug containers):

| Rule | Denies | Why this one exists |
| --- | --- | --- |
| 1 | `securityContext.privileged: true` | Privileged means near-host access |
| 2 | Containers without `runAsNonRoot: true` (set on the container or inherited from the pod) | The container must *promise* not to run as root; Kubernetes then refuses to start it as root |
| 3 | `runAsUser: 0` on the pod or a container | Closes a loophole: "I promise non-root" plus "run me as user 0" |

It denies (`validationActions: Deny`), checks Deployments through autogen, and applies to every namespace except Kubernetes' and Kyverno's own system namespaces, so the cluster can still repair itself if Kyverno is down. `.?field.orValue(x)` in the CEL means "the field if it is set, otherwise x".

```bash
kubectl apply -f infrastructure/k8s/policies/
kubectl get validatingpolicies
```

**The first test proved nothing.**

```bash
kubectl apply --dry-run=server -f infrastructure/k8s/vulnerable/
```

```text
deployment.apps/db unchanged (server dry run)
deployment.apps/claims-api unchanged (server dry run)
```

"Unchanged" means kubectl compared the file with the cluster, found no difference and **sent no request**. Kyverno never saw it: a broken policy and a perfect one print the same thing. A test that cannot fail is not a test.

Three tests that can fail, each with `--dry-run=server` (the request goes through admission; nothing is saved):

| Test | Proves | Result |
| --- | --- | --- |
| A bare pod with no `securityContext` | The Pod rule fires | **Denied:** "Containers must not run as root…" |
| The real `20-api.yaml`, renamed so it is a new object | Autogen catches the real vulnerable Deployment | **Denied** |
| The same pod with `runAsNonRoot: true` | The policy lets good pods through (positive control) | **Allowed** |

Evidence: [`04-03-admission-tests.txt`](../evidence/ch-04/04-03-admission-tests.txt).

Two details in that output matter. The webhook's name ends in `svc-fail`: it **fails closed**. And in the second test the Service was created *before* the Deployment was denied: `kubectl create` with several objects is not atomic, and without `--dry-run` it would have left a Service pointing at nothing.

### Step 4: Keep the vulnerable app deployable, visibly

Why: the policy now refuses the vulnerable app, which later chapters must attack while it runs (Chapter 8 scans it live). The vulnerable app is a known-bad test fixture ([ADR-0007](../adr/0007-vulnerable-app-as-known-bad-fixture.md)), so it needs a way in that nothing else gets.

Three options were considered: exclude its namespace inside the policy (one line, but a quiet hole in a "cluster-wide" rule), a second copy of the policy in audit-only mode for that namespace (two copies to keep in sync), or a **PolicyException**. The exception won: the hole is a separate file, named, commented and reviewable.

[`exception-vulnerable-fixture.yaml`](../../infrastructure/k8s/policies/exception-vulnerable-fixture.yaml):

- lives in its own namespace, `policy-exceptions`, so permission to *grant* an exception can be separated from permission to *deploy*;
- matches only namespace `claims-vulnerable`, the Deployments named `db` and `claims-api`, and the pods carrying their `app` labels (pods get random names, so they are matched by label);
- states its limitation: inside that namespace, any pod labelled `app=db` is exempt.

**The exception was accepted, and ignored.** Kyverno's documentation says exceptions are disabled by default, and v1.20.0's install confirmed it:

```text
"--enablePolicyException=false"
Warning: PolicyException resources would not be processed until it is enabled.
```

Without a before-and-after test, it would have looked finished. [`scripts/kyverno-enable-exceptions.sh`](../../scripts/kyverno-enable-exceptions.sh), run by `make kyverno`, sets `--enablePolicyException=true` and adds `--exceptionNamespace=policy-exceptions`, so exceptions count only from that one namespace. It does nothing if they are already enabled.

**Fail closed, observed.** Changing those flags restarts Kyverno's admission controller, which runs one copy. A test run during the restart:

```text
Error from server (InternalError): ... failed calling webhook "vpol.validate.kyverno.svc-fail": ... connect: connection refused
Error from server (InternalError): ... failed calling webhook "vpol.validate.kyverno.svc-fail": ... context deadline exceeded
```

Both requests were **refused**, not let through. Security kept, availability lost: while Kyverno is down, nobody deploys to a policed namespace. Production runs several replicas of the admission controller with a PodDisruptionBudget. Evidence: [`04-04-fail-closed-during-restart.txt`](../evidence/ch-04/04-04-fail-closed-during-restart.txt).

Then, with exceptions enabled (`kubectl replace --dry-run=server` always sends a request, unlike `apply`):

| Test | Before the exception | After |
| --- | --- | --- |
| The vulnerable Deployments | Denied | **Allowed** |
| A root pod labelled `app=other` in the same namespace | Denied | **Still denied** |

Evidence: [`04-05-exception-before-after.txt`](../evidence/ch-04/04-05-exception-before-after.txt).

**The audit command that lies.** Deleting an old exception with `kubectl delete policyexception <name>` answered "not found", although it existed. Kyverno v1.20 still installs *two* types called `PolicyException`, and the short name resolves to the deprecated legacy one. `kubectl get policyexceptions -A`, the obvious audit command, would answer "No resources found" on a cluster with an exception in place. Use the full name:

```bash
kubectl get policyexceptions.policies.kyverno.io -A
```

### Step 5: Require resource requests and a memory limit

Why: a pod with no memory limit can grow until the node runs out of memory, and the kernel then kills processes, possibly in *other* pods. A pod with no requests gives the scheduler nothing to plan with.

[`require-requests-and-memory-limit.yaml`](../../infrastructure/k8s/policies/require-requests-and-memory-limit.yaml) requires CPU and memory **requests** and a memory **limit**, but deliberately **not a CPU limit**. Running out of memory kills a process; running out of CPU only slows it down. A CPU limit throttles a pod even when the node has idle CPU, causing latency spikes that are hard to trace. The exception was extended to this policy, so the vulnerable app stays exactly as Chapter 1 deployed it.

| Test | Result |
| --- | --- |
| Vulnerable Deployments (exception covers both policies) | Allowed |
| A pod as the fixture's Deployment would create it (`app=db`) | Allowed: the pod part of the exception works |
| An unsafe pod with another label | **Denied by both policies**, in one message |
| Non-root, with requests and a memory limit (positive control) | Allowed |

Evidence: [`04-06-two-policies-and-exception.txt`](../evidence/ch-04/04-06-two-policies-and-exception.txt).

### Step 6: Take the database password out of Git

Why: `local-dev-only` sat in plain text in two manifests. Moving it into a Secret *file* would change nothing, since base64 is not encryption.

Three options were considered: a password generated straight into the cluster, never in Git; Sealed Secrets (an encrypted Secret in Git, decrypted by a controller); or External Secrets with a mocked AWS Secrets Manager in LocalStack. The simplest won for this chapter:

```bash
make secrets
```

creates the Secret `db-credentials` with `openssl rand -hex 24`: random, never written to a file, never printed. Hex rather than base64, because the password ends up inside a URL, where base64's `/`, `+` and `=` would corrupt it. The manifests now read it with `secretKeyRef`, and the API builds its URL with `$(DB_PASSWORD)`, which Kubernetes fills in only from variables defined *earlier* in the list.

What this does **not** protect: the value sits unencrypted in the cluster's datastore (kind does not enable encryption at rest), and a Secret created by hand is outside Git, so the GitOps chapter has to revisit it.

The redeploy was the first **real** deploy through Kyverno, allowed by the exception. Then the seed failed:

```text
psycopg.errors.ConnectionTimeout: connection timeout expired
```

A *timeout*, not `password authentication failed`: the app never got far enough to send the password. Two minutes later the same command printed `Seeded 3 users and 3 claims.` The likely cause: neither Deployment has a **readiness probe**, so "successfully rolled out" meant "container started", not "Postgres accepting connections". Chapter 1 listed "no readiness check" as a known weakness; here it caused a real failure. Evidence: [`04-07-db-password-secret.txt`](../evidence/ch-04/04-07-db-password-secret.txt).

### Step 7: Test the same policies in CI

Why: admission catches a bad manifest when someone deploys it. CI catches it when someone *proposes* it, before any cluster sees it.

[`platform-ci.yml`](../../.github/workflows/platform-ci.yml) installs the Kyverno CLI v1.20.0, the same version as the cluster, from the official release, checked against its published SHA-256, with no third-party action. It runs:

```bash
kyverno test infrastructure/k8s/policies/tests --detailed-results
```

[`kyverno-test.yaml`](../../infrastructure/k8s/policies/tests/kyverno-test.yaml) declares the expected results, inverted for the fixture as in Chapters 2 and 3:

- the vulnerable `db` and `claims-api` Deployments **must fail** both policies;
- [`good-deployment.yaml`](../../infrastructure/k8s/policies/tests/good-deployment.yaml), a compliant Deployment that is never deployed, **must pass** both.

The exception is deliberately not part of this test: the point is that the policies still catch the vulnerable manifests.

Before it went into CI, the test was sabotaged twice to prove it can fail:

| Change | Result |
| --- | --- |
| None | 16 tests passed, exit 0 |
| Expect the good Deployment to fail | "Want fail, got pass", exit 1 |
| Make the vulnerable `db` compliant | "Want fail, got pass", exit 1 |

`platform-ci` run #1 passed.

The workflow file had to be created by hand: the tool used to build this lab is not allowed to write files under `.github/workflows/`. A file that decides what runs with the repository's credentials is exactly what an attacker wants to change: "poisoned pipeline execution" heads the OWASP Top 10 CI/CD Security Risks (Chapter 9).

### Step 8: When CI broke for a reason outside the repository

The push that added `platform-ci` also edited one *comment* in `app-ci.yml`, and `app-ci` went red. It failed before checking out any code:

```text
/usr/bin/docker pull postgres:18
Error response from daemon: authentication required - incorrect username or password
```

Docker Hub refused anonymous pulls from GitHub's runners, three times, and again on a re-run. The CI test database was switched to **`mirror.gcr.io`**, Google's mirror of Docker Hub. `test` passed; then `build` failed in one second, on the next Docker Hub download, the base image:

```text
#3 ERROR: failed to authorize: failed to fetch oauth token: ... 401 Unauthorized: incorrect username or password
 >>> FROM python:3.12-slim
```

The first error on screen was a misleading traceback from a later step, "List what was found", crashing because no scan had produced a report. The real error was two steps above it.

The fix took the base image from the mirror **and pinned it by digest**, which closes a gap: Chapter 1 said the base image would be pinned, and until now the Dockerfile used the moving tag `python:3.12-slim`.

```dockerfile
FROM mirror.gcr.io/library/python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
```

Before pushing, `docker buildx imagetools inspect` confirmed the digest is the multi-platform index (including `linux/amd64` for GitHub's runners), not the Mac's own arm64 image. Its label says `3.12.16-slim-trixie`. `app-ci` run #9: all three jobs green. Evidence: [`04-08-ci-docker-hub-refusals.txt`](../evidence/ch-04/04-08-ci-docker-hub-refusals.txt).

A mirror restores availability; a digest makes *what* is pulled exact, whichever server serves it.

### Step 9 (found after the tag): switch the bouncer off politely, and the door opens

Why: rehearsing the fail-closed moment for the video, Kyverno was stopped deliberately with `kubectl -n kyverno scale deployment kyverno-admission-controller --replicas=0`. A compliant pod was admitted, which proves nothing (it would be admitted anyway). So the test was repeated with a root pod:

| State | Policy webhooks registered | Root pod |
| --- | --- | --- |
| Kyverno running | Yes | **Denied** |
| Admission controller scaled to 0 | **No**: only Kyverno's two internal webhooks remain | **Admitted**, with no error and no warning |
| Scaled back to 1 | Yes, re-registered within seconds | **Denied** |

When Kyverno is stopped gracefully, it deletes its own webhook registrations, so the API server stops asking anyone. Kyverno's documentation says it tries to clean up its webhooks when terminated; the design goal is that a stopped policy engine cannot block the whole cluster. The consequence: anyone allowed to scale one Deployment in the `kyverno` namespace can switch off every policy, silently. Step 4's refusals happened during a *restart*, when the webhook was still registered and nobody answered.

| How Kyverno goes away | Result |
| --- | --- |
| Crash or restart (webhook registered, nothing answering) | **Fail closed:** every request refused |
| Scaled to 0 (webhook deleted on the way out) | **Fail open:** every request admitted, unchecked |

Not fixed in this chapter; it is recorded as a known limitation. Options to weigh later: restrict with RBAC who may scale or delete anything in `kyverno`; alert when the admission controller has no ready replicas or its webhook registration disappears (Chapter 10); and have Kyverno generate native `ValidatingAdmissionPolicy` objects, which the API server enforces itself without a webhook (at the cost of autogen). Evidence: [`04-09-fail-open-when-scaled-to-zero.txt`](../evidence/ch-04/04-09-fail-open-when-scaled-to-zero.txt).

## Break it, catch it, fix it, prove it

1. **Break it:** done in Chapter 1: root containers, no resource limits, the password in Git.
2. **Catch it:** the cluster now **refuses** root, privileged and unbounded pods at admission, and `platform-ci` rejects such manifests on every change. The vulnerable app still runs, through one documented exception.
3. **Fix it:** the database password is out of Git, and the base image is pinned. The workloads themselves are fixed in the hardened app (non-root image, limits, readiness probes), in a later chapter.
4. **Prove it:** policy tests in CI that are shown to fail when the expectation is wrong; admission tests with positive controls.

## Decisions and tradeoffs

| Decision | Chosen | Rejected | Why | ADR |
| --- | --- | --- | --- | --- |
| Policy engine | Kyverno v1.20.0, `ValidatingPolicy` (CEL) | Pod Security Admission; OPA Gatekeeper | PSA cannot require limits or verify signatures (Chapter 6); Gatekeeper adds a second language, Rego | [0008](../adr/0008-kyverno-admission-policies.md) |
| Policy type | `ValidatingPolicy` | Legacy `ClusterPolicy` | Deprecated in 1.19; many tutorials still show it | [0008](../adr/0008-kyverno-admission-policies.md) |
| Vulnerable app vs policies | A scoped `PolicyException` in its own namespace | Excluding the namespace in the policy; an audit-only copy | The hole is named, owned and reviewable | — |
| CPU limit | Not required (requests and a memory limit are) | Require all four | A CPU limit throttles even on an idle node; memory exhaustion is the dangerous one | — |
| Database password | Generated into the cluster, never in Git | Sealed Secrets; External Secrets + LocalStack | Simplest correct answer now; must be revisited for GitOps | — |
| Where CI pulls images | `mirror.gcr.io`, base image pinned by digest | Docker Hub; a Docker Hub login | Docker Hub refused anonymous pulls; a login would mean a new secret to protect | — |
| NetworkPolicy | Deferred | Write it now | kind's default network plugin does not enforce NetworkPolicy: a policy that is never enforced is security theatre | — |

## What broke

1. **A dry-run test that never reached admission** ("unchanged"). Replaced by tests that always send a request.
2. **The legacy `ClusterPolicy` type still installed**, contradicting the release notes.
3. **A PolicyException accepted but ignored:** exceptions are off by default.
4. **Every deploy refused while Kyverno restarted** (fail closed, one replica).
5. **`kubectl delete policyexception` deleted nothing**: the short name points at the legacy type.
6. **The seed timed out** right after "successfully rolled out": no readiness probe.
7. **CI red after a comment-only change**: Docker Hub refused GitHub's runners, first for Postgres, then for the base image, hidden behind a misleading traceback.
8. **Found after the tag: scaling Kyverno to 0 switches every policy off silently** (Step 9). A good pod passing that test proved nothing; only the root pod did.

## Checkpoint

- [x] Kyverno v1.20.0 installed with `make kyverno`, pinned, on Kubernetes v1.37.0
- [x] Root, privileged and unbounded pods refused at admission, with positive controls
- [x] The vulnerable app allowed through one scoped exception, from one namespace only
- [x] The database password generated into the cluster; no password left in `infrastructure/`
- [x] `platform-ci` tests both policies against the manifests, shown to fail when it should
- [x] CI no longer pulls from Docker Hub; the base image is pinned by digest

## Check your understanding

1. `kubectl apply --dry-run=server` printed "unchanged" and the policy looked fine. Why did that test prove nothing, and what did you change?
2. Kyverno's webhook fails closed. What did you see when it restarted, and what would fail open have meant instead? Which planted flaw in the app fails open?
3. Why a `PolicyException` in its own namespace, rather than a line in the policy excluding `claims-vulnerable`?
4. The policy requires a memory limit but not a CPU limit. Defend that choice, and name its risk.
5. Moving the password into a Kubernetes Secret *file* in Git would have changed nothing. Why? And what does `make secrets` still not protect against?
6. Kyverno refused everything while it restarted, but admitted a root pod while it was scaled to 0. Explain the difference, and who in a real team should be allowed to scale it.
7. CI went red after a comment-only change. What does that say about your pipeline's dependencies, and what do a mirror and a digest each protect against?

## Clean up

To reset the cluster to the state at the start of this chapter, delete it and start again: `make down && make up` (the vulnerable app must then be redeployed as in Chapter 1, plus `make kyverno` and `make secrets`). To keep working, nothing needs cleaning up.

## Next

Chapter 5: Fix it. The cluster now checks *how* a pod runs; next, a hardened version of the app fixes all 11 flaws, and the same attacks prove it. (Signing, "what" a pod runs, follows in Chapter 6.)
