---
title: One Push to Main Got a SQL-Injectable Image Signed
title_alt: The Cluster Checks Who Signed, Not Whether the Gates Passed
canonical: docs/medium/12-attack-the-pipeline.md
seo_title: Attacking a CI/CD Pipeline: Signed on Main Is Not the Same as Safe
seo_description: Chapter 9 of a Kubernetes security lab: one pipeline attack failed, one got a SQL-injectable image signed; a ruleset closed the gap and the replay was refused.
slug: one-push-to-main-got-a-sql-injectable-image-signed
topics: DevSecOps, GitHub Actions, Continuous Integration, Supply Chain Security, Cybersecurity
---
# One Push to Main Got a SQL-Injectable Image Signed

*Chapter 9 of a lab release path: two attacks on the pipeline itself, one that failed and one that worked, the gap that let it work, and the replay that proves it is closed*

Chapters 2 to 8 of this series built a chain: gates in CI, a keyless signature, a cluster that runs only signed images, and releases through Git. Each link was tested against attacks on the *application*. Chapter 9 attacks the *pipeline*, the thing that decides what gets signed ([Chapter 9, line 12](../learn/ch-09-attack-the-pipeline.md)).

The uncomfortable result is stated up front: the cluster checks that an image was signed by the hardened pipeline on `main`. It does not check that the gates passed. Whoever can push to `main` decides what that workflow does ([line 14](../learn/ch-09-attack-the-pipeline.md)).

Everything below is a lab: the author attacking their own public repository and local cluster. No one else's pipeline was touched.

## Two ideas first

The chapter rests on two concepts ([lines 20–21](../learn/ch-09-attack-the-pipeline.md)):

- **Signing identity.** A keyless signature records which workflow, on which branch, signed the image, and the cluster can require one exact identity.
- **Flow control.** What has to happen before a change reaches the branch the pipeline trusts. With no rules, a push is enough.

It maps the work to the OWASP Top 10 CI/CD Security Risks, from insufficient flow control to poisoned pipeline execution and improper artifact integrity validation ([line 16](../learn/ch-09-attack-the-pipeline.md)).

## How "would the cluster run it?" is tested

Both attacks end with the same question, and it is answered without deploying anything. [`scripts/would_admit.sh`](/scripts/would_admit.sh) sends a well-behaved pod with a given image to the cluster as a **server-side dry run**: Kyverno's admission policies decide, and nothing is created ([line 30](../learn/ch-09-attack-the-pipeline.md)). The pod passes every Chapter 4 rule, so the answer depends only on the image's signature.

## Attack 1: sign on another branch

On an attack branch, the workflow's four "main only" conditions were changed to `true`, and the identity the pipeline checks its own signature against was made to follow the branch. Run by hand on that branch, every gate passed, the image was signed, and the pipeline's own verification passed ([line 36](../learn/ch-09-attack-the-pipeline.md)).

The cluster refused it. It expected a signature from the workflow on `refs/heads/main`, and got one from `refs/heads/attack/sign-from-branch` ([lines 40–43](../learn/ch-09-attack-the-pipeline.md), [evidence](../evidence/ch-09/09-01-signed-on-a-branch-denied.txt)). A branch can change what the pipeline checks, never what the cluster checks. That leaves one way in: `main` ([line 45](../learn/ch-09-attack-the-pipeline.md)).

## Attack 2: push straight to main

One direct commit to `main` put F05, the SQL injection, back into the hardened app, and changed the signing job so that it needed only the build to pass. The run went red: the tests and the code scan failed, and DAST was skipped. Yet the signing job signed the image as the pipeline on `main`, and the pipeline opened release pull request #3 ([line 49](../learn/ch-09-attack-the-pipeline.md)).

![Run 11: the gates red, the signing job green](../evidence/ch-09/09-02-run-11-gates-red-publish-green.png)

The cluster's answer for that image, asked as a server dry run, was `result: ALLOWED` ([line 49](../learn/ch-09-attack-the-pipeline.md), [evidence](../evidence/ch-09/09-02-direct-push-signed-and-admitted.txt)). So the image was **not deployed**. It was signed by the real pipeline, and the cluster said it would have admitted it. Release PR #3 was closed unmerged and the commit was reverted ([line 51](../learn/ch-09-attack-the-pipeline.md)).

Nothing stopped the push ([line 89](../learn/ch-09-attack-the-pipeline.md)). While `main` was unprotected, even the revert ran no pipeline at all: a `[skip ci]` in its commit message was enough ([line 109](../learn/ch-09-attack-the-pipeline.md)).

The payload was chosen on purpose: a real flaw rather than a harmless change, to prove that bad code gets signed, not only that gates were skipped ([line 98](../learn/ch-09-attack-the-pipeline.md)).

