#!/usr/bin/env bash
# Chapter 8 (ADR-0011): authenticated DAST with OWASP ZAP against one running app.
#
# The same script runs in two places (decision D-059):
#   - in CI, against the app started as a container (hardened-ci, job `dast`);
#   - on the laptop, against the app in the kind cluster (`make dast`).
#
# Usage: scripts/dast.sh <name> <url-from-this-machine> <url-from-zap> [docker-network-args]
#   name            vulnerable | hardened (used for report file names)
#   url-from-...    where THIS shell reaches the API (to log in), and where the ZAP
#                   container reaches it (host.docker.internal on a Mac, 127.0.0.1 in CI)
#
# Why authenticated: almost every endpoint needs a login token. A scan without one only
# collects 401s and reports the app as "clean". The script logs in as the seeded test
# user alice and ZAP sends her token on every request (ZAP_AUTH_HEADER_VALUE).
# Endpoints come from the app's own OpenAPI description (/openapi.json).
set -euo pipefail

NAME="${1:?name}"
HOST_URL="${2:?url from this machine}"
ZAP_URL="${3:?url from the ZAP container}"
NET_ARGS="${4:-}"
# ZAP stable from GitHub Container Registry (Docker Hub refused CI runners, D-044).
# Pinned by digest (the :stable tag on 2026-12-27, ZAP 2.17.0).
ZAP_IMAGE="${ZAP_IMAGE:-ghcr.io/zaproxy/zaproxy@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c}"
OUT="${OUT:-docs/evidence/ch-08/zap}"

mkdir -p "$OUT"
chmod 777 "$OUT"   # the ZAP container runs as its own user (zap) and writes reports here
# The rules file switches ZAP from its reduced API-Minimal policy to the full Default
# Policy (first scan, evidence 08-01: the reduced policy missed SQL injection).
cp .zap/rules.conf "$OUT/rules.conf"

# Seeded test user (lab data, not a real credential). Token lifetime: 15 min on the
# hardened app, so the active scan is capped at 10 minutes below.
TOKEN="$(curl -sSf -X POST "$HOST_URL/auth/login" -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"alice123"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')"
test -n "$TOKEN"
echo "Logged in as alice; scanning $ZAP_URL with $ZAP_IMAGE"

# -silent: no add-on updates at start. Without it ZAP downloaded newer scan rules on
# every run (run #3 log: "Installing new addon ascanrules v85"), so the pinned image
# was not the scanner that ran. Pinned image = pinned rules.
# ZAP's exit code: 0 no alerts, 1 a FAIL rule fired, 2 only warnings, 3 ZAP itself failed.
# Only 3 stops us here; whether findings are acceptable is decided by scripts/dast_gate.py
# (a FAIL is EXPECTED on the vulnerable app). Run #2 stopped `make dast` on exit code 1.
rc=0
# shellcheck disable=SC2086
docker run --rm $NET_ARGS -v "$PWD/$OUT:/zap/wrk:rw" \
  -e ZAP_AUTH_HEADER=Authorization \
  -e ZAP_AUTH_HEADER_VALUE="Bearer $TOKEN" \
  "$ZAP_IMAGE" zap-api-scan.py \
    -t "$ZAP_URL/openapi.json" -f openapi \
    -c rules.conf -J "$NAME.json" -r "$NAME.html" -I \
    -z "-silent -config scanner.maxScanDurationInMins=10" || rc=$?
if [ "$rc" -ge 3 ]; then echo "ZAP failed (exit $rc)"; exit "$rc"; fi

echo "Reports: $OUT/$NAME.json and $OUT/$NAME.html"
