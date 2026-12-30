# Medium series plan

Thirteen articles on the maintainer's own Medium profile, [medium.com/@tanyilucien](https://medium.com/@tanyilucien). Nothing is published from this repository: the maintainer imports each built page, sets the canonical link and schedules it by hand.

## How each article is made

1. Every article has a draft in `docs/medium/` (`NN-<name>.md`), and the canonical link is that draft's own GitHub page. The draft is written from a source page: the chapter page in `docs/learn/` for articles 3–13, `docs/architecture/README.md` for article 1 and `docs/evidence/release/fresh-cluster-summary.md` for article 2. Its front matter holds the title options, SEO title and description, story link and topics. A draft must be merged to `main` before its build passes, because the canonical page has to exist.
2. Build the paste-ready page with `make medium CH=<page>`. It writes `build/medium/<page>.html` (git-ignored) and prints what may not survive the paste.
3. Open the page in a browser, select all, copy, and paste into a new Medium story.
4. In the story settings, set the canonical link to the GitHub URL under the subtitle, and (More settings → Advanced Settings) the custom story link and the SEO title and description that `make medium` prints.
5. Images are pinned to the `main` commit at build time, so any new image must be merged first, or the build fails. Rebuild after merging.

Rules for every article (from CLAUDE.md):
- It is a lab. Label simulated attacks, synthetic traffic and lab results as such.
- Numbers come from `docs/evidence/` only.
- Alert timing is always worded "within about two minutes (91–131 s over three drills)".

## Cadence

**Daily at 09:00 ET** (America/New_York), from 2026-12-30.

Status of each article:
- **PUBLISHED**: live on Medium, with its link.
- **SCHEDULED**: only after the maintainer has confirmed the schedule in Medium.
- **PLANNED**: everything else.

The videos are in the git-ignored `media/` folder, and none is published yet. Each article names the final edit that matches it. Drafts link the channel, https://www.youtube.com/@luckylucci-dev.

## The articles

### 1. Signing Proves Where an Image Came From, Not That It's Safe — PUBLISHED 2026-12-29

- **Live:** https://medium.com/p/7788fde8cba4

- **Draft:** [`01-overview.md`](01-overview.md). Source: `docs/architecture/README.md`. Canonical: the draft. (The live story was published with the architecture README as its canonical link.)
- **Hook:** How one commit becomes a running pod in a deliberately vulnerable lab, and the four places where it can be stopped.
- **Evidence:**
  - `docs/architecture/img/architecture.svg` (Lucid; Medium gets `architecture@2x.png`). The trust-boundary and monitoring diagrams belong to articles 7 (Ch 4) and 13 (Ch 10), to be drawn in Lucid later.
  - `docs/evidence/ch-04/04-03`, `04-05`, `04-06`, `04-09`
  - `ch-06/06-03`, `ch-07/07-02`, `07-04`
  - `ch-09/09-01`, `09-02`, `09-03`
  - `ch-10/10-02`, `10-03`, `10-05`
  - ADR-0009, ADR-0012, ADR-0013
- **YouTube:** none. The series trailer `ch-01/01-00-intro` could link here.

### 2. Kubernetes said ready. It wasn't. — SCHEDULED 2026-12-30 09:00 ET

- **Draft:** [`02-ready-is-not-ready.md`](02-ready-is-not-ready.md). Source: `docs/evidence/release/fresh-cluster-summary.md`. Canonical: the draft.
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

### 3. Setup and threat model (ch-00) — SCHEDULED 2026-12-31 09:00 ET

- **Draft:** [`03-setup-and-threat-model.md`](03-setup-and-threat-model.md). Source: `docs/learn/ch-00-setup-and-threat-model.md`. Canonical: the draft.
- **Hook:** A protected repository, a three-node Kubernetes cluster on a laptop for $0, and a written list of the attacks this project will stop.
- **Evidence:** `docs/evidence/ch-00/` (Gitleaks on all files, tool versions, `kind create`, nodes, `make up`/`status`/`down`).
- **YouTube:** only a raw clip, `ch-00/00-03-kind-create-cluster` (needs a trim); no edited episode.

### 4. Meet the vulnerable app (ch-01) — SCHEDULED 2027-01-01 09:00 ET

- **Draft:** [`04-meet-the-vulnerable-app.md`](04-meet-the-vulnerable-app.md). Source: `docs/learn/ch-01-meet-the-vulnerable-app.md`. Canonical: the draft.
- **Hook:** Eleven planted flaws across all ten OWASP Top 10:2025 categories, broken by hand, and a basic pipeline still gives the app a green tick.
- **Evidence:** `docs/evidence/ch-01/` (54 files, one set per step and attack), `VULNERABILITIES.md`.
- **YouTube:** `ch-01/01-tour` (code tour) and `01-00-intro` (trailer), plus one short per attack, each with a Short: `01-05-sqli`, `-idor`, `-forge`, `-failopen`, `-debug`, `-noexp`, `-md5`, `-selfapprove`, `-rce`, `-deps`.

### 5. Secrets and code gates (ch-02) — SCHEDULED 2027-01-02 09:00 ET

- **Draft:** [`05-secrets-and-code-gates.md`](05-secrets-and-code-gates.md). Source: `docs/learn/ch-02-secrets-and-code-gates.md`. Canonical: the draft.
- **Hook:** A scanner that passes is not enough; the pipeline proves on every run that it still catches the planted flaws it should catch.
- **Evidence:** `docs/evidence/ch-02/` (secrets run, Semgrep baseline and own rules, expected detections in CI and test).
- **YouTube:** `ch-02/02-01-precommit`, `ch-02/02-02-semgrep` (and Shorts).

