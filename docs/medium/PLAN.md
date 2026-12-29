# Medium series plan

Thirteen articles on the maintainer's own Medium profile, [medium.com/@tanyilucien](https://medium.com/@tanyilucien). Nothing is published from this repository: the maintainer imports each built page, sets the canonical link and schedules it by hand.

## How each article is made

1. The canonical source is the GitHub page: the chapter page in `docs/learn/` for articles 3–13, `docs/architecture/README.md` for article 1 and `docs/evidence/release/fresh-cluster-summary.md` for article 2. Articles 1 and 2 get a draft in `docs/medium/` because no single page tells their story; the chapter articles are built straight from `docs/learn/`.
2. Build the paste-ready page with `make medium CH=<page>`. It writes `build/medium/<page>.html` (git-ignored) and prints what may not survive the paste.
3. Open the page in a browser, select all, copy, and paste into a new Medium story.
4. In the story settings, set the canonical link to the GitHub URL on the page's first line.
5. Images are pinned to the `main` commit at build time, so any new image must be merged first, or the build fails. Rebuild after merging.

Rules for every article (from CLAUDE.md):
- It is a lab. Label simulated attacks, synthetic traffic and lab results as such.
- Numbers come from `docs/evidence/` only.
- Alert timing is always worded "within about two minutes (91–131 s over three drills)".

## Cadence

**Weekly, on Tuesdays,** starting the first Tuesday after the pipeline is merged.

**Every date below is PROPOSED.** None is scheduled on Medium.

The videos are in the git-ignored `media/` folder, and none is published yet. Each article names the final edit that matches it.

## The articles

### 1. The whole release path in one picture — PROPOSED 2027-01-05

- **Draft:** [`01-overview.md`](01-overview.md). Canonical: `docs/architecture/README.md`.
- **Hook:** How one commit becomes a running pod in a deliberately vulnerable lab, and the four places where it can be stopped.
- **Evidence:**
  - `docs/architecture/img/architecture.svg` (Lucid; Medium gets `architecture@2x.png`). The trust-boundary and monitoring diagrams belong to articles 7 (Ch 4) and 13 (Ch 10), to be drawn in Lucid later.
  - `docs/evidence/ch-04/04-03`, `04-05`, `04-06`, `04-09`
  - `ch-06/06-03`, `ch-07/07-02`, `07-04`
  - `ch-09/09-01`, `09-02`, `09-03`
  - `ch-10/10-02`, `10-03`, `10-05`
  - ADR-0009, ADR-0012, ADR-0013
- **YouTube:** none. The series trailer `ch-01/01-00-intro` could link here.

### 2. Kubernetes said ready. It wasn't. — PROPOSED 2027-01-12

- **Draft:** not yet written. Canonical: `docs/evidence/release/fresh-cluster-summary.md`.
- **Hook:** Seven rebuilds from `make down` on the maintainer's laptop, and five times "ready" did not mean what the next step assumed. The five failures:
  - the Kyverno webhook was not serving yet;
  - a Deployment was not created yet;
  - `kubectl wait --for=create` with two names failed at once;
  - the vulnerable Postgres was not listening yet;
  - the hardened readiness probe passed on the Unix socket before TCP was up.
