---
title: The Cluster Now Tells You When Its Security Layer Goes Dark
title_alt: Detection, Not Prevention: Monitoring a Kubernetes Policy Engine in a Lab
canonical: docs/medium/13-observe-and-operate.md
seo_title: Alerting When Kyverno Goes Dark: Three Drills With Prometheus
seo_description: Chapter 10 of a Kubernetes security lab: alerts for a policy engine going dark, three drills with alerts in 91–131 s, and what is still open at the end.
slug: the-cluster-tells-you-when-its-security-layer-goes-dark
topics: Kubernetes, Observability, Prometheus, DevSecOps, Site Reliability Engineering
---
# The Cluster Now Tells You When Its Security Layer Goes Dark

*Chapter 10 of a lab release path, and the last: alerts for the moment the policy engine stops enforcing, three drills that break it on purpose, and an honest list of what is still open*

In Chapter 4 of this series, one ordinary command, scaling Kyverno to zero, switched off every admission policy, with no error and no warning. Since then, the signature policy from Chapter 6 became the thing that stops images not signed on `main`. A policy engine that can be switched off silently is a single point of failure nobody is watching ([Chapter 10, line 12](../learn/ch-10-observe-and-operate.md)).

Chapter 10 makes the cluster report when its own security layer stops working ([line 8](../learn/ch-10-observe-and-operate.md)). Everything below is a lab: a local kind cluster, and incidents that were simulated on purpose.

## Watching from outside

A stopped Kyverno reports nothing, so its own metrics cannot say it has stopped. The alerts read kube-state-metrics instead, which watches the Kubernetes API and reports Kyverno's Deployment, its webhook and its policies ([line 18](../learn/ch-10-observe-and-operate.md), [line 107](../learn/ch-10-observe-and-operate.md)). Three more ideas carry the design ([lines 17–20](../learn/ch-10-observe-and-operate.md)):

- **`absent()`** is an alert on *missing* data. The most dangerous failures often look like silence.
- **Each alert waits one minute** before firing, so a routine restart does not page anyone.
- **`Watchdog`** is an alert that is always firing. If it ever disappears, the monitoring itself is broken.

## The stack, under the cluster's own rules

One `make` target installs kube-prometheus-stack 96.2.2, after checking its SHA-256 against the chart repository's published digest. It also generates a random Grafana admin password as a Secret, and applies the alert rules and a dashboard ([line 35](../learn/ch-10-observe-and-operate.md)). Before installing, the chart was rendered and every container checked against the Chapter 4 policies. All of them pass, with no exception needed ([line 37](../learn/ch-10-observe-and-operate.md), [evidence](../evidence/ch-10/10-01-install-and-baseline.txt)).

Three choices shape the stack ([lines 105–108](../learn/ch-10-observe-and-operate.md)). Its scope is only "Kyverno goes dark", the failure Chapter 4 found and left open, not application error rates or Argo CD's health. Its signal is kube-state-metrics with `absent()`, because Kyverno's own metrics vanish when Kyverno stops. And the chart version was 13 days old when chosen, not the previous day's release: the chart releases almost daily, so a short cooldown applies.

Grafana was OOM-killed twice at a 256 Mi limit. It was raised to 512 Mi after measuring that Grafana uses about 390 Mi ([line 112](../learn/ch-10-observe-and-operate.md)). Helm was not installed at first, and the first checksum command failed in zsh, because `!` inside double quotes means "repeat a previous command" ([line 113](../learn/ch-10-observe-and-operate.md)).

## Three alerts

The rules live in [`kyverno-goes-dark.yaml`](/infrastructure/k8s/monitoring/kyverno-goes-dark.yaml) ([lines 43–47](../learn/ch-10-observe-and-operate.md)):

- **`KyvernoAdmissionControllerDown`** fires when the admission controller has no available replica, or its Deployment is gone.
- **`KyvernoResourceWebhookMissing`** fires when the webhook that makes the API server ask Kyverno is gone.
- **`KyvernoPolicyMissing`** fires when one of the four policies no longer exists, and names it.

Before any drill, the chapter checked that the alerts read real data and that nothing fires while Kyverno is healthy: four policy series, and only `Watchdog` active ([line 56](../learn/ch-10-observe-and-operate.md)).

![Grafana: the Kyverno goes dark dashboard, healthy](../evidence/ch-10/10-04-grafana-kyverno-goes-dark-healthy.png)

## Three drills

A drill script breaks Kyverno on purpose and times the alert. Three drills were run:

- **Drill 1, Kyverno scaled to zero:** the admission-controller alert was active after **91 s**, with the webhook alert active beside it. It cleared 64 s after Kyverno was restored ([lines 64–72](../learn/ch-10-observe-and-operate.md), [evidence](../evidence/ch-10/10-02-drill-admission-controller-to-zero.txt)).
- **A re-run of drill 1, for the video:** the same alert after **131 s** ([line 74](../learn/ch-10-observe-and-operate.md), [evidence](../evidence/ch-10/10-05-drill-admission-rerun-for-video.txt)).
- **Drill 2, the signature policy deleted:** `KyvernoPolicyMissing` was active after **110 s**, and cleared 30 s after the policy was restored. Kyverno's health alerts stayed quiet, correctly: Kyverno was up, it just had nothing to enforce for images ([lines 83–88](../learn/ch-10-observe-and-operate.md), [evidence](../evidence/ch-10/10-03-drill-signature-policy-deleted.txt)).

