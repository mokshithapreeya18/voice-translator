// "My voice": enrol once, before the call. Everything is defensive: a failure never disturbs a call (the normal voice simply speaks).
import { toWav } from "./wav.js";
const KEY = "voiceClones";
// Update GB: one recording, in any language, is "My voice" and is used for every language. It is stored under one key, ANY.
export const ANY = "any";
const LANGS = [ANY];
const TEXT_LANGS = ["en", "hi", "te"]; // the languages the consent text is written in

// { en?: { voice_id, delete_token, created (ms), use (bool) }, ... }. Voice ids are not secret; the delete token is kept only on this device.
export function loadClones(ttlHours = 0) {
  try {
    const p = JSON.parse(localStorage.getItem(KEY) || "{}");
    const out = {};
    for (const l of LANGS) {
      const c = p && p[l];
      if (!c || typeof c.voice_id !== "string" || !c.voice_id) continue;
      const created = Number(c.created) || 0;
      if (ttlHours > 0 && created && Date.now() - created > ttlHours * 3600e3) continue; // expired on the server too
      out[l] = { voice_id: c.voice_id.slice(0, 80), delete_token: typeof c.delete_token === "string" ? c.delete_token.slice(0, 200) : "", created, use: c.use !== false };
    }
    return out;
  } catch { return {}; }
}
export function saveClones(c) {
  try { localStorage.setItem(KEY, JSON.stringify(c)); } catch { /* private mode: lasts until the page closes */ }
  return c;
}

// Start-request field: the voice, if the person switched it on. The server key "all" means every language.
export function cloneBody(c) {
  return c && c[ANY] && c[ANY].use !== false && c[ANY].voice_id ? { clones: { all: c[ANY].voice_id } } : {};
}
export function clonesLine(c) {
  return `CLONES: ${c && c[ANY] ? `my voice ${c[ANY].use !== false ? "on (all languages)" : "off"}` : "none"}`;
}

// The server's `cloning` block, read tolerantly. null = no cloning on this server.
export function normalizeCloning(raw) {
  try {
    if (!raw || typeof raw !== "object") return null;
    const txt = (o) => { const r = {}; if (o && typeof o === "object") for (const l of TEXT_LANGS) if (typeof o[l] === "string") r[l] = o[l].slice(0, 600); return r; };
    const num = (v, d) => (Number.isFinite(Number(v)) && Number(v) > 0 ? Number(v) : d);
    return {
      enabled: raw.enabled === true, min: num(raw.min_secs, 10), max: num(raw.max_secs, 20), ttl: num(raw.ttl_hours, 24),
      passage: txt(raw.passage), consent: txt(raw.consent),
      priceNote: typeof raw.price_note === "string" ? raw.price_note.slice(0, 160) : "", reason: typeof raw.reason === "string" ? raw.reason.slice(0, 160) : "",
    };
  } catch { return null; }
}

// Server answer -> a reason key the screen turns into one plain line.
export function cloneFail(status, code) {
  if (status === 400) return ({ bad_audio: "bad", too_short: "short", too_long: "long", silent: "silent", no_consent: "consent" })[code] || "bad";
  if (status === 429) return code === "daily_limit" ? "daily" : "slow";
  if (status === 503) return "off";
  if (status === 502) return "failed";
  return "failed";
}

async function post(url, init, ms = 45000) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), ms);
  try { return await fetch(url, { ...init, signal: ctl.signal, cache: "no-store" }); } finally { clearTimeout(timer); }
}
const offlineReason = () => (typeof navigator !== "undefined" && navigator.onLine === false ? "offline" : "failed");

