# ADR-0013: Monitor the policy engine from outside it, with Prometheus, Alertmanager and Grafana

- **Status:** Accepted
- **Date:** 2026-12-28
- **Decided by:** Lucien Tanyi

## Context

Chapter 4, Step 9 showed that scaling Kyverno's admission controller to zero switches every policy off: Kyverno removes its own webhook and the API server admits everything, with no error and no warning. Since Chapter 6 Kyverno also enforces the image signature, and Chapter 9 showed that this signature check is what stands between `main` and the cluster. A silent Kyverno outage therefore switches off most of what Chapters 4 to 9 built.

The fix promised on camera in Chapter 4: an alert the moment the webhook disappears.

Constraints: $0; the kind cluster already runs Argo CD, Kyverno and two apps on a laptop with 7.65 GiB for Docker (about 4.05 GiB used before this chapter); every pod must pass the cluster's own Chapter 4 policies.

## Decisions

### 1. Monitoring stack

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| A. kube-prometheus-stack (Prometheus, Alertmanager, Grafana, kube-state-metrics) | Standard stack; dashboards; alert routing | About 1 GiB of memory; a large chart to pin and review |
| B. Prometheus and Alertmanager only | Lighter | No dashboard |
| C. A CronJob that checks and posts | Almost free | Reinvents monitoring; weak signal |

**Chosen: A**, chart **96.2.2** (released 2026-12-15), installed with Helm 4 from a downloaded chart whose SHA-256 equals the digest in the chart repository's index. The chart releases almost daily; 96.2.2 is the last patch before a run of daily releases, 13 days old (cooldown in the spirit of D-037). Node exporter and the control-plane scrapes kind does not expose are off.

### 2. What to detect

Only "Kyverno goes dark" (user's scope decision). Three alerts, each `critical`, each after `for: 1m`:

- `KyvernoAdmissionControllerDown`: no available replica, or the Deployment is gone;
- `KyvernoResourceWebhookMissing`: `kyverno-resource-validating-webhook-cfg` no longer exists;
- `KyvernoPolicyMissing`: any of the four policies no longer exists (the alert names it).

**Quality target:** an active alert at Alertmanager within 3 minutes of the break.

### 3. Watch Kyverno from outside

A stopped Kyverno exports no metrics, so its own metrics cannot announce its death. All three alerts read **kube-state-metrics**: Deployment replicas, webhook configurations, and (through its custom-resource feature) one series per Kyverno policy object. Missing data is treated as a failure (`absent()`).

## Why

The dangerous failure here is not a crash (Kyverno then fails closed, as Chapter 4 saw) but a clean stop or a deleted policy, which fail open and silent. Only something outside the policy engine can see that.

## Rejected alternatives

- **Kyverno's own metrics:** they vanish exactly when they are needed.
- **A policy exception for the monitoring namespace:** not needed; the chart was rendered and checked against the policies first (evidence 10-01).

## Consequences

- Measured: 91 s and, in a re-run, 131 s (admission controller at zero), and 110 s (signature policy deleted) to an active alert; cleared 30–91 s after the fix (evidence 10-02, 10-03, 10-05). The spread comes from scrape and evaluation intervals plus `for: 1m`; worst case about 160 s.
- Grafana's first memory limit (256 Mi) was OOM-killed; raised to 512 Mi after measuring. The stack uses about 1.07 GiB in total.
- Runbook: [`docs/runbooks/kyverno-goes-dark.md`](../runbooks/kyverno-goes-dark.md).
- **Limit:** detection, not prevention: for those 91–131 s, and until someone acts, anything is admitted. Restricting who can scale Kyverno or delete policies (RBAC) is not done.
- **Limit:** no receiver: Alertmanager holds the alert, nobody is paged.
- **Limit:** policies are not managed by Argo CD; a deleted policy is restored by hand.
- **Limit:** nothing outside the cluster checks that `Watchdog` is still firing.