The time varies with when the next scrape and rule evaluation happen, with a worst case of about 160 s ([line 74](../learn/ch-10-observe-and-operate.md)). So the honest summary is that the alerts fired within about two minutes (91–131 s over three drills), against a target of under three minutes ([line 97](../learn/ch-10-observe-and-operate.md)).

Each alert has a [runbook](../runbooks/kyverno-goes-dark.md): what the alert means, a two-minute impact check, the fix, how to verify it, and what to look at afterwards. A pod admitted while Kyverno was dark keeps running after Kyverno returns ([line 92](../learn/ch-10-observe-and-operate.md)).

In the series' four steps ([lines 96–99](../learn/ch-10-observe-and-operate.md)): Kyverno is scaled to zero and the signature policy deleted; an alert catches each; the runbook's two commands fix it; and the alerts clear until only `Watchdog` remains.

## Detection, not prevention

The chapter is careful about what this does not do ([lines 117–121](../learn/ch-10-observe-and-operate.md)):

- **Detection, not prevention.** For 91–131 s, and until someone acts, anything is admitted. Restricting who can scale Kyverno or delete its policies, with RBAC, is not done.
- **Nobody is paged.** No Alertmanager receiver is configured, so the alerts fire inside the cluster and go nowhere.
- **Restore is manual.** The policies are not managed by Argo CD.
- **Nothing outside the cluster watches `Watchdog`.**
- **Only one incident class is covered.** Application errors and the release path are not monitored.

## The series ends here

This is the last article in the series. Over eleven chapters, a deliberately vulnerable API was attacked, scanned, fixed, signed, released through Git, scanned live, attacked through its own pipeline and, finally, watched.

Each chapter added one layer, and each was tested by trying to get past it:

- **Chapters 0 and 1:** a threat model ([Chapter 0, line 156](../learn/ch-00-setup-and-threat-model.md)), and eleven planted flaws attacked by hand while a basic pipeline stayed green ([Chapter 1, line 777](../learn/ch-01-meet-the-vulnerable-app.md)).
- **Chapters 2 and 3:** scanners catching 8 of the 11, re-proven on every run ([Chapter 3, line 122](../learn/ch-03-dependencies-images-sbom.md)).
- **Chapter 4:** a cluster that refuses root and unbounded pods ([Chapter 4, line 281](../learn/ch-04-harden-the-cluster.md)).
- **Chapter 5:** all 11 fixed, proven by the same attacks ([Chapter 5, line 153](../learn/ch-05-fix-it.md)).
- **Chapters 6 and 7:** signed images, and releases only through Git ([Chapter 6, line 121](../learn/ch-06-sign-and-prove.md); [Chapter 7, line 111](../learn/ch-07-release-decision-and-gitops.md)).
- **Chapter 8:** a live scan that has to find the planted SQL injection ([Chapter 8, line 68](../learn/ch-08-test-the-running-app.md)).
- **Chapter 9:** the pipeline attacked, and `main` locked ([Chapter 9, line 91](../learn/ch-09-attack-the-pipeline.md)).

The chapters also leave a list of what is still open, and the series ends on that list rather than on a claim that the lab is secure:

- **Who can switch off the policy engine.** Anyone allowed to scale Kyverno or delete a policy can still do it. Monitoring now sees it, but RBAC does not stop it ([line 117](../learn/ch-10-observe-and-operate.md)).
- **Alerts that reach nobody.** No receiver is configured ([line 118](../learn/ch-10-observe-and-operate.md)).
- **A single maintainer.** With 0 approvals required, one person can still weaken the pipeline through a pull request and merge it ([Chapter 9, line 113](../learn/ch-09-attack-the-pipeline.md)).
- **Signatures with no freshness or revocation.** Any image the pipeline ever signed on `main` stays acceptable ([Chapter 6, line 144](../learn/ch-06-sign-and-prove.md)).
- **Secrets created by hand, outside Git** ([Chapter 7, line 134](../learn/ch-07-release-decision-and-gitops.md)).
- **No NetworkPolicy,** because kind's default network plugin does not enforce it ([Chapter 4, line 295](../learn/ch-04-harden-the-cluster.md)).
- **Audit rows the app can still delete** ([Chapter 5, line 54](../learn/ch-05-fix-it.md)).
- **Pull requests from forks, untested** ([Chapter 9, line 114](../learn/ch-09-attack-the-pipeline.md)).

Every chapter, with every command, raw output and screenshot, is [on GitHub](../learn/README.md). This one is [here](../learn/ch-10-observe-and-operate.md). Video walkthroughs of the series are on [YouTube](https://www.youtube.com/@luckylucci-dev).

That is the end of the series.