// Upload the recording. Resolves { ok:true, clone } or { ok:false, reason }. Never throws, never retries by itself.
export async function createClone(botUrl, wav, lang) {
  try {
    const q = new URLSearchParams({ language: lang, consent: "yes" });
    const r = await post(`${botUrl}/voice-clone/create?${q}`, { method: "POST", headers: { "Content-Type": "audio/wav" }, body: new Blob([wav], { type: "audio/wav" }) });
    let j = {};
    try { j = await r.json(); } catch { /* no JSON body */ }
    if (!r.ok) return { ok: false, reason: cloneFail(r.status, String(j.error || "")) };
    if (!j.voice_id) return { ok: false, reason: "failed" };
    return { ok: true, clone: { voice_id: String(j.voice_id), delete_token: String(j.delete_token || ""), created: Date.now(), use: true }, ttl: Number(j.expires_in_hours) || 0 };
  } catch { return { ok: false, reason: offlineReason() }; }
}
// Delete on the server. The local copy is always forgotten by the caller, whatever this says (the server also deletes by itself after the limit).
export async function deleteClone(botUrl, c) {
  try {
    const r = await post(`${botUrl}/voice-clone/${encodeURIComponent(c.voice_id)}`, { method: "DELETE", headers: { "X-Delete-Token": c.delete_token || "" } }, 10000);
    return r.ok;
  } catch { return false; }
}

// Hear the saved voice: one short sentence from the server, played once per tap.
let audio = null, lastUrl = null;
export function stopClonePreview() { try { if (audio) audio.pause(); } catch { /* ignore */ } }
export async function playClonePreview(botUrl, voiceId) {
  try {
    stopClonePreview();
    const r = await post(`${botUrl}/voice-clone/preview`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ voice_id: voiceId }) }, 20000);
    if (!r.ok) { let j = {}; try { j = await r.json(); } catch { /* none */ } return { ok: false, reason: cloneFail(r.status, String(j.error || "")) }; }
    const blob = await r.blob();
    if (!blob.size) return { ok: false, reason: "failed" };
    if (lastUrl) { try { URL.revokeObjectURL(lastUrl); } catch { /* ignore */ } }
    lastUrl = URL.createObjectURL(blob);
    if (!audio) audio = new Audio();
    audio.src = lastUrl;
    await audio.play();
    return { ok: true };
  } catch { return { ok: false, reason: offlineReason() }; }
}

// Microphone recorder. Asks for the microphone only when called (a tap). Resolves { stop(): Promise<{wav, secs, silent}>, cancel() }.
const WORKLET = "class R extends AudioWorkletProcessor{process(i){const c=i[0]&&i[0][0];if(c)this.port.postMessage(c.slice(0));return true}}registerProcessor('clone-rec',R)";
export async function startRecorder({ onLevel, onSecs } = {}) {
  // Echo cancellation and noise suppression OFF (they smear the voice); only gain control stays on so a quiet phone still works.
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: true, channelCount: 1 } });
  const Ctx = window.AudioContext || window.webkitAudioContext;
  const ctx = new Ctx();
  try { await ctx.resume(); } catch { /* ignore */ }
  const src = ctx.createMediaStreamSource(stream);
  const chunks = []; let total = 0; let node = null; let sink = null;
  const feed = (f) => {
    chunks.push(f); total += f.length;
    let s = 0; for (let i = 0; i < f.length; i++) s += f[i] * f[i];
    if (onLevel) onLevel(Math.min(1, Math.sqrt(s / f.length) * 5));
    if (onSecs) onSecs(total / ctx.sampleRate);
  };
  let usedWorklet = false;
  try {
    if (ctx.audioWorklet && typeof Blob !== "undefined") {
      const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
      await ctx.audioWorklet.addModule(url);
      URL.revokeObjectURL(url);
      node = new AudioWorkletNode(ctx, "clone-rec");
      node.port.onmessage = (e) => feed(e.data);
      usedWorklet = true;
    }
  } catch { node = null; }
  sink = ctx.createGain(); sink.gain.value = 0; // keeps the graph running without playing the microphone out loud
  if (!usedWorklet) {
    node = ctx.createScriptProcessor(4096, 1, 1); // older browsers
    node.onaudioprocess = (e) => feed(new Float32Array(e.inputBuffer.getChannelData(0)));
  }
  src.connect(node); node.connect(sink); sink.connect(ctx.destination);
  let done = false;
  const close = () => { if (done) return; done = true; try { node.disconnect(); src.disconnect(); } catch { /* ignore */ } try { stream.getTracks().forEach((t) => t.stop()); } catch { /* ignore */ } try { ctx.close(); } catch { /* ignore */ } };
  return {
    cancel: close,
    stop: async () => {
      const rate = ctx.sampleRate; close();
      const all = new Float32Array(total); let o = 0;
      for (const c of chunks) { all.set(c, o); o += c.length; }
      return toWav(all, rate);
    },
  };
}
