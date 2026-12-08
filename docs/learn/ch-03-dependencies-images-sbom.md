# Chapter 3: Dependencies, images and SBOM

> **Status:** Done (tag `ch-03`)
> **Time:** about 3 hours · **Cost:** $0 · **You will need:** the repository at tag `ch-02`, a GitHub account

## Goal

By the end of this chapter, the pipeline scans the app's dependencies, the built container image and its Dockerfile, produces a list of everything inside the image (an SBOM), and proves on every run that the planted supply-chain findings are still caught.

## Why this matters

Chapter 2's code scanner reads the code you wrote. Most of what ships is code you did not write: libraries from PyPI and the operating system inside the base image. Two Chapter 1 findings were out of its reach: **F11**, an unused library with published vulnerabilities, and the container running as **root**. This chapter goes after both, and shows how much else arrives with them.

Maps to: OWASP Top 10:2025 **A03 Software Supply Chain Failures** (F11), and A02 Security Misconfiguration (the root container).

## Concepts first

- **SCA** (Software Composition Analysis) checks the versions of the libraries you depend on against public vulnerability databases. It does not read your code; it reads your list of ingredients.
- **A container image** is layers: a **base image** (here `python:3.12-slim`, a small Debian Linux with Python), then your dependencies, then your code. You choose the base image with one line, `FROM`, and inherit everything in it.
- **Image scanning** looks inside the built image at every package: the operating system's and Python's.
- **Misconfiguration scanning** reads the Dockerfile for risky settings, such as running as `root`.
- **An SBOM** (Software Bill of Materials) is the ingredients list of the image: every package and version, in a standard format (CycloneDX). When the next big vulnerability is announced, an SBOM answers "are we affected?" in seconds instead of days.
- **Trivy** is one open-source tool that does all four.

## Before you start

- Starting point: `git checkout ch-02`
- `app-ci` is green, and the `build` job builds `claims-api:vulnerable`.

## Steps

### Step 1: Install the scanner carefully

Why: a scanner runs inside your pipeline, with your code and your token. It is part of your supply chain too.

That is not theory. In March 2026, Trivy itself was attacked: a malicious release, `v0.69.4`, was published with stolen credentials, and 76 of the 77 version tags of the official `trivy-action` were moved to point at code that stole pipeline credentials ([advisory GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23), CVE-2026-33634). Anyone whose workflow said `uses: aquasecurity/trivy-action@<tag>` during those hours ran the attacker's code.

So Trivy is installed in the `build` job of [`app-ci.yml`](../../.github/workflows/app-ci.yml) the same way as Gitleaks in Chapter 2, plus one more rule:

| Part | What it does | Why |
| --- | --- | --- |
| No `trivy-action` | The official release binary is downloaded directly | The attack moved the action's tags. No action, no tag to move |
| `TRIVY_SHA256` + `sha256sum --check` | Refuses to run the download unless its checksum matches the one published with the release | Proves the file is the one that was published |
| `TRIVY_VERSION: "0.76.2"` | A release that had been public for a month when it was chosen; the newest (`0.77.0`) was six days old | A checksum cannot tell you whether a release is malicious. The bad Trivy release was live for about three hours; waiting a few weeks gives everyone else time to catch a bad one |

### Step 2: Scan the dependencies

Why: F11 lives in `requirements.txt`, not in the code.

```bash
trivy fs apps/vulnerable --scanners vuln --format json --output deps.json
```

`fs` scans a folder; `--scanners vuln` looks only for known vulnerabilities in the packages it finds (here, the pinned lines of `requirements.txt`).

### Step 3: Scan the built image and its Dockerfile

Why: the image is what actually runs. It contains far more than your requirements file lists.

```bash
trivy image claims-api:vulnerable --scanners vuln --format json --output image.json
trivy config apps/vulnerable --format json --output config.json
```

`image` scans every package inside the built image; `config` reads the Dockerfile for misconfigurations.

### Step 4: Generate the SBOM

```bash
trivy image claims-api:vulnerable --format cyclonedx --output sbom.cdx.json
```

The four reports are kept as an **artifact** of each run (`chapter-3-scan-reports`), downloadable from the run's page. The job writes a summary of all four to the run's Summary page.

### Result: the first scan

