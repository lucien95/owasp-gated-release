---
title: Eleven Planted Flaws, and the Pipeline Still Passed
title_alt: A Green Pipeline Does Not Mean a Secure App
canonical: docs/medium/04-meet-the-vulnerable-app.md
seo_title: Attacking a Deliberately Vulnerable API Across the OWASP Top 10:2025
seo_description: A lab expense-claims API with eleven planted flaws across all ten OWASP Top 10:2025 categories, attacked by hand in Kubernetes, and a CI run that stayed green.
slug: eleven-planted-flaws-and-the-pipeline-still-passed
topics: Application Security, OWASP, Kubernetes, DevSecOps, Python
---
# Eleven Planted Flaws, and the Pipeline Still Passed

*Chapter 1 of a lab release path: an expense-claims API with all ten OWASP Top 10:2025 categories planted, attacked by hand inside Kubernetes, and a CI run that stayed green*

Chapter 0 of this series built a protected repository, a local cluster and a threat model. Chapter 1 builds the thing the rest of the series has to stop: a small expense-claims API with eleven deliberately planted flaws covering all ten OWASP Top 10:2025 categories, deployed into the cluster and attacked by hand ([Chapter 1, line 8](../learn/ch-01-meet-the-vulnerable-app.md)).

The chapter's lesson is stated up front, and it is an uncomfortable one: a green pipeline does not mean a secure application ([line 12](../learn/ch-01-meet-the-vulnerable-app.md)). Everything below is a lab: synthetic users and data, a local kind cluster, attacks run by the author against their own app.

## The app

The workload is an expense-claims API with three seeded users ([lines 20–26](../learn/ch-01-meet-the-vulnerable-app.md)):

- **alice**, an employee, who should see only her own claims;
- **bob**, a manager, who may approve his team's claims but never his own;
- **carol**, in finance, who marks approved claims paid.

Expense claims were chosen because all ten OWASP categories arise naturally in them, and newcomers instantly understand the motive ([Chapter 0, line 175](../learn/ch-00-setup-and-threat-model.md), [ADR-0005](../adr/0005-expense-claims-api-as-the-workload.md)).

It runs in the cluster the way an ordinary team's first deployment might, and the chapter says plainly what is wrong with that: at this stage the manifests keep the database password in plain text in Git, run containers as root, set no CPU or memory limits, have no readiness check and no network policy ([line 462](../learn/ch-01-meet-the-vulnerable-app.md)). None of those is one of the eleven planted flaws; they are listed so that nobody mistakes them for good practice, and later chapters refuse them one by one.

## Ten attacks, eleven flaws

The chapter's rule is that a flaw you have only read about is a claim, and a flaw you have exploited is evidence. Every planted flaw is attacked against the app running in the cluster before any tool is allowed to look for it ([line 507](../learn/ch-01-meet-the-vulnerable-app.md)). The full list, with the OWASP category for each flaw, is in [`VULNERABILITIES.md`](/VULNERABILITIES.md).

**1. SQL injection (F05, A05).** Alice's normal request returns her 2 claims. The same request with `x' OR '1'='1` in the status filter returns all 3, including bob's 1,899.00 laptop ([lines 539–540](../learn/ch-01-meet-the-vulnerable-app.md), [evidence](../evidence/ch-01/01-05-sqli-attack.txt)). The owner check is still in the query; the `OR` makes it irrelevant ([line 544](../learn/ch-01-meet-the-vulnerable-app.md)).

**2. Someone else's claim (F06, A01).** Alice changes one number in the address and reads bob's claim. The endpoint checks that a valid token is present, then returns whichever claim the URL names, without comparing the owner with the caller ([lines 560–564](../learn/ch-01-meet-the-vulnerable-app.md), [evidence](../evidence/ch-01/01-05-idor-attack.txt)).

**3. A forged token (F02, A04).** The token-signing key, `changeme`, is in the source code. With it, Alice writes her own token and the app answers as carol, finance, with no password and no login ([lines 580–581](../learn/ch-01-meet-the-vulnerable-app.md), [evidence](../evidence/ch-01/01-05-forge-attack.txt)).

**4. The wrong key works too (F04, A10).** A token signed with `not-the-key` is accepted as bob, manager. The signature check fails, and the error branch decodes the token again without checking it: the check fails open. Fixing the key from attack 3 would not stop this one, and the reverse is also true, so both have to be fixed ([lines 596–600](../learn/ch-01-meet-the-vulnerable-app.md), [evidence](../evidence/ch-01/01-05-failopen.txt)).

**5. The app explains itself (F07, A02).** A single quote as the status filter returns a 500 with a 104-line Python traceback, naming `claims.py` line 57 and ending with the full SQL query, quote included ([lines 616–618](../learn/ch-01-meet-the-vulnerable-app.md), [evidence](../evidence/ch-01/01-05-debug.txt)). The cause is one setting, `debug=True`: nothing is wrong with the logic, it is configured for the wrong environment ([line 622](../learn/ch-01-meet-the-vulnerable-app.md)).

**6. A token that never expires (F03, A07).** Two logins three seconds apart return the same token, character for character. Its payload holds only the user id and role, with no expiry and no issue time ([lines 640–641](../learn/ch-01-meet-the-vulnerable-app.md), [evidence](../evidence/ch-01/01-05-noexp.txt)). A copied token works until the signing key changes, and changing the password does not help ([line 646](../learn/ch-01-meet-the-vulnerable-app.md)).

