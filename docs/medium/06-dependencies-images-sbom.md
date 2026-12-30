---
title: 246 Vulnerabilities in the Image. Three Were Planted.
title_alt: Scan What Ships, Not Just What You Wrote
canonical: docs/medium/06-dependencies-images-sbom.md
seo_title: Trivy Image Scanning: 246 Findings, 3 Planted, and an SBOM
seo_description: Chapter 3 of a Kubernetes security lab: Trivy on dependencies, the image and its Dockerfile, an SBOM, and why the gate checks planted findings, not "any HIGH".
slug: 246-vulnerabilities-in-the-image-three-were-planted
topics: DevSecOps, Supply Chain Security, Docker, Cybersecurity, Open Source
---
# 246 Vulnerabilities in the Image. Three Were Planted.

*Chapter 3 of a lab release path: scanning the dependencies, the built container image and its Dockerfile, listing everything inside it, and deciding what should fail the build*

Chapter 2's code scanner reads the code you wrote. Most of what ships is code you did not write: libraries from PyPI and the operating system inside the base image ([Chapter 3, line 12](../learn/ch-03-dependencies-images-sbom.md)). Two findings from Chapter 1 were out of its reach: **F11**, a library pinned in the requirements file, never imported, with published vulnerabilities; and the container running as **root**. Chapter 3 goes after both, and shows how much else arrives with them.

Everything below is a lab: a deliberately vulnerable API, scanned in GitHub Actions, with every number taken from a recorded run.

## Four scans, one tool

The chapter uses Trivy for all four jobs ([lines 18–23](../learn/ch-03-dependencies-images-sbom.md)):

- **Dependency scanning (SCA)** checks the versions in the requirements file against public vulnerability databases. It does not read the code; it reads the list of ingredients.
- **Image scanning** looks at every package inside the built image, the operating system's and Python's.
- **Misconfiguration scanning** reads the Dockerfile for risky settings, such as running as root.
- **An SBOM**, a Software Bill of Materials, lists every package and version in the image in a standard format, CycloneDX. When the next big vulnerability is announced, it answers "are we affected?" in seconds instead of days.

One tool to learn, explain and update was the reason for choosing it over three separate ones ([line 130](../learn/ch-03-dependencies-images-sbom.md)).

## Installing the scanner as if it could be attacked

A scanner runs inside your pipeline, with your code and your token, so it is part of your supply chain too ([line 34](../learn/ch-03-dependencies-images-sbom.md)). For Trivy that is not theory. In March 2026, a malicious Trivy release was published with stolen credentials, and 76 of the 77 version tags of the official GitHub Action were moved to point at code that stole pipeline credentials ([line 36](../learn/ch-03-dependencies-images-sbom.md), [advisory GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)).

So the pipeline installs Trivy with three rules ([lines 42–44](../learn/ch-03-dependencies-images-sbom.md)):

- **No GitHub Action.** The official release binary is downloaded directly. The attack moved the action's tags; with no action, there is no tag to move.
- **A checksum check.** The job refuses to run the download unless its SHA-256 matches the one published with the release.
- **A cooldown.** The chosen version had been public for a month; the newest was six days old. A checksum proves you got the published file, not that the release is safe. The bad release was live for about three hours, and waiting a few weeks gives everyone else time to catch one.

## The first scan: found versus planted

The first run reported everything and blocked nothing ([line 77](../learn/ch-03-dependencies-images-sbom.md), [evidence](../evidence/ch-03/03-01-trivy-baseline.txt)).

![Trivy summary: 3 requests vulnerabilities, 246 in the built image, and 2 Dockerfile misconfigurations](../evidence/ch-03/03-01-trivy-baseline-1.png)

Here is what it **found** ([lines 81–88](../learn/ch-03-dependencies-images-sbom.md)):

- **Dependencies:** 3 vulnerabilities in `requests 2.31.0`: CVE-2024-35195, CVE-2024-47081 and CVE-2026-25645.
- **Dockerfile:** 2 misconfigurations, `DS-0002` (the image user should not be root, HIGH) and `DS-0026` (no HEALTHCHECK, LOW).
- **Built image:** **246** known vulnerabilities, 237 of them in the operating-system packages of the Debian base image and 9 in Python packages.
- **SBOM:** 111 components.

And here is what was **planted**:

