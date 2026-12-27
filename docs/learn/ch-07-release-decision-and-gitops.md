# Chapter 7: The release decision and GitOps

> **Status:** Done (tag `ch-07`)
> **Time:** about 2 hours · **Cost:** $0 · **You will need:** the repository at tag `ch-06`, the kind cluster with Kyverno and the signed hardened app from Chapter 6

## Goal

By the end of this chapter, a person no longer deploys the hardened app. The pipeline proposes each release as a one-line pull request, merging it is the release decision, Argo CD deploys it from Git, and the cluster refuses direct changes to the app, even from an admin.

## Why this matters

Until now, `make hardened` ran `kubectl apply` with cluster-admin rights. Nothing recorded who released which image, and anyone with cluster credentials could change what runs, whatever Git said.

GitOps turns the release into a commit: reviewable, with an author and a timestamp. CI never holds cluster credentials; it only proposes changes to Git. And this chapter settles an old contradiction: the README said the vulnerable app "never reaches the cluster", while it has run there since Chapter 4, on purpose.

Maps to: OWASP Top 10:2025 **A08 Software or Data Integrity Failures** and **A01 Broken Access Control** (who may change production), and the OWASP Top 10 CI/CD Security Risks (insufficient flow control, CICD-SEC-1).

## Concepts first

- **GitOps:** a controller inside the cluster (Argo CD) keeps the cluster equal to a folder in Git. Like `terraform apply` running in a loop forever. Git is the desired state.
- **Drift and self-heal:** a change made outside Git is drift. With `selfHeal`, Argo CD reverts it, but only after it has run.
- **Admission vs reconciliation:** Kyverno stops a change *before* it happens; Argo CD repairs drift *after*. This chapter uses both.
- **Propose, don't perform:** CI writes a pull request; a person merges it. The machine copies the 64-character digest; the human makes the decision.
- **Two paths, stated honestly:** the release path (Git → Argo CD) can only deploy the hardened app. The vulnerable app is an attack-lab fixture deployed by hand, through one reviewed exception.

## Before you start

- Starting point: `git checkout ch-06`
- `kubectl get imagevalidatingpolicies.policies.kyverno.io` shows `verify-hardened-image-signature` `READY true`.

## Steps

### Step 1: Decide (ADR-0010)

[ADR-0010](../adr/0010-gitops-release-path-with-argo-cd.md) records three decisions:

| Question | Chosen | Rejected |
| --- | --- | --- |
| What happens to the vulnerable app? | Two paths: Argo CD deploys only the hardened app; the vulnerable app stays a hand-deployed fixture | Argo CD deploys both (makes "only the hardened app deploys" false); remove it now (Chapter 8 loses its target) |
| How does a new signed digest reach Git? | CI opens a pull request; a person merges | Copy it by hand (it was read off a screenshot twice in Chapter 6); Argo CD Image Updater (writes to Git, nobody approves) |
| Enforce "Git is the only way in"? | Kyverno refuses direct changes unless they come from Argo CD | Rely on self-heal (kubectl still works; repaired only afterwards) |

The README and ADR-0006 were reworded to match what was built.

### Step 2: Install Argo CD, under the same rules as everything else

Argo CD **v3.6.7** (15 Dec 2026, a patch of the 3.6 line released 3 Nov 2026), from the tag's `manifests/install.yaml`, checksum pinned in the Makefile:

```bash
make argocd
kubectl get pods -n argocd
```

Argo CD's own pods run as non-root but set **no CPU or memory requests**, so the Chapter 4 policy would refuse all of them. Instead of excluding the `argocd` namespace (the "quiet hole" rejected in Chapter 4), a Kustomize patch, [`resources-patch.yaml`](../../infrastructure/k8s/argocd/install/resources-patch.yaml), adds requests and limits to all 10 containers. The deploy tool follows the same rules as the apps. Evidence: [07-01](../evidence/ch-07/07-01-argocd-install.txt).

### Step 3: Hand the hardened app to Argo CD

Two objects in [`infrastructure/k8s/argocd/apps/`](../../infrastructure/k8s/argocd/apps/):

- **AppProject `claims-release`:** the release path can read only this repository, deploy only to `claims-hardened`, and create only a Namespace, Deployments and Services.
- **Application `claims-hardened`:** watches `infrastructure/k8s/hardened/` on `main`, with `prune` and `selfHeal`.

```bash
make release
kubectl get applications -n argocd     # claims-hardened  Synced  Healthy
```

`make hardened` no longer applies anything: it only creates the two generated Secrets (never in Git) and seeds the database.

### Step 4: Lock the door to people

[`only-argocd-changes-hardened-app.yaml`](../../infrastructure/k8s/policies/only-argocd-changes-hardened-app.yaml) refuses any create, update or delete of the hardened app's Deployments, Services and ConfigMaps unless the request comes from Argo CD's application controller or Kubernetes' own controllers. The denial names who tried.

```bash
kubectl scale deployment/claims-api -n claims-hardened --replicas=3
kubectl label deployment/claims-api -n claims-hardened bypass=test
```

Both: `denied … Only Argo CD may change the hardened app (ADR-0010) … Request made by: kubernetes-admin`. Evidence: [07-02](../evidence/ch-07/07-02-handover-and-bypass-refused.txt).

### Step 5: Prove the door still opens for Git

