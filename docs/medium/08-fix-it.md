---
title: Every Attack Became a Test, and Every Test Had to Fail First
title_alt: Fixing Eleven Planted Flaws, and Proving Each Fix With the Attack That Found It
canonical: docs/medium/08-fix-it.md
seo_title: Fixing the OWASP Top 10 in a Lab API, Proven by Its Own Attacks
seo_description: Chapter 5 of a Kubernetes security lab: all 11 planted flaws fixed, each attack turned into a test run against both apps, and a live replay: 8 of 8 vs 0 of 8.
slug: every-attack-became-a-test
topics: Application Security, OWASP, Python, Kubernetes, Software Testing
---
# Every Attack Became a Test, and Every Test Had to Fail First

*Chapter 5 of a lab release path: a hardened copy of the API that fixes all eleven planted flaws, the Chapter 1 attacks rewritten as tests, and the same attacks replayed against the running cluster*

Chapters 2 to 4 of this series built gates that catch flaws. Catching is half the job. Chapter 5 is the other half of the series' rule, "break it, catch it, fix it, prove it": fix each flaw, then prove the fix with the same attack that found it ([Chapter 5, line 12](../learn/ch-05-fix-it.md)).

Before this chapter, the gates caught **8 of the 11** planted flaws. The other three are logic and design flaws that no scanner reads ([line 151](../learn/ch-05-fix-it.md)). This chapter fixes all eleven, including those three.

Everything below is a lab: a deliberately vulnerable expense-claims API, a hardened copy of it, synthetic users and data, and a local kind cluster.

## Why fixing comes before signing

The order is deliberate. The next chapter signs images, and a signature only means something if what is signed passed the gates. Signing the vulnerable app would put a seal of approval on SQL injection, so only the hardened image is ever signed ([line 14](../learn/ch-05-fix-it.md), [ADR-0007](../adr/0007-vulnerable-app-as-known-bad-fixture.md)).

## Same app, flaws fixed

The hardened app must be the same app with the flaws fixed, not a rewrite, so the comparison is fair. [`apps/hardened/`](/apps/hardened) starts as a copy of the vulnerable app, and each fix is marked in the code with its flaw number ([lines 34–36](../learn/ch-05-fix-it.md)). The fixes ([lines 40–50](../learn/ch-05-fix-it.md)):

- **F01, password storage:** unsalted MD5 becomes Argon2id, slow, salted and memory-hard.
- **F02, the signing key:** `changeme` in the code becomes a key from an environment variable, and the app refuses to start with fewer than 32 bytes.
- **F03, token lifetime:** tokens that never expired now carry a 15-minute `exp`, required on every token.
- **F04, failing open:** a failed signature check no longer falls back to no check; any invalid token gets `401`.
- **F05, SQL injection:** the status filter pasted into SQL becomes a bound parameter. The value is data, never SQL.
- **F06, reading someone else's claim:** only the owner, the owner's manager or finance may see a claim. Anyone else gets `404`, which does not even confirm the claim exists.
- **F07, debug mode:** `debug=False`, and a handler that logs the error and returns one generic line.
- **F08, self-approval:** a manager approves only claims from people who report to them, and finance cannot pay its own claim.
- **F09, no audit trail:** every approval and payment writes an audit row in the same transaction, plus a log line.
- **F10, pickle:** uploads are validated JSON only, at most 500 rows.
- **F11, the unused vulnerable library:** removed.

Two details keep the comparison honest. The seed data keeps the same weak passwords on purpose: the attacks must fail because of the code, not because the data changed ([line 52](../learn/ch-05-fix-it.md)). And the F09 fix has a stated limit: the app's database user can still update or delete audit rows. Real append-only storage needs a separate database role or an external log store ([line 54](../learn/ch-05-fix-it.md)).

## Attacks as tests, run against both apps

A fix you cannot re-check on every change is a fix that will quietly come undone ([line 58](../learn/ch-05-fix-it.md)). So [`test_attacks.py`](/apps/hardened/tests/test_attacks.py) replays all 11 attacks: the forged tokens, the injection, alice reading bob's claim, bob approving himself, the pickle that runs code. Each test asserts that the attack **fails**. It uses only the HTTP API, the database and the requirements file, so the same file runs against either app ([line 60](../learn/ch-05-fix-it.md)).

A security test that passes might be testing nothing. So every attack test also runs against the vulnerable app, where it must fail ([line 21](../learn/ch-05-fix-it.md)). The result ([lines 62–65](../learn/ch-05-fix-it.md), [evidence](../evidence/ch-05/05-01-attack-tests-both-apps.txt)):

- **Against the vulnerable app,** all 11 attack tests **fail**, each on a plain assertion, such as `assert 200 == 401` for the forged token.
- **Against the hardened app,** all 11 **pass**.
- **The 16 original tests,** which check that the app still works, pass on both.

