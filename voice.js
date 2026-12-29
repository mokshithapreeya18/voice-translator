// Voice choice: which voice speaks the translation. Everything here is defensive: a failed fetch, a full store or an unknown
// catalog shape must never disturb a call (the server then simply uses its default voices).
import { normalizeCloning } from "./clone.js";
const KEY = "voicePrefs";
export const SARVAM_LANGS = ["en", "hi", "te", "ta", "bn", "mr", "gu", "kn", "ml", "pa", "or"]; // the eleven languages Sarvam speaks (update FY): the only ones a voice can be copied for
export const STD_LANGS = [...SARVAM_LANGS, "es", "nl", "fr", "de", "it", "ja", "pt", "ru", "bg", "ca", "zh", "hr", "cs", "da", "et", "fi", "el", "hu", "id", "ko", "lv", "lt", "ms", "no", "pl", "ro", "sk", "sl", "sv", "tl", "tr", "uk", "ur", "vi"]; // update GQ: and every other language Deepgram speaks (Aura-2 or Flux)
export const CLONE_LANGS = ["en", "hi", "te"];                                                  // the languages a voice copy can speak

// What the person chose: { standard: { en?: id, hi?: id, te?: id }, live?: name }. Only explicit choices are stored, so "default" stays default.
export function loadVoicePrefs() {
  try {
    const p = JSON.parse(localStorage.getItem(KEY) || "{}");
    const std = {};
    for (const l of STD_LANGS) if (p && p.standard && typeof p.standard[l] === "string" && p.standard[l]) std[l] = p.standard[l].slice(0, 80);
    const out = { standard: std };
    if (p && typeof p.live === "string" && p.live) out.live = p.live.slice(0, 80);
    return out;
  } catch { return { standard: {} }; }
}
export function saveVoicePrefs(p) {
  try { localStorage.setItem(KEY, JSON.stringify(p)); } catch { /* private mode or full: the choice just lasts until the page closes */ }
  return p;
}

// The body fields for the start request: only chosen voices; the server fills in the rest.
export function voiceBody(p) {
  const out = {};
  if (p && p.standard && Object.keys(p.standard).length) out.voices = { ...p.standard };
  if (p && p.live) out.live_voice = p.live;
  return out;
}

// Tolerant reading of the server's catalog: field names may differ a little. Returns null when nothing usable arrived.
export function normalizeCatalog(raw) {
  try {
    if (!raw || typeof raw !== "object") return null;
    const item = (v) => {
      if (typeof v === "string") return { id: v, label: v.split("_")[0], style: "", gender: "" };
      if (!v || typeof v !== "object") return null;
      const id = v.id || v.name || v.voice || v.speaker;
      if (!id || typeof id !== "string") return null;
      const g = String(v.gender || "").toLowerCase();
      return { id, label: String(v.label || v.display_name || v.name || id).slice(0, 40), style: String(v.style || v.description || "").slice(0, 60), gender: g.startsWith("f") ? "f" : g.startsWith("m") ? "m" : "", isDefault: v.default === true, noSample: id === "copy", provider: v.provider === "deepgram" ? "deepgram" : "sarvam", recommended: v.recommended === true };
    };
    const list = (a) => (Array.isArray(a) ? a.map(item).filter(Boolean) : []);
    const std = raw.standard && typeof raw.standard === "object" ? raw.standard : {};
    const standard = {};
    for (const l of STD_LANGS) standard[l] = list(std[l]);
    const live = list(raw.live);
    const d = raw.defaults && typeof raw.defaults === "object" ? raw.defaults : {};
    const ds = d.standard && typeof d.standard === "object" ? d.standard : {};
    // The default is the row the server marked `default: true` (or an explicit `defaults` block); the first row otherwise.
    const flagged = (a) => a.find((v) => v.isDefault)?.id || a[0]?.id || "";
    const defaults = { standard: {}, live: typeof d.live === "string" ? d.live : flagged(live) };
    for (const l of STD_LANGS) defaults.standard[l] = typeof ds[l] === "string" ? ds[l] : flagged(standard[l]);
    const pv = raw.preview && typeof raw.preview === "object" ? raw.preview : {};
    const preview = { standard: pv.standard !== false, live: pv.live !== false, reason: typeof pv.reason === "string" ? pv.reason.slice(0, 160) : "" };
    if (!live.length && !STD_LANGS.some((l) => standard[l].length)) return null;
    const providers = Array.isArray(raw.live_providers) ? raw.live_providers.filter((x) => x === "gemini" || x === "openai") : ["gemini"];
    // Update GF: which Live models offer a voice to choose. Gemini does (its own list, and "same as the speaker"); OpenAI's translate model has no voice setting at all.
    const voiceModels = providers.filter((m) => m === "gemini" && live.length > 0);
    return { standard, live, defaults, preview, cloning: normalizeCloning(raw.cloning), providers, voiceModels };
  } catch { return null; }
}

// Forget a saved voice the catalog no longer has (the default is used instead).
export function pruneVoicePrefs(p, cat) {
  if (!cat) return { prefs: p, changed: false };
  let changed = false;
  const std = {};
  for (const l of STD_LANGS) {
    const id = p.standard?.[l];
    if (!id) continue;
    if (cat.standard[l].some((v) => v.id === id)) std[l] = id; else changed = true;
  }
  const out = { standard: std };
  if (p.live) { if (cat.live.some((v) => v.id === p.live)) out.live = p.live; else changed = true; }
  return { prefs: out, changed };
}

