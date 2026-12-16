#!/usr/bin/env bash
# Chapter 4 (D-042): switch on Kyverno PolicyExceptions, and only from one namespace.
#
# Kyverno v1.20.0's install.yaml starts the admission controller with
# --enablePolicyException=false, so a PolicyException is accepted by the API but
# silently ignored. This script flips that flag to true and adds
# --exceptionNamespace=policy-exceptions, so exceptions are honoured only from the
# namespace reserved for them (see infrastructure/k8s/policies/exception-*.yaml).
#
# Safe to run twice: it does nothing if the flag is already on.
set -euo pipefail

CTX="kind-${1:-owasp-gated-release}"
DEPLOY="kyverno-admission-controller"
ARGS_PATH="/spec/template/spec/containers/0/args"

# The container's arguments, one per line.
args=$(kubectl -n kyverno get deploy "$DEPLOY" --context "$CTX" \
  -o jsonpath='{range .spec.template.spec.containers[0].args[*]}{@}{"\n"}{end}')

if printf '%s\n' "$args" | grep -qx -- '--enablePolicyException=true'; then
  echo "PolicyExceptions are already enabled. Nothing to do."
  exit 0
fi

# Position of the flag in the list (grep counts from 1, JSON Patch from 0).
line=$(printf '%s\n' "$args" | grep -n -- '^--enablePolicyException=' | cut -d: -f1)
if [ -z "$line" ]; then
  echo "Flag --enablePolicyException not found; check the Kyverno version." >&2
  exit 1
fi
idx=$((line - 1))

# Replace the flag in place and add the namespace restriction at the end.
kubectl -n kyverno patch deploy "$DEPLOY" --context "$CTX" --type json -p "[
  {\"op\": \"replace\", \"path\": \"$ARGS_PATH/$idx\", \"value\": \"--enablePolicyException=true\"},
  {\"op\": \"add\",     \"path\": \"$ARGS_PATH/-\",    \"value\": \"--exceptionNamespace=policy-exceptions\"}
]"

# The change restarts the admission controller; wait until the new pod is ready.
kubectl -n kyverno rollout status deploy "$DEPLOY" --context "$CTX" --timeout=180s
