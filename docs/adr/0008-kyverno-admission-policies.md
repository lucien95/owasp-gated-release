# ADR-0008: Kyverno enforces workload rules at admission in the cluster

- **Status:** Accepted
- **Date:** 2026-12-16
- **Decided by:** Lucien Tanyi

## Context

Chapters 2 and 3 scan code, dependencies and images before anything runs. Nothing yet stops an unsafe *workload* from running. The vulnerable app's own Kubernetes manifests show the gap: its pods run as root (no `securityContext`), have no CPU or memory limits, and carry the database password in plain text. Chapter 4 needs the cluster itself to refuse such pods, and the same rules need to run in CI so a bad manifest fails before it reaches the cluster. Chapter 5 will need the cluster to refuse unsigned images.

Constraints: $0, a local kind cluster (ADR-0003), and policies a learner can read and explain.

## Options considered

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| A. Kyverno (CNCF graduated, March 2026) | Policies are Kubernetes resources (`ValidatingPolicy`, CEL expressions); a CLI to test the same policies in CI without a cluster; also verifies image signatures (`ImageValidatingPolicy`), which Chapter 5 needs | One more component to install and keep updated in the cluster |
| B. Pod Security Admission (built into Kubernetes) | Nothing to install: one label on the namespace; core CKA material | Fixed rule sets only: cannot require CPU/memory limits or a trusted registry, cannot verify signatures, so Chapter 5 would need a second tool anyway |
| C. OPA Gatekeeper | Very flexible; Rego is widely used | A second policy language (Rego) to learn and explain; more machinery than these rules need |

## Decision

Option A. Kyverno v1.20.0, installed from the release's `install.yaml` (a tagged release about a month old: the same release-cooldown rule used for Trivy in Chapter 3). Policies use the CEL-based `ValidatingPolicy` type (`policies.kyverno.io/v1`). The legacy `ClusterPolicy` type was deprecated in Kyverno 1.19 and is scheduled for removal, so it is not used. (The 1.19 release notes said 1.20 would remove it, but on our v1.20.0 install the `clusterpolicies.kyverno.io` CRD still serves `v1` and `v2beta1`, both marked `deprecated=true`: checked on the cluster 2026-12-16.)

## Why

One tool covers Chapter 4 (refuse unsafe pods) and Chapter 5 (refuse unsigned images), and the same policy files run in the cluster and in CI. The tradeoff we accept: an extra component in the cluster, which itself becomes something to patch and monitor.

## Rejected alternative

Pod Security Admission. It is the simplest correct answer for "no root, no privileged" alone, and we would revisit it as a second, built-in layer (defence in depth) once the Kyverno policies are in place. It was rejected as the main engine because it cannot express resource limits or verify signatures.

## Consequences

- Kyverno runs in its own namespace in the kind cluster; its policies live in `infrastructure/k8s/policies/` and are applied like any other manifest.
- `platform-ci` runs the Kyverno CLI against the manifests on every change, with expected results (ADR-0007): the vulnerable manifests must be **rejected**, the hardened ones **accepted**.
- CEL expressions are less readable than the old YAML-pattern policies; each policy carries comments explaining it in plain words.
- NetworkPolicy is out of scope for this decision: kind's default network plugin does not enforce NetworkPolicies, so writing them now would look like a control without being one. It needs its own decision.
