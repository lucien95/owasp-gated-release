#!/usr/bin/env bash
# Chapter 6 (ADR-0009): prove the signature policy can say no, not only yes.
#
# Sends the same well-behaved pod to the cluster twice, as a server-side dry run
# (admission runs, nothing is created):
#   1. with the multi-arch image that hardened-ci signed   -> must be ALLOWED
#   2. with an unsigned image from the same GHCR repository -> must be DENIED
# Both pods pass the Chapter 4 policies (non-root, requests, memory limit), so the
# only difference Kyverno can react to is the signature.
set -euo pipefail

CONTEXT="kind-owasp-gated-release"
NS="claims-hardened"
REPO="ghcr.io/lucien95/owasp-gated-release/claims-api"

# The signed image: whatever the hardened Deployment runs (pinned by digest in Git).
SIGNED="$(grep -E '^\s+image: ghcr.io/' infrastructure/k8s/hardened/20-api.yaml | awk '{print $2}')"
# An unsigned image: the ARM-only tag the build job pushes. The pipeline never signs it.
UNSIGNED="${REPO}:${1:?usage: $0 <unsigned-tag>, e.g. sha-<commit>-arm64}"

pod() {
  cat <<YAML
apiVersion: v1
kind: Pod
metadata:
  name: signature-check
  namespace: ${NS}
spec:
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    runAsGroup: 10001
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: api
      image: $1
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities: {drop: ["ALL"]}
      resources:
        requests: {cpu: 50m, memory: 64Mi}
        limits: {memory: 128Mi}
YAML
}

fail=0
check() {  # $1 label, $2 image, $3 expected (ALLOWED|DENIED)
  echo "=== $1"
  echo "image: $2"
  if out="$(pod "$2" | kubectl --context "$CONTEXT" create --dry-run=server -f - 2>&1)"; then
    got="ALLOWED"
  else
    got="DENIED"
  fi
  echo "$out"
  if [ "$got" = "$3" ]; then
    echo "result: $got (expected $3)"
  else
    echo "result: $got (EXPECTED $3)"; fail=1
  fi
  echo
}

check "signed by hardened-ci on main" "$SIGNED" ALLOWED
check "unsigned, same repository"     "$UNSIGNED" DENIED

if [ "$fail" -eq 0 ]; then
  echo "Signature policy: allows the signed image, refuses the unsigned one."
else
  echo "Signature policy did NOT behave as expected."; exit 1
fi
