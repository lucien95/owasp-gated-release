#!/usr/bin/env bash
# Chapter 10 incident drill (ADR-0013, runbook docs/runbooks/kyverno-goes-dark.md).
# Breaks Kyverno on purpose, measures how long the alert takes to reach Alertmanager, restores
# Kyverno, and measures how long the alert takes to clear. LAB ONLY: while it runs, the broken
# part of Kyverno is really off.
#   scripts/drill_kyverno_dark.sh admission   # scale the admission controller to 0 (Chapter 4, Step 9)
#   scripts/drill_kyverno_dark.sh policy      # delete the image signature policy (Chapter 6)
set -euo pipefail
DRILL="${1:?usage: $0 admission|policy}"
CTX="kind-owasp-gated-release"
K="kubectl --context $CTX"
PORT=19094
TIMEOUT=300

case "$DRILL" in
  admission) WANT="KyvernoAdmissionControllerDown" ;;
  policy)    WANT="KyvernoPolicyMissing" ;;
  *) echo "usage: $0 admission|policy"; exit 2 ;;
esac

$K -n monitoring port-forward svc/kps-alertmanager "$PORT":9093 >/dev/null 2>&1 &
PF=$!
trap 'kill $PF 2>/dev/null || true' EXIT
for _ in $(seq 1 20); do curl -s "http://127.0.0.1:$PORT/-/ready" >/dev/null 2>&1 && break; sleep 0.5; done

active() {  # names of active alerts, one per line
  curl -s "http://127.0.0.1:$PORT/api/v2/alerts?active=true&silenced=false&inhibited=false" |
    python3 -c 'import json,sys; [print(a["labels"]["alertname"]) for a in json.load(sys.stdin) if a["status"]["state"]=="active"]' | sort -u
}
now() { date -u +%H:%M:%S; }

echo "== Before: active alerts"; active | sed 's/^/   /'
if active | grep -qx "$WANT"; then echo "$WANT is already firing: fix that first."; exit 1; fi

echo "== $(now) BREAK ($DRILL)"
T0=$(date +%s)
if [ "$DRILL" = admission ]; then
  $K -n kyverno scale deployment kyverno-admission-controller --replicas=0
else
  $K delete imagevalidatingpolicy verify-hardened-image-signature
fi

echo "== Waiting for $WANT (checking every 10 s, up to ${TIMEOUT} s)"
while :; do
  E=$(( $(date +%s) - T0 ))
  if active | grep -qx "$WANT"; then echo "== $(now) ALERT: $WANT active after ${E} s"; break; fi
  [ "$E" -ge "$TIMEOUT" ] && { echo "== $(now) NO ALERT after ${E} s"; break; }
  sleep 10
done
echo "== Active alerts now:"; active | sed 's/^/   /'

echo "== $(now) RESTORE ($DRILL)"
T1=$(date +%s)
if [ "$DRILL" = admission ]; then
  $K -n kyverno scale deployment kyverno-admission-controller --replicas=1
  $K -n kyverno rollout status deployment kyverno-admission-controller --timeout=180s
else
  $K apply -f infrastructure/k8s/policies/verify-hardened-image-signature.yaml
fi

echo "== Waiting for $WANT to clear (up to ${TIMEOUT} s)"
while :; do
  E=$(( $(date +%s) - T1 ))
  if ! active | grep -qx "$WANT"; then echo "== $(now) CLEARED: $WANT resolved ${E} s after restore"; break; fi
  [ "$E" -ge "$TIMEOUT" ] && { echo "== $(now) STILL FIRING after ${E} s"; break; }
  sleep 10
done
echo "== After: active alerts"; active | sed 's/^/   /'
