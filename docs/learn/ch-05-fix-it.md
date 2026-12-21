# Chapter 5: Fix it

> **Status:** Done (tag `ch-05`)
> **Time:** about 4 hours · **Cost:** $0 · **You will need:** the repository at tag `ch-04`, the kind cluster with Kyverno from Chapter 4

## Goal

By the end of this chapter, a hardened version of the API fixes all 11 planted flaws, every Chapter 1 attack is a test that fails against the hardened app and still succeeds against the vulnerable one, and the hardened app runs in the cluster as a non-root user with no Kyverno exception.

## Why this matters

Chapters 2 to 4 built gates that **catch** flaws. Catching is half the job. This chapter is the other half of "break it, catch it, fix it, prove it": fix each flaw, then prove the fix with the same attack that found it.

It also comes before signing, on purpose. Chapter 6 signs images, and a signature only means something if what is signed passed the gates. Signing the vulnerable app would put a seal of approval on SQL injection ([ADR-0007](../adr/0007-vulnerable-app-as-known-bad-fixture.md): only the hardened image is ever signed).

Maps to: all ten OWASP Top 10:2025 categories, through the 11 planted flaws ([VULNERABILITIES.md](../../VULNERABILITIES.md)).

## Concepts first

- **A regression test for a security fix** is the attack itself, written as a test that asserts the attack fails. If someone later undoes the fix, the test turns red.
- **Proving a test can fail.** A security test that passes might be testing nothing. So every attack test also runs against the vulnerable app, where it must fail. Same idea as the smoke-alarm checks in Chapters 2 to 4, applied to fixes.
- **Defence in the code vs defence around it.** Gates and policies stop bad code reaching the cluster; only the code itself stops SQL injection. Both are needed.
- **Least privilege in the container.** A non-root user, a read-only filesystem, no Linux capabilities. If an attacker gets code execution, they get much less.

## Before you start

- Starting point: `git checkout ch-04`
- `kubectl get validatingpolicies` shows both Chapter 4 policies `READY true`.

## Steps

### Step 1: Copy the app, then fix one flaw at a time

Why: the hardened app must be the same app with the flaws fixed, not a rewrite, so the comparison is fair.

[`apps/hardened/`](../../apps/hardened) starts as a copy of `apps/vulnerable/`. Each fix is marked in the code with its flaw number.

