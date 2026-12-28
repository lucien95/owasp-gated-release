# Chapter 9: Attack the pipeline

> **Status:** Done (tag `ch-09`)
> **Time:** about 3 hours · **Cost:** $0 · **You will need:** the repository at tag `ch-08`, the kind cluster with Argo CD, admin rights on your GitHub repository (to create a ruleset)

## Goal

By the end of this chapter you will have attacked your own pipeline twice, watched one attack fail and one succeed, closed the gap that let it succeed, and replayed the attack to prove it is closed. Then you will lint the workflows themselves.

## Why this matters

Chapters 2 to 8 built a chain: gates in CI, a keyless signature, a cluster that runs only signed images, releases through Git. Each link was tested against attacks on the *application*. This chapter attacks the *pipeline*, the thing that decides what gets signed.

The uncomfortable result: the cluster checks that an image was signed by `hardened-ci.yml` on `main`. It does not check that the gates passed. Whoever can push to `main` decides what that workflow does.

Maps to the OWASP Top 10 CI/CD Security Risks: CICD-SEC-1 Insufficient Flow Control Mechanisms, CICD-SEC-3 Dependency Chain Abuse, CICD-SEC-4 Poisoned Pipeline Execution, CICD-SEC-5 Insufficient PBAC, CICD-SEC-6 Insufficient Credential Hygiene, CICD-SEC-9 Improper Artifact Integrity Validation.

## Concepts first

- **Signing identity:** a keyless signature records *which workflow, on which branch* signed the image. The cluster can require one exact identity.
- **Flow control:** what has to happen before a change reaches the branch the pipeline trusts. With no rules, a push is enough.
- **Ruleset:** GitHub's branch rules. With an empty bypass list they apply to everyone, including the owner and the pipeline's own token.
- **Required status check:** a check that must be green before a merge. A *skipped* required check counts as passed, which is a trap.
- **Pinning by SHA:** a tag like `@v7` can be moved to other code by whoever controls the action; a full commit SHA cannot.

## Before you start

- Starting point: `git checkout ch-08`
- `kubectl get applications -n argocd` shows `claims-hardened` `Synced` / `Healthy`.
- [`scripts/would_admit.sh`](../../scripts/would_admit.sh) sends a well-behaved pod with a given image to the cluster as a server-side dry run: Kyverno decides, nothing is created.

## Steps

### Step 1: Attack 1, sign on another branch

On a branch `attack/sign-from-branch`, the workflow's four "main only" conditions were changed to `true`, and the identity the pipeline checks its own signature against was made to follow the branch. Run by hand on that branch, every gate passed and the image was signed; the pipeline's own verification passed.

The cluster refused it:

```
expected SAN value "https://github.com/lucien95/owasp-gated-release/.github/workflows/hardened-ci.yml@refs/heads/main",
got "https://github.com/lucien95/owasp-gated-release/.github/workflows/hardened-ci.yml@refs/heads/attack/sign-from-branch"
```

A branch can change what the pipeline checks, never what the cluster checks. Evidence: [09-01](../evidence/ch-09/09-01-signed-on-a-branch-denied.txt). That leaves one way in: `main`.

### Step 2: Attack 2, push straight to `main`

One direct commit to `main`: F05 put back in the hardened app (status pasted into SQL), and `publish` changed to need only `build`. The run went red (test and SAST failed, DAST skipped), yet `publish` signed the image as `hardened-ci.yml@refs/heads/main`, and the pipeline opened release PR #3. The cluster's answer for that image: `result: ALLOWED`.

A SQL-injectable image, signed by the real pipeline, accepted by the cluster. PR #3 was closed unmerged and the commit reverted. Evidence: [09-02](../evidence/ch-09/09-02-direct-push-signed-and-admitted.txt).

### Step 3: Lock `main` (ADR-0012)

Ruleset `protect-main` on the default branch, bypass list empty:

- restrict deletions, block force pushes;
- require a pull request (0 approvals: with one maintainer, GitHub would block every merge otherwise);
- require checks `gates`, `secrets` and `zizmor`, each from source **GitHub Actions**.

`gates` is a new job in [`hardened-ci.yml`](../../.github/workflows/hardened-ci.yml): it needs test, sast, build and dast, runs with `if: always()`, and passes only if all four succeeded. `hardened-ci` now runs on every pull request, so the required check always starts.

### Step 4: Replay attack 2

The same commit, cherry-picked onto `main` and pushed:

```
remote: error: GH013: Repository rule violations found for refs/heads/main.
remote: - Changes must be made through a pull request.
remote: - 2 of 2 required status checks are expected.
 ! [remote rejected] main -> main (push declined due to repository rule violations)
```