- **F11** is the `requests` pin. Its three vulnerabilities show up in the dependency scan, and again among the image's 9 Python findings; the other 6 come with the base image's own tools ([line 87](../learn/ch-03-dependencies-images-sbom.md)). The third CVE was published after the flaw was planted: a pinned version does not stay safe, it only gets older ([line 83](../learn/ch-03-dependencies-images-sbom.md)).
- **The root container** is `DS-0002`. It is not one of the eleven planted flaws; Chapter 1 recorded it as a finding that was not planted, and Chapter 2's scanner flagged it too.
- **None** of the 237 operating-system vulnerabilities was planted ([line 86](../learn/ch-03-dependencies-images-sbom.md)).

The chapter puts its lesson in one sentence: the image has 246 known vulnerabilities, and three of them were planted. 237 arrived with one line, `FROM python:3.12-slim`. Only 51 have a fix available; for the other 195, there is nothing anyone can install today ([line 90](../learn/ch-03-dependencies-images-sbom.md)).

## What should fail the build

A pipeline that failed on "any HIGH vulnerability" would be red forever on this image, and a pipeline that is always red teaches people to ignore red ([line 92](../learn/ch-03-dependencies-images-sbom.md), [ADR-0007](../adr/0007-vulnerable-app-as-known-bad-fixture.md)). So the scans report everything, and what to do about the base image is left as a decision for the hardened app, where a smaller base image means fewer packages and so fewer vulnerabilities.

What does fail the build is narrower: a missing **expected** finding ([line 133](../learn/ch-03-dependencies-images-sbom.md)). It is the same idea as Chapter 2's check. Vulnerability databases and scanner rules change, and if Trivy stopped reporting F11, nothing would notice ([line 98](../learn/ch-03-dependencies-images-sbom.md)).

The list of what Trivy must report is in [`.trivy/expected-findings.txt`](/.trivy/expected-findings.txt), lines 6–8: two of the `requests` CVEs for F11, and `DS-0002` for the root container ([lines 100–106](../learn/ch-03-dependencies-images-sbom.md)). A step in the build job fails if any of them is missing, and names it. The roughly 240 base-image vulnerabilities are reported but not checked, because none was planted ([line 108](../learn/ch-03-dependencies-images-sbom.md)).

The check was tested both ways on local result files before it was pushed ([lines 110–113](../learn/ch-03-dependencies-images-sbom.md)):

- the real result of the first scan: exit 0, "All 3 expected findings reported.";
- the same result without the root finding: exit 1, "Trivy no longer reports: ROOT DS-0002".

In CI, all three expected findings were reported and the job passed ([line 115](../learn/ch-03-dependencies-images-sbom.md)).

## Where the reports live

The four reports, including the SBOM, are kept as an artifact of each run, downloadable from the run's page, and the job writes a summary of all four to the run's Summary page ([line 73](../learn/ch-03-dependencies-images-sbom.md)). The SBOM is not committed to Git: it describes one build and changes whenever the image does ([line 135](../learn/ch-03-dependencies-images-sbom.md)). GitHub's Dependabot alerts are left off for now, to keep one source of truth for dependency findings ([line 134](../learn/ch-03-dependencies-images-sbom.md)).

## What broke

The chapter records four things that went wrong ([lines 139–142](../learn/ch-03-dependencies-images-sbom.md)):

1. **The first scan was mostly noise, by design.** 246 image findings, three planted. That is the base image, not a bug in the setup, and it changed what the gate checks.
2. **A deprecation warning.** The artifact-upload action's old major version runs on a Node.js release GitHub's runners are retiring; the current major version removed the warning.
3. **A cosmetic gap.** This Trivy version leaves one of its two ID fields empty, which printed `DS-0002 ()` in the summary. The empty field is no longer shown.
4. **The vulnerability database was unreachable from the build workspace**, so the first real scan ran in CI. The summary code and the check were tested locally on sample reports first.

## Where that leaves the eleven

After Chapter 3, **8 of the 11** planted flaws are detected: Chapter 2's seven plus F11, and the root container too. The pipeline re-proves both chapters' findings on every run. F06, F08 and F09 remain: logic and design flaws that no scanner reads ([line 122](../learn/ch-03-dependencies-images-sbom.md)). Nothing is fixed yet, including the base-image decision ([line 123](../learn/ch-03-dependencies-images-sbom.md)).

The full chapter, with every command, raw output and screenshot, is [on GitHub](../learn/ch-03-dependencies-images-sbom.md). Video walkthroughs of the series are on [YouTube](https://www.youtube.com/@luckylucci-dev).

The next article is Chapter 4: harden the cluster. The root container is now detected in the pipeline; next, the cluster itself refuses to run it.
