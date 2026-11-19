#!/usr/bin/env python3
"""Print a hash-chained audit log as a compact table."""
import json, sys
print(f"{'#':>2}  {'event':<13} {'tool':<5} {'decision':<8} {'ticket':<9} {'target':<52} hash")
for l in open(sys.argv[1]):
    r = json.loads(l)
    t = r["target"].replace(__import__("os").path.expanduser("~"), "~")
    t = t if len(t) <= 52 else "…" + t[-51:]
    print(f"{r['seq']:>2}  {r['event']:<13} {str(r['tool'] or ''):<5} {r['decision']:<8} {str(r['ticket']):<9} {t:<52} {r['hash'][:12]}…")
