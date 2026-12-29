"""Voice choice and preview: strings in all three languages, wiring in the page, and the logic of voice.js run with node
(tolerant catalog reading, pruning a forgotten voice, one request per voice, 429/503 handling, report line)."""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

SRC = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "src"
KEYS = ["voiceTitle", "voiceBtn", "voiceLoading", "voiceUnavailable", "voicePreview", "voiceStop", "voiceBusy", "voiceLimited",
        "voicePreviewOff", "voiceOffline", "voicePreviewFailed", "voiceNoPreview", "voiceDefault", "voiceSpeaks", "voiceLiveAll",
        "voiceNone", "voiceNow", "voiceFemale", "voiceMale", "voiceSlow", "voiceDaily", "voiceRefused", "voiceAppliesNext",
        "voiceAppliesLive", "voiceNextCall"]


def table(name: str) -> str:
    text = (SRC / "strings.js").read_text(encoding="utf-8")
    start = text.index(f"const {name} = {{")
    return text[start:text.index("\n};", start)]


@pytest.mark.parametrize("lang", ["en", "hi", "te"])
def test_voice_strings_exist_in_every_language(lang):
    body = table(lang)
    for k in KEYS:
        assert re.search(rf"^\s+{k}: \"[^\"]+\",", body, re.M), f"{k} missing in {lang}"


def test_hindi_and_telugu_voice_texts_are_in_their_script():
    for lang, script in (("hi", r"[\u0900-\u097F]"), ("te", r"[\u0C00-\u0C7F]")):
        body = table(lang)
        for k in KEYS:
            m = re.search(rf"^\s+{k}: \"([^\"]+)\",", body, re.M)
            assert re.search(script, m.group(1)), f"{k} in {lang} is not in its own script"


def test_page_wiring():
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    assert "voiceBody(voicePrefsRef.current)" in app                  # chosen voices travel in the start request
    assert '"set-voice"' in app                                        # and change the next sentence during a call
    assert "<VoicePicker" in app and "voice-btn-top" not in app        # update FY: no Voice button in the header; a chip in the set-up area and a button in the call bar
    assert "chip-btn" in app and 't("cbVoice")' not in app and "set-live-model" in app   # update GR: the voice is chosen on the start page only
    assert 'phase === "speaking"' in app and "busy=" in app            # no previews over a spoken translation
    assert "voices: voiceLine" in app and "voices={voiceLine}" in app  # the VOICES line in saved and live developer reports
    assert "voicesLine(voicePrefsRef.current, null)" in app                                # and in the conversation history record
    dbg = (SRC / "DebugPanel.jsx").read_text(encoding="utf-8")
    assert "if (voices) L.push(voices)" in dbg
    hist = (SRC / "history.js").read_text(encoding="utf-8")
    assert "c.voices" in hist


def test_picker_is_cost_safe():
    pick = (SRC / "VoicePicker.jsx").read_text(encoding="utf-8")
    assert "autoPlay" not in pick and "autoplay" not in pick.lower()   # nothing plays by itself
    logic = (SRC / "voice.js").read_text(encoding="utf-8")
    assert "previewCache" in logic                                     # the same voice is never fetched twice in a visit
    assert "429" in logic and "503" in logic                           # limited / off are told plainly
    assert "setInterval" not in logic and "while (" not in logic and "for (;;)" not in logic  # no retry loop


NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_voice_logic_with_node(tmp_path):
    script = tmp_path / "t.mjs"
    src = (SRC / "voice.js").read_text(encoding="utf-8")
    src = src.replace('"./clone.js"', '"./clone.mjs"')
    (tmp_path / "voice.mjs").write_text(src, encoding="utf-8")
    (tmp_path / "clone.mjs").write_text((SRC / "clone.js").read_text(encoding="utf-8").replace('"./wav.js"', '"./wav.mjs"'), encoding="utf-8")
    (tmp_path / "wav.mjs").write_text((SRC / "wav.js").read_text(encoding="utf-8"), encoding="utf-8")
    script.write_text(r"""
import assert from "node:assert/strict";
const store = {};
globalThis.localStorage = { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: (k) => { delete store[k]; } };
const V = await import("./voice.mjs");
// catalog: tolerant of names, strings and bad rows
const cat = V.normalizeCatalog({ standard: { en: [{ name: "a_en_x", display_name: "A", gender: "Female" }, "b_en_y", null, {}], hi: [], te: [{ id: "k_te_c", label: "K" }] }, live: [{ id: "Kore" }], defaults: { standard: { en: "a_en_x" }, live: "Kore" }, preview: { live: false, reason: "off" } });
assert.equal(cat.standard.en.length, 2); assert.equal(cat.standard.en[0].gender, "f"); assert.equal(cat.standard.en[1].label, "b");
assert.equal(cat.defaults.standard.te, "k_te_c"); assert.equal(cat.preview.live, false); assert.equal(cat.preview.standard, true);
// the server marks its default with `default: true`; "copy" (same as the speaker) has no sample
const cat2 = V.normalizeCatalog({ standard: { en: [{ id: "x", name: "X", default: false }, { id: "y", name: "Y", default: true }], hi: [], te: [] }, live: [{ id: "copy", name: "Same", default: true }, { id: "Kore", name: "Kore" }], preview: { standard: true, live: true } });
assert.equal(cat2.defaults.standard.en, "y"); assert.equal(cat2.defaults.live, "copy"); assert.equal(cat2.live[0].noSample, true); assert.equal(cat2.live[1].noSample, false); assert.equal(cat2.standard.en[1].label, "Y");
assert.equal(V.normalizeCatalog({}), null); assert.equal(V.normalizeCatalog(null), null); assert.equal(V.normalizeCatalog("x"), null);
// prefs: only explicit choices, pruned when the voice disappears
V.saveVoicePrefs({ standard: { en: "a_en_x", hi: "gone" }, live: "Nope" });
let p = V.loadVoicePrefs(); assert.equal(p.standard.hi, "gone");
const { prefs, changed } = V.pruneVoicePrefs(p, cat); assert.equal(changed, true); assert.deepEqual(prefs, { standard: { en: "a_en_x" } });
assert.deepEqual(V.voiceBody({ standard: {} }), {}); assert.deepEqual(V.voiceBody(prefs), { voices: { en: "a_en_x" } });
assert.deepEqual(V.voiceBody({ standard: { hi: "q" }, live: "Puck" }), { voices: { hi: "q" }, live_voice: "Puck" });
store.voicePrefs = "{not json"; assert.deepEqual(V.loadVoicePrefs(), { standard: {} });
// report line
assert.equal(V.voicesLine({ standard: { en: "a_en_x" }, live: "Puck" }, cat), "VOICES: standard en=a_en_x hi=default te=k_te_c (default) ta=default bn=default mr=default gu=default kn=default ml=default pa=default or=default | live Puck");
assert.equal(V.voicesLine({ standard: {} }, null), "VOICES: standard en=default hi=default te=default ta=default bn=default mr=default gu=default kn=default ml=default pa=default or=default | live default");
// previews: one request per voice, errors mapped, never thrown
let calls = [];
globalThis.URL.createObjectURL = () => "blob:x";
globalThis.Audio = class { constructor() { this.src = ""; } pause() {} play() { return Promise.resolve(); } };
const setNav = (v) => Object.defineProperty(globalThis, "navigator", { value: v, configurable: true, writable: true });
setNav({ onLine: true });
let status = 200;
globalThis.fetch = async (url) => { calls.push(url); return { ok: status === 200, status, headers: { get: () => "audio/wav" }, blob: async () => ({ size: 10 }), json: async () => { throw new Error("no json"); } }; };
let r = await V.playPreview("http://x", "standard", "hi", "v1"); assert.equal(r.ok, true);
V.stopPreview(); r = await V.playPreview("http://x", "standard", "hi", "v1"); assert.equal(r.ok, true);
assert.equal(calls.length, 1, "the same voice is fetched once");
assert.ok(calls[0].includes("engine=standard") && calls[0].includes("lang=hi") && calls[0].includes("voice=v1"));
V.stopPreview(); await V.playPreview("http://x", "live", "hi", "Kore"); assert.ok(calls[1].includes("engine=live") && calls[1].includes("lang=hi"));  // a Live sample is in the language translated into
assert.deepEqual([V.failReason(429, "slow_down"), V.failReason(429, "daily_limit"), V.failReason(429, ""), V.failReason(503, "preview_off"), V.failReason(502, "voice_refused"), V.failReason(502, "preview_failed"), V.failReason(400, "unknown_voice"), V.failReason(500, "")], ["slow", "daily", "limited", "off", "refused", "failed", "unknown", "failed"]);
status = 429; V.stopPreview(); r = await V.playPreview("http://x", "standard", "en", "z"); assert.equal(r.ok, false); assert.equal(r.reason, "limited");
status = 503; r = await V.playPreview("http://x", "standard", "en", "z2"); assert.equal(r.reason, "off");
status = 500; r = await V.playPreview("http://x", "standard", "en", "z3"); assert.equal(r.reason, "failed");
assert.equal(calls.length, 5, "an error is not retried");
globalThis.fetch = async () => { throw new TypeError("net"); }; setNav({ onLine: false });
r = await V.playPreview("http://x", "standard", "en", "z4"); assert.deepEqual(r, { ok: false, reason: "offline" });
console.log("ok");
""", encoding="utf-8")
    out = subprocess.run([NODE, str(script)], capture_output=True, text=True, cwd=tmp_path, timeout=60)
    assert out.returncode == 0 and "ok" in out.stdout, out.stdout + out.stderr


