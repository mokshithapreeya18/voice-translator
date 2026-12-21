"""Summarise latency_log.csv (written by the bot). Usage: python scripts/analyze_latency.py [path]"""
import csv
import statistics
import sys
from collections import defaultdict

path = sys.argv[1] if len(sys.argv) > 1 else "latency_log.csv"
rows = list(csv.DictReader(open(path, encoding="utf-8")))
if not rows:
    sys.exit("No rows found.")


def summary(values):
    values = sorted(values)
    p90 = values[min(len(values) - 1, int(0.9 * len(values)))]
    return (f"n={len(values)}  median={statistics.median(values):.2f}s  mean={statistics.mean(values):.2f}s  "
            f"p90={p90:.2f}s  min={values[0]:.2f}s  max={values[-1]:.2f}s")


# Two engines measure the delay from different moments, so their numbers are never mixed:
#   standard: from the end of the sentence to the first translated sound ("stop")
#   direct:   from the start of the speech to the first translated sound ("start"); it translates while you talk
# Older files have no engine column: those rows are the standard engine.
by_kind = defaultdict(list)
for r in rows:
    by_kind[(r.get("engine") or "standard", r.get("measured_from") or "stop")].append(r)
for (engine, basis), part in sorted(by_kind.items()):
    print(f"== {engine} engine, measured from the {'end of the sentence' if basis == 'stop' else 'start of speech'}")
    print("ALL      ", summary([float(r["latency_secs"]) for r in part]))
    groups = defaultdict(list)
    for r in part:
        groups[f"{r['source']}->{r['target']}"].append(float(r["latency_secs"]))
    for name, vals in sorted(groups.items()):
        print(f"{name:9}", summary(vals))