| Flaw | OWASP 2025 | Vulnerable | Hardened | Where |
| --- | --- | --- | --- | --- |
| F01 | A04 Cryptographic Failures | Unsalted MD5 | Argon2id: slow, salted, memory-hard (OWASP's first choice for password storage) | [`security.py`](../../apps/hardened/app/security.py) |
| F02 | A04 Cryptographic Failures | Signing key `"changeme"` in the code | Key from the `JWT_SECRET` environment variable; the app **refuses to start** without at least 32 bytes | [`settings.py`](../../apps/hardened/app/settings.py) |
| F03 | A07 Authentication Failures | Tokens never expire | 15-minute `exp`, required on every token | [`auth.py`](../../apps/hardened/app/auth.py) |
| F04 | A10 Mishandling of Exceptional Conditions | Failed signature check falls back to no check (fail open) | Any invalid token gets `401`, no fallback (fail closed) | [`auth.py`](../../apps/hardened/app/auth.py) |
| F05 | A05 Injection | Status filter pasted into SQL | SQLAlchemy `select` with a bound parameter: the value is data, never SQL | [`claims.py`](../../apps/hardened/app/claims.py) |
| F06 | A01 Broken Access Control | Any logged-in user reads any claim | Owner, the owner's manager, or finance; anyone else gets `404`, which does not even confirm the claim exists | [`claims.py`](../../apps/hardened/app/claims.py) |
| F07 | A02 Security Misconfiguration | `debug=True`: stack traces to the caller | `debug=False`, and a handler that logs the error and returns one generic line | [`main.py`](../../apps/hardened/app/main.py) |
| F08 | A06 Insecure Design | Any manager approves any claim, including his own | A manager approves only claims from people who report to him; finance cannot pay its own claim | [`claims.py`](../../apps/hardened/app/claims.py) |
| F09 | A09 Security Logging and Alerting Failures | Approvals and payments leave no trace | An `audit_events` row (who, what, which claim, when) in the same transaction, plus a log line | [`audit.py`](../../apps/hardened/app/audit.py) |
| F10 | A08 Software or Data Integrity Failures | `pickle.loads` on uploaded data | Validated JSON only, at most 500 rows | [`imports.py`](../../apps/hardened/app/imports.py) |
| F11 | A03 Software Supply Chain Failures | Unused `requests==2.31.0` | Removed | [`requirements.txt`](../../apps/hardened/requirements.txt) |

The seed data keeps the same weak passwords (`alice123`, ...) on purpose: the attacks must fail because of the code, not because the data changed.

Honest limit of the F09 fix: the app's database user can still update or delete audit rows. Real append-only storage needs a separate database role or an external log store.

### Step 2: Turn every Chapter 1 attack into a test

Why: a fix you cannot re-check on every change is a fix that will quietly come undone.

[`tests/test_attacks.py`](../../apps/hardened/tests/test_attacks.py) replays all 11 attacks: the forged tokens, the injection, alice reading bob's claim, bob approving himself, the pickle that runs code, and so on. Each test asserts that the attack **fails**. It uses only the HTTP API, the database and the requirements file, so the same file runs against either app.

| | Vulnerable app | Hardened app |
| --- | --- | --- |
| 11 attack tests | **all 11 fail**, each on a plain assertion: `assert 200 == 401` for the forged token, `assert not True` for the pickle that ran code | **all 11 pass** |
| 16 original tests (the app still works) | pass | pass |

Evidence: [`05-01-attack-tests-both-apps.txt`](../evidence/ch-05/05-01-attack-tests-both-apps.txt).

One detail made the vulnerable results trustworthy: the attack tests see server errors as `500` responses instead of crashing. So a failing test always means "the attack worked", never "the test broke".

### Step 3: A pipeline for the hardened app

Why: same gates, opposite expectations. The vulnerable app must keep **failing** them (Chapters 2 and 3); the hardened app must **pass** them.

[`hardened-ci.yml`](../../.github/workflows/hardened-ci.yml):

| Job | Gate |
| --- | --- |
| `test` | All hardened tests pass, including the 11 attacks; **and** the same 11 attacks, run against the vulnerable app, must all still succeed (or the tests cannot detect the flaws) |
| `sast` | Semgrep, same public and own rules as Chapter 2, with `--error`: any finding in the hardened code fails the job |
| `build` | The image's user must not be root; Trivy: no **fixable** vulnerability in the dependencies, no HIGH Dockerfile misconfiguration; image vulnerabilities reported (most come from the base image, Chapter 3); SBOM kept |

hardened-ci run #1 passed on its first run, including Semgrep's public rulesets, which could not be run in the build workspace beforehand.

Two problems were caught before the first push: a hard-coded test signing key that Gitleaks would have blocked (the tests now generate one at runtime), and the vulnerable app's database reset failing on the hardened app's `audit_events` table (the pipeline now drops it between the two runs).

### Step 4: Run it in the cluster, with no exception

Why: Chapter 4's policies refuse root and unbounded pods. The vulnerable app needed an exception; the hardened app must not.

[`infrastructure/k8s/hardened/`](../../infrastructure/k8s/hardened) runs in its own namespace, `claims-hardened`:

- **API:** user 10001, read-only root filesystem, all Linux capabilities dropped, resource requests and a memory limit, readiness and liveness probes.
- **PostgreSQL:** the same image as the vulnerable app, run as the image's own unprivileged user (uid 70), with a `pg_isready` readiness probe, the fix for Chapter 4's seed timeout.
- **Two generated Secrets**, never in Git: the database password and the token-signing key.

`platform-ci` now also requires these manifests to **pass** both policies (28 policy tests, shown to fail when `runAsNonRoot` is switched off).

```bash
make hardened
```

builds the image, loads it into kind, creates the Secrets, deploys, waits for both rollouts and seeds the database.

**It crashed first.** The database came up; the API crash-looped:

```text
PermissionError: [Errno 13] Permission denied: '/app/app/__init__.py'
```

The files on the build laptop were owner-only (`-rw-------`). `COPY` keeps those permissions; inside the image the owner is root, so user 10001 could not read its own code. The vulnerable app never hit this, because it runs as root and root can read anything. CI did not catch it either: GitHub's checkout creates normal `-rw-r--r--` files. The fix, one line in the Dockerfile, makes the code readable by everyone and writable by no one:

```dockerfile
RUN chmod -R a=rX /app
```

Then:

```text
$ kubectl exec -n claims-hardened deploy/claims-api -- id
uid=10001(app) gid=10001(app) groups=10001(app)
```

Chapter 1's attack 9, against the vulnerable app, returned `uid=0(root)`. Evidence: [`05-02-hardened-deploy.txt`](../evidence/ch-05/05-02-hardened-deploy.txt).

### Step 5: Replay the attacks against the live cluster

Why: the tests prove the fixes in-process. The real question is whether the deployed app resists the same attacks over the network.

[`scripts/replay_attacks.py`](../../scripts/replay_attacks.py) reseeds each app, port-forwards to it, runs eight attacks over HTTP and prints what came back:

| Flaw | Attack | Vulnerable | Hardened |
| --- | --- | --- | --- |
| F05 | `x' OR '1'='1` | everyone's claims | `[]` |
| F06 | alice reads claim 3 | bob's $1,899 laptop | `404` |
| F02 | token forged with `"changeme"` | logged in as carol (finance) | `401` |
| F04 | token signed with `"not-the-key"` | logged in as bob (manager) | `401` |
| F03 | token expiry | none | 15 minutes |
| F07 | error response | 113-line stack trace | 1 line |
| F08 | bob approves claim 3 | approved | `403` |
| F10 | pickle upload | `uid=0(root)` | `422` |
| | | **8 of 8 worked** | **0 of 8 worked** |

Evidence: [`05-03-live-attack-replay.txt`](../evidence/ch-05/05-03-live-attack-replay.txt).

F07 needs honest wording: the hardened app still answers `500` to an id that overflows the database. The error is not gone; it is handled safely, and nothing leaks.

## Break it, catch it, fix it, prove it

1. **Break it:** Chapter 1.
2. **Catch it:** Chapters 2 to 4: 8 of 11 detected by scanners; the other 3 are logic and design flaws.
3. **Fix it:** this chapter, all 11, including the 3 no scanner can see.
4. **Prove it:** the same attacks, as tests in CI (11 of 11 stopped, 11 of 11 still working against the vulnerable app) and live against the cluster (0 of 8 vs 8 of 8).

## Decisions and tradeoffs

| Decision | Chosen | Rejected | Why |
| --- | --- | --- | --- |
| When to build the hardened app | A chapter of its own, before signing | Inside the signing chapter; or signing a container-only fix | A signature should only ever go on code that passed every gate |
| Password hashing | Argon2id (`argon2-cffi`) | bcrypt | OWASP's first recommendation; memory-hard |
| Who may see a claim | Owner, owner's manager, finance; others get `404` | `403` | `403` confirms the claim exists |
| Approval rule | Only the owner's own manager | "Not your own claim" only | Also stops a manager approving another team's claims |
| Import format | Validated JSON | Restricted unpickler | Pickle cannot be made safe for untrusted data; JSON cannot run code |
| Proof of the fixes | The attacks as tests, run against both apps | Tests against the hardened app only | A security test is only trusted once it has been seen to fail |
| Audit trail | Rows in the same database | External log store | Simple and transactional; the limit (deletable rows) is written down |

## What broke

1. **Gitleaks would have blocked the commit:** a hard-coded test signing key. Now generated at test time.
2. **The vulnerable app's database reset failed after the hardened tests** (the `audit_events` table referenced its tables). Fixed in the pipeline.
3. **The policy test matched Deployments by name only**, so `db` matched both apps. Now `claims-vulnerable/db` and `claims-hardened/db`.
4. **The hardened API could not read its own code** as a non-root user (owner-only files from the laptop). Fixed with `chmod -R a=rX /app`; a bug that existed only because a flaw was fixed.
5. **Rebuilding an image with the same tag did not restart the pod.** `make hardened` now restarts the Deployment.

## Checkpoint

- [x] All 11 flaws fixed in `apps/hardened/`, each marked in the code
- [x] 11 attack tests: pass against the hardened app, fail against the vulnerable app, in CI
- [x] `hardened-ci` green: Semgrep clean with `--error`, no fixable dependency vulnerability, non-root image
- [x] Hardened app running in the cluster as uid 10001, with no Kyverno exception
- [x] Live replay: 8 of 8 attacks work against the vulnerable app, 0 of 8 against the hardened app

## Check your understanding

1. Why does every attack test also run against the vulnerable app, where it must fail?
2. The F06 fix answers `404`, not `403`, for someone else's claim. What does `403` tell an attacker that `404` does not?
3. Running as non-root broke the app before it fixed anything. What was the cause, and why did neither the vulnerable app nor CI show it?
4. The hardened app still returns `500` for one of the attacks. Why is that a pass?
5. Three flaws were never detected by any scanner, yet they are fixed and tested here. Which three, and what kind of test catches them?

## Clean up

Nothing to clean up; the hardened app stays in the cluster for the next chapters. To remove it: `kubectl delete namespace claims-hardened`.

## Next

Chapter 6: Sign and prove. The pipeline signs the hardened image it built, with no private key to protect (keyless signing with GitHub's identity), and the cluster refuses any image it did not sign.
