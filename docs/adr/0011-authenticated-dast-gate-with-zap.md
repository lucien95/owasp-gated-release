# ADR-0011: OWASP ZAP attacks both running apps, logged in, and gates the release

- **Status:** Accepted
- **Date:** 2026-12-27
- **Decided by:** Lucien Tanyi

## Context

Chapters 2 to 6 check code, dependencies, images, manifests and signatures before anything runs. Nothing yet attacks the running app the way an outsider would. Dynamic testing (DAST) sees what is actually served: response headers, error handling, how unexpected input is treated. It cannot see code, and it can only test what it can reach: almost every endpoint of this API needs a login token.

Constraints: $0; Docker Hub refused GitHub's runners in Chapter 4 (D-044); a gate must be able to fail (ADR-0007).

## Decisions

### 1. Where the scan runs

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| A. Laptop only (`make dast` against kind) | Simple; scans the real cluster deployment | Not a gate: nothing fails when a fix is undone |
| B. CI only (apps as containers) | A gate on every push | Scans the app, not the cluster configuration |
| C. Both, from one script | CI gate plus scans of the live cluster for evidence | One more script to keep working in two places |

**Chosen: C.** `scripts/dast.sh` runs in `hardened-ci` (job `dast`, before `publish`: nothing is signed unless DAST passes) and in `make dast`.

### 2. How ZAP scans

- **ZAP 2.17.0**, `zap-api-scan.py`, image from GitHub Container Registry pinned by digest (`ghcr.io/zaproxy/zaproxy@sha256:d0fa70b1…`, the `:stable` tag on 2026-12-27).
- **Authenticated:** the script logs in as the seeded test user `alice`; ZAP sends her token on every request (`ZAP_AUTH_HEADER_VALUE`).
- **Endpoints from the app's own `/openapi.json`.**
- **Full scan policy:** a rules file (`.zap/rules.conf`) is always supplied. Without one, the API scan silently uses its reduced `API-Minimal` policy, which in the first scan missed the planted SQL injection (evidence 08-01).
- **`-silent`:** no add-on updates at start, so the pinned image is the scanner that runs (otherwise ZAP downloaded newer scan rules on every run).
- **DOM-based XSS rule (40026) off:** it drives a real browser to test web pages; this API serves JSON only, and the rule crashed ZAP in run #3.
- **Active scan capped at 10 minutes:** the hardened app's tokens expire after 15.

### 3. What the gate demands

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| A. Fix what ZAP found now; hardened app: no High, no server error, nothing not explicitly accepted | The gate covers exceptional conditions, not just headline vulnerabilities | About an hour of fixes and a release through the full path |
| B. Record the findings; gate only on "no High" | Faster | The hardened app ships with known crash paths, and the gate tolerates new ones |

**Chosen: A.** `scripts/dast_gate.py`: the vulnerable app must raise SQL Injection (rule 40018), or the scan is not seeing the app; the hardened app may raise nothing Low or above except what `.zap/accepted-alerts.tsv` lists, with a reason (today: "HTTP Only Site", because the lab has no TLS).

## Why

A green DAST report proves nothing on its own: the first scan was green on an app with a known SQL injection. Scanning a known-vulnerable app next to the fixed one is what showed the scanner was misconfigured.

## Rejected alternative

Unauthenticated baseline scan (`zap-baseline.py`). It is the common tutorial setup and passes easily, because it never gets past the login and so tests almost nothing.

## Consequences

- ZAP found real problems in the hardened app that no earlier gate caught: four inputs (NUL bytes in text fields, a claim number beyond the database range) made it answer `500`, and responses lacked `X-Content-Type-Options: nosniff`. Fixed in `apps/hardened/app/validation.py` and `main.py`; each becomes a test in `tests/test_dast_findings.py`.
- The active scan writes data (claims, approvals); `make dast` reseeds before and after.
- **Limit:** ZAP did not report the vulnerable app's stack-trace leak (F07) as its own finding, at any policy. A plain-text Python traceback does not match its error-disclosure rules.
- **Limit:** DAST finds none of the logic flaws (F06, F08, F09): it does not know that alice must not read bob's claims. Those are covered by the Chapter 5 attack tests.
- **Limit:** in CI it scans the apps as containers, not the cluster deployment; `make dast` covers the cluster.
- **Limit:** beta passive rules are not included (`-silent` stops ZAP from installing them).