The pipeline's own release PR #5 then went through the lock: grey merge button while `gates` ran, merged when green, deployed by Argo CD. Evidence: [09-03](../evidence/ch-09/09-03-direct-push-rejected-by-ruleset.txt).

### Step 5: Lint the pipeline with zizmor

[zizmor](https://docs.zizmor.sh/) reads workflows the way Semgrep reads code. On the four workflows: **33 findings** ([09-04](../evidence/ch-09/09-04-zizmor-before.txt)):

- 21 actions referenced by a movable tag;
- 10 checkouts leaving the token in `.git`;
- 2 steps pasting `${{ github.actor }}` into shell code.

Fixed: every action pinned to a commit SHA (version as a comment), `persist-credentials: false` everywhere (the release job passes its token explicitly to its one push), values passed as environment variables. A new workflow [`zizmor.yml`](../../.github/workflows/zizmor.yml) installs zizmor 1.33.1 with a verified hash and runs on every pull request; it is the third required check. After: **0 findings** ([09-05](../evidence/ch-09/09-05-zizmor-after.txt)).

## Break it, catch it, fix it, prove it

1. **Break it:** one push to `main` made the pipeline sign a SQL-injectable image.
2. **Catch it:** the cluster would have run it; nothing stopped the push.
3. **Fix it:** a ruleset with no bypass and three required checks; pinned, linted workflows.
4. **Prove it:** the same push, refused; a release through the lock; zizmor at 0.

## Decisions and tradeoffs

| Decision | Chosen | Rejected | Why |
| --- | --- | --- | --- |
| Order | Attack, then protect, then replay | Protect first | A before/after instead of a claim |
| Attack 2 payload | A real flaw (F05) | Gates skipped, harmless change | Proves bad code gets signed, not just that gates were skipped |
| Ruleset checks | PR + `gates` + `secrets` + `zizmor` | PR only; PR + `secrets` | A merge needs every gate green |
| Required check | One `gates` job, `if: always()` | Each job by name | Stable name; a skipped check would count as passed |
| Approvals | 0 | 1 or more | One maintainer cannot approve their own PR |
| Action references | Commit SHA | Tags | A tag can be moved to other code |

## What broke

1. **The ruleset protected nothing at first.** It was saved without a target branch: "This ruleset does not target any resources and will not be applied."
2. **The first required check was "Any source".** Any app allowed to post statuses could have faked a green `gates`. Changed to GitHub Actions.
3. **A network reset failed one build** on the pinning PR (`curl: (56) Recv failure: Connection reset by peer` while downloading Trivy). `gates` failed and the merge stayed blocked until a re-run ([09-06](../evidence/ch-09/09-06-flake-blocks-merge-gates-fails-closed.png)). Gates fail closed.
4. **`[skip ci]` worked on `main`** while it was unprotected: the revert of attack 2 ran no pipeline at all.

## Known limits

- **One maintainer can still weaken the pipeline through a pull request and merge it.** The checks on a PR run that PR's version of the workflow, so a PR could rewrite `gates` to always pass. The ruleset makes it visible and recorded; it does not add a second person. Closing it needs a second reviewer (CODEOWNERS on `.github/` with required review) or organization-level required workflows.
- **Pull requests from forks were not tested.**
- **The over-scoped release token was not attacked directly;** the ruleset's empty bypass list now covers it.
- **Downloads have no retry** (Trivy, Cosign, Gitleaks, Kyverno CLI).
- **The two attack images are permanent in the public transparency log**, even after deletion from GHCR.

## Checkpoint

- [x] An image signed on another branch is refused by the cluster
- [x] A direct push to `main` is refused by GitHub
- [x] Releases still pass through the lock and deploy
- [x] `gates`, `secrets` and `zizmor` are required, from GitHub Actions, no bypass
- [x] zizmor reports 0 findings on every workflow

## Check your understanding

1. What does a keyless signature prove, and what does it not prove?
2. Why did attack 1 fail and attack 2 succeed?
3. Why does `gates` run with `if: always()`?
4. Why is a required check from "Any source" weaker than one from GitHub Actions?
5. What can a single maintainer still do, and what would stop it?

## Clean up

- Delete the attack image versions in GHCR (`…f518614a…`, `…de59ba35…`).
- Delete the branches `attack/sign-from-branch`, `ch-09/lock-main`, `ch-09/pin-and-lint` and the merged `release/*` branches.

## Next

Chapter 10: Observe and operate. Metrics, an alert, and a simulated incident, including "the signature policy is gone".
