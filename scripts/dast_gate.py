#!/usr/bin/env python3
"""Chapter 8 DAST gate (ADR-0011): decide pass/fail from the ZAP JSON reports.

Same smoke-alarm idea as every gate since Chapter 2 (ADR-0007):
  vulnerable  MUST raise SQL Injection (rule 40018), or the scan is not seeing the app.
  hardened    MUST raise no High alert, no server error (rule 100000 at Low = a 500),
              and nothing Low or above that is not listed in .zap/accepted-alerts.tsv.
Informational alerts are ignored. Exit code 1 if either app fails.

Usage: python3 scripts/dast_gate.py   (reads docs/evidence/ch-08/zap/{vulnerable,hardened}.json)
"""
import json
import os
import sys
from pathlib import Path

ZAP_DIR = Path(os.environ.get("OUT", "docs/evidence/ch-08/zap"))
RISK = {3: "High", 2: "Medium", 1: "Low", 0: "Info"}
MUST_FIND_IN_VULNERABLE = {"40018": "SQL Injection (F05)"}


def alerts(name):
    report = json.loads((ZAP_DIR / f"{name}.json").read_text())
    return [a for site in report.get("site", []) for a in site.get("alerts", [])]


def accepted():
    rules = {}
    for line in Path(".zap/accepted-alerts.tsv").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            rule, reason = line.split("\t", 1)
            rules[rule] = reason
    return rules


failures = []

found = {a["pluginid"] for a in alerts("vulnerable")}
for rule, what in MUST_FIND_IN_VULNERABLE.items():
    status = "found" if rule in found else "MISSING"
    print(f"vulnerable  must raise {what} [{rule}]: {status}")
    if rule not in found:
        failures.append(f"vulnerable: {what} not detected; the scan cannot see the planted flaw")

allowed = accepted()
for a in alerts("hardened"):
    risk, rule, name = int(a["riskcode"]), a["pluginid"], a["name"]
    if risk == 0:
        continue
    if rule in allowed and risk < 3:
        print(f"hardened    {RISK[risk]:6} [{rule}] {name}: accepted ({allowed[rule].split(':')[0]})")
        continue
    print(f"hardened    {RISK[risk]:6} [{rule}] {name}: NOT ALLOWED")
    failures.append(f"hardened: {RISK[risk]} {name} [{rule}]")

if failures:
    print("\nDAST gate FAILED:\n  " + "\n  ".join(failures))
    sys.exit(1)
print("\nDAST gate passed: the planted SQL injection is found in the vulnerable app; "
      "the hardened app has no High, no server errors, nothing unaccepted.")
