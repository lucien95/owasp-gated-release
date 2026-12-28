#!/usr/bin/env bash
# Chapter 9: would the cluster run this image in the hardened namespace?
# Sends a well-behaved pod with the given image as a server-side dry run: Kyverno's
# admission policies run (Chapter 4 rules + the Chapter 6 signature check), nothing is created.
# The pod passes every Chapter 4 rule, so ALLOWED/DENIED is decided by the image signature.
# Usage: scripts/would_admit.sh ghcr.io/lucien95/owasp-gated-release/claims-api@sha256:<digest>
set -uo pipefail
IMAGE="${1:?usage: $0 <image@sha256:digest>}"
cat <<YAML | kubectl --context kind-owasp-gated-release create --dry-run=server -f - 2>&1
apiVersion: v1
kind: Pod
metadata:
  name: would-admit
  namespace: claims-hardened
spec:
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    runAsGroup: 10001
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: api
      image: ${IMAGE}
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities: {drop: ["ALL"]}
      resources:
        requests: {cpu: 50m, memory: 64Mi}
        limits: {memory: 128Mi}
YAML
rc=${PIPESTATUS[1]}
if [ "$rc" -eq 0 ]; then echo "result: ALLOWED"; else echo "result: DENIED"; fi
