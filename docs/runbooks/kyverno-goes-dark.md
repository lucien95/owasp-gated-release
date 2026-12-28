# Runbook: Kyverno goes dark

Alerts: `KyvernoAdmissionControllerDown`, `KyvernoResourceWebhookMissing`, `KyvernoPolicyMissing` (all `critical`).
Rules: [`infrastructure/k8s/monitoring/kyverno-goes-dark.yaml`](../../infrastructure/k8s/monitoring/kyverno-goes-dark.yaml) · Dashboard: Grafana → "Kyverno goes dark" · Decision: [ADR-0013](../adr/0013-monitor-kyverno-from-outside.md)

## What it means

The cluster's admission policies are not being enforced. Until this is fixed, the cluster accepts what it normally refuses:

- root and privileged pods;
- pods without CPU and memory requests or a memory limit;
- **images not signed by `hardened-ci` on `main`** (the Chapter 6 signature check, which since Chapter 9 is what stands between `main` and the cluster);
- direct changes to the hardened app that do not come from Argo CD.

Nothing else reports this: a stopped Kyverno removes its own webhook and the API server admits everything without an error (Chapter 4, Step 9).

## Impact check (2 minutes)

1. Which alert is firing?

   ```
   make alerts
   ```

2. Is the admission controller running?

   ```
   kubectl -n kyverno get deployment kyverno-admission-controller
   ```

3. Is the webhook registered? (About seven `kyverno-…` lines when healthy; only `cleanup` and `ttl` when Kyverno was stopped.)

   ```
   kubectl get validatingwebhookconfigurations
   ```

4. Are all four policies present and `READY true`?

   ```
   kubectl get validatingpolicies,imagevalidatingpolicies
   ```

5. Who did it? Kubernetes audit logging is not enabled in this lab, so the answer comes from `kubectl -n kyverno describe deployment kyverno-admission-controller` (events) and from asking. Write down what you find.

## Fix

**`KyvernoAdmissionControllerDown` / `KyvernoResourceWebhookMissing`:**

```
kubectl -n kyverno scale deployment kyverno-admission-controller --replicas=1
```

```
kubectl -n kyverno rollout status deployment kyverno-admission-controller --timeout=180s
```

The webhook returns by itself once the controller is ready (a few seconds).

**`KyvernoPolicyMissing`:** re-apply the missing policy from Git. The alert names it in its `policy` label.

```
kubectl apply -f infrastructure/k8s/policies/verify-hardened-image-signature.yaml
```

(Other policies: same folder, file name = policy name.)

## Verify

- `make alerts` shows only `Watchdog` (the alert clears 30–70 s after the fix; measured in evidence 10-02, 10-03).
- The refusal works again:

  ```
  kubectl run root-test --image=claims-api:vulnerable -n default --dry-run=server
  ```

  must be **denied**.

## After the incident

What was admitted while the policies were off? Look for pods created during the window and check each one against the policies:

```
kubectl get pods -A --sort-by=.metadata.creationTimestamp
```

A pod admitted while Kyverno was dark stays running after Kyverno returns: admission checks only run when something is created or changed.

## Known gaps

- **Detection, not prevention.** In the drills the alert took 91 s and 110 s; anyone could have deployed anything in that window. Prevention means restricting who can scale Kyverno or delete policies (RBAC), which this lab does not do yet.
- **Nobody is paged.** Alertmanager holds the alert, but no receiver (email, chat, pager) is configured: in this lab, "notified" means it shows in `make alerts` and Grafana.
- **The fix is manual.** Policies are not managed by Argo CD, so nothing restores a deleted policy automatically.
- **If the monitoring stack is down too,** nothing fires. `Watchdog` must always be active; its absence is the signal, but nothing outside the cluster watches for that absence yet.
