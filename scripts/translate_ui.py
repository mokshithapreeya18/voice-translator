"""Builds frontend/src/locales/<code>.json from scripts/locale_src/<code>.txt.

Each .txt line is `N|text` where N is the line number in the English list (keys of `en` in frontend/src/strings.js, in file order)
and `\n` inside text means a line break. Only this script writes the json files; the page fetches one when a person picks that screen language.
Run: python scripts/translate_ui.py [code ...]   (no code = all)
"""
import json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "scripts", "locale_src")
OUT = os.path.join(ROOT, "frontend", "src", "locales")

DUMP = r"""
const s=require("fs").readFileSync("frontend/src/strings.js","utf8");
const a=s.indexOf("const en = {"), b=s.indexOf("\n};",a);
console.log(JSON.stringify((0,eval)("("+s.slice(a+11,b+3).replace(/;$/,"")+")")));
"""

def english():
    out = subprocess.run(["node", "-e", DUMP], cwd=ROOT, capture_output=True, text=True, encoding="utf8", check=True).stdout
    return json.loads(out)

def holes(t):
    return sorted(re.findall(r"\{\w+\}", t))

def build(code, en, keys):
    rows = {}
    for n, line in enumerate(open(os.path.join(SRC, code + ".txt"), encoding="utf8").read().split("\n"), 1):
        if not line.strip():
            continue
        m = re.match(r"(\d+)\|(.*)$", line)
        if not m:
            raise SystemExit(f"{code}.txt line {n}: expected N|text")
        i = int(m.group(1))
        if not 1 <= i <= len(keys):
            raise SystemExit(f"{code}.txt line {n}: number {i} is not in the English list")
        rows[i] = m.group(2).replace("\\n", "\n")
    table, problems = {}, []
    for i, k in enumerate(keys, 1):
        t = rows.get(i)
        if not t:
            problems.append(f"{code}: missing {i}|{k}")
            continue
        if holes(t) != holes(en[k]):
            problems.append(f"{code}: {i}|{k} placeholders differ: {holes(en[k])} vs {holes(t)}")
        if t.count("\n") != en[k].count("\n"):
            problems.append(f"{code}: {i}|{k} line breaks differ")
        table[k] = t
    return table, problems

def main(codes):
    en = english(); keys = list(en)
    os.makedirs(OUT, exist_ok=True)
    codes = codes or sorted(f[:-4] for f in os.listdir(SRC) if f.endswith(".txt"))
    bad = 0
    for c in codes:
        table, problems = build(c, en, keys)
        for p in problems[:8]:
            print(p)
        bad += len(problems)
        if not problems:
            with open(os.path.join(OUT, c + ".json"), "w", encoding="utf8", newline="\n") as f:
                json.dump(table, f, ensure_ascii=False, indent=0)
            print(f"{c}: ok ({len(table)} texts)")
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main(sys.argv[1:])
