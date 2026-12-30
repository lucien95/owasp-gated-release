---
title: Seven of Eleven: What a Code Scanner Caught in a Deliberately Vulnerable App
title_alt: A Green Scan Proves Nothing Until the Scanner Is Seen Catching Something
canonical: docs/medium/05-secrets-and-code-gates.md
seo_title: Semgrep vs the OWASP Top 10: 7 of 11 Planted Flaws Caught
seo_description: Chapter 2 of a Kubernetes security lab: secret scanning on every push, Semgrep against eleven planted OWASP flaws (4, then 7), and a check it still sees them.
slug: seven-of-eleven-what-a-code-scanner-caught
topics: DevSecOps, Application Security, OWASP, GitHub Actions, Python
---
# Seven of Eleven: What a Code Scanner Caught in a Deliberately Vulnerable App

*Chapter 2 of a lab release path: a secret scan on every push, a code scanner measured against eleven planted flaws, and a pipeline that turns red if the scanner goes blind*

Chapter 1 of this series ended with a green pipeline on an expense-claims API with eleven known holes ([Chapter 2, line 12](../learn/ch-02-secrets-and-code-gates.md)). The first gates most teams add are a secret scanner and a code scanner, and Chapter 2 adds both. It also asks the question that tutorials tend to skip: of the eleven planted flaws, which does a code scanner actually catch, and which does it miss?

Everything below is a lab. The app is a deliberately vulnerable fixture with synthetic data, and every count comes from a recorded run in the repository.

## Secrets: one job, on every push

The pre-commit hook from Chapter 0 only protects commits made on a machine where it is installed. It does not see a teammate who never ran `pre-commit install`, an edit made in GitHub's web editor, or anyone who uses `--no-verify`. A CI job scans whatever reaches GitHub, from anyone ([line 34](../learn/ch-02-secrets-and-code-gates.md)).

The workflow is one job that runs on every push, whatever changed, because a secret can land in any file ([line 36](../learn/ch-02-secrets-and-code-gates.md), [`secrets.yml`](/.github/workflows/secrets.yml)). Its choices are small and deliberate ([lines 40–44](../learn/ch-02-secrets-and-code-gates.md)):

- **The same Gitleaks version as the hook**, so local and CI give the same answer.
- **A SHA-256 check on the download.** The job refuses to run the release unless its checksum matches the published one. A version tag can be moved; a checksum cannot.
- **No third-party action.** Gitleaks runs directly, so no outside JavaScript runs with the job's token.
- **The whole Git history.** By default only the latest commit is fetched, and a secret committed and later deleted still lives in older commits.
- **Redacted output**, because the log of a public repository is public too.

The first run scanned the full history and found no leaks ([line 46](../learn/ch-02-secrets-and-code-gates.md), [evidence](../evidence/ch-02/02-01-secrets-run.txt)).

**A design that was withdrawn.** The first version also had a file of planted fake secrets, a one-file exception, and a second job that had to find exactly three of them. It worked, and it was removed: four moving parts only to demonstrate a control, and a setup that was harder to explain ([line 48](../learn/ch-02-secrets-and-code-gates.md), [line 182](../learn/ch-02-secrets-and-code-gates.md)). The secret scan in the repository today is the single job above. The withdrawn design left one trace: its fake values remain in Git history, so [`.gitleaksignore`](/.gitleaksignore) accepts exactly those three findings by fingerprint. A fingerprint names one finding in one commit, so any new secret, even in a file with the same name, is still reported.

## The code scanner, with no tuning

Before writing any rule of its own, the chapter measures what an off-the-shelf scanner finds. That baseline is the honest answer to "does SAST catch the OWASP Top 10?" ([line 52](../learn/ch-02-secrets-and-code-gates.md)).

The scanner is Semgrep, pinned to one version, with two public rulesets downloaded by name at scan time and never copied into the repository, because Semgrep's maintained rules are licensed for use, not redistribution ([lines 58–59](../learn/ch-02-secrets-and-code-gates.md)). Usage metrics are off. Results go to GitHub's Security tab as SARIF, and only this one job has permission to upload them ([lines 60–64](../learn/ch-02-secrets-and-code-gates.md)).

The first scan returned **6 findings, covering 4 of the 11 planted flaws** ([line 66](../learn/ch-02-secrets-and-code-gates.md), [evidence](../evidence/ch-02/02-02-semgrep-baseline.txt)):

- **F01**, MD5 used for passwords, flagged by two rules on one line;
- **F02**, the hard-coded token-signing key;
- **F04**, a token decoded without verifying it;
- **F05**, the SQL injection, through a rule on SQLAlchemy's `text()`;
- and one finding that was not planted: the container runs as root, the weakness Chapter 1's ninth attack had already shown ([lines 68–74](../learn/ch-02-secrets-and-code-gates.md)).

Three details in that result matter ([lines 82–84](../learn/ch-02-secrets-and-code-gates.md)). F02 is flagged where the key is *used*, in `jwt.encode`, not where it is defined: the rule follows the value to where it matters. Gitleaks never flagged that key, `changeme`, and Semgrep did, because it understands that the value signs tokens. Second, the F05 rule is blunt: it fires on any use of `text()`, not on injection specifically, so a safe, parameterised query would trigger it too. And third, the scanner found something nobody planted, which counts in its favour.

