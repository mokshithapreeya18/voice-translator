"""Summarise latency_log.csv (written by the bot).

Usage: python scripts/analyze_latency.py [path] [--markdown]
--markdown also prints table rows ready to paste into docs/PERFORMANCE.md (median, fastest, slowest per engine and direction).
Nothing is estimated: the rows come only from the file."""
import csv
import statistics
import sys
from collections import defaultdict

args = [a for a in sys.argv[1:] if not a.startswith("--")]
MARKDOWN = "--markdown" in sys.argv
path = args[0] if args else "latency_log.csv"
rows = list(csv.DictReader(open(path, encoding="utf-8")))
if not rows:
    sys.exit("No rows found.")


def summary(values):
    values = sorted(values)
    p90 = values[min(len(values) - 1, int(0.9 * len(values)))]
    return (f"n={len(values)}  median={statistics.median(values):.2f}s  mean={statistics.mean(values):.2f}s  "
            f"p90={p90:.2f}s  min={values[0]:.2f}s  max={values[-1]:.2f}s")


# Rows counted from different moments are never mixed:
#   standard: from the end of the sentence to the first translated sound ("stop")
#   direct:   from the end of the speech to the first translated sound ("stop", since update DG; the same measure as the standard engine).
#             Older rows say "start": they were counted from the start of the speech, so they include how long the person talked.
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


# Where the time goes (cascading engine only: the stages are measured inside the server).
STAGES = [("recognise_secs", "speech recognition"), ("wait_secs", "waiting on purpose (so a sentence is not cut in two)"),
          ("translate_secs", "translation"), ("voice_secs", "voice")]
staged = [r for r in rows if (r.get("engine") or "standard") == "standard" and all(r.get(k) not in (None, "") for k, _ in STAGES)]
if staged:
    print()
    print(f"== Where the delay goes (cascading engine, {len(staged)} sentences with a breakdown), median seconds")
    medians = {}
    for key, label in STAGES:
        medians[label] = statistics.median([float(r[key]) for r in staged])
        print(f"{label:58} {medians[label]:.2f}s")
    total = statistics.median([float(r["latency_secs"]) for r in staged])
    biggest = max(medians, key=medians.get)
    print(f"{'whole delay':58} {total:.2f}s")
    print(f"Largest part: {biggest} ({medians[biggest]:.2f}s of {total:.2f}s)")


if MARKDOWN:
    NAMES = {"en": "English", "hi": "Hindi", "te": "Telugu"}
    print()
    print("| Date | Direction | Sentences | Median (s) | Fastest (s) | Slowest (s) | Notes |")
    print("|---|---|---|---|---|---|---|")
    for (engine, basis), part in sorted(by_kind.items()):
        groups = defaultdict(list)
        for r in part:
            groups[(r["source"], r["target"], r["time"][:10])].append(float(r["latency_secs"]))
        for (src, tgt, day), vals in sorted(groups.items()):
            vals.sort()
            note = f"{engine} engine" + ("" if basis == "stop" else ", counted from the start of speech") + ("; fewer than 5 sentences" if len(vals) < 5 else "")
            print(f"| {day} | {NAMES.get(src, src)} to {NAMES.get(tgt, tgt)} | {len(vals)} | {statistics.median(vals):.2f} | {vals[0]:.2f} | {vals[-1]:.2f} | {note} |")