**7. Stealing and cracking the passwords (F05 + F01, A05 + A04).** The SQL injection from attack 1, as a `UNION`, returns every username with its MD5 hash through the normal claims API. Hashing 500,000 guesses takes about 0.3 seconds on a laptop, and all three passwords are found ([lines 663–664](../learn/ch-01-meet-the-vulnerable-app.md), [evidence](../evidence/ch-01/01-05-md5-leak.txt)). MD5 is fast and unsalted, so guessing is cheap; neither flaw alone gives the passwords up so easily ([line 669](../learn/ch-01-meet-the-vulnerable-app.md)).

**8. Approving your own expenses, with no trace (F08 + F09, A06 + A09).** No trick this time. Bob approves his own 1,899.00 claim, carol pays it, and each of them does only what their role allows. The server log has three lines for all of it, each with a method, a path and `200 OK`, and no user ([lines 689–692](../learn/ch-01-meet-the-vulnerable-app.md), [evidence](../evidence/ch-01/01-05-selfapprove.txt), [log](../evidence/ch-01/01-05-nolog.txt)). No line of code is wrong: the rule that an approver must not be the owner was never part of the design ([line 696](../learn/ch-01-meet-the-vulnerable-app.md)).

**9. Running code on the server (F02 + F10 + F06, A04 + A08 + A01).** The import endpoint reads uploaded files with Python's `pickle`. A forged finance token gets past the role check, the uploaded file runs a command, and a claim reads the result back: `uid=0(root) gid=0(root) groups=0(root)`. The command ran inside the API container, as root ([lines 715–716](../learn/ch-01-meet-the-vulnerable-app.md), [evidence](../evidence/ch-01/01-05-rce.txt)).

**10. A vulnerable library nobody uses (F11, A03).** `requests==2.31.0` is pinned in the requirements file and imported nowhere. pip-audit lists three advisories for it, each with a fixed release ([lines 737–738](../learn/ch-01-meet-the-vulnerable-app.md), [evidence](../evidence/ch-01/01-05-deps.txt)). When the flaw was planted it had two known CVEs; a third was published since. A pinned version does not stay safe; it only gets older ([line 746](../learn/ch-01-meet-the-vulnerable-app.md)). The output also printed each advisory twice, a quirk of the tool: read a scanner's output, do not just count it ([line 745](../learn/ch-01-meet-the-vulnerable-app.md)).

Three of the flaws, the IDOR, the self-approval and the missing audit log, are not expected to be caught by any scanner at all; they need tests and design rules ([line 787](../learn/ch-01-meet-the-vulnerable-app.md)).

## The pipeline that stayed green

Then the chapter adds the kind of first pipeline it describes as common: run the tests, build the image, and read a green check as "the app is fine" ([line 752](../learn/ch-01-meet-the-vulnerable-app.md)). The job's token can only read the repository, the tests run against a real PostgreSQL service, and the image is built only after the tests pass ([lines 756–764](../learn/ch-01-meet-the-vulnerable-app.md)).

Both jobs succeeded: `16 passed, 22 warnings` ([lines 770–771](../learn/ch-01-meet-the-vulnerable-app.md), [evidence](../evidence/ch-01/01-06-ci-run.txt)).

![GitHub Actions: 16 tests passed, 22 warnings](../evidence/ch-01/01-06-ci-green.png)

The warnings are where it gets interesting. One of the 22 is PyJWT's `InsecureKeyLengthWarning`: the signing key is 8 bytes long, below the recommended 32. That 8-byte key is `changeme`, the flaw behind attacks 3 and 9. The pipeline saw it, printed it, and passed anyway, because a warning does not fail a build ([line 775](../learn/ch-01-meet-the-vulnerable-app.md)). The tests behaved the same way: they check what the app is meant to do, never what an attacker would try.

The README badge for that workflow says **passing**, on an app with eleven known holes ([line 777](../learn/ch-01-meet-the-vulnerable-app.md)).

## Keeping the list honest

Chapter 1 ends by writing every flaw onto one page, [`VULNERABILITIES.md`](/VULNERABILITIES.md), with two rules ([lines 785–788](../learn/ch-01-meet-the-vulnerable-app.md)):

- **"Expected detection" is a hypothesis, not a result.** It becomes "detected by", with a link to the failing run, only when a gate actually catches the flaw, and a miss is recorded too.
- **Findings that were not planted are listed separately.** The attacks turned up three: the container runs as root, the database password sits in plain text in Git, and the pipeline's actions are pinned by tag rather than by commit. None of them is one of the eleven, and each has a planned chapter.

Of the four steps the series follows, break it, catch it, fix it, prove it, Chapter 1 completes only the first ([lines 797–800](../learn/ch-01-meet-the-vulnerable-app.md)). The vulnerable app stays in the repository from here on as a known-bad fixture ([ADR-0007](../adr/0007-vulnerable-app-as-known-bad-fixture.md)): each later gate has to catch what this chapter proved ([line 507](../learn/ch-01-meet-the-vulnerable-app.md)).

The full chapter, with every command, raw output and screenshot, is [on GitHub](../learn/ch-01-meet-the-vulnerable-app.md). Video walkthroughs of the attacks are on [YouTube](https://www.youtube.com/@luckylucci-dev).

The next article is Chapter 2: the first gates, for secrets and for the code itself, and a pipeline that proves on every run that its scanner still catches the planted flaws it is expected to catch.
