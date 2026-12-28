# ADR-0012: Lock `main` with a ruleset, require one `gates` check, pin and lint every workflow

- **Status:** Accepted
- **Date:** 2026-12-28
- **Decided by:** Lucien Tanyi

## Context

Since Chapter 6 the cluster runs only images signed by `hardened-ci.yml` on `main` (ADR-0009). Chapter 9 attacked that trust:

- **Signed on another branch:** refused by Kyverno, because the certificate names the branch (evidence 09-01).
- **Pushed straight to `main`:** one commit put F05 back and removed the gates from `publish`'s `needs`. Every gate went red, the image was still signed with the trusted identity, and the cluster would have run it (evidence 09-02).

The signature proves *where* an image was built, not *that* its gates passed. Whoever can push to `main` controls what "where" means. Also: the `propose-release` token has `contents: write`, which reached `main` too; every action was referenced by a movable tag; `checkout` left the token in `.git`; two steps pasted `github.actor` into shell code (09-04).

Maps to the OWASP Top 10 CI/CD Security Risks: CICD-SEC-1 Insufficient Flow Control Mechanisms, CICD-SEC-4 Poisoned Pipeline Execution, CICD-SEC-5 Insufficient PBAC, CICD-SEC-3 Dependency Chain Abuse, CICD-SEC-6 Insufficient Credential Hygiene, CICD-SEC-9 Improper Artifact Integrity Validation.

Constraints: one maintainer; $0; public repository.

## Decisions

### 1. Order: attack first, then protect

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| A. Protect `main`, then attack | `main` never unprotected again | The chapter shows a claim, not a before/after |
| B. Attack first, then protect, then replay | Evidence that the gap was real and that the lock closes it | A signed vulnerable image exists in GHCR and in the public transparency log |

**Chosen: B.** The attack image (`…f518614a…`) and the branch-signed image (`…de59ba35…`) are deleted from GHCR afterwards; their Rekor entries are permanent.

### 2. What the ruleset requires

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| A. Pull request only | No workflow change | Nothing automatic stops a red merge |
| B. Pull request + `secrets` only | Always-running check | App gates can be red at merge |
| C. Pull request + every gate | A merge needs green tests, SAST, builds, image scans, DAST, secrets and workflow lint | About 4–12 minutes of free CI on every PR, docs included |

**Chosen: C.** Ruleset `protect-main` on the default branch, **empty bypass list** (not the owner, not an admin, not the pipeline's token): restrict deletions, block force pushes, require a pull request (0 approvals), require checks `gates`, `secrets` and `zizmor`, each from source **GitHub Actions** (any other source could post a fake green status).

Supporting changes:

- `hardened-ci` runs on every pull request (a required check that never starts blocks the PR forever); pushes to `main` keep the path filter, so a docs merge does not re-sign.
- New job `gates` (`needs: [test, sast, build, dast]`, `if: always()`): passes only if all four succeeded. `if: always()` matters because GitHub counts a *skipped* required check as passed.

### 3. Lint the pipelines themselves

- Every `uses:` pinned to a full commit SHA, version as a comment (`actions/checkout@3d3c42e5… # v7.0.1`); SHAs read from each action's own repository on 2026-12-28.
- `persist-credentials: false` on every checkout; `propose-release` passes the token explicitly to its one `git push`.
- Values reach shell steps as environment variables, never as `${{ }}` inside `run:`.
- New workflow `zizmor.yml`: zizmor 1.33.1 (released 2026-11-22) from PyPI, installed with `--require-hashes`, runs offline on every pull request and on `main`. Before: 33 findings, exit 14 (09-04). After: 0 (09-05).

## Why

A pipeline that signs whatever `main` contains is only as strong as the lock on `main`. The cheapest attack in this lab was not on the code or the cluster: it was one direct push.

## Rejected alternatives

- **Branch protection rules (classic):** rulesets apply to the pipeline's own token with no bypass, and are the newer mechanism.
- **Required approvals ≥ 1:** GitHub does not let an author approve their own pull request, so with one maintainer nothing could merge.
- **Requiring each job by name:** the build jobs carry long matrix names that include a checksum; one `gates` check is stable.

## Consequences

- Attack 2 replayed after the lock: `GH013: Repository rule violations … Changes must be made through a pull request … 2 of 2 required status checks are expected` (09-03).
- Releases still work: release PR #5 (opened by the pipeline) waited for every required check, was merged, and Argo CD deployed it (09-03).
- A network reset while downloading Trivy failed one build on PR #6; `gates` failed and the merge stayed blocked until a re-run (09-06). Gates fail closed.
- Every change, docs included, now goes through a pull request.
- **Limit (the important one):** with one maintainer, a pull request can still weaken the pipeline and be merged by its author. The checks on a pull request run *that pull request's* version of the workflow, so a PR could rewrite `gates` to always pass. The ruleset makes this visible and recorded; it does not add a second person. Closing it needs a second reviewer (CODEOWNERS on `.github/` with required review) or organization-level required workflows.
- **Limit:** pull requests from forks were not tested (GitHub gives them a read-only token and no secrets by default).
- **Limit:** downloads (Trivy, Cosign, Gitleaks, Kyverno CLI) have no retry; a resilience fix, logged.