let zoneNow = "india"; // update GQ: the region the page chose (the server lists the voices of that region)
export function setVoiceZone(z) { z = z === "us" ? "us" : "india"; if (z !== zoneNow) { zoneNow = z; catalogCache = null; } }
let catalogCache = null; // one fetch per page visit (it is free, but there is no reason to repeat it)
export async function fetchCatalog(botUrl, { force = false } = {}) {
  if (catalogCache && !force) return catalogCache;
  const r = await fetch(`${botUrl}/voices?zone=${zoneNow}`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
  if (!r.ok) throw new Error(`voices ${r.status}`);
  const cat = normalizeCatalog(await r.json());
  if (!cat) throw new Error("voices: nothing usable");
  catalogCache = cat;
  return cat;
}
export function resetCatalogCache() { catalogCache = null; }

// Previews: one tap = at most one request; the audio is kept for this visit, so the same voice never costs a second request.
const previewCache = new Map(); // key -> object URL
let player = null;              // the one audio element: only one preview plays at a time
let current = null;             // key now loading or playing
const listeners = new Set();
let state = { key: null, phase: "idle" }; // phase: idle | loading | playing
let abort = null;
const emit = (s) => { state = s; listeners.forEach((f) => { try { f(state); } catch { /* ignore */ } }); };
export const onPreview = (f) => { listeners.add(f); f(state); return () => listeners.delete(f); };
export const previewKey = (engine, lang, voice) => `${engine}|${lang || ""}|${voice}`; // a Live voice sample is spoken in the language the person translates into

export function stopPreview() {
  try { if (abort) abort.abort(); } catch { /* ignore */ }
  abort = null;
  try { if (player) { player.pause(); player.onended = null; player.onerror = null; } } catch { /* ignore */ }
  current = null;
  if (state.phase !== "idle") emit({ key: null, phase: "idle" });
}

// What the server's error means for the person: slow (too many a minute), daily (today's allowance of new samples is used),
// limited (any other 429), off (previews switched off), refused (the vendor refused this voice: reload the list), unknown (not on the list).
export function failReason(status, code) {
  if (status === 429) return code === "slow_down" ? "slow" : code === "daily_limit" ? "daily" : "limited";
  if (status === 503) return "off";
  if (status === 502) return code === "voice_refused" ? "refused" : "failed";
  if (status === 400) return "unknown";
  return "failed";
}

// Resolves to { ok: true } or { ok: false, reason: slow | daily | limited | off | refused | unknown | offline | failed }. Never throws, never retries.
export async function playPreview(botUrl, engine, lang, voice) {
  const key = previewKey(engine, lang, voice);
  if (current === key) { stopPreview(); return { ok: true, stopped: true }; } // tapping the playing one stops it
  stopPreview();
  current = key;
  try {
    let url = previewCache.get(key);
    if (!url) {
      emit({ key, phase: "loading" });
      abort = new AbortController();
      const timer = setTimeout(() => { try { abort && abort.abort(); } catch { /* ignore */ } }, 20000);
      let r;
      try {
        const q = new URLSearchParams({ engine, voice, zone: zoneNow, ...(lang ? { lang } : {}) });
        r = await fetch(`${botUrl}/voice-preview?${q}`, { signal: abort.signal, cache: "no-store" });
      } finally { clearTimeout(timer); }
      if (current !== key) return { ok: true, stopped: true }; // another tap took over meanwhile
      if (!r.ok) {
        current = null; emit({ key: null, phase: "idle" });
        let code = "";
        try { code = String((await r.json()).error || ""); } catch { /* no JSON body */ }
        return { ok: false, reason: failReason(r.status, code), code };
      }
      const type = (r.headers.get("content-type") || "").toLowerCase();
      if (type.includes("json")) { current = null; emit({ key: null, phase: "idle" }); return { ok: false, reason: "failed" }; }
      const blob = await r.blob();
      if (!blob.size) { current = null; emit({ key: null, phase: "idle" }); return { ok: false, reason: "failed" }; }
      if (current !== key) return { ok: true, stopped: true };
      url = URL.createObjectURL(blob);
      previewCache.set(key, url);
    }
    if (!player) player = new Audio();
    player.src = url;
    player.onended = () => { if (current === key) { current = null; emit({ key: null, phase: "idle" }); } };
    player.onerror = () => { if (current === key) { current = null; emit({ key: null, phase: "idle" }); } };
    emit({ key, phase: "playing" });
    await player.play();
    return { ok: true };
  } catch (e) {
    if (current === key) { current = null; emit({ key: null, phase: "idle" }); }
    if (e && e.name === "AbortError") return { ok: true, stopped: true };
    return { ok: false, reason: typeof navigator !== "undefined" && navigator.onLine === false ? "offline" : "failed" };
  }
}

// One line for the reports: VOICES: standard en=aparna_en_companion hi=... (all eleven) | live Kore (default)
export function voicesLine(p, cat) {
  const one = (chosen, def) => (chosen ? chosen : def ? `${def} (default)` : "default");
  const std = STD_LANGS.filter((l) => SARVAM_LANGS.includes(l) || p?.standard?.[l]).map((l) => `${l}=${one(p?.standard?.[l], cat?.defaults?.standard?.[l])}`).join(" ");
  return `VOICES: standard ${std} | live ${one(p?.live, cat?.defaults?.live)}`;
}
