# Chapter 8: Test the running app (DAST)

> **Status:** Done (tag `ch-08`)
> **Time:** about 3 hours · **Cost:** $0 · **You will need:** the repository at tag `ch-07`, the kind cluster with both apps and Argo CD, Docker (the ZAP image is about 1 GB)

## Goal

By the end of this chapter, OWASP ZAP attacks both running apps, logged in, on every push and on demand against the cluster. The release is gated on the result: the vulnerable app must show the planted SQL injection, and the hardened app must show no High finding, no server error and nothing that has not been explicitly accepted with a reason.

## Why this matters

Every gate so far reads something: code, dependencies, images, manifests, signatures. None of them attacks the app the way a stranger with a browser would. Dynamic testing (DAST) cannot see the code, but it sees what is really served: headers, error handling, what unexpected input does.

The chapter's real lesson came from the first scan, which was **green on an app with a known SQL injection.** A DAST report is only as good as its configuration, and the only way to know is to scan something you know is broken.

Maps to: OWASP Top 10:2025 **A05 Injection** (detected), **A10 Mishandling of Exceptional Conditions** and **A02 Security Misconfiguration** (found in the hardened app and fixed).

## Concepts first

- **DAST vs SAST:** SAST (Chapter 2) reads code; DAST sends requests to the running app and judges the responses.
- **Authenticated scanning:** almost every endpoint needs a token. A scan without one collects `401`s and reports the app as clean. Here the script logs in as the seeded test user and ZAP sends the token on every request.
- **Scan policy:** which attack rules run, and how hard. A tool's default profile can quietly skip the checks you think you are running.
- **False positives:** a scanner infers vulnerabilities from responses. An inference can be wrong; the fix is evidence, not an exception.
- **Accepted risk, written down:** an alert you choose not to fix belongs in a file with a reason someone can disagree with.

## Before you start

- Starting point: `git checkout ch-07`
- `kubectl get applications -n argocd` shows `claims-hardened` `Synced` / `Healthy`.
- `docker pull ghcr.io/zaproxy/zaproxy@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c`

## Steps

### Step 1: One script, two places (ADR-0011)

[`scripts/dast.sh`](../../scripts/dast.sh) logs in as `alice`, then runs ZAP's API scan against the app's own `/openapi.json` with her token. It runs in CI (job `dast` in [`hardened-ci.yml`](../../.github/workflows/hardened-ci.yml), apps as containers) and on the laptop:

```bash
make dast        # reseed, port-forward, scan, reseed, for both apps; then report and gate
```

ZAP 2.17.0 comes from GitHub Container Registry (Docker Hub refused CI runners in Chapter 4), pinned by digest. The active scan is capped at 10 minutes, because the hardened app's tokens expire after 15.

### Step 2: The first scan, and why it was wrong

The first scan logged in, found all 12 endpoints, and rated both apps the same: 0 High, 3 Low. It reported `PASS: SQL Injection` on the vulnerable app. A single quote mark by hand returned the PostgreSQL error and the raw SQL. ZAP's own script explained it: without a rules file, the API scan uses a reduced policy (`API-Minimal`), and `PASS` only means "no alert", including for rules that never ran. Evidence: [08-01](../evidence/ch-08/08-01-first-scan-api-minimal-missed.txt).

The fix is [`.zap/rules.conf`](../../.zap/rules.conf): supplying it switches ZAP to the full policy, and marks the alerts that count. Two more setup problems appeared on the way: ZAP crashed in its DOM XSS rule (it drives a browser; this API serves JSON, so the rule is off, with the reason in the file), and ZAP installed newer scan rules on every start (`-silent` stops that, so the pinned image is the scanner that runs).

### Step 3: What the full scan found

| Finding | Vulnerable | Hardened |
| --- | --- | --- |
| SQL Injection (High) | **found** (F05) | not found |
| Server error `500` | 4 | **4** |
| `X-Content-Type-Options` missing | yes | **yes** |
| HTTP Only Site | yes | yes |
| XSS weakness, stored text in JSON | yes | yes |

The hardened app's server log showed the cause of its `500`s: NUL bytes (`\x00`) in a username, a description and the status filter, and a claim number beyond the database's `INTEGER` range, all reached PostgreSQL unchecked. The caller saw only `Internal server error` (F07 stayed fixed), but the app still crashed on input it should have refused. Evidence: [08-02](../evidence/ch-08/08-02-full-policy-findings.txt).

ZAP did **not** report the vulnerable app's stack-trace leak (F07) as its own finding: a plain-text Python traceback does not match its error-disclosure rules.

### Step 4: A gate that can fail

[`scripts/dast_gate.py`](../../scripts/dast_gate.py):

- the vulnerable app **must** raise SQL Injection (rule 40018), or the scan is not seeing the app;
- the hardened app may raise nothing Low or above except what [`.zap/accepted-alerts.tsv`](../../.zap/accepted-alerts.tsv) lists, with a reason.

Run against the unfixed hardened app, it fails on the `500`s, the missing header and the JSON XSS weakness. Evidence: [08-03](../evidence/ch-08/08-03-gate-fails-before-fix.txt). In CI, `publish` now waits for `dast`: nothing is signed unless DAST passes.

### Step 5: Fix what DAST found

