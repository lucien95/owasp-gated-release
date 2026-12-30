---
title: A Release Is a One-Line Pull Request
title_alt: GitOps in a Lab: Even a Cluster Admin Cannot Change the App by Hand
canonical: docs/medium/10-release-decision-and-gitops.md
seo_title: GitOps With Argo CD and Kyverno: Releases as One-Line Pull Requests
seo_description: Chapter 7 of a Kubernetes security lab: CI proposes each release as a one-line PR, Argo CD deploys it, and Kyverno refuses direct changes, even from an admin.
slug: a-release-is-a-one-line-pull-request
topics: GitOps, Kubernetes, DevOps, DevSecOps, Platform Engineering
---
# A Release Is a One-Line Pull Request

*Chapter 7 of a lab release path: the pipeline proposes each release, merging it is the decision, Argo CD deploys it from Git, and the cluster refuses direct changes to the app*

Until this chapter, deploying the hardened app meant running `kubectl apply` with cluster-admin rights. Nothing recorded who released which image, and anyone with cluster credentials could change what runs, whatever Git said ([Chapter 7, line 12](../learn/ch-07-release-decision-and-gitops.md)).

GitOps turns the release into a commit: reviewable, with an author and a timestamp. CI never holds cluster credentials; it only proposes changes to Git ([line 14](../learn/ch-07-release-decision-and-gitops.md)).

Everything below is a lab: one maintainer, a public repository and a local kind cluster.

## Before and after

The chapter relies on two mechanisms that work at different moments ([lines 20–22](../learn/ch-07-release-decision-and-gitops.md)):

- **Reconciliation.** Argo CD, a controller inside the cluster, keeps the cluster equal to a folder in Git, like `terraform apply` running in a loop. A change made outside Git is drift, and with self-healing turned on, Argo CD reverts it, but only after it has run.
- **Admission.** Kyverno stops a change *before* it happens.

The chapter uses both. Self-healing alone was rejected because `kubectl` would still work and the damage would only be repaired afterwards; the rule it chose is "refuse before, not repair after" ([line 120](../learn/ch-07-release-decision-and-gitops.md)).

## Two paths, stated honestly

The chapter starts by settling a contradiction. The README said the vulnerable app "never reaches the cluster", yet it had run there since Chapter 4, on purpose, as an attack target ([line 14](../learn/ch-07-release-decision-and-gitops.md)).

The answer, recorded in [ADR-0010](../adr/0010-gitops-release-path-with-argo-cd.md), is two paths ([line 24](../learn/ch-07-release-decision-and-gitops.md), [line 39](../learn/ch-07-release-decision-and-gitops.md)):

- **The release path, Git to Argo CD,** deploys **only the hardened app**.
- **The vulnerable app** stays an attack-lab fixture, **deployed by hand**, through one reviewed exception.

Letting Argo CD deploy both was rejected, because it would make "only the hardened app deploys" false. Removing the vulnerable app was rejected too, because the DAST chapter needs it as a target. The README and ADR-0006 were reworded to match what was built ([line 43](../learn/ch-07-release-decision-and-gitops.md)).

The same ADR settles two more questions ([lines 40–41](../learn/ch-07-release-decision-and-gitops.md)). A new signed digest reaches Git through a pull request that CI opens and a person merges. Copying it by hand was rejected: it had been read off a screenshot twice in Chapter 6. And "Git is the only way in" is enforced by Kyverno, not left to Argo CD's self-healing, which only repairs a change after it has run.

## Argo CD under the same rules

Argo CD was chosen over Flux. The chapter calls them equally capable, and picked Argo CD because its application model and UI make the release path visible ([line 117](../learn/ch-07-release-decision-and-gitops.md)). It is installed pinned, at v3.6.7, with its checksum in the Makefile ([line 47](../learn/ch-07-release-decision-and-gitops.md)). Its own pods run as non-root but set no CPU or memory requests, so the Chapter 4 policy would refuse all of them. Instead of excluding Argo CD's namespace, the "quiet hole" Chapter 4 rejected, a patch adds requests and limits to all 10 of its containers. The deploy tool follows the same rules as the apps ([line 54](../learn/ch-07-release-decision-and-gitops.md), [evidence](../evidence/ch-07/07-01-argocd-install.txt)).

**It never became ready the first time.** One of Argo CD's startup containers copies a binary of about 200 MB. At the 64 Mi memory limit set by the project's own patch, it was killed and restarted 7 times, because copying a file counts as memory. The limit was raised to 256 Mi ([line 125](../learn/ch-07-release-decision-and-gitops.md)).

The hardened app is then handed over with two objects ([lines 60–61](../learn/ch-07-release-decision-and-gitops.md)):

