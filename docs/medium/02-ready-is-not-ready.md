---
title: Kubernetes Said Ready. It Wasn't.
title_alt: Four Times "Ready" Did Not Mean Ready: Rebuilding a Kubernetes Lab From Scratch
canonical: docs/medium/02-ready-is-not-ready.md
seo_title: Kubernetes Readiness Races: Five Failures From a Fresh Cluster
seo_description: Seven rebuilds of a lab Kubernetes cluster from scratch: five failures, what "ready" really meant each time, and the fix for each one.
slug: kubernetes-said-ready-it-wasnt
topics: Kubernetes, DevOps, Platform Engineering, Site Reliability Engineering, Testing
---
# Kubernetes Said Ready. It Wasn't.

*Seven rebuilds of a lab cluster from an empty start: five failures, four false readings of "ready", and one fix that caused the next failure*

The lab behind this series is a deliberately vulnerable expense-claims API and a release path that is meant to refuse it, all on a local kind cluster. Its README has a "Run it" section: a short list of `make` targets that should take an empty cluster to a running system with both apps, admission policies, GitOps, monitoring and a DAST gate.

Writing that list down is easy. Proving it works from nothing is not. So the list was run, top to bottom, from `make down`, until it passed. Runs 1 to 5 failed, run 6 passed every step in 380 seconds, and run 7, which checked the follow-up fixes, passed in 372 seconds ([summary, line 3](../evidence/release/fresh-cluster-summary.md)).

What makes the five failures worth writing about is that they had one cause. In the words of the evidence file: no failure was a policy deny; each was a step that started before the thing it needed was actually serving ([line 120](../evidence/release/fresh-cluster-summary.md)). In four of the five, something had reported itself ready, and the next step believed it.

## What this is and is not

Each run started from a new cluster, but not from a clean laptop: Docker's build cache, images already on the host and a chart archive were reused ([lines 7–8](../evidence/release/fresh-cluster-summary.md)). One person ran it on one machine; nobody else has reproduced it, and it was not a clean clone ([line 10](../evidence/release/fresh-cluster-summary.md)). The tools were kind v0.33.0, kubectl v1.38.0, Helm v4.3.3 and Docker 28.5.1 ([line 11](../evidence/release/fresh-cluster-summary.md)). It is a lab: the attacks are simulated and the scan ran against the lab apps ([line 12](../evidence/release/fresh-cluster-summary.md)).

## Run 1: the rollout was complete, the webhook was not

The third step, `make policies`, applies the cluster's admission policies. It failed with `failed calling webhook "kyverno-svc.kyverno.svc"` and `context deadline exceeded` ([run 1 log](../evidence/release/fresh-cluster-run-1-failed.txt)).

The step before it, `make kyverno`, restarts Kyverno's admission controller so that policy exceptions are enabled. The restart reported its rollout complete, and the apply ran in the same second. Kyverno did not answer within 10 seconds ([line 124](../evidence/release/fresh-cluster-summary.md)).

**What "ready" meant:** the controller's pod was ready. Its webhook, the thing the apply actually talks to, was not serving yet.

**The fix** was a small script, [`apply_with_webhook_retry.sh`](/scripts/apply_with_webhook_retry.sh), which `make policies` now uses. It retries only errors that contain "failed calling webhook", every 5 seconds, and gives up after 90 seconds. Any other error, such as a real policy deny, fails at once ([line 124](../evidence/release/fresh-cluster-summary.md)). That narrowness matters: a retry loop that retried everything would also retry a refusal, and hide it. The retry was needed exactly once in every later run ([line 124](../evidence/release/fresh-cluster-summary.md), [line 29](../evidence/release/fresh-cluster-summary.md)).

## Run 2: the Deployment did not exist yet

`make hardened` failed on its first command, `rollout status deployment/db`, with `deployments.apps "db" not found` ([run 2 log](../evidence/release/fresh-cluster-run-2-failed.txt)).

The hardened app is deployed by Argo CD, not by `kubectl apply`. The step before, `make release`, creates the Argo CD Application, and `make hardened` ran in the same second. `rollout status` fails at once on a Deployment that does not exist yet. Argo CD had synced the app within a minute ([line 125](../evidence/release/fresh-cluster-summary.md)).

**What "ready" meant:** the Application existed. The objects it would create did not, yet.

**The fix:** wait for the Deployment to be created before waiting for its rollout, with `kubectl wait --for=create` ([line 125](../evidence/release/fresh-cluster-summary.md)).

## Run 3: the fix was wrong

The first version of that fix put both Deployments into one command: `wait --for=create deployment/db deployment/claims-api`. Run 3 failed on exactly that line, with `NotFound` for both. With two names in one call, kubectl v1.38 fails at once instead of waiting ([line 126](../evidence/release/fresh-cluster-summary.md)).

This one was not a readiness race; it was the previous fix. So before run 4, the replacement was tested in isolation, on the run-3 cluster ([lines 130–138](../evidence/release/fresh-cluster-summary.md)):

