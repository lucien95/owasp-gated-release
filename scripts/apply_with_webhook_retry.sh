#!/usr/bin/env bash
# kubectl apply that waits for Kyverno's webhooks to answer (used by `make policies`).
#
# Why: `make kyverno` restarts Kyverno's admission controller to enable exceptions. The
# rollout can report complete before the new pod answers its webhooks, so an apply right
# after it fails with "failed calling webhook ... context deadline exceeded"
# (evidence docs/evidence/release/fresh-cluster-run-1-failed.txt). Rollout complete is
# not the same as webhook serving.
#
# Retries ONLY that error, every 5 s, for up to 90 s. Any other error, such as a real
# policy deny, fails at once. `kubectl apply` is idempotent, so a retry re-applies
# what was already created as "unchanged".
#
# Usage: scripts/apply_with_webhook_retry.sh <kube-context> <file-or-dir>
set -uo pipefail

CTX="${1:?usage: $0 <kube-context> <file-or-dir>}"
TARGET="${2:?usage: $0 <kube-context> <file-or-dir>}"
INTERVAL=5
LIMIT=90

start=$SECONDS
attempt=1
while true; do
  out="$(kubectl --context "$CTX" apply -f "$TARGET" 2>&1)"
  rc=$?
  echo "$out"
  if [ "$rc" -eq 0 ]; then
    exit 0
  fi
  if ! grep -q "failed calling webhook" <<<"$out"; then
    echo "apply failed (not a webhook timeout): not retrying." >&2
    exit "$rc"
  fi
  elapsed=$((SECONDS - start))
  if [ "$elapsed" -ge "$LIMIT" ]; then
    echo "Kyverno's webhook still not answering after ${elapsed} s (${attempt} attempts). Giving up." >&2
    echo "Check: kubectl --context $CTX -n kyverno get pods,endpoints" >&2
    exit "$rc"
  fi
  echo "Kyverno's webhook is not answering yet (attempt ${attempt}, ${elapsed} s). Retrying in ${INTERVAL} s." >&2
  sleep "$INTERVAL"
  attempt=$((attempt + 1))
done
