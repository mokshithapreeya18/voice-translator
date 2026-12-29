"""The longest silent pause inside a sentence that the real Dispatcher still joins, found by trying pauses of 0.1 s steps.

Each case runs the real Dispatcher against a scripted speaker whose every pause inside the sentence is exactly the same length, with the real
event order of the pipeline: the voice detector's stop 0.2 s after the voice, Pipecat's turn timer 0.5 s after that, the recogniser's words
after its own delay, and the "talking again" event 0.2 s after the voice really resumes (START_LAG).

  python scripts/tolerance_scan.py [out.json]

"Joined" means one request that ends with the real last word. Cases:
  eager   the recogniser puts a full stop at every pause (the worst case: the text looks finished, only the first wait protects)
  ideal   no full stop until the very end (the text looks unfinished, the first and the second wait protect)
Numbers printed are seconds of silence. This is a simulation of the app's own logic, not a measurement of people."""
import asyncio, json, os, sys
os.environ.setdefault("SIM_TURN", "0.5")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simulate_waits as sw

PARAMS = {"extra": float(os.getenv("INDIC_EXTRA_WAIT", "0.2")), "fallback": 0.9}
PAUSES = [round(0.3 + 0.1 * i, 1) for i in range(0, 38)]  # 0.3 .. 4.0 s


async def scan(lang: str, setting: str, punct: str, sent_idx: int):
    # "ideal" = a recogniser that puts a full stop only where a sentence really ends and has already shown that in this call (warm)
    # "none"  = a recogniser that never puts a full stop (some Hindi and Telugu output): every text is judged finished
    params = {**PARAMS, **({"warm": True} if punct == "ideal" else {})}
    jobs = [sw.scenario(lang, f"p{p}", setting, punct, sent_idx, params=dict(params)) for p in PAUSES]
    res = await asyncio.gather(*jobs)
    joined = [p for p, r in zip(PAUSES, res) if r["bad_splits"] == 0 and r["requests"] == 1]
    # the longest pause below the first one that splits (a later "joined" pause that is only luck is not counted)
    longest = 0.0
    for p, r in zip(PAUSES, res):
        if r["bad_splits"] == 0 and r["requests"] == 1:
            longest = p
        else:
            break
    return {"lang": lang, "setting": setting, "punct": punct, "sentence": sent_idx, "longest_joined_pause": longest}


async def main(out):
    rows = []
    for lang in ("en", "hi", "te"):
        for setting in sw.SCALE:
            for punct in ("eager", "ideal") + (("none",) if lang != "en" else ()):
                rows.append(await scan(lang, setting, punct, 0))
    json.dump(rows, open(out, "w"), indent=1)
    print("lang setting  | full stop at every pause (worst case) | full stop only where a sentence ends | recogniser never writes a full stop")
    for lang in ("en", "hi", "te"):
        for setting in sw.SCALE:
            def g(k):
                r = next((r for r in rows if r["lang"] == lang and r["setting"] == setting and r["punct"] == k), None)
                return f"{r['longest_joined_pause']:.1f} s" if r else "n/a"
            print(f"{lang} {setting:6} | {g('eager')} | {g('ideal')} | {g('none')}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/tolerance_scan.json"))