- With one name and nothing created, it waited and then timed out after 10.2 seconds, with no instant `NotFound`.
- A test Deployment created 3 seconds into a wait was refused by Kyverno, in the `default` namespace. That showed the workload policies apply beyond the app namespaces, including `default`. They are not cluster-wide: both exclude Kubernetes' and Kyverno's own system namespaces ([disallow-root-and-privileged.yaml](/infrastructure/k8s/policies/disallow-root-and-privileged.yaml), [require-requests-and-memory-limit.yaml](/infrastructure/k8s/policies/require-requests-and-memory-limit.yaml)).
- With a policy-compliant test Deployment, the wait returned `condition met` at 3.6 seconds.

The fix became one `wait --for=create` per Deployment ([line 126](../evidence/release/fresh-cluster-summary.md)). The option was added in kubectl v1.31.0, so that is now a stated prerequisite ([line 140](../evidence/release/fresh-cluster-summary.md)).

## Run 4: "rolled out" meant "container started"

The vulnerable app's seed step failed with `connection to server … port 5432 failed: Connection refused` ([run 4 log](../evidence/release/fresh-cluster-run-4-failed.txt)).

The vulnerable database has no readiness probe. That is deliberate: Chapter 1 lists the missing readiness check among the weaknesses of its manifests ([Chapter 1](../learn/ch-01-meet-the-vulnerable-app.md)). Without a probe, "rolled out" meant only that the container had started. The seed ran about a second before Postgres listened on TCP ([line 127](../evidence/release/fresh-cluster-summary.md)).

**What "ready" meant:** the process was running. The database inside it was not accepting connections.

The obvious fix was to add a readiness probe. It would have fixed run 4 more simply, and it would have changed no published number: Trivy gave the same 32 findings on those manifests before and after, and the policy tests gave the same 28 passing results ([line 146](../evidence/release/fresh-cluster-summary.md)). It was still not done, because Chapter 1 states that these manifests have no readiness check, and the vulnerable app is a fixture that has to stay as Chapter 1 describes it.

**The fix** went into the run instead: wait until Postgres answers over TCP (`pg_isready -h 127.0.0.1`, at most 180 seconds), then seed ([line 127](../evidence/release/fresh-cluster-summary.md)). That wait now lives in a `make vulnerable` target ([line 17](../evidence/release/fresh-cluster-summary.md)). In run 6 it caught the same race in the act: the first check got no response, and Postgres accepted connections 3 seconds later ([lines 68 and 72](../evidence/release/fresh-cluster-summary.md)).

## Run 5: the probe checked the wrong door

The hardened app's seed failed with the same `Connection refused` ([run 5 log](../evidence/release/fresh-cluster-run-5-failed.txt)), and this time the database *did* have a readiness probe.

The probe ran `pg_isready` without `-h`, which checks Postgres's Unix socket, not its TCP port. On a fresh volume, the Postgres image first runs a temporary setup server that listens on the socket only. In run 5 that window was 03:33:18.215 to .372. The probe passed inside it, and the seed connected over TCP before the real server was listening at 03:33:18.458. Run 4 had passed this same step by timing luck ([line 128](../evidence/release/fresh-cluster-summary.md)).

**What "ready" meant:** Postgres answered, but on a door the app never uses.

**The fix** came in two parts. `make hardened` now waits for Postgres over TCP before seeding ([line 128](../evidence/release/fresh-cluster-summary.md)). Separately, the probe itself was changed to `pg_isready -h 127.0.0.1` ([10-db.yaml](/infrastructure/k8s/hardened/10-db.yaml)), and run 7 checked it on the running cluster after Argo CD had deployed it from `main` ([lines 37–40](../evidence/release/fresh-cluster-summary.md)).

## Runs 6 and 7: passed, and what that does not prove

Run 6 passed every step, including the DAST gate ([lines 48–70](../evidence/release/fresh-cluster-summary.md)). Run 7 passed again, with the new `make vulnerable` target and the new probe, and ended with 33 pods running and the same signed image digest as before ([lines 20–46](../evidence/release/fresh-cluster-summary.md)).

One number from run 7 is worth reading carefully. The TCP wait in `make hardened` looped zero times: Postgres answered on the first try. It also looped zero times in run 6, before the probe change. The race window in run 5 was about 150 milliseconds. So two clean runs show the wait costs nothing; they do not show that the probe change alone removes the race ([line 42](../evidence/release/fresh-cluster-summary.md)). So the wait stays, as defence in depth ([line 152](../evidence/release/fresh-cluster-summary.md)).

## The pattern

Four of the five failures were a status that was true about the wrong thing:

- a pod ready, while its webhook was not serving;
- an Application created, while its Deployments did not exist;
- a container started, while its database was not listening;
- a database answering, but on the socket instead of the port.

The fifth was a command that looked like a wait and did not wait.

The fixes have a pattern too. Each one waits for the exact thing the next step uses, over the same path the next step will use, with a time limit, and fails loudly at the limit. None of them is a longer `sleep`.

Two parts of the story are about the process rather than Kubernetes: a fix that was wrong until it was tested in isolation, and a fixture that was kept as documented even though changing it would have been simpler.

Everything above, including all seven console logs, is in the repository: [the summary](../evidence/release/fresh-cluster-summary.md) and [the run logs](../evidence/release/).

Video walkthroughs of the series are on [YouTube](https://www.youtube.com/@luckylucci-dev).

The next article goes back to the beginning: Chapter 0, where the threat model was written before any application code.