Report only, nothing blocking (app-ci run #5, [47929372181](https://github.com/lucien95/owasp-gated-release/actions/runs/47929372181)). Evidence: [`03-01-trivy-baseline.txt`](../evidence/ch-03/03-01-trivy-baseline.txt).

![Trivy summary: 3 requests vulnerabilities, 246 in the built image, and 2 Dockerfile misconfigurations](../evidence/ch-03/03-01-trivy-baseline-1.png)

| Finding | Count | Planted? |
| --- | --- | --- |
| `requests 2.31.0`: CVE-2024-35195, CVE-2024-47081, CVE-2026-25645 | 3 | **F11, detected.** The third was published after the flaw was planted: a pinned version only gets older |
| Dockerfile `DS-0002`: image user should not be root | 1 (HIGH) | **The root container, detected** |
| Dockerfile `DS-0026`: no HEALTHCHECK defined | 1 (LOW) | No |
| Built image: OS packages of the Debian base image | **237** | **None** |
| Built image: Python packages | 9 | 3 are `requests`; the rest come with the base image's own tools |
| SBOM | 111 components | — |

**The lesson of this chapter is in that table.** The image has **246** known vulnerabilities, and three of them were planted. 237 arrived with one line, `FROM python:3.12-slim`. Only 51 have a fix available; for the other 195, there is nothing anyone can install today.

A pipeline that failed on "any HIGH vulnerability" would therefore be red forever, and a pipeline that is always red teaches people to ignore red ([ADR-0007](../adr/0007-vulnerable-app-as-known-bad-fixture.md)). The scans report everything; what to do about the base image is a decision for the hardened app (a smaller base image means fewer packages, which means fewer vulnerabilities).

![Trivy summary, continued: Dockerfile misconfigurations and the SBOM with 111 components](../evidence/ch-03/03-01-trivy-baseline-2.png)

### Step 5: Prove on every run that the planted findings are still caught

Why: the same smoke-alarm test as Chapter 2. Vulnerability databases and scanner rules change; if Trivy stopped reporting F11, nothing would notice.

[`.trivy/expected-findings.txt`](../../.trivy/expected-findings.txt) lists what Trivy must report:

```text
F11   deps    CVE-2024-35195
F11   deps    CVE-2024-47081
ROOT  config  DS-0002
```

A step in the `build` job, "Check every expected finding was reported", fails the job if any of them is missing, and names it. The ~240 base-image vulnerabilities are reported but not checked: none was planted.

Tested locally before pushing, by running the step's own code on two result files:

- the real result of run #5 → exit 0, "All 3 expected findings reported."
- the same result without the root finding → exit 1, "Trivy no longer reports: ROOT DS-0002"

In CI (app-ci run #6, [47962555786](https://github.com/lucien95/owasp-gated-release/actions/runs/47962555786)): all three expected findings reported, and the job passed.

![app-ci run #6: the Expected findings table lists CVE-2024-35195, CVE-2024-47081 and DS-0002, each reported](../evidence/ch-03/03-05-expected-findings.png)

## Break it, catch it, fix it, prove it

1. **Break it:** done in Chapter 1.
2. **Catch it:** **8 of 11** planted flaws are now detected (Chapter 2's seven plus F11), and the root container too. The pipeline re-proves both chapters' findings on every run. F06, F08 and F09 remain: logic and design flaws no scanner reads.
3. **Fix it:** not yet. The hardened app comes in a later chapter, including the base-image decision.
4. **Prove it:** not yet.

## Decisions and tradeoffs

| Decision | Chosen | Rejected | Why |
| --- | --- | --- | --- |
| Tool | Trivy, for dependencies, image, Dockerfile and SBOM | pip-audit + Grype + Syft | One tool to learn, explain and update |
| How Trivy is installed | Release binary, checksum-verified, no GitHub Action | `trivy-action` by tag | The March 2026 attack moved the action's tags; no action, no tag to move |
| Which Trivy version | `0.76.2`, a month old when chosen | The newest, `0.77.0` (six days old) | A checksum proves you got the published file, not that the release is safe; a cooldown gives time for a bad release to be caught |
| What fails the build | Only a missing **expected** finding | Any HIGH or CRITICAL vulnerability | 237 of 246 image findings come from the base image and none was planted; a build that is always red teaches people to ignore red ([ADR-0007](../adr/0007-vulnerable-app-as-known-bad-fixture.md)) |
| GitHub Dependabot alerts | Off for now | On | One source of truth for dependency findings; one click to turn on later |
| Where the SBOM lives | An artifact of each run | Committed to Git | It describes one build; it changes whenever the image does |

## What broke

1. **The first scan was mostly noise, by design.** 246 findings, three planted. That is the base image, not a bug in the setup, and it changed what the gate checks.
2. **A deprecation warning.** `upload-artifact@v4` runs on Node.js 20, which GitHub's runners are retiring. The current major version, `v7`, removed the warning.
3. **A cosmetic gap.** This Trivy version leaves one of its two ID fields empty, which printed `DS-0002 ()` in the summary. The empty field is no longer shown.
4. **The vulnerability database is unreachable from the build workspace**, so, as with Semgrep, the first real scan ran in CI. The summary code and the check were tested locally on sample reports before pushing.

## Checkpoint

- [x] Trivy installed from its official release, pinned and checksum-verified, without a GitHub Action
- [x] Dependencies, image and Dockerfile scanned on every relevant change, with a summary on the run page
- [x] F11 (`requests 2.31.0`, three CVEs) and the root container reported
- [x] SBOM generated and kept with each run
- [x] The `build` job fails if an expected finding is no longer reported; tested both ways locally and passing in CI
- [x] [`VULNERABILITIES.md`](../../VULNERABILITIES.md) updated

## Check your understanding

1. Chapter 2's scanner could not find F11. Why not, and what does SCA read that SAST does not?
2. The image has 246 known vulnerabilities and you planted 3. Where do the others come from, and why would failing the build on "any HIGH" be a bad gate?
3. Trivy was itself compromised in March 2026. Name the two protections in this pipeline, and what each one does and does not protect against.
4. A new critical vulnerability is announced in a library you might use. How does an SBOM help you answer "are we affected?"
5. CVE-2026-25645 did not exist when F11 was planted. What does that say about pinning a dependency and never revisiting it?

## Clean up

Nothing to clean up. Run artifacts (the reports and the SBOM) expire automatically after GitHub's retention period; the summary tables and the evidence files in this repository remain.

## Next

Chapter 4: Harden the cluster. The root container is now detected in the pipeline; next, the cluster itself refuses to run it.
