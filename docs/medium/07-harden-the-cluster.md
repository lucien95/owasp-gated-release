---
title: The Cluster Said No. Then Someone Switched It Off.
title_alt: Kubernetes Admission Control in a Lab: Refusing Root Pods, and How It Failed Open
canonical: docs/medium/07-harden-the-cluster.md
seo_title: Kyverno Admission Policies: Refusing Root Pods, and Failing Open
seo_description: Chapter 4 of a Kubernetes security lab: Kyverno refuses root, privileged and unbounded pods, fails closed on restart, and fails open when scaled to zero.
slug: the-cluster-said-no-then-someone-switched-it-off
topics: Kubernetes, DevSecOps, Cloud Native, Cybersecurity, Platform Engineering
---
# The Cluster Said No. Then Someone Switched It Off.

*Chapter 4 of a lab release path: a policy engine that refuses root, privileged and unbounded pods, the same rules in CI, the database password out of Git, and the way it fails open*

Chapters 2 and 3 of this series scan code, dependencies and images before anything runs. Nothing yet stops an unsafe *workload* from running: anyone with `kubectl` access can start a root container, and a pod with no memory limit can starve a whole node. Chapter 3 detected the root container in the pipeline, but a pipeline can be skipped; the cluster's front door cannot ([Chapter 4, line 12](../learn/ch-04-harden-the-cluster.md)).

Everything below is a lab: a three-node kind cluster on a laptop, a deliberately vulnerable app, and test pods created to be refused.

## A bouncer at the door

Every request to create something in Kubernetes goes through the API server, which can ask an **admission webhook** "may this be created?" before saving it. A webhook that says no stops the object from existing. It checks people coming in, not people already inside ([line 18](../learn/ch-04-harden-the-cluster.md)).

The webhook here is Kyverno, installed by one pinned `make` target, on a Kubernetes version inside its tested range, though at the very top of it ([lines 38–48](../learn/ch-04-harden-the-cluster.md), [line 58](../learn/ch-04-harden-the-cluster.md)). Its policies are Kubernetes resources, reviewed and applied like any other manifest ([ADR-0008](../adr/0008-kyverno-admission-policies.md)).

## Two policies

**No root, no privileged** ([lines 80–88](../learn/ch-04-harden-the-cluster.md)). [`disallow-root-and-privileged.yaml`](/infrastructure/k8s/policies/disallow-root-and-privileged.yaml) has three rules, checked on every container:

- deny `privileged: true`, which means near-host access;
- deny containers that do not promise `runAsNonRoot: true`;
- deny `runAsUser: 0`, which closes the loophole of promising non-root and then asking for user 0.

**Requests and a memory limit** ([line 169](../learn/ch-04-harden-the-cluster.md)). [`require-requests-and-memory-limit.yaml`](/infrastructure/k8s/policies/require-requests-and-memory-limit.yaml) requires CPU and memory requests and a memory limit, and deliberately **no CPU limit**. Running out of memory kills a process, possibly in other pods; running out of CPU only slows it down. A CPU limit throttles a pod even when the node has idle CPU, causing latency spikes that are hard to trace ([line 292](../learn/ch-04-harden-the-cluster.md)).

**Not cluster-wide.** Both policies apply to every namespace except Kubernetes' and Kyverno's own system namespaces, so the cluster can still repair itself if Kyverno is down ([line 88](../learn/ch-04-harden-the-cluster.md)). The exclusion list is the same five namespaces in both files: `kube-system`, `kube-public`, `kube-node-lease`, `local-path-storage` and `kyverno` ([`disallow-root-and-privileged.yaml`, lines 34–38](/infrastructure/k8s/policies/disallow-root-and-privileged.yaml); [`require-requests-and-memory-limit.yaml`, lines 32–36](/infrastructure/k8s/policies/require-requests-and-memory-limit.yaml)).

## The first test proved nothing

The first check was a server-side dry run of the vulnerable app's manifests. It printed "unchanged" for both Deployments. That means kubectl compared the files with the cluster, found no difference and **sent no request**: Kyverno never saw it, and a broken policy and a perfect one print the same thing ([lines 97–106](../learn/ch-04-harden-the-cluster.md)).

It was replaced by three tests that can fail ([lines 110–114](../learn/ch-04-harden-the-cluster.md), [evidence](../evidence/ch-04/04-03-admission-tests.txt)):

- a bare pod with no security settings: **denied**;
- the real vulnerable Deployment, renamed so it is a new object: **denied**;
- the same pod with `runAsNonRoot: true`, as a positive control: **allowed**.

The output also showed that the webhook fails closed, and that `kubectl create` with several objects is not atomic: the Service was created before the Deployment was denied ([line 118](../learn/ch-04-harden-the-cluster.md)).

## A visible way in for the vulnerable app

The policies now refuse the vulnerable app, which later chapters must attack while it runs. Rather than quietly excluding its namespace inside the policy, the chapter grants a **PolicyException**: a separate file, named, commented and reviewable ([lines 122–124](../learn/ch-04-harden-the-cluster.md), [`exception-vulnerable-fixture.yaml`](/infrastructure/k8s/policies/exception-vulnerable-fixture.yaml)). It lives in its own namespace, so permission to grant an exception can be separated from permission to deploy, and it matches only the two named Deployments and the pods carrying their labels; the file states its own limit, that any pod in that namespace labelled `app=db` or `app=claims-api` is exempt ([lines 128–130](../learn/ch-04-harden-the-cluster.md); [`exception-vulnerable-fixture.yaml`, lines 37–44](/infrastructure/k8s/policies/exception-vulnerable-fixture.yaml)).