One detail made the vulnerable results trustworthy: the attack tests see server errors as `500` responses instead of crashing. A failing test always means "the attack worked", never "the test broke" ([line 69](../learn/ch-05-fix-it.md)).

## A pipeline with opposite expectations

The hardened app gets its own pipeline, [`hardened-ci.yml`](/.github/workflows/hardened-ci.yml). It uses the same gates as the vulnerable app's, with opposite expectations: the vulnerable app must keep failing them, and the hardened app must pass ([lines 73–81](../learn/ch-05-fix-it.md)).

- **Tests:** every hardened test passes, including the 11 attacks, **and** the same 11 attacks, run against the vulnerable app, must all still succeed. If they stopped succeeding, the tests could no longer detect the flaws.
- **Code scan:** Semgrep, with the same public and project rules as Chapter 2, where any finding in the hardened code fails the job.
- **Build:** the image's user must not be root; no fixable dependency vulnerability and no HIGH Dockerfile misconfiguration; the image report and SBOM are kept.

The first run passed ([line 83](../learn/ch-05-fix-it.md)). Two problems were caught before the first push: a hard-coded test signing key that the secret scanner would have blocked, and a database reset that failed on the hardened app's new audit table ([line 85](../learn/ch-05-fix-it.md)).

## In the cluster, with no exception

Chapter 4's policies refuse root and unbounded pods. The vulnerable app needed an exception; the hardened app must not ([line 89](../learn/ch-05-fix-it.md)). Its manifests run the API as user 10001, with a read-only root filesystem, all Linux capabilities dropped, resource requests, a memory limit and readiness and liveness probes. The database gets a readiness probe too, the fix for Chapter 4's seed timeout. Two generated Secrets, never in Git, hold the database password and the token-signing key ([lines 91–95](../learn/ch-05-fix-it.md)). The platform pipeline now also requires these manifests to pass both policies, in 28 policy tests ([line 97](../learn/ch-05-fix-it.md)).

**It crashed first.** The database came up, and the API crash-looped with `PermissionError: [Errno 13] Permission denied` on its own code ([lines 105–109](../learn/ch-05-fix-it.md)). The files on the build laptop were owner-only. `COPY` keeps those permissions, and inside the image the owner is root, so user 10001 could not read its own code. The vulnerable app never hit this because it runs as root, and CI did not catch it because GitHub's checkout creates normally readable files. One line in the Dockerfile fixed it, making the code readable by everyone and writable by no one ([line 111](../learn/ch-05-fix-it.md)). The chapter lists it as a bug that existed only because a flaw was fixed ([line 172](../learn/ch-05-fix-it.md)).

Then `id` inside the API container returned `uid=10001(app)`. Chapter 1's attack 9 had returned `uid=0(root)` ([lines 120–124](../learn/ch-05-fix-it.md), [evidence](../evidence/ch-05/05-02-hardened-deploy.txt)).

## The live replay: a separate number

The tests prove the fixes in-process. The real question is whether the deployed app resists the same attacks over the network ([line 128](../learn/ch-05-fix-it.md)). A [replay script](/scripts/replay_attacks.py) reseeds each app, port-forwards to it and runs **eight** of the attacks over HTTP ([line 130](../learn/ch-05-fix-it.md)). What came back ([lines 134–142](../learn/ch-05-fix-it.md), [evidence](../evidence/ch-05/05-03-live-attack-replay.txt)):

- **F05**, `x' OR '1'='1`: everyone's claims from the vulnerable app, `[]` from the hardened one.
- **F06**, alice reads claim 3: bob's $1,899 laptop, against `404`.
- **F02**, a token forged with `changeme`: logged in as carol, against `401`.
- **F04**, a token signed with the wrong key: logged in as bob, against `401`.
- **F03**, token expiry: none, against 15 minutes.
- **F07**, an error response: a 113-line stack trace, against one line.
- **F08**, bob approves claim 3: approved, against `403`.
- **F10**, a pickle upload: `uid=0(root)`, against `422`.

**8 of 8** attacks worked against the vulnerable app, and **0 of 8** against the hardened app.

F07 needs honest wording, and the chapter gives it: the hardened app still answers `500` to an id that overflows the database. The error is not gone; it is handled safely, and nothing leaks ([line 146](../learn/ch-05-fix-it.md)).

## Two proofs, kept apart

The chapter ends with both numbers side by side, and they measure different things ([line 153](../learn/ch-05-fix-it.md)):

- **In CI:** 11 of 11 attack tests stopped by the hardened app, and 11 of 11 still working against the vulnerable app.
- **Live against the cluster:** 0 of 8 attacks working on the hardened app, against 8 of 8 on the vulnerable app.

The full chapter, with every command and its raw output, is [on GitHub](../learn/ch-05-fix-it.md). Video walkthroughs of the series are on [YouTube](https://www.youtube.com/@luckylucci-dev).

The next article is Chapter 6: sign and prove. The pipeline signs the hardened image it built, with no private key to protect, and the cluster refuses any image it did not sign.
