import json, sys, statistics as st, collections
res = json.load(open(sys.argv[1]))
agg = collections.defaultdict(list)
for r in res: agg[(r["lang"], r["setting"], r["speaker"])].append(r)
print("lang setting speaker | bad-splits/9 scenarios | median wait after last word (s) | worst")
for lang in ("en","hi","te"):
    for setting in ("fast","normal","slow"):
        row=[]
        for speaker in ("fast","normal","slow"):
            rs = agg[(lang,setting,speaker)]
            bad = sum(1 for r in rs if r["bad_splits"]>0 or r["requests"]>1)
            w=[r["wait_after_last_word"] for r in rs if r["wait_after_last_word"] is not None]
            row.append(f"{speaker}: split {bad}/{len(rs)} wait {st.median(w):.2f} (max {max(w):.2f})")
        print(f"{lang} setting={setting:6s} | "+" | ".join(row))