def test_update_gf_live_voices_are_the_ones_of_the_model_in_use():
    """Only Gemini has voices to choose; OpenAI's translate model has none. The Voice window shows the voices of the model in use (nothing is switched
    behind the person's back), and a model with no voice choice shows no Voice button at all."""
    voice_js = (SRC / "voice.js").read_text(encoding="utf-8")
    picker = (SRC / "VoicePicker.jsx").read_text(encoding="utf-8")
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    assert 'voiceModels = providers.filter((m) => m === "gemini"' in voice_js
    assert "modelHasVoices = voiceModels.includes(liveModel)" in picker and "onUseModel" not in picker and "vp-off" not in picker
    assert "onUseModel" not in app and "includes(liveModel)" in app
    assert "!(engine === \"direct\" && noLiveVoices)" in app and "toggleMultiInCall" in app


def test_voice_chip_uses_my_language_in_two_devices():
    src = open("frontend/src/App.jsx", encoding="utf-8").read()
    assert '(mode === "room" ? source : target) || target' in src


def test_invite_has_copy_code_and_visible_code():
    src = open("frontend/src/App.jsx", encoding="utf-8").read()
    assert "copyCode" in src and "invite-code-big" in src and "invite-code-chip" not in src  # one Share button; the code lives inside its window
    st = open("frontend/src/strings.js", encoding="utf-8").read()
    assert st.count("copyCode:") == 3 and st.count("codeCopied:") == 3


def test_language_cards_labelled_and_multi_is_a_switch_not_a_button():
    src = open("frontend/src/App.jsx", encoding="utf-8").read()
    assert 't("labelISpeak")' in src and 't("labelTheyHear")' in src
    assert "function MultiRow" in src and "<Toggle" in src  # Toggle is the Astryx switch
    assert "multi-chip" not in src and 'onClick={toggleMultiInCall} title' not in src  # no "Any language" button in the setup options or the call bar
    st = open("frontend/src/strings.js", encoding="utf-8").read()
    for k in ("labelISpeak:", "labelTheyHear:", "multiOn:", "histTabChat:", "histTabTimes:"):
        assert st.count(k) == 3, k


def test_saved_conversation_keeps_timings_and_has_two_tabs():
    h = open("frontend/src/history.js", encoding="utf-8").read()
    assert "timingBits" in h and "timingsCsv" in h and "timingLog" in h
    v = open("frontend/src/History.jsx", encoding="utf-8").read()
    assert "oneView" in v and "historyFullText" in v and "debugStats(timingLog(c))" in v and "timesTab" not in v  # update HS: one view, timings on each sentence


def test_connecting_can_be_cancelled_and_mic_loader_times_out():  # update HC
    src = (ROOT / "frontend" / "src" / "App.jsx").read_text() if "ROOT" in globals() else open("frontend/src/App.jsx").read()
    assert "cancelConnect" in src and "cancel-connect" in src
    assert "timed out" in src and "Promise.race" in src
    assert 'label={t("closeSheet")}' in src


def test_own_name_is_not_given_to_the_recogniser_as_a_keyterm():
    import re
    src = (pathlib.Path(__file__).resolve().parents[1] / "frontend" / "src" / "App.jsx").read_text(encoding="utf-8")
    line = next(l for l in src.splitlines() if "const termsList" in l)
    assert "myNameRef" not in line and "peerNameRef" not in line