- **A project** that limits the release path to this repository, the `claims-hardened` namespace, and three kinds of resource. If Argo CD is tricked, the box is small ([line 119](../learn/ch-07-release-decision-and-gitops.md)).
- **An application** that watches the hardened manifests on `main`, with pruning and self-healing.

From here, the old deploy target only creates the two generated Secrets and seeds the database ([line 68](../learn/ch-07-release-decision-and-gitops.md)).

## Locking the door to people

A Kyverno policy, [`only-argocd-changes-hardened-app.yaml`](/infrastructure/k8s/policies/only-argocd-changes-hardened-app.yaml), refuses any create, update or delete of the hardened app's Deployments, Services and ConfigMaps unless the request comes from Argo CD's application controller or Kubernetes' own controllers. The denial names who tried ([line 72](../learn/ch-07-release-decision-and-gitops.md)).

**The first test got through.** `kubectl scale` changes replicas through the `deployments/scale` *subresource*, which the policy did not list. Argo CD's self-healing put the replica count back, but after the fact. The subresource was added to the policy, and the same command was then refused. The chapter's lesson: a guardrail only covers the doors you list ([line 126](../learn/ch-07-release-decision-and-gitops.md)).

After the fix, both a `kubectl scale` and a `kubectl label` on the hardened Deployment were denied, with the message "Only Argo CD may change the hardened app (ADR-0010)" and "Request made by: kubernetes-admin" ([lines 75–79](../learn/ch-07-release-decision-and-gitops.md), [evidence](../evidence/ch-07/07-02-handover-and-bypass-refused.txt)).

## And opening it for Git

A policy that blocked Argo CD too would be a lock with no key. So the same kind of change that `kubectl label` was refused, a label on the Deployment, was committed to Git instead. Within Argo CD's 3-minute polling interval it appeared in the cluster ([line 83](../learn/ch-07-release-decision-and-gitops.md), [evidence](../evidence/ch-07/07-03-change-through-git.txt)).

## CI proposes, a person decides

A new pipeline job runs after the image is signed. It takes the digest that was just signed, changes one line in the hardened app's manifest, pushes a release branch and opens a pull request. It never touches the cluster ([line 94](../learn/ch-07-release-decision-and-gitops.md)). The machine copies the 64-character digest; the human makes the decision ([line 23](../learn/ch-07-release-decision-and-gitops.md)).

The first full run: CI signed a new image, release PR #1 changed exactly one line, from one digest to the next, the pull request's checks ran green, it was merged, and three minutes later the pod was running the new digest ([lines 96–101](../learn/ch-07-release-decision-and-gitops.md), [evidence](../evidence/ch-07/07-05-release-pr-merged-and-deployed.txt)).

![Release pull request #1: one line changed, the image digest](../evidence/ch-07/07-04-release-pr-one-line.png)

That run also hit the chapter's third failure. GitHub refused to let the pipeline open the pull request, because that is off by default; it was enabled in the repository settings. The failed run had already pushed its branch, which had to be deleted before re-running ([line 127](../learn/ch-07-release-decision-and-gitops.md)).

## What is still open

The chapter lists its limits plainly ([lines 131–136](../learn/ch-07-release-decision-and-gitops.md)):

- **A cluster admin can delete the enforcement policy.** It stops mistakes and casual bypasses, not someone who already has cluster-admin.
- **The release job's write permission would also allow pushing straight to `main`.** The job only pushes release branches, but GitHub does not enforce that. Branch protection would; Chapter 9 attacks this gap.
- **Argo CD and the `main` branch are now the crown jewels:** whoever controls either controls the hardened app.
- **Secrets are still created by hand, outside Git.**
- **Re-running the release job after a partial failure needs the release branch deleted first.**
- **Checks on pull requests opened by the bot need a person to approve them** before they run.

In the series' four steps, the chapter's "break it" is an admin changing the running app directly with `kubectl`. The cluster catches it at admission, and if anything slips through, Argo CD reverts it. The fix is that the only way to change the app is a commit to `main` ([lines 108–110](../learn/ch-07-release-decision-and-gitops.md)).

The proof the chapter closes on: `kubectl label` refused and the same label through Git applied; a release proposed by CI, merged by a person, deployed by Argo CD and verified by Kyverno ([line 111](../learn/ch-07-release-decision-and-gitops.md)).

The full chapter, with every command and its raw output, is [on GitHub](../learn/ch-07-release-decision-and-gitops.md). Video walkthroughs of the series are on [YouTube](https://www.youtube.com/@luckylucci-dev).

The next article is Chapter 8: testing the running app (DAST). OWASP ZAP attacks both apps live, and finds what static scanners cannot see.