It was accepted, and ignored: exceptions are disabled by default in this Kyverno release. A script now enables them, from that one namespace only ([lines 132–139](../learn/ch-04-harden-the-cluster.md)). Before and after the fix ([lines 152–155](../learn/ch-04-harden-the-cluster.md), [evidence](../evidence/ch-04/04-05-exception-before-after.txt)):

- the vulnerable Deployments went from denied to **allowed**;
- a root pod with another label in the same namespace was **still denied**.

Changing those flags restarted Kyverno's single admission controller, and requests sent during the restart were **refused**, not let through. That is failing closed: security kept, availability lost ([lines 141–148](../learn/ch-04-harden-the-cluster.md), [evidence](../evidence/ch-04/04-04-fail-closed-during-restart.txt)).

## The rest of the chapter

**The password leaves Git.** The database password sat in plain text in two manifests. A Kubernetes Secret *file* would change nothing, since base64 is not encryption, so `make secrets` generates a random password straight into the cluster, never written to a file and never printed ([lines 182–190](../learn/ch-04-harden-the-cluster.md)). What that does not protect is stated too: the value sits unencrypted in the cluster's datastore, and a Secret created by hand is outside Git ([line 192](../learn/ch-04-harden-the-cluster.md)).

**The same rules in CI.** Admission catches a bad manifest when someone deploys it; CI catches it when someone proposes it ([line 204](../learn/ch-04-harden-the-cluster.md)). The pipeline runs the Kyverno CLI, at the cluster's version and checksum-verified, against the manifests: the vulnerable Deployments must fail both policies, and a compliant one must pass. The test was sabotaged twice before it went in, and both times it exited 1 ([lines 206–225](../learn/ch-04-harden-the-cluster.md)).

**CI broke for a reason outside the repository.** Docker Hub refused anonymous pulls from GitHub's runners after a comment-only change. CI now pulls through `mirror.gcr.io`, with the base image pinned by digest: a mirror restores availability, and a digest makes *what* is pulled exact ([lines 233–257](../learn/ch-04-harden-the-cluster.md), [evidence](../evidence/ch-04/04-08-ci-docker-hub-refusals.txt)).

**NetworkPolicy is deferred.** kind's default network plugin does not enforce NetworkPolicy, and a policy that is never enforced is security theatre ([line 295](../learn/ch-04-harden-the-cluster.md)).

## Switched off politely, the door opens

The most important finding came after the chapter was tagged, while rehearsing the fail-closed moment for a video. Kyverno's admission controller was scaled to zero replicas. A compliant pod was admitted, which proves nothing, so the test was repeated with a root pod ([line 261](../learn/ch-04-harden-the-cluster.md), [evidence](../evidence/ch-04/04-09-fail-open-when-scaled-to-zero.txt)):

- **Kyverno running:** the root pod was denied.
- **Scaled to zero:** the policy webhooks were no longer registered, and the root pod was **admitted, with no error and no warning**.
- **Scaled back to one:** the webhooks were re-registered within seconds, and the root pod was denied again.

When Kyverno is stopped gracefully, it deletes its own webhook registrations, so the API server stops asking anyone. The design goal is that a stopped policy engine cannot block the whole cluster. The consequence is that anyone allowed to scale one Deployment in the `kyverno` namespace can switch off every policy, silently ([line 269](../learn/ch-04-harden-the-cluster.md)). A crash or restart fails closed; scaling to zero fails open ([lines 271–274](../learn/ch-04-harden-the-cluster.md)).

Chapter 4 did not fix this. It recorded it as a known limitation and listed options: restrict with RBAC who may scale anything in `kyverno`, alert when the admission controller has no ready replicas or its webhook disappears, and have Kyverno generate native admission policies the API server enforces itself ([line 276](../learn/ch-04-harden-the-cluster.md)).

Chapter 10 later added the alert. In two lab drills that scaled Kyverno to zero, monitoring raised an alert after 91 and 131 seconds ([evidence](../evidence/ch-10/10-02-drill-admission-controller-to-zero.txt), [re-run](../evidence/ch-10/10-05-drill-admission-rerun-for-video.txt)). That is detection, not prevention: until the alert fires and someone acts, anything is admitted, and the RBAC restriction is still not done ([Chapter 10, line 117](../learn/ch-10-observe-and-operate.md)).

## Where that leaves the cluster

The cluster now refuses root, privileged and unbounded pods at admission, and CI rejects such manifests on every change. The vulnerable app still runs, through one documented exception. The password is out of Git and the base image is pinned; the workloads themselves are fixed in a later chapter ([lines 281–282](../learn/ch-04-harden-the-cluster.md)).

The full chapter, with every command and its raw output, is [on GitHub](../learn/ch-04-harden-the-cluster.md). Video walkthroughs of the series are on [YouTube](https://www.youtube.com/@luckylucci-dev).

The next article is Chapter 5: fix it. The cluster now checks *how* a pod runs; next, a hardened version of the app fixes all 11 flaws, and the same attacks prove it.
