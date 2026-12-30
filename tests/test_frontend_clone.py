"""My voice (cloning): strings in all three languages, wiring in the page, and the logic of wav.js / clone.js run with node
(WAV file layout, downsampling, silence check, stored clones and expiry, request body, report line, error mapping, upload and delete calls)."""
import pathlib
import re
import shutil
import subprocess

import pytest

SRC = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "src"
KEYS = ["clTitle", "clIntro", "clWho", "clSetUp", "clLocked", "clLockedNote", "clStepOf", "clQuiet", "clQuietHint", "clOkTitle", "clConsentDefault",
        "clPrivacy", "clRead", "clNext", "clCancel", "clRecord", "clStop", "clRecording", "clKeepGoing", "clEnough", "clListen", "clAgain", "clSave",
        "clSaving", "clReady", "clUse", "clHear", "clDelete", "clFallback", "clLiveNote", "clOff", "clOffKey", "clNoMic", "clSilent", "clShort", "clLong", "clBad",
        "clNoConsentErr", "clSlow", "clDaily", "clOffErr", "clFailed", "clOffline", "clSayAny", "clSayAnyHint"]


def table(name: str) -> str:
    text = (SRC / "strings.js").read_text(encoding="utf-8")
    start = text.index(f"const {name} = {{")
    return text[start:text.index("\n};", start)]


@pytest.mark.parametrize("lang", ["en", "hi", "te"])
def test_clone_strings_exist_in_every_language(lang):
    body = table(lang)
    for k in KEYS:
        assert re.search(rf"^\s+{k}: \"[^\"]+\",", body, re.M), f"{k} missing in {lang}"


def test_clone_keys_used_in_components_exist():
    used = set(re.findall(r'\bt\("(cl[A-Za-z]+)"', (SRC / "CloneCard.jsx").read_text(encoding="utf-8") + (SRC / "VoicePicker.jsx").read_text(encoding="utf-8")))
    used.discard("closeSheet")
    assert used <= set(KEYS), used - set(KEYS)


def test_wiring_in_the_page():
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    assert "cloneBody(clonesRef.current)" in app and "clonesLine(" in app and "onCloneSaved={cloneSaved}" in app
    assert 'lang: lang === "any" ? "all" : lang, voice_id: voiceId' in app          # mid-call set-voice (update GB: one voice for every language)
    card = (SRC / "CloneCard.jsx").read_text(encoding="utf-8")
    assert 'type="checkbox"' in card and "disabled={!agreed}" in card   # consent gate: Next is off until ticked
    assert "getUserMedia" not in card                                   # the microphone is only asked for inside startRecorder, on a tap
    assert "echoCancellation: false" in (SRC / "clone.js").read_text(encoding="utf-8")


NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_clone_logic_with_node(tmp_path):
    (tmp_path / "wav.mjs").write_text((SRC / "wav.js").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "clone.mjs").write_text((SRC / "clone.js").read_text(encoding="utf-8").replace('"./wav.js"', '"./wav.mjs"'), encoding="utf-8")
    script = tmp_path / "t.mjs"
    script.write_text(r"""
import assert from "node:assert/strict";
const store = {};
globalThis.localStorage = { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: (k) => { delete store[k]; } };
const W = await import("./wav.mjs");
const C = await import("./clone.mjs");
// WAV: header fields and sample values
const sine = new Float32Array(48000).map((_, i) => 0.5 * Math.sin(2 * Math.PI * 440 * i / 48000));
const out = W.toWav(sine, 48000);
const v = new DataView(out.wav);
const tag = (o) => String.fromCharCode(v.getUint8(o), v.getUint8(o + 1), v.getUint8(o + 2), v.getUint8(o + 3));
assert.equal(tag(0), "RIFF"); assert.equal(tag(8), "WAVE"); assert.equal(tag(36), "data");
assert.equal(v.getUint16(22, true), 1); assert.equal(v.getUint32(24, true), 16000); assert.equal(v.getUint16(34, true), 16);
assert.equal(v.getUint32(40, true), out.wav.byteLength - 44); assert.ok(Math.abs(out.secs - 1) < 0.01); assert.equal(out.silent, false);
assert.equal(W.toWav(new Float32Array(32000), 16000).silent, true);                // silence is caught before upload
assert.equal(W.downsample(new Float32Array(0), 48000).length, 0);
assert.equal(W.encodeWav(Float32Array.of(2, -2)).byteLength, 48);                  // out-of-range samples are clipped, not wrapped
assert.equal(new DataView(W.encodeWav(Float32Array.of(2, -2))).getInt16(44, true), 32767);
// stored clones
const now = Date.now();
store.voiceClones = JSON.stringify({ any: { voice_id: "svc-1", delete_token: "t", created: now, use: true }, en: { voice_id: "svc-old" } });
assert.deepEqual(Object.keys(C.loadClones()), ["any"]);                             // update GB: one voice for every language; the old per-language copies are ignored
store.voiceClones = JSON.stringify({ any: { voice_id: "svc-2", created: now - 30 * 3600e3 } });
assert.deepEqual(Object.keys(C.loadClones(24)), []);                                // the 30-hour-old one has expired (limit 24 h)
store.voiceClones = JSON.stringify({ any: { voice_id: 5 } }); assert.deepEqual(C.loadClones(), {});   // bad rows ignored
store.voiceClones = "{nope"; assert.deepEqual(C.loadClones(), {});
assert.deepEqual(C.cloneBody({ any: { voice_id: "svc-1", use: true } }), { clones: { all: "svc-1" } });   // one voice, every language
assert.deepEqual(C.cloneBody({ any: { voice_id: "svc-1", use: false } }), {});
assert.deepEqual(C.cloneBody({}), {});
assert.equal(C.clonesLine({ any: { voice_id: "a", use: true } }), "CLONES: my voice on (all languages)");
assert.equal(C.clonesLine({ any: { voice_id: "a", use: false } }), "CLONES: my voice off");
assert.equal(C.clonesLine({}), "CLONES: none");
// catalog block
const n = C.normalizeCloning({ enabled: true, min_secs: 10, max_secs: 20, ttl_hours: 24, passage: { en: "x", hi: "y" }, consent: { te: "z" }, price_note: "n" });
assert.equal(n.enabled, true); assert.equal(n.passage.hi, "y"); assert.equal(n.consent.te, "z"); assert.equal(n.priceNote, "n");
assert.equal(C.normalizeCloning({ enabled: "yes" }).enabled, false); assert.equal(C.normalizeCloning(null), null); assert.equal(C.normalizeCloning({}).min, 12);
// errors -> reasons
assert.equal(C.cloneFail(400, "silent"), "silent"); assert.equal(C.cloneFail(400, "too_short"), "short"); assert.equal(C.cloneFail(400, "weird"), "bad");
assert.equal(C.cloneFail(429, "daily_limit"), "daily"); assert.equal(C.cloneFail(429, "slow_down"), "slow"); assert.equal(C.cloneFail(503, ""), "off"); assert.equal(C.cloneFail(502, ""), "failed");
// upload and delete
const calls = [];
Object.defineProperty(globalThis, "navigator", { value: { onLine: true }, configurable: true, writable: true });
let reply = { ok: true, status: 200, json: async () => ({ voice_id: "svc-9", delete_token: "tk", expires_in_hours: 24 }) };
globalThis.fetch = async (url, init) => { calls.push([url, init.method, init.headers]); return reply; };
let r = await C.createClone("http://s", new ArrayBuffer(100), "hi");
assert.equal(r.ok, true); assert.equal(r.clone.voice_id, "svc-9"); assert.equal(r.clone.delete_token, "tk"); assert.equal(calls[0][0], "http://s/voice-clone/create?language=hi&consent=yes"); assert.equal(calls[0][2]["Content-Type"], "audio/wav");
reply = { ok: false, status: 400, json: async () => ({ error: "no_consent" }) };
r = await C.createClone("http://s", new ArrayBuffer(100), "hi"); assert.deepEqual(r, { ok: false, reason: "consent" });
globalThis.fetch = async () => { throw new Error("net"); };
r = await C.createClone("http://s", new ArrayBuffer(100), "hi"); assert.deepEqual(r, { ok: false, reason: "failed" });   // never throws
globalThis.fetch = async (url, init) => { calls.push([url, init.method, init.headers]); return { ok: true, status: 200 }; };
assert.equal(await C.deleteClone("http://s", { voice_id: "svc-9", delete_token: "tk" }), true);
const d = calls[calls.length - 1]; assert.equal(d[0], "http://s/voice-clone/svc-9"); assert.equal(d[1], "DELETE"); assert.equal(d[2]["X-Delete-Token"], "tk");
console.log("ok");
""", encoding="utf-8")
    res = subprocess.run([NODE, str(script)], capture_output=True, text=True, cwd=tmp_path, timeout=60)
    assert res.returncode == 0, res.stdout + res.stderr
