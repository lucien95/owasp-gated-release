# Build log

One entry per working session, newest first. What we set out to do, what happened, including what broke, and what comes next.

## 2026-12-07: Session 8, Chapter 3 (dependencies, images, SBOM)

**Goal:** Catch what code scanning cannot reach (F11 and the root container) and list everything inside the image.

**Done**
- Trivy 0.76.2 in the `build` job: dependency scan, image scan, Dockerfile scan and a CycloneDX SBOM, with a summary on the run page and the reports kept as an artifact
- Baseline: F11's three CVEs and the root user (`DS-0002`) reported; 246 vulnerabilities in the image, 237 from the Debian base image, none planted; SBOM of 111 components
- `.trivy/expected-findings.txt` and a check that fails the build if an expected finding is no longer reported, tested both ways and passing in CI (run #6)
- `VULNERABILITIES.md`: 8 of 11 planted flaws detected

**Decisions**
- One tool (Trivy) for four jobs
- Trivy installed from its release binary, checksum-verified, no GitHub Action, and pinned to a month-old release: Trivy's own releases and action tags were hijacked in March 2026
- The build fails only on a missing expected finding, not on base-image vulnerabilities
- Dependabot alerts stay off for now

**What broke**
- `upload-artifact@v4` triggered a Node.js 20 deprecation warning; `v7` fixed it
- Trivy left one ID field empty, printing `DS-0002 ()`; the display was fixed
- The vulnerability database is unreachable from the build workspace, so the first scan ran in CI

**Next:** tag `ch-03`; then the outstanding content work before the first publication (Chapter 1 mock interview, Chapter 2 and 3 recordings, OWASP fact check, channel decision).

## 2026-12-06 to 2026-12-07: Session 7, Chapter 2 Steps 1 to 5

**Goal:** Add secret scanning and code scanning, and find out honestly which of the 11 planted flaws a code scanner catches.

**Done**
- Step 1: `secrets` workflow: Gitleaks 8.30.1 (same as the pre-commit hook), installed from the official release and checked against its SHA-256, scanning the full Git history on every push
- Step 2: `sast` job in `app-ci`: Semgrep 1.188.0 with two public rulesets, results to the Security tab. Baseline: 6 findings, 4 of 11 planted flaws (F01, F02, F04, F05), plus the root container, which was not planted
- Step 4: three project rules (F03 no expiry, F07 debug mode, F10 pickle), each tested against the app and against safe code. Result: 9 findings, 7 of 11
- Step 5: `.semgrep/expected-findings.txt` and a check that fails the job if any expected flaw is no longer detected (ADR-0007), tested both ways before pushing

**Decisions**
- Semgrep Community Edition; public rules are referenced by name and downloaded at scan time, never copied into the repository (their licence allows use, not redistribution)
- Gitleaks without the third-party action; checksum-verified release instead of an image tag
- `security-events: write` only on the job that uploads results
- A third workflow, `secrets`, for repository-wide scanning (a refinement of ADR-0004: a secret can land in any file, so it must not sit behind `app-ci`'s `paths:` filter)

**What broke**
- The first secrets design (a fake-secrets fixture, a one-file exception, a second "smoke-alarm" job and a planned test branch) worked but was withdrawn as too complicated for what it showed. Its fake values stay in history, accepted by fingerprint in `.gitleaksignore`
- A YAML check caught `run: "$RUNNER_TEMP/gitleaks" git ...` before it reached GitHub: a quoted string followed by more text is invalid YAML
- The Semgrep rule registry is unreachable from the build workspace, so the baseline was run in CI; local rule tests needed `--disable-version-check`
- A command chain stopped at a failed `git pull`, so a rule file was never written and its "silent" scan looked like a miss. Checking the error before reading the result caught it

**Next:** close Chapter 2 (decisions table, checkpoint, check-your-understanding, the recorded moments), then Chapter 3: dependencies, images, SBOM.

## 2026-12-04 to 2026-12-06: Session 6, Chapter 1 closed (Steps 6 and 7)

**Goal:** Finish Chapter 1: a pipeline that stays green, the vulnerabilities matrix, and the chapter page.

**Done**
- Step 6: `app-ci` on GitHub Actions (tests against a PostgreSQL 18 service, then the image build). Green on the first run: 16 passed, 22 warnings, in 68 seconds. The README carries its badge
- Step 7: `VULNERABILITIES.md`: eleven flaws, file and line, attack, evidence, expected detection, planned fix; plus three findings that were not planted (root container, plain-text database password, actions pinned by tag)
- Chapter page closed: decisions and tradeoffs, checkpoint, what broke, check-your-understanding questions, clean-up, next chapter; 73 local links checked
- Series intro and attack-1 opener recorded (kept outside Git)

**Decisions**
- The workflow's token is limited to `contents: read` from the start; SHA pinning of actions is deferred to Chapter 8, where the risk is demonstrated
- "Expected detection" in `VULNERABILITIES.md` is a hypothesis; it becomes "Detected by" only with a failing run as evidence

**What broke**
- Among the 22 CI warnings was PyJWT's `InsecureKeyLengthWarning` for the 8-byte `changeme` key: the pipeline saw F02 and passed anyway, because warnings do not fail builds
- The test count is not in the GitHub API's step results; the screenshot of the log is the evidence for "16 passed"
- Two ADR links in the new decisions table guessed the file names; a link check caught both before commit
- Two voice takes were recorded with the microphone muted (no sound at all); a level check before building caught it

**Next:** private mock interview on the Chapter 1 attacks, then the annotated `ch-01` tag; then Chapter 2.

## 2026-12-03: Session 5, Chapter 1 Step 5 complete (attacks 2 to 10)

**Goal:** Attack the planted flaws one at a time against the app in the cluster, with evidence for each.

**Done**
- Attack 2, IDOR (F06): alice reads bob's claim by changing one number in the URL
- Attack 3, forged token (F02): a token signed with the hard-coded key `changeme` makes alice carol, finance
- Attack 4, failing open (F04): a token signed with a wrong key is still accepted, as bob, manager
- Attack 5, debug mode (F07): one quote returns a 104-line traceback that names `claims.py` line 57 and prints the full SQL query
- Attack 6, no expiry (F03): two logins three seconds apart return the same token; its payload holds only `sub` and `role`
- Attack 7, a chain (F05 + F01): a `UNION` injection pulls every username and MD5 hash through the claims API; 500,000 guesses in 0.3 s recover all three passwords
- Attack 8 (F08 + F09): Bob approves his own 1899.00 claim and Carol pays it; the server log shows three lines with no user, all from 127.0.0.1
- Attack 9, a chain (F02 + F10 + F06): a forged finance token uploads a pickle; the server runs `id` and claim 4 reads `uid=0(root)`
- Attack 10 (F11): `requests 2.31.0` is never imported but ships; pip-audit lists three CVEs, one published since the flaw was planted
- All 11 planted flaws are now attacked, each with raw output, a screenshot and a narrated clip

**Decisions**
- F01 is demonstrated as a chain with F05, not with direct database access: an attacker gets the hashes the way a real one would
- The cracking wordlist is deliberately small and follows one stated pattern (name followed by a number), not a leaked-password list
- F10's command writes its output into a claim, because the import endpoint returns only a count; the demo runs `id` and nothing destructive
- Attacks that change data (F08, F10) reseed the database before and after with `python -m app.seed`
- F11 uses pip-audit (one job, no new concepts); container-image scanning with Trivy stays in Chapter 3

**What broke**
- The first planned F01 demo assumed database access; the chain is both more realistic and needs no `kubectl exec`
- Writing the Attack 5 page section from Python failed on the evidence itself: the `'''` in the leaked SQL closed the script's own string. The same bug class as the attack, in the tooling
- Lessons in reading tracebacks: the f-string is on line 56, but Python reports line 57, where the query runs
- pip-audit printed every advisory twice, with both the PyPI and OSV sources and without dependency resolution: a tool quirk, shown and explained rather than hidden
- One voice take was recorded with the mic still muted from the silent take and had to be redone; one OBS stop hotkey failed (recordings now started and stopped with the buttons)

**Next:** Step 6, a basic pipeline that stays green with all eleven flaws in place; Step 7, `VULNERABILITIES.md`; then the `ch-01` tag.

## 2026-12-01 to 2026-12-03: Session 4, Chapter 1 Steps 4a to 5 (first attack)

**Goal:** Package the vulnerable app, run it in the cluster, record the code tour, and start attacking.

**Done**
- Step 4a: container image (`claims-api:vulnerable`, 318 MB); planted A03 (`requests==2.31.0`, published CVEs); the container runs as `root` and reaches the database by name
- Step 4b: the image and its own PostgreSQL running in `kind` (namespace `claims-vulnerable`); the API and the database landed on different nodes and talk through the `db` Service
- Code tour recorded (kept outside Git): every planted flaw explained in its file, in order
- Step 5, attack 1: SQL injection confirmed against PostgreSQL in the cluster (2 claims become 3, including another user's)

**Decisions**
- Wildcard CORS stays out of scope as a planted flaw (recorded on the Chapter 1 page)
- Manifests are applied by hand with `kubectl` until Argo CD arrives in Chapter 6, as ADR-0004 anticipates
- Attack clips are recorded silently and narrated afterwards

**What broke**
- Port 8080 was held by an unrelated Java process; the container was published on 8088 instead
- A command pasted twice reported "container name already in use"; the first run had already worked
- `pip show ... | head -2` printed a `BrokenPipeError`; replaced with `grep`
- The Step 4b port-forward was still running two days later and blocked a new one; `lsof -P -i :8088` showed it, and it was reused

**Not yet verified:** reproduction from a clean clone (scheduled before v1.0)

**Next:** the remaining ten attacks, then a pipeline that stays green anyway, then `VULNERABILITIES.md`.

## 2026-11-17 to 2026-11-18: Session 3, Chapter 1 Steps 1 to 3c

**Goal:** Build the vulnerable expense-claims API one slice at a time, planting each flaw on purpose.

**Done**
- Step 1: FastAPI skeleton with `/health` and its first test
- Step 2: PostgreSQL 18 in Docker Compose (bound to `127.0.0.1` only), `users` and `claims` tables, seed data; planted A04 (unsalted MD5 passwords)
- Step 3a: login and `/auth/me` with JWTs; planted A04 (hard-coded signing key), A07 (no token expiry), A10 (token check fails open)
- Step 3b: submit, list and view claims; planted A05 (SQL injection), A01 (any user reads any claim), A02 (debug mode leaks stack traces)
- Step 3c: approve, pay and import; planted A06 (a manager approves his own claim), A08 (`pickle.loads` on uploads: code execution), A09 (no audit record of approvals or payments)
- 16 tests pass against the real database, none of them hostile: every flaw ships green

**Decisions**
- [ADR-0006](adr/0006-vulnerable-and-hardened-as-side-by-side-folders.md): vulnerable and hardened apps live side by side in `apps/`
- [ADR-0007](adr/0007-vulnerable-app-as-known-bad-fixture.md): the vulnerable app is a known-bad fixture with inverted expectations
- Step 3 split into 3a, 3b and 3c so each flaw is understood before it is attacked
- A wildcard CORS policy was dropped as a planted flaw: with bearer tokens it is a scanner finding with almost no attack behind it (reasoning on the Chapter 1 page)

**What broke**
- Commands run from the repository root instead of `apps/vulnerable` (twice: `pip`, then `docker compose`)
- `ModuleNotFoundError: No module named 'app'` with plain `pytest`; fixed with `pytest.ini`. Lesson: verify with exactly the command you document
- Gitleaks flagged a saved login response holding a real, non-expiring token; the signature was redacted instead of bypassing the hook
- `uvicorn` could not bind port 8000 because the previous server was still running old code; found with `lsof -P -i :8000`

**What was found**
- The threat model v0.1 lists no business-logic threats, so it missed the self-approval flaw (A06). Recorded on the Chapter 1 page; an app-logic section is due in a later revision.

**Next:** the container image (A03) and running it in kind, then a recorded code tour, then attack every flaw by hand on camera.

## 2026-10-22: Session 2, Chapter 0 built

**Goal:** Protect the repository, create the local cluster, and write the threat model.

**Done**
- Installed the Gitleaks hook and scanned every already-published file: passed
- Recorded tool versions: Docker 28.5.1, kind v0.33.0, kubectl v1.37.1
- Created a three-node kind cluster (Kubernetes v1.37.0); all nodes `Ready`
- Added `make up`, `make down`, `make status`; proved the cluster rebuilds from the repository alone
- Wrote the threat model v0.1: 8 assets, 7 actors, 7 trust boundaries, 21 threats

**Decisions**
- [ADR-0004](adr/0004-separate-application-and-platform-pipelines.md): separate application and platform pipelines; Argo CD is the only thing that applies changes
- [ADR-0005](adr/0005-expense-claims-api-as-the-workload.md): the workload is an expense-claims API
- [ADR-0002](adr/0002-documentation-as-code-in-the-repo.md) accepted: documentation stays as Markdown in this repository

**What broke**
- The commit command was missing its closing quote, and the shell waited at `dquote>`
- The first commit was pushed without the secret scan; fixed and verified in Chapter 0, Step 1
- `make up` printed `No kind clusters found.` into the evidence; the Makefile now discards it

**Not yet verified:** reproduction from a clean clone (scheduled before v1.0)

**Next:** Chapter 1. Build the vulnerable expense-claims API and attack it by hand.

## 2026-10-22: Session 1, project set up

**Goal:** Decide the flagship and create the repository with its documentation system.

**Decisions**
- One flagship combining OWASP gates and a signed release gate ([ADR-0001](adr/0001-one-flagship-release-gate-and-owasp-pipeline.md))
- Documentation and evidence live in this repository ([ADR-0002](adr/0002-documentation-as-code-in-the-repo.md))
- A local kind cluster, not a managed cloud cluster ([ADR-0003](adr/0003-local-kind-cluster-not-managed-cloud.md))
- Repository name `owasp-gated-release`, public from the first commit

**Built**
- README, license, `.gitignore`, Gitleaks pre-commit hook (v8.30.1)
- Documentation standard, chapter template, ADR template, evidence conventions

**Evidence:** none yet. No code has run.

**What broke**
- The commit command was missing its closing quote, so the shell waited at `dquote>` and absorbed the next commands into the message. Fixed with `Ctrl + C` and one command per line.
- `pre-commit install` was skipped, so the first commit was pushed **without** the Gitleaks scan. Nothing secret was in it, but the protection was not in place. Chapter 0, Step 1 installs the hook and scans every existing file.

**Next:** Chapter 0, starting with Step 1 (install the hook and scan what is already published). Then install the tools, create the kind cluster, capture the first evidence, and draft the threat model.
