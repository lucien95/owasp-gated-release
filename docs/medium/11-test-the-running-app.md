---
title: The First Scan Was Green on an App With a Known SQL Injection
title_alt: A DAST Report Is Only as Good as Its Configuration
canonical: docs/medium/11-test-the-running-app.md
seo_title: OWASP ZAP in CI: Why the First Scan Missed a Known SQL Injection
seo_description: Chapter 8 of a Kubernetes security lab: ZAP's default API policy missed a planted SQL injection; the full policy found it, and a gate now requires it.
slug: the-first-scan-was-green-on-a-known-sql-injection
topics: Application Security, OWASP, DevSecOps, Penetration Testing, API Security
---
# The First Scan Was Green on an App With a Known SQL Injection

*Chapter 8 of a lab release path: OWASP ZAP attacks both running apps, logged in, the release is gated on the result, and the first scan showed why the gate has to be tested on something known to be broken*

Every gate in this series so far reads something: code, dependencies, images, manifests, signatures. None of them attacks the app the way a stranger with a browser would. Dynamic testing, DAST, cannot see the code, but it sees what is really served: headers, error handling, and what unexpected input does ([Chapter 8, line 12](../learn/ch-08-test-the-running-app.md)).

The chapter's real lesson came from its first scan, which was **green on an app with a known SQL injection**. A DAST report is only as good as its configuration, and the only way to know is to scan something you know is broken ([line 14](../learn/ch-08-test-the-running-app.md)).

Everything below is a lab: two copies of an expense-claims API, one deliberately vulnerable and one hardened, scanned in CI and in a local kind cluster.

## One script, two places

[`scripts/dast.sh`](/scripts/dast.sh) logs in as the seeded test user, then runs ZAP's API scan against the app's own OpenAPI description with her token. It runs in CI, against the apps as containers, and on the laptop against the cluster ([line 36](../learn/ch-08-test-the-running-app.md)). Logging in matters: almost every endpoint needs a token, and a scan without one collects `401`s and reports the app as clean ([line 21](../learn/ch-08-test-the-running-app.md)).

ZAP 2.17.0 is pinned by digest and pulled from GitHub's registry, not Docker Hub. The active scan is capped at 10 minutes, because the hardened app's tokens expire after 15 ([line 42](../learn/ch-08-test-the-running-app.md)).

## The first scan, and why it was wrong

The first scan logged in, found all 12 endpoints, and rated both apps the same: 0 High, 3 Low. It reported `PASS: SQL Injection` on the vulnerable app, which has a planted SQL injection ([line 46](../learn/ch-08-test-the-running-app.md), [evidence](../evidence/ch-08/08-01-first-scan-api-minimal-missed.txt)).

**ZAP missed it.** A single quote mark sent by hand returned the PostgreSQL error and the raw SQL. ZAP's own script explained why: without a rules file, the API scan uses a reduced policy, `API-Minimal`, and `PASS` only means "no alert", including for rules that never ran ([line 46](../learn/ch-08-test-the-running-app.md)).

The fix was a [rules file](/.zap/rules.conf). Supplying one switches ZAP to the full policy, and marks the alerts that count ([line 48](../learn/ch-08-test-the-running-app.md)). Two more setup problems appeared on the way. ZAP crashed in its DOM XSS rule, which drives a browser; this API serves JSON, so that rule is off, with the reason in the file. And ZAP installed newer scan rules on every start; a flag stops that, so the pinned image is the scanner that actually runs.

## What the full scan found

With the full policy, the results split ([lines 52–58](../learn/ch-08-test-the-running-app.md), [evidence](../evidence/ch-08/08-02-full-policy-findings.txt)):

- **SQL Injection (High):** found in the vulnerable app (F05), not in the hardened one.
- **Server errors (`500`):** 4 in each app.
- **A missing `X-Content-Type-Options` header:** in both.
- **HTTP Only Site:** in both.
- **An XSS weakness, stored text returned in JSON:** in both.

The hardened app's `500`s were real. Its server log showed NUL bytes in a username, a description and the status filter, and a claim number beyond the database's integer range, all reaching PostgreSQL unchecked. The caller saw only "Internal server error", so the Chapter 5 fix for leaked stack traces held, but the app still crashed on input it should have refused ([line 60](../learn/ch-08-test-the-running-app.md)).

## A gate that can fail

[`scripts/dast_gate.py`](/scripts/dast_gate.py) makes the result a release condition ([lines 68–69](../learn/ch-08-test-the-running-app.md)):