## Why the other seven were missed

The seven misses fall into three groups, and the chapter treats that grouping as its main lesson ([lines 86–92](../learn/ch-02-secrets-and-code-gates.md)):

- **Logic flaws: F06, F08, F09.** Reading someone else's claim, approving your own expenses, and no audit log. No single line is wrong, so no code pattern can see them. They need tests and design rules.
- **The wrong tool: F11.** The vulnerable dependency. SAST reads your code, not your libraries. That is Chapter 3's job.
- **Code-shaped, but not covered: F03, F07, F10.** A token with no expiry, `debug=True`, and `pickle.loads` on uploaded data. A pattern can catch them; these two rulesets simply do not.

## Three rules for the misses a pattern can catch

A scanner's public rules are a starting point; knowing a codebase means writing the rules it is missing ([line 102](../learn/ch-02-secrets-and-code-gates.md)). The chapter adds three, in [`.semgrep/owasp-gated-release.yml`](/.semgrep/owasp-gated-release.yml) ([lines 106–110](../learn/ch-02-secrets-and-code-gates.md)):

- `pickle-loads-untrusted-data` for F10: any call to `pickle.loads` or `pickle.load`;
- `fastapi-debug-enabled` for F07: a FastAPI app created with `debug=True`;
- `jwt-encode-without-expiry` for F03: a dictionary is signed with `jwt.encode` and has no `"exp"` key.

Every rule was tested both ways before it was pushed: against the vulnerable app, where each fires on exactly its line, and against safe code (`debug=False`, a token with `exp`, `json.loads`), where each returned zero findings. A rule that also fires on correct code is noise that people learn to ignore ([lines 127–130](../learn/ch-02-secrets-and-code-gates.md)).

With the three rules, the scan returned **9 findings, covering 7 of the 11 planted flaws** ([line 132](../learn/ch-02-secrets-and-code-gates.md), [evidence](../evidence/ch-02/02-04-semgrep-own-rules.txt)).

## Proving on every run that the scanner still sees them

Rules change. Semgrep updates its public rulesets, and a rule can be edited by mistake. If an update quietly stopped catching the SQL injection, nothing in a normal pipeline would notice ([line 140](../learn/ch-02-secrets-and-code-gates.md)).

So the repository keeps a list of the seven planted flaws the scanner must find, as flaw, file and rule, in [`.semgrep/expected-findings.txt`](/.semgrep/expected-findings.txt) ([line 142](../learn/ch-02-secrets-and-code-gates.md)). A step in the scan job reads Semgrep's output and checks each line. It matches on file and rule, not line number, so editing nearby code does not break it. It writes a table of what was detected to the run summary and **fails the job if any expected flaw is missing**, naming it ([line 151](../learn/ch-02-secrets-and-code-gates.md)).

That changes what a green result means. The pipeline stays green not because the app is safe, which it is not, but because the gate is proven to see what is wrong with it. It turns red if the gate goes blind ([line 153](../learn/ch-02-secrets-and-code-gates.md)).

The check was tested both ways before it was pushed ([lines 155–158](../learn/ch-02-secrets-and-code-gates.md), [evidence](../evidence/ch-02/02-05-expected-findings-test.txt)):

- the nine results of the scan with the project's rules: exit 0, "All 7 expected flaws detected.";
- the same results without the pickle rule: exit 1, "The scanner no longer detects: F10".

In CI, the step passed and the run summary lists all seven flaws as detected ([line 160](../learn/ch-02-secrets-and-code-gates.md), [evidence](../evidence/ch-02/02-05-expected-findings-ci.txt)).

![app-ci run #4: the Expected detections table lists F01, F02, F03, F04, F05, F07 and F10, each detected](../evidence/ch-02/02-05-expected-detections.png)

That run was started by hand. The run triggered by the push was lost during a GitHub Actions incident on 7 December 2026, and the workflow's manual trigger ran the same jobs on the same commit, which is why the evidence shows `workflow_dispatch` ([line 164](../learn/ch-02-secrets-and-code-gates.md)).

## Where that leaves the eleven

After Chapter 2, **7 of the 11** planted flaws are detected by the code scanner, and the pipeline proves on every run that they still are. The other four need other tools: tests and design rules for F06, F08 and F09, and dependency scanning for F11 ([line 169](../learn/ch-02-secrets-and-code-gates.md)). Nothing is fixed yet; the hardened app comes in later chapters ([lines 170–171](../learn/ch-02-secrets-and-code-gates.md)).

The chapter also records what went wrong on the way ([lines 187–191](../learn/ch-02-secrets-and-code-gates.md)). The withdrawn secrets design is one item. Invalid YAML was caught by a local check before GitHub could refuse the whole workflow. A scan that looked like a miss was really a missing rule file, after a command chain stopped at a failed `git pull`; the chapter's lesson there is to read the error before reading the result.

The full chapter, with every command, raw output and screenshot, is [on GitHub](../learn/ch-02-secrets-and-code-gates.md). Video walkthroughs of the series are on [YouTube](https://www.youtube.com/@luckylucci-dev).

The next article is Chapter 3: dependencies, images and SBOM. It covers the two findings this chapter could not reach, the vulnerable library (F11) and the container running as root, by scanning the dependencies and the built image, and a bill of materials listing everything the image contains.