A policy that blocked Argo CD too would be a lock with no key. The same kind of change that `kubectl label` was refused, a label on the Deployment, was committed to Git instead. Within Argo CD's 3-minute polling interval it appeared in the cluster:

```bash
kubectl get deployment claims-api -n claims-hardened --show-labels
# app.kubernetes.io/part-of=owasp-gated-release
```

Evidence: [07-03](../evidence/ch-07/07-03-change-through-git.txt).

### Step 6: Let CI propose the release

A new job in [`hardened-ci.yml`](../../.github/workflows/hardened-ci.yml), `propose-release`, runs after `publish`. It takes the digest `publish` just signed, changes one line in [`20-api.yaml`](../../infrastructure/k8s/hardened/20-api.yaml), pushes a `release/sha-<commit>` branch and opens a pull request. It never touches the cluster.

The first full run: CI signed a new image, PR #1 changed exactly one line (`c04fcd28…` → `91c847c5…`), the PR's checks ran green, it was merged, and three minutes later:

```bash
kubectl get pod -n claims-hardened -l app=claims-api \
  -o jsonpath='{.items[0].spec.containers[0].image}{"\n"}'
# ghcr.io/lucien95/owasp-gated-release/claims-api@sha256:91c847c5…e95cd1
```

Evidence: [07-04](../evidence/ch-07/07-04-release-pr-one-line.png) (the pull request), [07-05](../evidence/ch-07/07-05-release-pr-merged-and-deployed.txt).

## Break it, catch it, fix it, prove it

1. **Break it:** an admin changes the running app directly with `kubectl`.
2. **Catch it:** the cluster refuses it at admission; if anything slips through, Argo CD reverts it.
3. **Fix it:** the only way to change the app is a commit to `main`.
4. **Prove it:** `kubectl label` refused, the same label through Git applied; a release proposed by CI, merged by a person, deployed by Argo CD, verified by Kyverno.

## Decisions and tradeoffs

| Decision | Chosen | Rejected | Why |
| --- | --- | --- | --- |
| GitOps engine | Argo CD v3.6.7 | Flux | Equally capable; Argo CD's Application model and UI make the release path visible; planned since ADR-0004 |
| Argo CD and the Chapter 4 policy | Kustomize patch adds requests/limits | Exclude the `argocd` namespace | No silent hole for platform tools |
| Release path scope | AppProject: one repo, one namespace, three kinds | Default project (anything, anywhere) | If Argo CD is tricked, the box is small |
| Who may change the app | Kyverno: Argo CD and Kubernetes controllers only | Self-heal alone | Refuse before, not repair after |
| Release trigger | CI opens a PR, a person merges | Hand-copied digest; Image Updater | Machine copies, human decides, Git records |

## What broke

1. **Argo CD never became ready the first time.** The `copyutil` init container copies the ~200 MB `argocd` binary; at the 64 Mi memory limit set by our own patch it was killed and restarted 7 times. Copying a file counts as memory (page cache). Fixed: 256 Mi.
2. **The first bypass test got through.** `kubectl scale` changes replicas through the `deployments/scale` *subresource*, which the policy did not list. Argo CD's self-heal put it back to 1 replica, but after the fact. Fixed by adding `deployments/scale`; then refused. A guardrail only covers the doors you list.
3. **GitHub refused to let the pipeline open the pull request** (`GitHub Actions is not permitted to create or approve pull requests`). It is off by default; enabled in the repository settings. The failed run had already pushed its branch, which had to be deleted before re-running.

## Known limits

- **A cluster admin can delete the enforcement policy.** It stops mistakes and casual bypasses, not someone who already has cluster-admin.
- **`contents: write` on `propose-release` would also allow pushing straight to `main`.** The job only pushes `release/*`, but GitHub does not enforce that. Branch protection on `main` would; that is a repository setting, and Chapter 9 attacks this gap.
- **Argo CD and the `main` branch are now the crown jewels:** whoever controls either controls the hardened app.
- **Secrets are still created by hand, outside Git** (D-043).
- **Re-running `propose-release` after a partial failure needs the release branch deleted first.**
- **Pull-request checks opened by the bot need a person to approve them** before they run.

## Checkpoint

- [x] Argo CD v3.6.7 running, every container within the Chapter 4 policy
- [x] `claims-hardened` `Synced` / `Healthy`, deployed by Argo CD from `main`
- [x] Direct `kubectl scale` and `kubectl label` refused, even as admin
- [x] The same kind of change through Git applied
- [x] A release proposed by CI as a one-line PR, merged, deployed, signature verified
- [x] README and ADR-0006 say what was actually built

## Check your understanding

1. What does Argo CD's `selfHeal` protect against, and why was it not enough on its own?
2. Why did `kubectl scale` get past the first version of the policy, while `kubectl label` would not have?
3. The pipeline never has cluster credentials. Where, then, is the most valuable thing an attacker could take?
4. Why does the AppProject restrict resource kinds, when the Application already names one path in one repository?
5. The vulnerable app still runs in the cluster. Why is "the release path can only deploy the hardened app" still a true statement?

## Clean up

Nothing to clean up; Argo CD keeps deploying the hardened app for the next chapters. To hand the app back to people: `kubectl delete validatingpolicy only-argocd-changes-hardened-app`, then `kubectl delete application claims-hardened -n argocd` (add `--cascade=orphan` to keep the app running).

## Next

Chapter 8: Test the running app (DAST). OWASP ZAP attacks both apps live, and finds what static scanners cannot see.
