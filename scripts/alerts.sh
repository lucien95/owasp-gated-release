#!/usr/bin/env bash
# Chapter 10: list the alerts Alertmanager holds right now (name, state, since when, summary).
# Port-forwards to Alertmanager for a moment; nothing is changed.
set -euo pipefail
CTX="kind-owasp-gated-release"
PORT=19093
kubectl --context "$CTX" -n monitoring port-forward svc/kps-alertmanager "$PORT":9093 >/dev/null 2>&1 &
PF=$!
trap 'kill $PF 2>/dev/null || true' EXIT
for _ in $(seq 1 20); do curl -s "http://127.0.0.1:$PORT/-/ready" >/dev/null 2>&1 && break; sleep 0.5; done
curl -s "http://127.0.0.1:$PORT/api/v2/alerts" | python3 -c '
import json, sys
alerts = sorted(json.load(sys.stdin), key=lambda a: a["labels"]["alertname"])
print("%d alert(s) at Alertmanager" % len(alerts))
for a in alerts:
    l = a["labels"]
    extra = (" policy=" + l["policy"]) if "policy" in l else ""
    print("%-10s %-34s since %sZ%s" % (a["status"]["state"], l["alertname"], a["startsAt"][11:19], extra))
    s = a.get("annotations", {}).get("summary")
    if s:
        print("           " + s)
'
