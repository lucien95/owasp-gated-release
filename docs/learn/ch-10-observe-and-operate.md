# Chapter 10: Observe and operate

> **Status:** Done (tag `ch-10`)
> **Time:** about 2 hours · **Cost:** $0 · **You will need:** the repository at tag `ch-09`, the kind cluster with Kyverno and Argo CD, [Helm](https://helm.sh/) 4, about 1.1 GiB of free memory for Docker

## Goal

By the end of this chapter, the cluster tells you when its own security layer stops working. You will install Prometheus, Alertmanager and Grafana, write three alerts for "Kyverno goes dark", break Kyverno on purpose twice, and measure how long the alert takes.

## Why this matters

In Chapter 4 (Step 9) one ordinary command, scaling Kyverno to zero, switched off every policy: no error, no warning. Since then the signature policy (Chapter 6) became the thing that stops images not signed on `main` (Chapter 9). A policy engine that can be switched off silently is a single point of failure nobody is watching.

## Concepts first

- **Metric, rule, alert:** Prometheus collects numbers (metrics); a rule turns a condition into an alert; Alertmanager receives, groups and routes alerts.
- **`for:`:** how long a condition must stay true before it fires. Here one minute, so a restart does not page anyone.
- **Watch from outside:** a stopped Kyverno reports nothing. kube-state-metrics, which reads the Kubernetes API, reports Kyverno's Deployment, its webhook and its policies instead.
- **`absent()`:** an alert on *missing* data. The most dangerous failures often look like silence.
- **Watchdog:** an alert that is always firing. If it ever disappears, the monitoring itself is broken.

## Before you start

- Starting point: `git checkout ch-09`
- `brew install helm`, then `helm version` shows v4.

## Steps

### Step 1: Install the stack (ADR-0013)

```bash
make monitoring
```

It downloads kube-prometheus-stack **96.2.2**, checks its SHA-256 against the chart repository's published digest, generates a random Grafana admin password as a Secret, installs the chart with [`values.yaml`](../../infrastructure/k8s/monitoring/values.yaml), and applies the alert rules and a dashboard.

Before installing, the chart was rendered and every container checked against the Chapter 4 policies: all pass, no exception needed. Evidence: [10-01](../evidence/ch-10/10-01-install-and-baseline.txt).

### Step 2: The alerts

[`kyverno-goes-dark.yaml`](../../infrastructure/k8s/monitoring/kyverno-goes-dark.yaml):

| Alert | Fires when |
| --- | --- |
| `KyvernoAdmissionControllerDown` | No available replica, or the Deployment is gone |
| `KyvernoResourceWebhookMissing` | The webhook that makes the API server ask Kyverno is gone |
| `KyvernoPolicyMissing` | One of the four policies no longer exists (named in the alert) |

Check that they read real data, and that nothing fires while Kyverno is healthy:

```bash
./scripts/promql.sh '{__name__=~"kyverno_(image)?validatingpolicy_info"}'
make alerts
```

Four series; only `Watchdog`.

### Step 3: Drill 1, Kyverno to zero

```bash
./scripts/drill_kyverno_dark.sh admission
```

```
== 20:00:05 BREAK (admission)
== 20:01:36 ALERT: KyvernoAdmissionControllerDown active after 91 s
== Active alerts now:
   KyvernoAdmissionControllerDown
   KyvernoResourceWebhookMissing
   Watchdog
== 20:02:40 CLEARED: KyvernoAdmissionControllerDown resolved 64 s after restore
```

The vanishing webhook from Chapter 4 is now caught. A re-run for the video took 131 s: the time varies with when the next scrape and rule evaluation happen (worst case about 160 s), so the honest figure is "within about two minutes" ([10-05](../evidence/ch-10/10-05-drill-admission-rerun-for-video.txt)). Evidence: [10-02](../evidence/ch-10/10-02-drill-admission-controller-to-zero.txt).

### Step 4: Drill 2, the signature policy deleted

```bash
./scripts/drill_kyverno_dark.sh policy
```

```
== 20:02:50 BREAK (policy)
== 20:04:41 ALERT: KyvernoPolicyMissing active after 110 s
== 20:05:11 CLEARED: KyvernoPolicyMissing resolved 30 s after restore
```

Kyverno's health alerts stayed quiet, correctly: Kyverno was up, it just had nothing to enforce for images. Evidence: [10-03](../evidence/ch-10/10-03-drill-signature-policy-deleted.txt).

### Step 5: The runbook

[`docs/runbooks/kyverno-goes-dark.md`](../runbooks/kyverno-goes-dark.md): what the alert means, a two-minute impact check, the fix, how to verify, and what to look at afterwards (a pod admitted while Kyverno was dark keeps running after Kyverno returns).

## Break it, catch it, fix it, prove it

1. **Break it:** Kyverno to zero; the signature policy deleted.
2. **Catch it:** an alert in 91–131 s (three drills; target: under 3 minutes).
3. **Fix it:** the runbook's two commands.
4. **Prove it:** the alerts clear; only `Watchdog` remains.

## Decisions and tradeoffs

| Decision | Chosen | Rejected | Why |
| --- | --- | --- | --- |
| Stack | kube-prometheus-stack 96.2.2 | Prometheus only; a CronJob | Standard, with dashboards; about 1 GiB |
| Scope | Only "Kyverno goes dark" | App error rates, Argo CD health | The failure Chapter 4 found and left open |
| Signal | kube-state-metrics, `absent()` | Kyverno's own metrics | They vanish when Kyverno stops |
| Version | 13 days old | Yesterday's release | The chart releases almost daily; a short cooldown |

## What broke

1. **Grafana was OOM-killed** twice at a 256 Mi limit; raised to 512 Mi after measuring (it uses about 390 Mi).
2. **Helm was not installed,** and the first checksum command failed in zsh, because `!` inside double quotes means "repeat a previous command".

## Known limits

- **Detection, not prevention:** for 91–131 s, and until someone acts, anything is admitted. Restricting who can scale Kyverno or delete policies (RBAC) is not done.
- **Nobody is paged:** no Alertmanager receiver is configured.
- **Restore is manual:** policies are not managed by Argo CD.
- **Nothing outside the cluster watches `Watchdog`.**
- **Only one incident class is covered;** application errors and the release path are not monitored.

## Checkpoint

- [x] Monitoring runs within the cluster's own policies
- [x] Three alerts read real metrics and stay quiet when healthy
- [x] Kyverno at zero: alert in 91 s, and 131 s in a re-run ([10-05](../evidence/ch-10/10-05-drill-admission-rerun-for-video.txt))
- [x] Signature policy deleted: alert in 110 s
- [x] A runbook for both

## Check your understanding

1. Why can't Kyverno's own metrics tell you that Kyverno is stopped?
2. What does `absent()` detect that `== 0` does not?
3. Why does `KyvernoPolicyMissing` fire in drill 2 while the health alerts stay quiet?
4. What could an attacker do in the one to two minutes before the alert, and what would prevent it?
5. What is `Watchdog` for?

## Clean up

To remove the stack: `helm uninstall monitoring -n monitoring --kube-context kind-owasp-gated-release`.

## Next

Chapter 11 (optional): runtime detection with Falco. A shell inside a container, detected.
