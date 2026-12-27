#!/usr/bin/env python3
"""Chapter 8: summarise a ZAP JSON report (docs/evidence/ch-08/zap/<name>.json).

Usage: python3 scripts/dast_report.py vulnerable hardened
Prints one table per app: risk, alert name, ZAP rule id, how many URLs.
Standard library only. (The pass/fail gate is added once the first real scans
show what ZAP actually finds: rules from data, not from hope.)
"""
import json
import os
import sys
from pathlib import Path

RISK = {"3": "High", "2": "Medium", "1": "Low", "0": "Info"}

for name in sys.argv[1:] or ["vulnerable", "hardened"]:
    path = Path(os.environ.get("OUT", "docs/evidence/ch-08/zap")) / f"{name}.json"
    report = json.loads(path.read_text())
    alerts = [a for site in report.get("site", []) for a in site.get("alerts", [])]
    alerts.sort(key=lambda a: (-int(a["riskcode"]), a["name"]))
    counts = {r: sum(1 for a in alerts if a["riskcode"] == r) for r in RISK}
    print(f"\n=== {name}: " + ", ".join(f"{counts[r]} {RISK[r]}" for r in RISK) + " ===")
    print(f"{'Risk':7} {'Rule':6} {'URLs':>4}  Alert")
    for a in alerts:
        print(f"{RISK[a['riskcode']]:7} {a['pluginid']:6} {len(a.get('instances', [])):>4}  {a['name']}")