### 6. Dependencies, images and SBOM (ch-03) — SCHEDULED 2027-01-03 09:00 ET

- **Draft:** [`06-dependencies-images-sbom.md`](06-dependencies-images-sbom.md). Source: `docs/learn/ch-03-dependencies-images-sbom.md`. Canonical: the draft.
- **Hook:** A dependency that is never imported still ships. Scan what is actually inside the image, and list it.
- **Evidence:** `docs/evidence/ch-03/` (Trivy baseline, expected findings).
- **YouTube:** `ch-03/03-01-trivy` (and Short).

### 7. Harden the cluster (ch-04) — SCHEDULED 2027-01-04 09:00 ET

- **Draft:** [`07-harden-the-cluster.md`](07-harden-the-cluster.md). Source: `docs/learn/ch-04-harden-the-cluster.md`. Canonical: the draft.
- **Hook:** The cluster itself refuses root, privileged and unbounded pods. And it fails open, silently, when the policy engine is scaled to zero.
- **Evidence:** `docs/evidence/ch-04/`, in particular:
  - admission tests
  - fail closed during restart
  - the exception before and after
  - fail open when scaled to zero
- **YouTube:** `ch-04/04-01-cluster-says-no`, `ch-04/04-02-bouncer` (and Shorts).

### 8. Fix it (ch-05) — SCHEDULED 2027-01-05 09:00 ET

- **Draft:** [`08-fix-it.md`](08-fix-it.md). Source: `docs/learn/ch-05-fix-it.md`. Canonical: the draft.
- **Hook:** Every Chapter 1 attack becomes a test that fails against the hardened app and still succeeds against the vulnerable one.
- **Evidence:** `docs/evidence/ch-05/` (attack tests on both apps, hardened deploy, live attack replay).
- **YouTube:** `ch-05/05-01-fix-it` (and Short).

### 9. Sign and prove (ch-06) — SCHEDULED 2027-01-06 09:00 ET

- **Draft:** [`09-sign-and-prove.md`](09-sign-and-prove.md). Source: `docs/learn/ch-06-sign-and-prove.md`. Canonical: the draft.
- **Hook:** No private key anywhere. Same pod, two images: signed is allowed, unsigned from the same repository is denied.
- **Evidence:** `docs/evidence/ch-06/` (CI sign and verify, signed deploy, allowed vs denied).
- **YouTube:** `ch-06/06-01-signed-vs-unsigned` (and Short).

### 10. The release decision and GitOps (ch-07) — SCHEDULED 2027-01-07 09:00 ET

- **Draft:** [`10-release-decision-and-gitops.md`](10-release-decision-and-gitops.md). Source: `docs/learn/ch-07-release-decision-and-gitops.md`. Canonical: the draft.
- **Hook:** A release is a one-line pull request, and even a cluster admin cannot change the app by hand.
- **Evidence:** `docs/evidence/ch-07/` (Argo CD install, the handover and refused bypass, change through Git, release PR).
- **YouTube:** `ch-07/07-01-refused-vs-git` (and Short).

### 11. Test the running app (DAST) (ch-08) — SCHEDULED 2027-01-08 09:00 ET

- **Draft:** [`11-test-the-running-app.md`](11-test-the-running-app.md). Source: `docs/learn/ch-08-test-the-running-app.md`. Canonical: the draft.
- **Hook:** The first ZAP scan came back green on an app with a known SQL injection. The gate now has to find it.
- **Evidence:** `docs/evidence/ch-08/`:
  - first scan missed
  - full policy findings
  - gate fails before fix
  - CI false positive
  - gate passes after fix
- **YouTube:** `ch-08/08-01-green-scan` (and Short).

### 12. Attack the pipeline (ch-09) — SCHEDULED 2027-01-09 09:00 ET

- **Draft:** [`12-attack-the-pipeline.md`](12-attack-the-pipeline.md). Source: `docs/learn/ch-09-attack-the-pipeline.md`. Canonical: the draft.
- **Hook:** Two attacks on my own pipeline: one failed, one got a SQL-injectable image signed. Then the gap was closed and the attack replayed.
- **Evidence:** `docs/evidence/ch-09/`:
  - signed on a branch, denied
  - direct push signed and admitted
  - direct push rejected by the ruleset
  - zizmor before and after
  - a flaky check blocks the merge
- **YouTube:** `ch-09/09-01-signed-and-admitted` (and Short).

### 13. Observe and operate (ch-10) — SCHEDULED 2027-01-10 09:00 ET

- **Draft:** [`13-observe-and-operate.md`](13-observe-and-operate.md). Source: `docs/learn/ch-10-observe-and-operate.md`. Canonical: the draft.
- **Hook:** The cluster tells you when its own security layer stops working: alerts fired within about two minutes (91–131 s over three drills).
- **Evidence:** `docs/evidence/ch-10/` (install and baseline, two drills, the re-run, the Grafana screenshot).
- **YouTube:** `ch-10/10-01-kyverno-dark-alert` (and Short).

## Not decided here

- Whether the articles go into a Medium publication or stay on the profile only. This plan assumes the profile only.
- Whether each article embeds its video once published. That needs the YouTube link first.