- [`app/validation.py`](../../apps/hardened/app/validation.py): text fields refuse NUL bytes; ids must fit the database range; the answer is `422`, not `500`.
- [`app/main.py`](../../apps/hardened/app/main.py): `X-Content-Type-Options: nosniff` on every response.
- [`tests/test_dast_findings.py`](../../apps/hardened/tests/test_dast_findings.py): each ZAP payload becomes a test.

### Step 6: The fix that caused a false alarm

The first CI run after the fixes failed the gate on a **High Path Traversal**, on `/claims?status=claims`. The app never opens files. ZAP compares the response to a value like the page name (`claims`) with the response to a random value; the first fix limited `status` to 20 characters, so `claims` got `200` and ZAP's long random value got `422`, a difference it read as file access. The real fix is better design: `status` is an allow-list (`submitted`, `approved`, `rejected`, `paid`), and everything else gets the same `422`. The F05 attack test now expects that refusal. Evidence: [08-04](../evidence/ch-08/08-04-ci-gate-false-path-traversal.txt).

The JSON XSS weakness (stored `<script>` text returned as-is inside JSON) was **accepted with a written reason**: the API returns `application/json` with `nosniff`, so a browser never runs it as a page; encoding for display belongs to whatever renders it, and the decision is to be revisited if a web front end is added.

### Step 7: Release the fix and scan the cluster

The fix went through the whole path built in Chapters 6 and 7: CI green including `dast`, signed, PR #2 opened by the pipeline ([08-05](../evidence/ch-08/08-05-release-pr-2.png)), merged, deployed by Argo CD. Then, against the cluster:

```
hardened: 0 High, 1 Medium, 1 Low
DAST gate passed: the planted SQL injection is found in the vulnerable app; the hardened app has no High, no server errors, nothing unaccepted.
```

Evidence: [08-06](../evidence/ch-08/08-06-after-fix-gate-passes-on-cluster.txt).

## Break it, catch it, fix it, prove it

1. **Break it:** ZAP sends NUL bytes and oversized numbers to the hardened app.
2. **Catch it:** four `500`s, and a gate that fails on them.
3. **Fix it:** validate at the edge; allow-list the status filter; `nosniff`.
4. **Prove it:** five tests, the CI gate green, a signed release, and the gate passing against the cluster.

## Decisions and tradeoffs

| Decision | Chosen | Rejected | Why |
| --- | --- | --- | --- |
| Where DAST runs | CI gate and `make dast`, one script | Laptop only; CI only | A gate on every push, plus scans of the real deployment |
| Scan type | Authenticated API scan from `/openapi.json` | Unauthenticated baseline scan | A baseline scan never gets past the login |
| Scan policy | Full policy via rules file, `-silent`, pinned digest | Defaults | The default policy missed the planted SQL injection |
| What ZAP found in the hardened app | Fix now; strict gate | Record and gate only on High | A gate that tolerates `500`s is no gate on exceptional conditions |
| Status filter | Allow-list | Length limit | The length limit caused a false High; an allow-list is also the better control |
| JSON XSS weakness | Accepted, reason written down | Reject `<`/`>`; escape on output | Rejecting blocks real text; escaping corrupts data for non-browser clients |

## What broke

1. **The first scan was green on a known SQL injection** (reduced default policy).
2. **`make dast` stopped after the first app**: ZAP exits `1` when a `FAIL` rule fires, which is the expected result on the vulnerable app.
3. **The port-forward died mid-scan**, silently. Now restarted in a loop.
4. **ZAP crashed** in the DOM XSS rule, and **changed its own scan rules** at every start.
5. **A fix caused a false High** (Path Traversal), which the gate correctly stopped.

## Known limits

- **DAST did not detect F07** (stack-trace leak) as its own finding.
- **DAST finds none of the logic flaws** (F06, F08, F09); the Chapter 5 attack tests cover those.
- **In CI it scans containers, not the cluster**; `make dast` covers the cluster.
- **The active scan writes data**; `make dast` reseeds before and after.
- **Two alerts are accepted, not fixed** (HTTP Only Site, JSON XSS weakness), each with a reason.
- **Beta passive rules are not included** (`-silent`).

## Checkpoint

- [x] `make dast` scans both apps in the cluster, logged in, with the full policy and a pinned image
- [x] The gate fails on the unfixed hardened app and on a missing SQL injection
- [x] The hardened app answers `422`, never `500`, to everything ZAP sent; `nosniff` on every response
- [x] `hardened-ci` runs DAST before signing; the fix released through PR #2
- [x] The gate passes in CI and against the cluster

## Check your understanding

1. Why was the first scan green, and what made it possible to notice?
2. What does `PASS` mean in ZAP's output, and what does it not mean?
3. The hardened app hid its tracebacks, yet ZAP still found a real problem in it. Which OWASP category, and why did no earlier gate see it?
4. How did a length limit on `status` produce a High Path Traversal, and why is an allow-list better?
5. Why is the JSON XSS weakness accepted rather than fixed, and what would change that decision?

## Clean up

Nothing to clean up. To free disk space: `docker rmi ghcr.io/zaproxy/zaproxy@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c`.

## Next

Chapter 9: Attack the pipeline. A poisoned pull request, an over-scoped token, a hand-pushed image: does the chain built in Chapters 2 to 8 hold when the attacker targets the pipeline itself?
