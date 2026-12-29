#!/usr/bin/env bash
# Chapter 10: run one PromQL query against the lab's Prometheus and print each series and value.
# Usage: scripts/promql.sh 'kube_deployment_status_replicas_available{namespace="kyverno"}'
set -euo pipefail
Q="${1:?usage: $0 '<promql>'}"
CTX="kind-owasp-gated-release"
PORT=19090
kubectl --context "$CTX" -n monitoring port-forward svc/kps-prometheus "$PORT":9090 >/dev/null 2>&1 &
PF=$!
trap 'kill $PF 2>/dev/null || true' EXIT
for _ in $(seq 1 20); do curl -s "http://127.0.0.1:$PORT/-/ready" >/dev/null 2>&1 && break; sleep 0.5; done
curl -s -G "http://127.0.0.1:$PORT/api/v1/query" --data-urlencode "query=$Q" | python3 -c '
import json, sys
r = json.load(sys.stdin)
if r.get("status") != "success":
    print("error:", r.get("error")); sys.exit(1)
res = r["data"]["result"]
print("%d series" % len(res))
skip = {"instance", "job", "endpoint", "service", "container", "prometheus", "uid"}
for s in res:
    labels = ",".join("%s=%s" % (k, v) for k, v in sorted(s["metric"].items()) if k not in skip)
    print("  {%s} %s" % (labels, s["value"][1]))
'
