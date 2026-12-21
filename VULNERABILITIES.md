# Vulnerabilities

Every security flaw planted in the vulnerable expense-claims API (`apps/vulnerable/`), how each was proven, and, as the chapters are built, what detects it and what fixes it.

> **Status (after Chapter 5):** all 11 planted flaws are **attacked** (Chapter 1), **8 are detected** by the pipeline (Chapters 2 and 3), and **all 11 are fixed** in [`apps/hardened/`](apps/hardened) (Chapter 5). Each fix is proven by replaying its attack as a test ([`test_attacks.py`](apps/hardened/tests/test_attacks.py)): it fails against the hardened app and still succeeds against the vulnerable one, on every push ([`hardened-ci`](.github/workflows/hardened-ci.yml)). Live against the cluster: 8 of 8 HTTP attacks work on the vulnerable app, 0 of 8 on the hardened app ([evidence](docs/evidence/ch-05/05-03-live-attack-replay.txt)).

The flaws are deliberate and the data is synthetic. Do not deploy `apps/vulnerable/` anywhere reachable from the internet. See [ADR-0007](docs/adr/0007-vulnerable-app-as-known-bad-fixture.md).

## The matrix

| ID | OWASP Top 10:2025 | Flaw | Where | Attack (Chapter 1) | Evidence | Detection | Fix |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F01 | A04 Cryptographic Failures | Passwords hashed with unsalted MD5 | `app/security.py:13` | [7](docs/learn/ch-01-meet-the-vulnerable-app.md#attack-7-stealing-and-cracking-the-passwords-f05--f01-a-chain): hashes stolen through F05, 500,000 guesses in 0.3 s recover all three passwords | [txt](docs/evidence/ch-01/01-05-md5-leak.txt) · [png](docs/evidence/ch-01/01-05-md5.png) | **Detected:** Semgrep `md5-used-as-password` (public rule), [run #3](https://github.com/lucien95/owasp-gated-release/actions/runs/47752151806) | **Fixed (Ch 5):** Argon2id, salted ([`security.py`](apps/hardened/app/security.py)); proven by `test_f01` |
| F02 | A04 Cryptographic Failures | Token-signing key hard-coded as `changeme` | `app/auth.py:18` | [3](docs/learn/ch-01-meet-the-vulnerable-app.md#attack-3-forging-a-login-token-f02-hard-coded-key): alice signs her own token and becomes carol, finance | [txt](docs/evidence/ch-01/01-05-forge-attack.txt) · [png](docs/evidence/ch-01/01-05-forge-attack.png) | **Detected:** Semgrep `jwt-python-hardcoded-secret` (public rule), [run #3](https://github.com/lucien95/owasp-gated-release/actions/runs/47752151806). Gitleaks did **not** flag it | **Fixed (Ch 5):** key from a generated Secret, app refuses to start without 32+ bytes ([`settings.py`](apps/hardened/app/settings.py)); `test_f02`, live replay `401` |
| F03 | A07 Authentication Failures | Tokens have no expiry (`exp`) | `app/auth.py:28` | [6](docs/learn/ch-01-meet-the-vulnerable-app.md#attack-6-a-token-that-never-runs-out-f03-no-expiry): two logins return the same token; payload holds only `sub` and `role` | [txt](docs/evidence/ch-01/01-05-noexp.txt) · [png](docs/evidence/ch-01/01-05-noexp.png) | **Detected:** Semgrep `jwt-encode-without-expiry` (own rule, Ch 2 Step 4), [run #3](https://github.com/lucien95/owasp-gated-release/actions/runs/47752151806) | **Fixed (Ch 5):** 15-minute `exp`, required ([`auth.py`](apps/hardened/app/auth.py)); `test_f03` |
| F04 | A10 Mishandling of Exceptional Conditions | Failed signature check falls back to decoding without verification (fails open) | `app/auth.py:42` | [4](docs/learn/ch-01-meet-the-vulnerable-app.md#attack-4-a-token-signed-with-the-wrong-key-f04-failing-open): token signed with `not-the-key` accepted as bob, manager | [txt](docs/evidence/ch-01/01-05-failopen.txt) · [png](docs/evidence/ch-01/01-05-failopen.png) | **Detected:** Semgrep `unverified-jwt-decode` (public rule), [run #3](https://github.com/lucien95/owasp-gated-release/actions/runs/47752151806) | **Fixed (Ch 5):** fails closed, `401` ([`auth.py`](apps/hardened/app/auth.py)); `test_f04`, live replay `401` |
| F05 | A05 Injection | Status filter pasted into SQL with an f-string | `app/claims.py:56` | [1](docs/learn/ch-01-meet-the-vulnerable-app.md#attack-1-sql-injection-f05): `x' OR '1'='1` returns every claim | [txt](docs/evidence/ch-01/01-05-sqli-attack.txt) · [png](docs/evidence/ch-01/01-05-sqli-attack.png) | **Detected:** Semgrep `avoid-sqlalchemy-text` (public rule, fires on any `text()`), [run #3](https://github.com/lucien95/owasp-gated-release/actions/runs/47752151806). Expected: DAST (ZAP), Ch 8 | **Fixed (Ch 5):** bound parameter ([`claims.py`](apps/hardened/app/claims.py)); `test_f05`, live replay returns `[]` |
| F06 | A01 Broken Access Control | View-claim checks login, never ownership (IDOR) | `app/claims.py:71` | [2](docs/learn/ch-01-meet-the-vulnerable-app.md#attack-2-reading-someone-elses-claim-f06-idor): alice reads bob's claim 3 | [txt](docs/evidence/ch-01/01-05-idor-attack.txt) · [png](docs/evidence/ch-01/01-05-idor-attack.png) | **Not detected** by Semgrep (logic flaw), as expected. Expected: an authorisation test in the hardened app | **Fixed (Ch 5):** owner, owner's manager or finance; others `404` ([`claims.py`](apps/hardened/app/claims.py)); `test_f06`, live replay `404` |
| F07 | A02 Security Misconfiguration | `debug=True` returns full stack traces | `app/main.py:9` | [5](docs/learn/ch-01-meet-the-vulnerable-app.md#attack-5-making-the-app-explain-itself-f07-debug-mode): one quote returns 104 lines incl. `claims.py:57` and the SQL query | [txt](docs/evidence/ch-01/01-05-debug.txt) · [png](docs/evidence/ch-01/01-05-debug.png) | **Detected:** Semgrep `fastapi-debug-enabled` (own rule, Ch 2 Step 4), [run #3](https://github.com/lucien95/owasp-gated-release/actions/runs/47752151806). Expected: DAST (ZAP), Ch 8 | **Fixed (Ch 5):** `debug=False`, generic 500, details to the log ([`main.py`](apps/hardened/app/main.py)); `test_f07`, live replay 1 line |
| F08 | A06 Insecure Design | Approver's role is checked, but not that the approver is not the owner | `app/claims.py:87` | [8](docs/learn/ch-01-meet-the-vulnerable-app.md#attack-8-approving-your-own-expenses-with-no-trace-f08--f09): bob approves his own 1899.00 claim, carol pays it | [txt](docs/evidence/ch-01/01-05-selfapprove.txt) · [paid](docs/evidence/ch-01/01-05-selfapprove-paid.txt) · [png](docs/evidence/ch-01/01-05-selfapprove.png) | **Not detected** by Semgrep (design flaw), as expected. Expected: a test in the hardened app | **Fixed (Ch 5):** only the owner's own manager may approve ([`claims.py`](apps/hardened/app/claims.py)); `test_f08`, live replay `403` |
| F09 | A09 Security Logging and Alerting Failures | Approvals and payments leave no audit record | `app/claims.py:94` | [8](docs/learn/ch-01-meet-the-vulnerable-app.md#attack-8-approving-your-own-expenses-with-no-trace-f08--f09): the log shows three anonymous `200 OK` lines | [txt](docs/evidence/ch-01/01-05-nolog.txt) | **Not detected** by Semgrep (missing code), as expected. Expected: audit events and alerting, Ch 10 | **Fixed (Ch 5):** `audit_events` row per approval, payment and import, same transaction ([`audit.py`](apps/hardened/app/audit.py)); `test_f09`. Limit: rows are not append-only at database level |
| F10 | A08 Software or Data Integrity Failures | Import endpoint calls `pickle.loads` on uploaded data | `app/imports.py:35` | [9](docs/learn/ch-01-meet-the-vulnerable-app.md#attack-9-running-code-on-the-server-f02--f10--f06-a-chain): with a forged finance token, the server runs `id`: `uid=0(root)` | [txt](docs/evidence/ch-01/01-05-rce.txt) · [png](docs/evidence/ch-01/01-05-rce.png) | **Detected:** Semgrep `pickle-loads-untrusted-data` (own rule, Ch 2 Step 4), [run #3](https://github.com/lucien95/owasp-gated-release/actions/runs/47752151806) | **Fixed (Ch 5):** validated JSON only ([`imports.py`](apps/hardened/app/imports.py)); `test_f10`, live replay `422` |
| F11 | A03 Software Supply Chain Failures | `requests==2.31.0` pinned, never imported, with published CVEs | `requirements.txt:11` | [10](docs/learn/ch-01-meet-the-vulnerable-app.md#attack-10-a-vulnerable-library-nobody-uses-f11): pip-audit lists CVE-2024-35195, CVE-2024-47081, CVE-2026-25645 | [txt](docs/evidence/ch-01/01-05-deps.txt) · [png](docs/evidence/ch-01/01-05-deps.png) | **Detected:** Trivy dependency scan (CVE-2024-35195, CVE-2024-47081, CVE-2026-25645), [run #6](https://github.com/lucien95/owasp-gated-release/actions/runs/47962555786). Not in scope for SAST | **Fixed (Ch 5):** removed ([`requirements.txt`](apps/hardened/requirements.txt)); `test_f11`, Trivy gate in `hardened-ci` |

Paths in "Where" are relative to `apps/vulnerable/`. Line numbers are those at tag `ch-01`.

All ten OWASP Top 10:2025 categories are covered; A04 has two flaws (F01, F02).

## Found along the way, not planted

These were not planted on purpose, but the attacks showed they matter. They are tracked so they are not forgotten:

| Finding | Seen in | Planned |
| --- | --- | --- |
| The API container runs as `root` (no `USER` in the Dockerfile) | Attack 9: `uid=0(root)`; **detected** by Trivy `DS-0002` ([run #6](https://github.com/lucien95/owasp-gated-release/actions/runs/47962555786)) and by Semgrep `missing-user` ([run #3](https://github.com/lucien95/owasp-gated-release/actions/runs/47752151806)) | Image scanning (Ch 3). **Refused at admission** by Kyverno policy `disallow-root-and-privileged` (Ch 4), for every workload except the vulnerable app's documented exception; the same policy fails the vulnerable manifests in `platform-ci`. **Fixed (Ch 5):** the hardened image runs as user 10001 (`uid=10001`, [evidence](docs/evidence/ch-05/05-02-hardened-deploy.txt)), with no exception needed |
| The database password is in plain text in Git (`infrastructure/k8s/vulnerable/10-db.yaml`, and the CI service) | Step 4b | **Fixed (Ch 4):** generated into the cluster by `make secrets`, never in Git. The CI service keeps a fixed value for a throwaway database that lives only for the job |
| GitHub Actions are referenced by tag, not by commit SHA | Step 6 | Pinned by SHA as a pipeline-hardening fix (Ch 9) |
| No CPU/memory requests or limits on the vulnerable pods | Ch 1 Step 4b | **Refused at admission** by `require-requests-and-memory-limit` (Ch 4), except through the same exception. **Fixed (Ch 5)** in the hardened manifests: requests, memory limits and readiness probes |
| The base image was a moving tag (`python:3.12-slim`) | Ch 1 | **Fixed (Ch 4):** pinned by digest, pulled from `mirror.gcr.io` |

## What the Chapter 1 pipeline said about all of this

[`app-ci`](.github/workflows/app-ci.yml) passed with every flaw in place: [16 passed, 22 warnings](docs/evidence/ch-01/01-06-ci-green.png). One of the warnings was PyJWT reporting the 8-byte key from F02. A warning does not fail a build.

## Detection so far

| | Flaws |
| --- | --- |
| Detected by the code scanner (Semgrep), checked on every run ([`.semgrep/expected-findings.txt`](.semgrep/expected-findings.txt)) | F01, F02, F03, F04, F05, F07, F10 |
| Not detectable by a scanner (logic or design) | F06, F08, F09 |
| Detected by the dependency scanner (Trivy), checked on every run ([`.trivy/expected-findings.txt`](.trivy/expected-findings.txt)) | F11 |

Four of the seven were found by Semgrep's public rules; three (F03, F07, F10) needed rules written for this project ([Chapter 2, Step 4](docs/learn/ch-02-secrets-and-code-gates.md#step-4-write-rules-for-the-misses-a-pattern-can-catch)).

## How this file is updated

- **Expected** becomes **Detected**, with a link to the run that showed it, only when a gate actually catches the flaw. If a gate misses a flaw it was expected to catch, that is recorded too.
- **Fix** links to the hardened code and the test that proves the attack no longer works.