- **Evidence:**
  - `docs/evidence/release/fresh-cluster-run-1-failed.txt` … `-5-failed.txt`
  - `fresh-cluster-run-6.txt`, `fresh-cluster-run-7.txt`
  - `fresh-cluster-summary.md` (causes, the isolated `--for=create` tests, the PR #14 verification)
- **YouTube:** none.

### 3. Setup and threat model — PROPOSED 2027-01-19

- **Page:** `docs/learn/ch-00-setup-and-threat-model.md`
- **Hook:** A protected repository, a three-node Kubernetes cluster on a laptop for $0, and a written list of the attacks this project will stop.
- **Evidence:** `docs/evidence/ch-00/` (Gitleaks on all files, tool versions, `kind create`, nodes, `make up`/`status`/`down`).
- **YouTube:** only a raw clip, `ch-00/00-03-kind-create-cluster` (needs a trim); no edited episode.

### 4. Meet the vulnerable app — PROPOSED 2027-01-26

- **Page:** `docs/learn/ch-01-meet-the-vulnerable-app.md`
- **Hook:** Eleven planted flaws across all ten OWASP Top 10:2025 categories, broken by hand, and a basic pipeline still gives the app a green tick.
- **Evidence:** `docs/evidence/ch-01/` (54 files, one set per step and attack), `VULNERABILITIES.md`.
- **YouTube:** `ch-01/01-tour` (code tour) and `01-00-intro` (trailer), plus one short per attack, each with a Short: `01-05-sqli`, `-idor`, `-forge`, `-failopen`, `-debug`, `-noexp`, `-md5`, `-selfapprove`, `-rce`, `-deps`.

### 5. Secrets and code gates — PROPOSED 2027-02-02

- **Page:** `docs/learn/ch-02-secrets-and-code-gates.md`
- **Hook:** A scanner that passes is not enough; the pipeline proves on every run that it still catches the planted flaws it should catch.
- **Evidence:** `docs/evidence/ch-02/` (secrets run, Semgrep baseline and own rules, expected detections in CI and test).
- **YouTube:** `ch-02/02-01-precommit`, `ch-02/02-02-semgrep` (and Shorts).

### 6. Dependencies, images and SBOM — PROPOSED 2027-02-09

- **Page:** `docs/learn/ch-03-dependencies-images-sbom.md`
- **Hook:** A dependency that is never imported still ships. Scan what is actually inside the image, and list it.
- **Evidence:** `docs/evidence/ch-03/` (Trivy baseline, expected findings).
- **YouTube:** `ch-03/03-01-trivy` (and Short).

### 7. Harden the cluster — PROPOSED 2027-02-16

- **Page:** `docs/learn/ch-04-harden-the-cluster.md`
- **Hook:** The cluster itself refuses root, privileged and unbounded pods. And it fails open, silently, when the policy engine is scaled to zero.
- **Evidence:** `docs/evidence/ch-04/`, in particular:
  - admission tests
  - fail closed during restart
  - the exception before and after
  - fail open when scaled to zero
- **YouTube:** `ch-04/04-01-cluster-says-no`, `ch-04/04-02-bouncer` (and Shorts).

### 8. Fix it — PROPOSED 2027-02-23

- **Page:** `docs/learn/ch-05-fix-it.md`
- **Hook:** Every Chapter 1 attack becomes a test that fails against the hardened app and still succeeds against the vulnerable one.
- **Evidence:** `docs/evidence/ch-05/` (attack tests on both apps, hardened deploy, live attack replay).
- **YouTube:** `ch-05/05-01-fix-it` (and Short).

### 9. Sign and prove — PROPOSED 2027-03-02

- **Page:** `docs/learn/ch-06-sign-and-prove.md`
- **Hook:** No private key anywhere. Same pod, two images: signed is allowed, unsigned from the same repository is denied.
- **Evidence:** `docs/evidence/ch-06/` (CI sign and verify, signed deploy, allowed vs denied).
- **YouTube:** `ch-06/06-01-signed-vs-unsigned` (and Short).

### 10. The release decision and GitOps — PROPOSED 2027-03-09

- **Page:** `docs/learn/ch-07-release-decision-and-gitops.md`
- **Hook:** A release is a one-line pull request, and even a cluster admin cannot change the app by hand.
- **Evidence:** `docs/evidence/ch-07/` (Argo CD install, the handover and refused bypass, change through Git, release PR).
- **YouTube:** `ch-07/07-01-refused-vs-git` (and Short).

### 11. Test the running app (DAST) — PROPOSED 2027-03-16

- **Page:** `docs/learn/ch-08-test-the-running-app.md`
- **Hook:** The first ZAP scan came back green on an app with a known SQL injection. The gate now has to find it.
- **Evidence:** `docs/evidence/ch-08/`:
  - first scan missed
  - full policy findings
  - gate fails before fix
  - CI false positive
  - gate passes after fix
- **YouTube:** `ch-08/08-01-green-scan` (and Short).

### 12. Attack the pipeline — PROPOSED 2027-03-23

- **Page:** `docs/learn/ch-09-attack-the-pipeline.md`
- **Hook:** Two attacks on my own pipeline: one failed, one got a SQL-injectable image signed. Then the gap was closed and the attack replayed.
- **Evidence:** `docs/evidence/ch-09/`:
  - signed on a branch, denied
  - direct push signed and admitted
  - direct push rejected by the ruleset
  - zizmor before and after
  - a flaky check blocks the merge
- **YouTube:** `ch-09/09-01-signed-and-admitted` (and Short).

### 13. Observe and operate — PROPOSED 2027-03-30

- **Page:** `docs/learn/ch-10-observe-and-operate.md`
- **Hook:** The cluster tells you when its own security layer stops working: alerts fired within about two minutes (91–131 s over three drills).
- **Evidence:** `docs/evidence/ch-10/` (install and baseline, two drills, the re-run, the Grafana screenshot).
- **YouTube:** `ch-10/10-01-kyverno-dark-alert` (and Short).

## Not decided here

- Whether the articles go into a Medium publication or stay on the profile only. This plan assumes the profile only.
- Whether each article embeds its video once published. That needs the YouTube link first.
