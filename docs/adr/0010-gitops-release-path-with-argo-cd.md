# ADR-0010: Argo CD is the only way the hardened app reaches the cluster

- **Status:** Accepted
- **Date:** 2026-12-26
- **Decided by:** Lucien Tanyi

## Context

Until Chapter 6 the hardened app was deployed by a person running `make hardened`, with cluster-admin rights. Two problems follow. First, nothing records who decided to release which image, or when. Second, anyone with cluster credentials can change what runs, whatever Git says. ADR-0004 already planned that Argo CD would be the only applier; this chapter builds it.

It also has to settle an open contradiction (decision D-046): the README promised that the vulnerable service "never reaches the cluster", but it has run there since Chapter 4, on purpose, because Chapter 8 attacks it live.

Constraints: $0, kind (ADR-0003), no cluster credentials in CI, and the Chapter 4 policies apply to every workload, including platform tools.

## Decisions

### 1. Two paths, stated honestly

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| A. Argo CD deploys only the hardened app (release path); the vulnerable app stays a hand-deployed attack-lab fixture | Each claim is true and testable: the release path can only ever deploy the hardened app | Two ways things reach the cluster, which must be explained |
| B. Argo CD deploys both apps | One mechanism | "Only the hardened version deploys" becomes false; the vulnerable app gets an official-looking release path |
| C. Remove the vulnerable app now; redeploy it by hand for Chapter 8 | Cleanest story | Chapter 8's target disappears and has to be rebuilt |

**Chosen: A.** The README and ADR-0006 are reworded to say exactly that.

### 2. How a new signed digest gets into Git

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| A. CI opens a pull request that changes the digest; a person reviews and merges | The machine copies 64 characters; the human makes the release decision, recorded in Git | A workflow that can write branches and open pull requests |
| B. A person copies the digest by hand | Nothing to build | Error-prone (in Chapter 6 the digest was read off a screenshot twice); no approval record |
| C. Argo CD Image Updater changes it automatically | Fully automatic | A new component with write access to Git; nobody approves a release |

**Chosen: A.**

### 3. Enforcing "Git is the only way in"

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| A. A Kyverno policy refuses direct changes to the hardened app's Deployments, Services and ConfigMaps unless the request comes from Argo CD's application controller (or Kubernetes' own controllers) | Even an admin's `kubectl apply` is refused before it runs | A cluster admin can still delete the policy; break-glass must be explained |
| B. Rely on Argo CD's self-heal | Nothing extra | `kubectl` still works; Argo CD only undoes a change after it has run |

**Chosen: A.**

### Installation

Argo CD **v3.6.7** (15 Dec 2026; the 3.6 line was released 3 Nov 2026), from the tag's `manifests/install.yaml`, checksum recorded in the Makefile. A Kustomize patch adds CPU and memory requests and a memory limit to every Argo CD container, so Argo CD passes the Chapter 4 policy. The `argocd` namespace is **not** excluded from the policies.

An `AppProject` limits what the release path can do: one source repository, one destination namespace, and only the resource kinds the hardened app uses.

## Why

The release decision becomes a commit with an author and a timestamp, CI never holds cluster credentials, and the cluster itself refuses changes that did not come through Git.

## Rejected alternative

Flux. Equally capable and also CNCF-graduated, but Argo CD's UI and Application model make the release path visible to a reader, and the project plan (ADR-0004) named Argo CD from the start.

## Consequences

- `make hardened` no longer applies manifests; it creates the two generated Secrets (never in Git, D-043) and seeds the database. Argo CD applies everything else.
- Secrets are still created by hand, outside Git. A GitOps-native secret store is out of scope for this chapter (limit, D-043).
- **Limit:** a cluster admin can delete or edit the enforcement policy. It stops mistakes and casual bypasses, not an attacker who already has cluster-admin.
- **Limit:** Argo CD itself becomes a high-value target: whoever controls it, or the Git branch it watches, controls the hardened app. Chapter 9 attacks the pipeline with this in mind.