- the vulnerable app **must** raise SQL Injection, or the scan is not seeing the app;
- the hardened app may raise nothing Low or above, except what [`.zap/accepted-alerts.tsv`](/.zap/accepted-alerts.tsv) lists, with a reason.

Run against the unfixed hardened app, the gate failed on the `500`s, the missing header and the JSON XSS weakness ([line 71](../learn/ch-08-test-the-running-app.md), [evidence](../evidence/ch-08/08-03-gate-fails-before-fix.txt)). In CI, signing now waits for DAST: nothing is signed unless it passes.

## Fixing what DAST found, and a false alarm

The fixes ([lines 75–77](../learn/ch-08-test-the-running-app.md)): text fields refuse NUL bytes, ids must fit the database range, and the answer is `422`, not `500`. Every response carries `X-Content-Type-Options: nosniff`. Each ZAP payload became a test.

The first CI run after those fixes **failed the gate on a High Path Traversal**, on an app that never opens files ([line 81](../learn/ch-08-test-the-running-app.md), [evidence](../evidence/ch-08/08-04-ci-gate-false-path-traversal.txt)). ZAP compares the response to a value like the page name with the response to a random value. The first fix had limited the status filter to 20 characters, so the page name got `200` and ZAP's long random value got `422`, a difference it read as file access. The real fix was better design: the status filter is now an allow-list of the four valid states, and everything else gets the same `422`. The gate was right to stop it ([line 120](../learn/ch-08-test-the-running-app.md)).

## Accepted, not fixed

Two alerts are **accepted, with written reasons**, and stay that way ([line 128](../learn/ch-08-test-the-running-app.md)). Each is a decision someone can disagree with, which is the point of writing it down ([`.zap/accepted-alerts.tsv`, lines 3–5](/.zap/accepted-alerts.tsv)):

- **HTTP Only Site:** the lab cluster serves plain HTTP on localhost, and TLS is out of scope. A real deployment terminates TLS in front of the API.
- **The XSS weakness in JSON responses:** the API stores text and returns it unchanged inside JSON, with `application/json` and `nosniff`, so a browser never runs it as a page. Encoding for display belongs to whatever renders it, and the decision is to be revisited if a web front end is added ([line 83](../learn/ch-08-test-the-running-app.md)).

## Released, then scanned in the cluster

The fix went through the whole release path built in Chapters 6 and 7: CI green including DAST, signed, release PR #2 opened by the pipeline, merged and deployed by Argo CD ([line 87](../learn/ch-08-test-the-running-app.md)). Then, against the cluster ([lines 89–92](../learn/ch-08-test-the-running-app.md), [evidence](../evidence/ch-08/08-06-after-fix-gate-passes-on-cluster.txt)):

- **The hardened app:** 0 High, 1 Medium, 1 Low, both of them the accepted alerts.
- **The gate:** passed. The planted SQL injection is found in the vulnerable app; the hardened app has no High, no server errors, and nothing unaccepted.

## What DAST did and did not detect

Of the eleven planted flaws, the project's flaw register, [`VULNERABILITIES.md`](/VULNERABILITIES.md), records DAST against two:

- **Detected: F05, the SQL injection,** as a High, by a logged-in API scan, but only with the full scan policy. The default policy missed it ([`VULNERABILITIES.md`, line 17](/VULNERABILITIES.md)).
- **Not detected: F07, the stack-trace leak.** ZAP's error-disclosure rules do not recognise a plain-text Python traceback, even with the full policy ([`VULNERABILITIES.md`, line 19](/VULNERABILITIES.md); [line 62](../learn/ch-08-test-the-running-app.md)).

The chapter adds that DAST finds none of the logic flaws, F06, F08 and F09, which the Chapter 5 attack tests cover ([line 125](../learn/ch-08-test-the-running-app.md)).

Its other stated limits ([lines 126–129](../learn/ch-08-test-the-running-app.md)): in CI it scans containers, not the cluster; the active scan writes data, so the laptop run reseeds before and after; and beta passive rules are not included.

The full chapter, with every command and its raw output, is [on GitHub](../learn/ch-08-test-the-running-app.md). Video walkthroughs of the series are on [YouTube](https://www.youtube.com/@luckylucci-dev).

The next article is Chapter 9: attacking the pipeline. A poisoned pull request, an over-scoped token, a hand-pushed image: does the chain built so far hold when the attacker targets the pipeline itself?
