# Chapter 2: Secrets and code gates

> **Status:** Done (tag `ch-02`)
> **Time:** about 4 hours · **Cost:** $0 · **You will need:** the repository at tag `ch-01`, a GitHub account

## Goal

By the end of this chapter, every push is scanned for leaked secrets, the application's code is scanned for security flaws with the results in GitHub's Security tab, and the pipeline **proves on every run** that the scanner still catches the planted OWASP flaws it is expected to catch.

## Why this matters

Chapter 1 ended with a green pipeline on an app with eleven known holes. The first gates most teams add are a secret scanner and a code scanner (SAST). This chapter adds both, and asks the honest question tutorials skip: **of the eleven planted flaws, which does a code scanner actually catch, and which does it miss?**

Maps to: OWASP Top 10:2025 (the code-level flaws F01–F05, F07, F10), and the CI/CD risk of secrets leaking into a repository (threat T01 in the [threat model](../threat-model.md)).

## Concepts first

- **Secret scanning** looks for things that should never be in Git: passwords, API keys, tokens. It reads text and Git history, not program logic.
- **SAST** (Static Application Security Testing) reads source code for dangerous patterns **without running it**. Chapter 1's attacks were a burglar trying the doors; SAST is an inspector reading the building plans. It can see a risky design in the plans; it cannot see that a door is left open at night.
- **Semgrep** is a SAST tool that matches **code structure**, not text. The pattern `pickle.loads(...)` means "a call to `pickle.loads` with any arguments": it matches the call however it is formatted, and ignores the same words in a comment. That is what a plain `grep` cannot do.
- **A rule** is a small YAML file: an id, a message (what is wrong, why, the fix), labels (OWASP category, CWE), and a pattern.
- **SARIF** is a standard file format for scanner results. GitHub reads it and shows each finding as an alert in the Security tab.
- **A known-bad sample.** [ADR-0007](../adr/0007-vulnerable-app-as-known-bad-fixture.md) treats the vulnerable app like the test button on a smoke alarm: the gate is only trustworthy if it is seen catching the flaws we know are there, on every run.

## Before you start

- Starting point: `git checkout ch-01`
- The Chapter 1 pipeline, `app-ci`, is green.

## Steps

### Step 1: Scan every push for secrets

Why: the pre-commit hook from Chapter 0 only protects commits made on a machine where it is installed. It does not see a teammate who never ran `pre-commit install`, an edit made in GitHub's web editor, or anyone who uses `--no-verify`. A CI job scans whatever reaches GitHub, from anyone.

The workflow is [`.github/workflows/secrets.yml`](../../.github/workflows/secrets.yml): one job, on every push, whatever changed (a secret can land in any file, so there is no `paths:` filter).

| Part | What it does | Why |
| --- | --- | --- |
| `GITLEAKS_VERSION: "8.30.1"` | The same version as the pre-commit hook | One version to maintain; local and CI give the same answer |
| `GITLEAKS_SHA256` + `sha256sum --check` | Downloads the official release and refuses to run it unless its checksum matches the published one | A version tag can be moved; a checksum cannot. The same idea as image signing in Chapter 5 |
| No third-party action | Gitleaks is run directly, not through `gitleaks-action` | No outside JavaScript running with the job's token; no license key needed if the repository ever moves to an organization |
| `fetch-depth: 0` | Fetches the whole Git history | By default only the latest commit is fetched. A secret committed and later deleted still lives in older commits |
| `gitleaks git . --redact` | Scans every commit; `--redact` hides secret values in the log | The log of a public repository is public too |

Evidence: [`02-01-secrets-run.txt`](../evidence/ch-02/02-01-secrets-run.txt): run 47736353372, the full history scanned, no leaks.

**The design that was removed.** A first version also had a file of planted fake secrets, a one-file exception, and a second "smoke-alarm" job that had to find exactly three. It worked, and it was withdrawn: it added four moving parts only to demonstrate a control, and made the setup harder to explain. Its fake values remain in Git history (commit `388355c`), so [`.gitleaksignore`](../../.gitleaksignore) lists exactly those three findings by fingerprint. A fingerprint names one finding in one commit, so any new secret, even in a file with the same name, is still reported. Lesson: do not add machinery just to show that a control works.

### Step 2: The first code scan, with no tuning

Why: before writing any rule of our own, measure what an off-the-shelf scanner finds on its own. That baseline is the honest answer to "does SAST catch the OWASP Top 10?"

