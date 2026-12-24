"""Real Dispatcher against scripted speakers. Measures bad splits (a request that ends in the middle of a sentence) and the wait after the last word."""
import asyncio, sys, time, itertools, json, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import conversation as c
from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame, VADUserStoppedSpeakingFrame

TEXT = {  # (pieces split where a speaker might hesitate, ends sentence)
 "en": [["I would like to book a table", "for four people", "at eight pm tomorrow"], ["I want to go to the market and", "buy some vegetables for dinner"], ["Can you tell me where", "the nearest pharmacy is"]],
 "hi": [["मुझे कल सुबह", "डॉक्टर से मिलना है"], ["मैं बाज़ार जाकर", "कुछ सब्ज़ियाँ खरीदना चाहता हूँ"], ["क्या आप मुझे बता सकते हैं", "कि सबसे पास की दवाई की दुकान कहाँ है"]],
 "te": [["నాకు రేపు ఉదయం", "డాక్టర్‌ని కలవాలి"], ["నేను మార్కెట్‌కి వెళ్లి", "కొన్ని కూరగాయలు కొనాలి"], ["దగ్గరలో మందుల షాప్", "ఎక్కడ ఉందో చెప్పగలరా"]],
}
END = {"en": ".", "hi": "।", "te": "."}
PROFILE = {"fast": [0.25, 0.35], "normal": [0.6, 0.8], "slow": [1.2, 1.7]}  # pause lengths inside a sentence (cycled)
import os
SCALE = json.loads(os.getenv("SCALES", "{\"fast\": 0.7, \"normal\": 1.0, \"slow\": 1.8}"))
REC = {"en": (0.3, float(os.getenv("DG_DELAY","0.2"))), "hi": (0.3, float(os.getenv("DG_DELAY","0.2"))), "te": (0.5, float(os.getenv("SV_DELAY","0.8")))}  # (recogniser cuts at this silence, delivers this long after the group ended)
VAD_STOP = 0.2
START_LAG = float(os.getenv("START_LAG", "0.2"))  # the voice detector (Silero, start_secs 0.2) needs 0.2 s of voice before it says "talking again": a pause is only seen as over this much later (update DN; before, 0)
TURN_TIMER = float(os.getenv("SIM_TURN")) if os.getenv("SIM_TURN") else None  # seconds of silence Pipecat's turn timer waits after the voice detector's stop (real: 0.5)

async def scenario(lang, speaker, setting, punct, sent_idx, rec_override=None, params=None):
    p = dict(after_stop=0.2, fallback=0.9, patience=1.2, extra=0.45, max_hold=15.0); p.update(params or {})
    seat = c.Seat(lang=lang, hears="en" if lang != "en" else "hi")
    warm = p.pop("warm", False)  # the recogniser has already shown in this call that it puts full stops (after the call's first sentence it has)
    d = c.Dispatcher(seat, **p)
    if warm: d._pieces, d._punctuated = 4, 2
    sent = []
    async def cap(frame, direction=None):
        if hasattr(frame, "context"): sent.append((time.monotonic(), frame.context.messages[-1]["content"]))
    d.push_frame = cap
    d.scale = SCALE[setting]
    pieces = TEXT[lang][sent_idx]
    pauses = PROFILE.get(speaker) or [float(speaker[1:])] * 2  # "p0.65": every pause inside the sentence is exactly 0.65 s (used by tolerance_scan.py)
    t = 0.0; segs = []
    for i, txt in enumerate(pieces):
        dur = 0.32 * len(txt.split()); segs.append([t, t + dur, txt])
        t += dur + (pauses[i % 2] if i < len(pieces) - 1 else 0)
    rec_gap, rec_delay = rec_override or REC[lang]
    groups = [[segs[0]]]
    for s in segs[1:]:
        (groups[-1].append(s) if s[0] - groups[-1][-1][1] < rec_gap else groups.append([s]))
    events = []
    if TURN_TIMER is None:  # the older model: a "stopped" event 0.2 s after every pause
        for i, s in enumerate(segs):
            events.append((s[0] + (START_LAG if i else 0.0), "start")); gap_after = (segs[i+1][0] - s[1]) if i + 1 < len(segs) else 99
            if gap_after >= VAD_STOP: events.append((s[1] + VAD_STOP, "stop"))
    else:  # as in the real pipeline: the voice detector's stop after 0.2 s, the turn ends only after TURN_TIMER more of silence (and once words exist)
        turn_open = False
        for i, s in enumerate(segs):
            if not turn_open: events.append((s[0] + (START_LAG if i else 0.0), "start")); turn_open = True
            gap_after = (segs[i+1][0] - s[1]) if i + 1 < len(segs) else 99
            if gap_after >= VAD_STOP: events.append((s[1] + VAD_STOP, "vadstop"))
            if gap_after >= VAD_STOP + TURN_TIMER:
                last_words = s[1] + rec_override[1] if rec_override else s[1] + REC[lang][1]
                events.append((max(s[1] + VAD_STOP + TURN_TIMER, last_words if i + 1 == len(segs) else 0), "stop")); turn_open = False
    for gi, g in enumerate(groups):
        last = gi == len(groups) - 1
        txt = " ".join(x[2] for x in g)
        if punct == "eager" or (punct == "ideal" and last): txt += END[lang]
        events.append((g[-1][1] + rec_delay, ("words", txt)))
    events.sort(key=lambda e: e[0])
    t0 = time.monotonic()
    for at, ev in events:
        await asyncio.sleep(max(0, t0 + at - time.monotonic()))
        if ev == "start": await d.process_frame(UserStartedSpeakingFrame(), None)
        elif ev == "vadstop": await d.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2, timestamp=0.0), None)
        elif ev == "stop": await d.process_frame(UserStoppedSpeakingFrame(), None)
        else: seat.spoken.append(ev[1]); d.seat.on_words()
    end_voice = segs[-1][1]
    await asyncio.sleep(max(0, t0 + end_voice + 8 - time.monotonic()))
    full = " ".join(pieces)
    bad = 0; texts = [x[1] for x in sent]
    for tx in texts:
        if not tx.rstrip().rstrip(END[lang] + ".").endswith(pieces[-1].split()[-1]): bad += 1  # a request that does not end with the real last word of the sentence
    lat = (sent[-1][0] - t0 - end_voice) if sent else None
    return dict(lang=lang, speaker=speaker, setting=setting, punct=punct, sent=sent_idx, requests=len(sent), bad_splits=bad, wait_after_last_word=None if lat is None else round(lat, 2))

async def main(params=None, out=None):
    jobs = []
    for lang in ("en", "hi", "te"):
        for speaker in PROFILE:
            for setting in SCALE:
                for punct in (["ideal", "eager"] + (["none"] if lang != "en" else [])):
                    for si in range(3):
                        jobs.append(scenario(lang, speaker, setting, punct, si, params=params))
    res = await asyncio.gather(*jobs)
    json.dump(res, open(out or "/tmp/sim_out.json", "w"))
    return res

if __name__ == "__main__":
    params = json.loads(sys.argv[1]) if len(sys.argv) > 1 else None
    out = sys.argv[2] if len(sys.argv) > 2 else None
    asyncio.run(main(params, out))
