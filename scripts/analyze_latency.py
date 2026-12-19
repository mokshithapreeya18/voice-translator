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


print("ALL      ", summary([float(r["latency_secs"]) for r in rows]))
groups = defaultdict(list)
for r in rows:
    groups[f"{r['source']}->{r['target']}"].append(float(r["latency_secs"]))
for name, vals in sorted(groups.items()):
    print(f"{name:9}", summary(vals))