A new `sast` job in [`.github/workflows/app-ci.yml`](../../.github/workflows/app-ci.yml):

| Part | What it does | Why |
| --- | --- | --- |
| `pip install semgrep==1.188.0` | A pinned Semgrep version | Reproducible results |
| `--config p/python --config p/owasp-top-ten` | Two public rulesets, downloaded by name at scan time | Never copied into this repository: Semgrep's maintained rules are licensed for use, not redistribution ([licensing](https://semgrep.dev/docs/licensing)). Anyone who copies this project gets the same rules the same way |
| `--metrics=off` | No usage data sent to Semgrep | Nothing leaves the runner except the rule download |
| `--sarif-output` / `--json-output` | SARIF for the Security tab, JSON for the summary table | One scan, two readers |
| "List what was found" | Writes a File / Line / Rule table to the run's Summary page | Readable without opening the logs |
| `permissions: security-events: write` on this job only | Lets this job, and only this job, upload to the Security tab | Least privilege per job: `test` and `build` still cannot write anything |
| `upload-sarif@v4`, `category: semgrep` | Uploads the SARIF file | Results appear as code-scanning alerts |

Result (app-ci run #2, [47738490746](https://github.com/lucien95/owasp-gated-release/actions/runs/47738490746)): **6 findings, 4 of the 11 planted flaws.**

| Rule that fired | Where | Planted flaw |
| --- | --- | --- |
| `md5-used-as-password`, `insecure-hash-algorithm-md5` | `security.py:13` | F01 (one flaw, two rules) |
| `jwt-python-hardcoded-secret` | `auth.py:31` | F02 |
| `unverified-jwt-decode` | `auth.py:42` | F04 |
| `avoid-sqlalchemy-text` | `claims.py:57` | F05 |
| `missing-user` | `Dockerfile:24` | none: the root container seen in Chapter 1, attack 9 |

Evidence: [`02-02-semgrep-baseline.txt`](../evidence/ch-02/02-02-semgrep-baseline.txt), [summary screenshot](../evidence/ch-02/02-02-semgrep-baseline.png), [Security tab](../evidence/ch-02/02-02-code-scanning-alerts.png).

![Semgrep's first scan: 6 results, including MD5, the hard-coded JWT secret, unverified JWT decode and SQLAlchemy text](../evidence/ch-02/02-02-semgrep-baseline.png)

How to read it:

- **F02 is flagged where the key is used** (`auth.py:31`, `jwt.encode(..., SECRET_KEY, ...)`), not where it is defined (line 18). The rule follows the value to where it matters. Gitleaks never flagged `changeme`; Semgrep does, because it understands that the value signs tokens.
- **The F05 rule is blunt.** `avoid-sqlalchemy-text` fires on any use of `text()`, not on injection specifically. A safe, parameterised `text()` query would trigger it too. This matters when the hardened app is scanned.
- **The scanner found something that was not planted** (the root container). A fair point in its favour.

The seven misses fall into three groups, and that grouping is the lesson of this chapter:

| Missed | Why |
| --- | --- |
| F06 IDOR, F08 self-approval, F09 no audit log | **Logic flaws.** No single line is wrong, so no code pattern can see them. They need tests and design rules |
| F11 vulnerable dependency | **Wrong tool.** SAST reads your code, not your libraries. That is Chapter 3 |
| F03 no expiry, F07 `debug=True`, F10 `pickle.loads` | **Code-shaped, but not covered by these two rulesets.** A pattern can catch them: Step 4 |

### Step 3: Results in the Security tab

Done by the upload in Step 2. Each finding is an alert under **Security and quality → Code scanning**, with the rule, the file and line, and a severity (Error or Warning). Alerts stay open until the code changes, so the list is a running record, not a one-off log.

![GitHub code scanning: six open alerts detected by Semgrep](../evidence/ch-02/02-02-code-scanning-alerts.png)

### Step 4: Write rules for the misses a pattern can catch

Why: a scanner's public rules are a starting point. Knowing a codebase means writing the rules it is missing.

Three rules in [`.semgrep/owasp-gated-release.yml`](../../.semgrep/owasp-gated-release.yml), added to the scan with `--config .semgrep/`:

| Rule | Catches | Pattern, in plain words |
| --- | --- | --- |
| `pickle-loads-untrusted-data` | F10, `imports.py:35` | Any call to `pickle.loads(...)` or `pickle.load(...)` |
| `fastapi-debug-enabled` | F07, `main.py:9` | `FastAPI(..., debug=True, ...)`: a FastAPI app created with `debug=True` anywhere among its arguments |
| `jwt-encode-without-expiry` | F03, `auth.py:31` | A dictionary is assigned to a variable, that variable is signed with `jwt.encode`, and the dictionary has no `"exp"` key |

The F03 rule is the only one with logic. It combines three conditions:

```yaml
patterns:
  - pattern-inside: |        # the code AROUND the match must contain this ...
      $CLAIMS = {...}
      ...
  - pattern: jwt.encode($CLAIMS, ...)   # ... the match itself ...
  - pattern-not-inside: |    # ... but NOT when the dictionary has an "exp" key
      $CLAIMS = {..., "exp": $EXP, ...}
      ...
```

`$CLAIMS` is a metavariable: whatever variable name is used, it must be the same one in all three places. `...` means "anything here".

Every rule was tested both ways before it was pushed:

- against the vulnerable app: each fires on exactly its line;
- against safe code (`debug=False`, a token with `exp`, `json.loads`): **zero** findings. A rule that also fires on correct code is noise that people learn to ignore.

Result (app-ci run #3, [47752151806](https://github.com/lucien95/owasp-gated-release/actions/runs/47752151806)): **9 findings, 7 of the 11 planted flaws.**

Evidence: [`02-04-semgrep-own-rules.txt`](../evidence/ch-02/02-04-semgrep-own-rules.txt), [summary screenshot](../evidence/ch-02/02-04-semgrep-own-rules.png).

![Semgrep with the project's own rules: 9 results, including jwt-encode-without-expiry, pickle-loads-untrusted-data and fastapi-debug-enabled](../evidence/ch-02/02-04-semgrep-own-rules.png)

### Step 5: Prove on every run that the scanner still catches them

Why: rules change. Semgrep updates its public rulesets, and a rule can be edited by mistake. If an update quietly stopped catching the SQL injection, nothing in a normal pipeline would notice. This step is ADR-0007's smoke-alarm test.

[`.semgrep/expected-findings.txt`](../../.semgrep/expected-findings.txt) lists the seven planted flaws the scanner must find, as flaw, file and rule:

```text
F01  app/security.py  md5-used-as-password
F05  app/claims.py    avoid-sqlalchemy-text
F10  app/imports.py   pickle-loads-untrusted-data
...
```

A new step in the `sast` job, "Check every expected flaw was detected", reads Semgrep's JSON output and checks each line. It matches on file and rule, not line number, so editing nearby code does not break it. It writes a Flaw / File / Rule / Detected table to the run summary, and **fails the job if any expected flaw is missing**, naming it.

So the pipeline stays green for a good reason: not because the app is safe (it is not), but because the gate is proven to see what is wrong with it. It turns red if the gate goes blind.

Tested locally before pushing, by running the step's own code on two result files ([`02-05-expected-findings-test.txt`](../evidence/ch-02/02-05-expected-findings-test.txt)):

- the nine results of run #3 → exit 0, "All 7 expected flaws detected."
- the same results without the pickle rule → exit 1, "The scanner no longer detects: F10"

In CI (app-ci run #4, [47913351200](https://github.com/lucien95/owasp-gated-release/actions/runs/47913351200)): the step "Check every expected flaw was detected (ADR-0007)" passed, and the run's summary lists all seven flaws as detected. Evidence: [`02-05-expected-findings-ci.txt`](../evidence/ch-02/02-05-expected-findings-ci.txt).

![app-ci run #4: the Expected detections table lists F01, F02, F03, F04, F05, F07 and F10, each detected](../evidence/ch-02/02-05-expected-detections.png)

That run was started by hand. The run triggered by the push was lost during a GitHub Actions incident on 7 December 2026: it never started, and GitHub's status page reported Actions problems at the time. The **Run workflow** button (`workflow_dispatch`, added in Chapter 1) ran the same jobs on the same commit, which is why the evidence shows `event: workflow_dispatch`.

## Break it, catch it, fix it, prove it

1. **Break it:** done in Chapter 1 (11 flaws, 10 attacks).
2. **Catch it:** **7 of 11** flaws are now detected by the code scanner, and the pipeline proves on every run that they still are. The other 4 need other tools: tests and design rules for F06, F08 and F09; dependency scanning (Chapter 3) for F11.
3. **Fix it:** not yet. The hardened app comes in later chapters.
4. **Prove it:** not yet. The hardened app must scan clean of these findings, and every Chapter 1 attack must fail against it.

## Decisions and tradeoffs

| Decision | Chosen | Rejected | Why | ADR |
| --- | --- | --- | --- | --- |
| Code scanner | Semgrep Community Edition | Opengrep (a fully open fork); a paid scanner | Free, widely used and asked about in job descriptions; the engine is open source (LGPL 2.1) | — |
| Public rules | Referenced by name, downloaded at scan time | Copied into the repository | Semgrep's maintained rules are licensed for use, not redistribution | — |
| Installing Gitleaks in CI | Official release, pinned to the hook's version, verified by SHA-256 | The `gitleaks-action`; a Docker image by tag | No third-party JavaScript holding the token; a checksum cannot be moved the way a tag can | — |
| Where secret scanning runs | A third workflow, `secrets`, on every push | Inside `app-ci` | `app-ci` only runs when app code changes; a secret can land in any file. A refinement of ADR-0004 | [0004](../adr/0004-separate-application-and-platform-pipelines.md) |
| Upload permission | `security-events: write` on the `sast` job only | On the whole workflow | Least privilege per job | — |
| Demonstrating the secret scanner | Kept simple: one job; the hook blocking a fake secret locally is the demo | A fake-secrets fixture, a one-file exception and a "smoke-alarm" job | The extra parts only demonstrated a control, and made the setup harder to explain | — |
| Proving the code scanner | An expected-findings list checked on every run | Trusting the scanner once | Rules change; a scanner that silently stops catching a flaw should turn the pipeline red | [0007](../adr/0007-vulnerable-app-as-known-bad-fixture.md) |

## What broke

1. **The first secret-scanning design was too complicated.** A fake-secrets file, a one-file exception, a second job counting exactly three findings, and a planned test branch. It worked, and it was withdrawn: four moving parts to demonstrate one control. Its fake values stay in Git history and are accepted by fingerprint in `.gitleaksignore`.
2. **Invalid YAML caught before pushing.** `run: "$RUNNER_TEMP/gitleaks" git . --redact` starts a quoted string and then continues after the closing quote. A local YAML check caught it; GitHub would have refused the whole workflow.
3. **The rule registry was unreachable from the build workspace**, so the baseline scan was run in CI instead, and local rule tests needed `--disable-version-check`.
4. **A "silent" scan that was really a missing file.** A command chain stopped at a failed `git pull` before the rule file was written, so the scan found nothing and looked like a miss. Lesson: read the error before reading the result.
5. **A GitHub Actions incident.** After the Step 5 push, the `secrets` run sat queued for over an hour and the `app-ci` run was never created. Both were started by hand once GitHub recovered.

## Checkpoint

- [x] Every push scans the full Git history for secrets ([`secrets.yml`](../../.github/workflows/secrets.yml))
- [x] Semgrep scans the app on every relevant change, with results in the Security tab
- [x] Baseline recorded honestly: 4 of 11 flaws with public rules only
- [x] Three project rules, each tested against the app and against safe code: 7 of 11
- [x] The `sast` job fails if any of the 7 is no longer detected; tested both ways locally and passing in CI
- [x] [`VULNERABILITIES.md`](../../VULNERABILITIES.md) shows which gate detects which flaw, with links to the runs

## Check your understanding

1. The pre-commit hook already blocks secrets. Name two ways a secret can still reach GitHub, and say which control catches each.
2. Why does the secrets job fetch the whole Git history (`fetch-depth: 0`)? What would it miss without it?
3. Semgrep found F05 with a rule that fires on any use of `text()`. Why is that a problem when the hardened app is scanned, and what would you do about it?
4. Why can no code-pattern rule find F08 (self-approval)? What kind of check can?
5. The `sast` job is green on an app with seven detected flaws. Explain why that green result is a good sign, not a bad one.

## Clean up

Nothing to clean up: this chapter changes only workflows and rules in the repository. Findings stay open in the Security tab until the code changes; that is intended.

## Next

Chapter 3: Dependencies, images and SBOM. The two findings this chapter could not reach: the vulnerable library (F11) and the container running as root, found by scanning the dependencies and the built image, and a bill of materials listing everything the image contains.
