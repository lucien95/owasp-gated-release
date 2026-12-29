---
title: Signing Proves Where an Image Came From, Not That It's Safe
canonical: docs/architecture/README.md
---
# Signing Proves Where an Image Came From, Not That It's Safe

*A lab release path from pull request to Kubernetes pod: four places it can stop a bad image, and the test it failed first*

This series is about one small system: an expense-claims API with eleven planted vulnerabilities ([VULNERABILITIES.md](/VULNERABILITIES.md)), a hardened copy of the same API, and a release path that is supposed to refuse the first and ship the second. Everything runs on a local kind cluster on a laptop, at no cost. It is an independent lab: no production users, no real traffic, and the attacks are simulated.

Before the chapters go into detail, here is the whole thing in one picture. The four sections below each explain one part of it, and each claim links to the file in the repository that shows it happening.

![The release path on GitHub (top) and the runtime in a kind cluster on the laptop (bottom). Amber marks the security controls and the signed-digest path.](../architecture/img/architecture.svg)

*Drawn in Lucidchart from the repository's architecture docs.*

## 1. Who and what is involved

*In the picture: the whole of it. The top panel is GitHub, the bottom panel is the cluster.*

A maintainer changes code through pull requests. GitHub Actions builds, scans and signs images and pushes them to GHCR; the signature is stored in GHCR next to the image, and the signing is recorded in Sigstore's public Rekor transparency log. Inside the cluster, Argo CD deploys from Git, Kyverno decides what may run, and Prometheus, Alertmanager and Grafana watch Kyverno itself. A simulated attacker sends HTTP requests to both apps.

## 2. From a commit to a running pod

*In the picture: the top panel, left to right along the first row, back along the second, then the amber "signed digest" line down to Argo CD, Kyverno and claims-hardened.*

**Nothing reaches `main` without a pull request.** A ruleset requires the checks `gates`, `secrets` and `zizmor`, and a direct push is refused with `GH013` ([evidence 09-03](../evidence/ch-09/09-03-direct-push-rejected-by-ruleset.txt)).

**The image is signed only after every gate,** keylessly, with the identity of one workflow on one branch: `hardened-ci.yml` on `main` ([ADR-0009](../adr/0009-keyless-signing-and-image-verification.md)).

**The release decision is a one-line pull request** that pins the new image digest ([evidence 07-04](../evidence/ch-07/07-04-release-pr-one-line.png)). Merging it is the decision; Argo CD then applies it from Git.

**The cluster checks the signature again at admission.** The same pod spec is allowed with the signed image and denied with an unsigned one from the same repository ([evidence 06-03](../evidence/ch-06/06-03-signed-allowed-unsigned-denied.txt)). An image signed by the same workflow, but on another branch, is denied too ([evidence 09-01](../evidence/ch-09/09-01-signed-on-a-branch-denied.txt)).

That last check exists because of a failure. Before the ruleset, one direct push to `main` produced a SQL-injectable image that the pipeline signed while the gates were red, and that the cluster would have admitted (checked with a server dry run, [evidence 09-02](../evidence/ch-09/09-02-direct-push-signed-and-admitted.txt)). Signing proves where an image came from, not that it is safe.

## 3. Where each control sits

*In the picture: the amber boxes (required checks, build and scan, keyless signing), Kyverno admission, and the "scoped exception" arrow to claims-vulnerable. The laptop's own check is not drawn.*

**On the laptop,** Gitleaks runs before every commit.

**On GitHub,** the ruleset and the gates decide what may merge, and signing happens only after them.

**At the cluster API,** Kyverno refuses pods that run as root or privileged, or that declare no resource requests and memory limit ([evidence 04-03](../evidence/ch-04/04-03-admission-tests.txt), [04-06](../evidence/ch-04/04-06-two-policies-and-exception.txt)). Only Argo CD may change the hardened app; a change made by hand is refused even for a cluster admin ([evidence 07-02](../evidence/ch-07/07-02-handover-and-bypass-refused.txt)).

**In the namespaces,** the vulnerable app keeps running for the attack chapters through one named, scoped exception ([the exception](/infrastructure/k8s/policies/exception-vulnerable-fixture.yaml), [evidence 04-05](../evidence/ch-04/04-05-exception-before-after.txt)), not by switching the rules off.

## 4. Watching the policy engine from outside

*In the picture: the Prometheus icon at the bottom, and its arrow up to Kyverno admission.*

Kyverno has a quiet failure mode: scaled to zero, it fails open and the cluster admits what it would have refused ([evidence 04-09](../evidence/ch-04/04-09-fail-open-when-scaled-to-zero.txt)). Kyverno cannot report its own absence, so Prometheus watches for it from outside, through kube-state-metrics.

In drills, the alert fired within about two minutes (91–131 s over three drills) ([10-02](../evidence/ch-10/10-02-drill-admission-controller-to-zero.txt), [10-03](../evidence/ch-10/10-03-drill-signature-policy-deleted.txt), [10-05](../evidence/ch-10/10-05-drill-admission-rerun-for-video.txt)). Alertmanager has no receiver yet, so for now the alert waits to be seen.

## The weak points, written down

- A single maintainer can still merge a pull request that weakens the pipeline ([ADR-0012](../adr/0012-protect-main-and-lint-the-pipeline.md)).
- Kyverno can still be switched off. That is detected, not prevented ([ADR-0013](../adr/0013-monitor-kyverno-from-outside.md)).
- The vulnerable app runs in the cluster through a scoped exception, by design.

The next article is about something smaller that broke more often: what "ready" means in Kubernetes, and five times it did not mean what the next step assumed.