## Lock main

The fix is a GitHub ruleset on the default branch, `protect-main`, with an **empty bypass list**, so it applies to everyone, including the owner and the pipeline's own token ([line 22](../learn/ch-09-attack-the-pipeline.md), [lines 55–59](../learn/ch-09-attack-the-pipeline.md), [ADR-0012](../adr/0012-protect-main-and-lint-the-pipeline.md)):

- deletions restricted and force pushes blocked;
- a pull request required, with **0 approvals**, because with one maintainer, GitHub would otherwise block every merge;
- three required checks, `gates`, `secrets` and `zizmor`, each from the source GitHub Actions.

`gates` is a new job that needs the tests, the code scan, the build and DAST, runs even when they fail, and passes only if all four succeeded. The pipeline now runs on every pull request, so the required check always starts ([line 61](../learn/ch-09-attack-the-pipeline.md)). That matters because a *skipped* required check counts as passed ([line 23](../learn/ch-09-attack-the-pipeline.md)).

Two choices in that list are deliberate ([lines 100–101](../learn/ch-09-attack-the-pipeline.md)). Requiring one `gates` job, rather than each job by name, gives the check a stable name, and its "run even when they fail" setting means it cannot be skipped. And 0 approvals is the honest setting for one maintainer, who cannot approve their own pull request.

The ruleset was wrong twice before it worked ([lines 106–107](../learn/ch-09-attack-the-pipeline.md)). It was first saved without a target branch, so it protected nothing. And the first required check accepted "any source", so any app allowed to post statuses could have faked a green `gates`; it now requires GitHub Actions.

## Replay attack 2

The same commit, cherry-picked onto `main` and pushed, was refused by GitHub: changes must be made through a pull request, and the required status checks are expected ([lines 66–72](../learn/ch-09-attack-the-pipeline.md), [evidence](../evidence/ch-09/09-03-direct-push-rejected-by-ruleset.txt)).

The pipeline's own release pull request then went through the lock: the merge button stayed grey while `gates` ran, the PR merged once it was green, and Argo CD deployed it ([line 74](../learn/ch-09-attack-the-pipeline.md)). Later, a network reset failed one build on the pull request that pinned the actions, `gates` failed, and the merge stayed blocked until a re-run. Gates fail closed ([line 108](../learn/ch-09-attack-the-pipeline.md)).

## Lint the workflows themselves

[zizmor](https://docs.zizmor.sh/) reads workflows the way Semgrep reads code. On the repository's four workflows it reported **33 findings** ([lines 78–82](../learn/ch-09-attack-the-pipeline.md), [evidence](../evidence/ch-09/09-04-zizmor-before.txt)):

- 21 actions referenced by a movable tag;
- 10 checkouts leaving the token in `.git`;
- 2 steps pasting the GitHub actor's name into shell code.

Every action is now pinned to a commit SHA, checkouts no longer keep the token, and values are passed as environment variables. A new workflow runs zizmor, installed with a verified hash, on every pull request; it is the third required check. After the fixes: **0 findings** ([line 84](../learn/ch-09-attack-the-pipeline.md), [evidence](../evidence/ch-09/09-05-zizmor-after.txt)).

In the series' four steps ([lines 88–91](../learn/ch-09-attack-the-pipeline.md)): one push to `main` made the pipeline sign a SQL-injectable image; the cluster would have run it; a ruleset with no bypass and three required checks, plus pinned, linted workflows, fixed it; and the same push refused, a release through the lock and zizmor at 0 prove it.

## The gap that is still open

The chapter does not claim the pipeline is now safe. Its first known limit is the one that matters most ([line 113](../learn/ch-09-attack-the-pipeline.md)):

**One maintainer can still weaken the pipeline through a pull request and merge it.** The checks on a pull request run that pull request's version of the workflow, so a pull request could rewrite `gates` to always pass. With 0 approvals required, nobody else has to agree. The ruleset makes such a change visible and recorded; it does not add a second person. Closing the gap needs a second reviewer, such as code owners on the workflow folder with required review, or organization-level required workflows.

The other stated limits ([lines 114–117](../learn/ch-09-attack-the-pipeline.md)):

- pull requests from forks were not tested;
- the over-scoped release token was not attacked directly, though the ruleset's empty bypass list now covers it;
- downloads in the pipeline have no retry;
- the two attack images are permanent in the public transparency log, even after deletion from the registry.

The full chapter, with every command and its raw output, is [on GitHub](../learn/ch-09-attack-the-pipeline.md). Video walkthroughs of the series are on [YouTube](https://www.youtube.com/@luckylucci-dev).

The next article is Chapter 10, the last in the series: observe and operate. Metrics, alerts and simulated incidents, including "the signature policy is gone".
