// Developer panel: where the time goes, service by service. Everything shown is measured by the server on this call
// (its own marks, plus the timings Pipecat takes of each service) or read from the code's settings and labelled so.
// English only, on purpose: it is a tool for the people who debug the app, and for the report they can copy from it.
import { useState } from "react";
import { createPortal } from "react-dom";

const GOAL = 1.0; // seconds from "you stopped talking" to "the first translated sound". Our target, not a measurement.
const STAGES = [
  { key: "recognise", label: "Speech recognition", color: "#5eb6ff", budget: 0.25, hint: "you stopped, until the words arrived" },
  { key: "wait", label: "Built-in wait", color: "#f5a524", budget: 0.2, hint: "on purpose, so a sentence is not cut in two" },
  { key: "translate", label: "Translation", color: "#8f7bff", budget: 0.3, hint: "sentence sent, until the first translated words came back" },
  { key: "voice", label: "Voice", color: "#3ddc97", budget: 0.25, hint: "first translated words, until the first sound left the server" },
];
// Everything for the speech-to-speech engine is counted from the moment you STOPPED talking: how long you talked is not a delay.
const DIRECT = [
  { key: "after_you_stopped", label: "After you stopped, until the sound", note: "the number to compare with the 1 s goal", goal: true },
  { key: "model_wait", label: "Gemini's own time", note: "from your stop until its first voice reached our server (0 = it had already arrived while you talked)" },
  { key: "held", label: "Held on purpose by us", note: "set in our code: the voice waits until you have been quiet a moment, so it does not play in pieces" },
  { key: "text_after_stop", label: "First translated text, after you stopped", note: "negative: it appeared while you were still talking" },
];
// For the record only (counted from the start of your speech, so they include your own talking). Used by the hints and the copied report.
const DIRECT_RAW = [
  { key: "you_talked", label: "You talked", note: "your own speaking time (not a delay)" },
  { key: "hears_first_words", label: "Gemini heard your first words", note: "from the start of your speech" },
  { key: "first_translated_text", label: "First translated text", note: "from the start of your speech" },
  { key: "first_sound", label: "First translated sound", note: "from the start of your speech" },
  { key: "connection_set_up", label: "Opening the connection", note: "only when the first sentence after a pause had to open it; counted from the start of your speech" },
];
const SPEED_SCALE = { 0: 0.7, 1: 1.0, 2: 1.8 };
const SPEED_NAME = { 0: "Fast", 1: "Normally", 2: "Slowly", 3: "I tap Done" };

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const fmt = (v, d = 2) => (num(v) == null ? "n/a" : `${v.toFixed(d)} s`);
const median = (a) => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : null);
const tone = (v, budget) => (num(v) == null ? "none" : v <= budget ? "ok" : v <= budget * 2 ? "warn" : "bad");
const short = (s) => String(s || "?").replace(/^.*\./, "");

export function debugStats(log) {
  const rows = log.filter((x) => num(x.delay) != null).map((x, i) => ({
    n: i + 1, who: x.who, total: x.delay, basis: x.basis, parts: x.parts || null, vendors: x.vendors || null, server: x.server || null,
  }));
  const isDirect = (r) => r.parts && num(r.parts.first_sound) != null; // the speech-to-speech engine's marks
  const std = rows.filter((r) => r.basis !== "start" && !isDirect(r));
  const withParts = std.filter((r) => r.parts && num(r.parts.recognise) != null);
  const direct = rows.filter(isDirect).map((r) => {
    const p = r.parts, t = num(p.first_translated_text) != null && num(p.you_talked) != null ? +(p.first_translated_text - p.you_talked).toFixed(2) : null;
    return { ...r, parts: { ...p, text_after_stop: t } };
  });
  const totals = std.map((r) => r.total);
  const col = (list, k) => list.map((r) => r.parts[k]).filter((v) => num(v) != null);
  const agg = (vals) => ({ last: vals.length ? vals[vals.length - 1] : null, avg: mean(vals), max: vals.length ? Math.max(...vals) : null, n: vals.length });
  const stage = STAGES.reduce((o, s) => ({ ...o, [s.key]: agg(col(withParts, s.key)) }), {});
  const dstage = [...DIRECT, ...DIRECT_RAW].reduce((o, s) => ({ ...o, [s.key]: agg(col(direct, s.key)) }), {});
  const sum = STAGES.reduce((a, s) => a + (stage[s.key].avg || 0), 0);
  const tap = agg(col(withParts, "tap_gap")); // one device, "I tap when done": the person's own time before tapping (not a delay)
  const directTotals = direct.map((r) => r.parts.after_you_stopped).filter((v) => num(v) != null);
  const chains = withParts.map((r) => chainOf(r.parts)).filter(Boolean);
  const chain = CHAIN.reduce((o, c) => ({ ...o, [c.key]: agg(chains.map((x) => x[c.key])) }), {});
  const lastServer = [...std].reverse().map((r) => r.server).find(Boolean) || null;
  const vendors = [...withParts].reverse().map((r) => r.vendors).find(Boolean) || null;
  return {
    tap, directMedian: median(directTotals), chain, chains, lastChain: chains[chains.length - 1] || null, lastServer, rows, std, withParts, direct, count: rows.length, stage, dstage, vendors,
    median: median(totals), mean: mean(totals), fastest: totals.length ? Math.min(...totals) : null, slowest: totals.length ? Math.max(...totals) : null,
    over3: totals.filter((x) => x > 3).length,
    inGoal: totals.filter((x) => x <= GOAL).length,
    share: STAGES.reduce((o, s) => ({ ...o, [s.key]: sum > 0 ? (stage[s.key].avg || 0) / sum : null }), {}),
  };
}

// Every component on the path a sentence waited on, from the real end of your speech. Deepgram works at the same time as
// the voice detector and the turn timer, so only the time it kept the sentence waiting beyond them is counted.
const CHAIN = [
  { key: "vad", name: "Silero VAD", what: "confirms that you stopped (a setting: 0.2 s of silence)", who: "model", color: "#d2bfff" },
  { key: "timer", name: "Turn timer", what: "Pipecat rule: silence that ends your turn", who: "our code", color: "#f5a524" },
  { key: "stt", name: "Speech recognition", what: "waiting for the last words, beyond the timer", who: "service", color: "#5eb6ff" },
  { key: "dispatch", name: "Dispatcher", what: "extra wait to see if you go on (our code)", who: "our code", color: "#ffb86b" },
  { key: "translate", name: "Translation", what: "sentence sent, until the first translated words", who: "service", color: "#8f7bff" },
  { key: "voice", name: "Voice", what: "first translated words, until the first sound", who: "service", color: "#3ddc97" },
];
export function chainOf(parts) {
  const t = parts && parts.t;
  if (!t || num(t.audio) == null || num(t.sent) == null || num(t.translated) == null) return null;
  // In "I tap when done" mode the sentence is sent at the tap, whatever the voice detector and the turn timer say: neither can
  // have been waited on beyond that, so they are capped at the moment it was sent (the parts then always add up to the total).
  const vad = Math.min(num(t.vad) != null ? t.vad : 0, t.sent);
  const turn = Math.min(Math.max(vad, num(t.turn) != null ? t.turn : vad), t.sent);
  const words = num(t.words) != null ? t.words : turn;
  const ready = Math.max(turn, words);
  const out = {
    vad, timer: turn - vad, stt: Math.max(0, words - turn), dispatch: Math.max(0, t.sent - ready),
    translate: Math.max(0, t.translated - t.sent), voice: Math.max(0, t.audio - t.translated),
    wordsAt: words, total: t.audio,
  };
  out.other = Math.max(0, out.total - (out.vad + out.timer + out.stt + out.dispatch + out.translate + out.voice));
  return out;
}

export function metricStats(svc) {
  return Object.values(svc || {}).map((m) => ({ ...m, avg: m.sum / m.n })).sort((a, b) => a.service.localeCompare(b.service));
}

const FIXES = {
  recognise: (v) => `Speech recognition (${v}): slow to return words after you stop. Check: the language (Hindi and Telugu are slower), the connection, or try another recogniser (Sarvam) and compare here.`,
  wait: () => "Built-in wait: this is our own code waiting on purpose. Lower it with the speed setting (Fast), or replace the fixed timers with a model that decides when you are finished (Pipecat Smart Turn). Trade-off: a sentence may be cut in two if you pause to think.",
  translate: (v) => `Translation (${v}): the time until the first translated words came back. Check: a smaller or faster model, a provider closer to India, the free plan's rate limits, and a shorter instruction prompt.`,
  voice: (v) => `Voice (${v}): from the first translated words to the first sound. It includes the translator finishing its first sentence (the voice is only started on a whole sentence) and then the voice service's first byte (Pipecat's own timing for it is in Components). Check: that first-byte time, which voice took over after a failure, and the network distance.`,
};

// Rules of thumb. They point at the biggest overrun against the budget; they are not measurements.
export function debugHints(st, pipeline, speed) {
  const out = [];
  if (pipeline?.engine === "direct") {
    const a = st.dstage.after_you_stopped;
    if (!a.n) return ["No Live voice sentence has been measured yet. Say a sentence and wait for the translation."];
    out.push(`After you stopped, the first translated sound took ${fmt(a.avg)} on average (slowest ${fmt(a.max)}); the goal is ${fmt(GOAL, 1)}.`);
    const mw = st.dstage.model_wait, hd = st.dstage.held;
    if (mw.n && hd.n) {
      out.push(`It splits into Gemini's own time ${fmt(mw.avg)} and our deliberate hold ${fmt(hd.avg)}.`);
      if ((hd.avg || 0) > 0.4) out.push(`The hold is set in our code (${pipeline?.direct_waits ? fmt(pipeline.direct_waits.hold, 1) + " of quiet, times the speed setting" : "a fixed wait"}). Quick test: set "My speed" to Fast and make another call; the hold should shrink. Trade-off: the voice may start before a slow speaker has finished.`);
      if ((mw.avg || 0) > 0.8) out.push("Gemini's own time is the larger part. We cannot change it from our side: it depends on the model and the distance to Google's servers. The only choice is the Standard engine.");
    }
    const hear = st.dstage.hears_first_words.avg, text = st.dstage.first_translated_text.avg, sound = st.dstage.first_sound.avg;
    if (num(text) != null && num(sound) != null && sound - text > 0.8) out.push("Gemini's text came much earlier than its sound: the voice part of the model is the slow step.");
    if (num(hear) != null && hear > 1.5) out.push("Gemini heard your first words late (counted from the start of your speech): check the connection.");
    const cs = st.dstage.connection_set_up;
    if (cs.n) out.push(`${cs.n} sentence${cs.n === 1 ? "" : "s"} had to open the connection first (after a pause), taking ${fmt(cs.avg)} on average. That time falls inside "Gemini's own time" for those sentences.`);
    out.push("Live voice is one model: there is no separate recogniser, translator or voice to swap.");
    return out;
  }
  if (!st.withParts.length) return ["No sentence has been measured yet. Say a sentence and wait for its translation."];
  const names = st.vendors || {};
  if (st.chains.length) {
    const big = CHAIN.map((c) => ({ ...c, avg: st.chain[c.key].avg || 0 })).sort((a, b) => b.avg - a.avg)[0];
    out.push(`Largest single component on average: ${big.name} (${big.who}), ${fmt(big.avg)}.`);
    if ((st.chain.timer.avg || 0) + (st.chain.dispatch.avg || 0) > 0.8) out.push(`Our own waiting (turn timer ${fmt(st.chain.timer.avg)} + dispatcher ${fmt(st.chain.dispatch.avg)}) is the biggest cost. It is set in our code, so it can be lowered directly.`);
    if (st.lastServer && st.lastServer.lag_ms > 150) out.push(`The server was busy (a ${st.lastServer.lag_ms} ms stall). On a small free server this slows every stage.`);
  }
  if (st.tap && st.tap.n) out.push(`"I tap when done" mode: the delay is counted from your tap. Your own time between the end of your voice and the tap (${fmt(st.tap.avg)} on average) is not counted.`);
  const over = STAGES.map((s) => ({ ...s, avg: st.stage[s.key].avg, over: (st.stage[s.key].avg || 0) - s.budget })).filter((s) => s.over > 0.05).sort((a, b) => b.over - a.over);
  if (!over.length) out.push(`Every stage is within its share of the ${fmt(GOAL, 1)} goal on average.`);
  over.forEach((s) => out.push(`${FIXES[s.key](names[s.key] || "?")} Average ${fmt(s.avg)} against a budget of ${fmt(s.budget)} (${fmt(s.over)} over).`));
  if (speed !== 0 && over.some((s) => s.key === "wait")) out.push('Quick test: set "My speed" to Fast and make another call. The built-in wait should drop.');
  return out;
}

// Which scripts a piece of text is written in. Shows at a glance whether Hindi or Telugu text really arrived in its own
// script, mixed with Latin letters, or broken (stray spaces inside words, the replacement mark, invisible characters).
export function scriptMix(text) {
  const t = String(text || "");
  const count = (re) => (t.match(re) || []).length;
  const parts = [
    ["Devanagari", count(/\p{Script=Devanagari}/gu)], ["Telugu", count(/\p{Script=Telugu}/gu)], ["Latin", count(/\p{Script=Latin}/gu)],
    ["digits", count(/\p{Nd}/gu)], ["replacement-mark", count(/\uFFFD/g)], ["invisible", count(/[\u200B\u2060\uFEFF]/g)],
    ["one-letter-words", t.split(/\s+/).filter((w) => [...w].length === 1 && /\p{L}/u.test(w)).length],
  ].filter(([, n]) => n > 0);
  return parts.length ? parts.map(([k, n]) => `${k} ${n}`).join(", ") : "empty";
}

export function debugReport({ stats, metrics, pipeline, ping, link, quality, mode, speed, langs, stamp, log, lastError }) {
  const L = [];
  const direct = pipeline?.engine === "direct";
  L.push("DEVELOPER REPORT");
  L.push(`page: ${stamp || "?"}`);
  L.push(`server: ${pipeline?.version || "not received yet"} | pipecat ${pipeline?.pipecat || "?"} | engine ${pipeline?.engine || "?"}`);
  L.push(`call: ${mode} | speaking ${langs?.from || "?"} to ${langs?.to || "?"} | speed ${SPEED_NAME[speed] ?? speed}`);
  L.push(`connection: signal ${quality} | ping last ${ping?.last != null ? Math.round(ping.last) + " ms" : "n/a"}, median ${ping?.median != null ? Math.round(ping.median) + " ms" : "n/a"}`);
  L.push(`voice path: round trip ${link?.rtt_ms != null ? link.rtt_ms + " ms" : "n/a"} | playback buffer ${link?.buffer_ms != null ? link.buffer_ms + " ms" : "n/a"} | jitter ${link?.jitter_ms != null ? link.jitter_ms + " ms" : "n/a"} | route ${link?.path || "n/a"}`);
  L.push(`goal: first translated sound within ${fmt(GOAL, 1)} after you stop`);
  L.push("WHAT THE NUMBERS MEAN");
  measureLines({ direct, mode, speed }).forEach((l) => L.push("- " + l));
  if (lastError) L.push(`last error (exact text): ${lastError}`);
  L.push("");
  L.push("PIPELINE (in order)");
  (pipeline?.components || []).forEach((c, i) => L.push(`${i + 1}. [${c.who}] ${c.name}: ${c.detail}`));
  if (pipeline?.waits) {
    const w = pipeline.waits;
    L.push(`built-in waits (settings): silence ${w.pause} s, after stop ${w.after_stop} s, finished-sentence wait ${w.finished} s x speed, extra for non-English ${w.extra_other_languages} s, unfinished sentence ${w.incomplete} s`);
  }
  L.push("");
  if (direct) {
    L.push(`LIVE VOICE SENTENCES: ${stats.direct.length} | median ${fmt(stats.directMedian)}${(() => { const h = heardEstimate(stats.directMedian, link); return h ? ` | estimated heard ${fmt(h.secs)}` : ""; })()}`);
    DIRECT.forEach((s) => { const a = stats.dstage[s.key]; L.push(`${s.label}: last ${fmt(a.last)} | avg ${fmt(a.avg)} | max ${fmt(a.max)} (${s.note})`); });
    L.push("For the record (counted from the start of your speech, so they include your own talking):");
    DIRECT_RAW.forEach((s) => { const a = stats.dstage[s.key]; L.push(`  ${s.label}: last ${fmt(a.last)} | avg ${fmt(a.avg)} | max ${fmt(a.max)}`); });
    stats.direct.slice(-30).forEach((r) => L.push(`#${r.n} after you stopped ${fmt(r.parts.after_you_stopped)} | Gemini ${fmt(r.parts.model_wait)} + hold ${fmt(r.parts.held)} | text after stop ${fmt(r.parts.text_after_stop)}${num(r.parts.connection_set_up) != null ? ` | connection opened (${fmt(r.parts.connection_set_up)} from start)` : ""} | [from start: sound ${fmt(r.parts.first_sound)}, talked ${fmt(r.parts.you_talked)}, heard ${fmt(r.parts.hears_first_words)}]`));
  } else {
    L.push(`SENTENCES: ${stats.std.length} | median ${fmt(stats.median)}${(() => { const h = heardEstimate(stats.median, link); return h ? ` (estimated heard ${fmt(h.secs)})` : ""; })()} | mean ${fmt(stats.mean)} | fastest ${fmt(stats.fastest)} | slowest ${fmt(stats.slowest)} | within goal ${stats.inGoal} | over 3 s ${stats.over3}`);
    if (stats.chains.length) {
      L.push("EVERY COMPONENT ON THE PATH (seconds after you stopped; averages over the sentences)");
      CHAIN.forEach((c) => { const a = stats.chain[c.key]; L.push(`${c.name} [${c.who}] ${c.what}: last ${fmt(a.last)} | avg ${fmt(a.avg)} | max ${fmt(a.max)}`); });
      if (stats.lastServer) L.push(`server: busiest delay ${stats.lastServer.lag_ms} ms | app used ${stats.lastServer.cpu_pct == null ? "n/a" : stats.lastServer.cpu_pct + "%"} of one processor | ${stats.lastServer.cpus} cores`);
      L.push("");
    }
    STAGES.forEach((s) => { const a = stats.stage[s.key]; L.push(`${s.label} [${stats.vendors?.[s.key] || "?"}]: last ${fmt(a.last)} | avg ${fmt(a.avg)} | max ${fmt(a.max)} | budget ${fmt(s.budget)}`); });
    stats.std.slice(-30).forEach((r) => L.push(`#${r.n} ${r.who} ${fmt(r.total)}` + (r.parts && num(r.parts.recognise) != null ? `${r.parts.why ? " [dispatcher " + r.parts.why + "]" : ""} ${num(r.parts.tap_gap) != null ? " [from your tap; you took " + fmt(r.parts.tap_gap) + " to tap]" : ""} = recognise ${fmt(r.parts.recognise)} + wait ${fmt(r.parts.wait)} + translate ${fmt(r.parts.translate)} + voice ${fmt(r.parts.voice)}` : " (no breakdown)")));
  }
  if (metrics.length) {
    L.push("");
    L.push("PIPECAT'S OWN TIMINGS (per service)");
    metrics.forEach((m) => L.push(`${short(m.service)}${m.model ? " (" + m.model + ")" : ""} ${m.kind}: last ${fmt(m.last, 3)} | avg ${fmt(m.avg, 3)} | max ${fmt(m.max, 3)} | n ${m.n}`));
  }
  L.push("");
  const shown = (log || []).slice(-8);
  if (shown.length) {
    L.push("");
    L.push("TEXT ON SCREEN (last sentences; shows the words and which scripts they are written in)");
    shown.forEach((x, i) => {
      L.push(`#${i + 1} ${x.from || "?"} to ${x.to || "?"}`);
      L.push(`  heard: ${x.original || ""}   [${scriptMix(x.original)}]`);
      L.push(`  translated: ${x.translated || ""}   [${scriptMix(x.translated)}]`);
      if (x.voice) L.push(`  voice: ${x.voice.pieces} pieces, ${x.voice.sound} s of sound, ${x.voice.breaks} breaks in it (${x.voice.break_secs} s of silence)${x.voice.pace != null ? `, the model sent it at ${x.voice.pace}x the speed it plays (below 1 = too slow, the voice stutters)` : ""}`);
    });
  }
  L.push("");
  L.push("FINDINGS");
  debugHints(stats, pipeline, speed).forEach((h) => L.push("- " + h));
  return L.join("\n");
}


const fmtT = (v) => (num(v) == null ? "n/a" : v >= 1 ? `${v.toFixed(2)} s` : `${Math.round(v * 1000)} ms`);
const pct = (v) => (num(v) == null ? "n/a" : `${Math.round(v * 100)}%`);
const goalTone = (v) => (num(v) == null ? "none" : v <= GOAL ? "ok" : v <= GOAL * 2 ? "warn" : "bad");
const TONE_TEXT = { ok: "Within goal", warn: "Over goal", bad: "Well over goal", none: "No data" };

function Tag({ who }) {
  return <em className={`dbg-who ${String(who).replace(" ", "-")}`}>{who}</em>;
}

// What the numbers mean for each engine and mode, in plain words. Shown on the Timeline tab and copied into the report.
export function measureLines({ direct, mode, speed }) {
  const two = mode === "two devices";
  const common = [
    "Start: the real end of your speech (the voice detector's stop, minus its 0.2 s of confirming silence). How long you talked is never counted.",
    "End: the first translated sound leaves our server. Hearing it takes a little longer (see the estimate under the waterfall).",
    "Goal: 1 s. Industry voice-agent targets are about 0.8 s median and 1.5 s for the slowest.",
  ];
  const engine = direct ? [
    "Live voice is one model (Gemini). It listens while you talk and starts translating before you finish, so its first text can appear before you stop.",
    "After you stopped = Gemini's own time (until its first voice reached us) + our deliberate hold (the voice waits until you have been quiet a moment, scaled by My speed, and until a little of it is ready, so it does not play in pieces).",
    "The first sentence after a pause also opens the connection to Gemini; that time sits inside Gemini's own time and is shown separately.",
  ] : [
    "Standard is a chain: voice detector, turn timer, speech recognition, our dispatcher (decides the sentence is finished), translation, voice. The waterfall shows each part from your stop.",
    "Speech recognition runs in parallel with the timer; only the extra time it kept the sentence waiting counts.",
    "Translation = sentence sent until the first translated words. Voice = first translated words until the first sound; it includes the translator finishing its first sentence and the voice service's first byte.",
  ];
  const how = two ? [
    "Two devices: both phones are open all the time, the speaker's phone shows the numbers (the listener's phone does not). Listener-side network is not included.",
  ] : [
    direct && speed === 3 ? "One device, I tap the mic when done: the delay is counted from your tap (your own time before tapping is not a delay)." : "",
    !direct && speed === 3 ? "One device, I tap the mic when done: the delay is counted from your tap on Done; the time you took before tapping is shown separately and is not a delay." : "",
    speed !== 3 ? "One device, automatic: the delay is counted from when your voice stopped." : "",
  ].filter(Boolean);
  return [...common, ...engine, ...how];
}

// Where the measured delay ends: the first sound LEAVES THE SERVER. Hearing it also takes the trip back (half a round trip), and
// the stop reached the server half a round trip late, and the phone holds a little audio in a playback buffer. From the browser's own
// WebRTC numbers that gives an estimate; what the phone's speaker adds after that cannot be measured.
export function heardEstimate(total, link) {
  if (num(total) == null || !link || num(link.rtt_ms) == null) return null;
  const extra = (link.rtt_ms + (num(link.buffer_ms) != null ? link.buffer_ms : 0)) / 1000;
  return { secs: total + extra, extra };
}
function heardNote(wf, link) {
  if (wf.fromStart) return "No end of speech was seen for this sentence, so no estimate of when it was heard.";
  const h = heardEstimate(wf.total, link);
  if (!h) return "The delay ends when the first sound leaves our server. The estimate of when you hear it needs this browser's WebRTC numbers, which are not available here.";
  return `Estimate of when it is heard: about ${fmtT(h.secs)}. That is the ${fmtT(wf.total)} above + this phone's connection round trip ${link.rtt_ms} ms${num(link.buffer_ms) != null ? ` + its playback buffer ${link.buffer_ms} ms` : ""}${link.path ? `, route ${link.path}` : ""}. Only an estimate (taken from the latest reading); what the speaker itself adds cannot be measured. With two devices, these are the numbers of the phone that spoke; the listener's phone adds its own.`;
}

// One sentence as a waterfall: every component is a bar on a shared time axis, like a network or trace view.
function waterfallStandard(parts, names) {
  const c = chainOf(parts);
  if (!c) return null;
  const t = parts.t;
  const vadEnd = c.vad, turnEnd = c.vad + c.timer, ready = Math.max(turnEnd, c.wordsAt);
  const rows = [
    { name: "Silero VAD", who: "model", detail: "confirms that you stopped", from: 0, to: vadEnd, color: "#a78bfa" },
    { name: "Turn timer", who: "our code", detail: "silence that ends your turn", from: vadEnd, to: turnEnd, color: "#f59e0b" },
    { name: names.recognise || "Speech recognition", who: "service", detail: `final words arrived at +${fmtT(c.wordsAt)} (runs in parallel; only extra wait counts)`, from: 0, to: c.wordsAt, color: "#4c8dff", parallel: true },
    ...(c.stt > 0.005 ? [{ name: "Waiting for the last words", who: "service", detail: "after the turn timer had finished", from: turnEnd, to: ready, color: "#4c8dff" }] : []),
    { name: "Dispatcher", who: "our code", detail: parts.why ? `${parts.why}` : "extra wait to see if you go on", from: ready, to: ready + c.dispatch, color: "#fb923c" },
    { name: names.translate || "Translation", who: "service", detail: "until the first translated words", from: t.sent, to: t.translated, color: "#c084fc" },
    { name: names.voice || "Voice", who: "service", detail: "until the first sound left the server", from: t.translated, to: t.audio, color: "#34d399" },
  ];
  const notes = [];
  if (num(parts.tap_gap) != null) notes.push(`Counted from your tap on Done. You took ${fmtT(parts.tap_gap)} between the end of your voice and the tap: that is your own time, not a delay.`);
  return { rows, total: c.total, mark: t.audio, markLabel: "first sound", notes };
}

function waterfallDirect(p) {
  if (!p) return null;
  const after = num(p.after_you_stopped);
  if (after == null) {
    // No end of speech was seen (a long speech played in parts): only the time from the start is known, and it says so.
    return { rows: [{ name: "Gemini first translated sound", who: "service", detail: "from the START of your speech (no end of speech was seen)", from: 0, to: p.first_sound, color: "#34d399" }], total: p.first_sound, mark: p.first_sound, markLabel: "first sound", goalFrom: 0, fromStart: true };
  }
  const text = num(p.text_after_stop);
  const mw = num(p.model_wait), held = num(p.held);
  const split = mw != null && held != null;
  const conn = num(p.connection_set_up);
  const rows = [
    ...(text != null && text > 0 ? [{ name: "Gemini first translated text", who: "service", detail: "after you stopped", from: 0, to: text, color: "#c084fc" }] : []),
    ...(text != null && text <= 0 ? [{ name: "Gemini first translated text", who: "service", detail: `came ${fmtT(-text)} before you stopped, while you were still talking`, from: 0, to: 0.001, color: "#c084fc", parallel: true }] : []),
    ...(conn != null ? [{ name: "Opening the connection", who: "service", detail: `this sentence came after a pause, so the connection to Gemini was opened for it (${fmtT(conn)} from the start of your speech${num(p.connection_after_stop) > 0 ? `, ${fmtT(p.connection_after_stop)} of it after you stopped` : ", finished while you were still talking"})`, from: 0, to: Math.max(0.001, num(p.connection_after_stop) || 0), color: "#94a3b8", parallel: true }] : []),
    ...(split ? [
      { name: "Gemini's own time", who: "service", detail: mw === 0 ? "its first voice had already reached us before you stopped" : "from your stop until its first voice reached our server", from: 0, to: mw, color: "#34d399" },
      { name: "Held on purpose", who: "our code", detail: "the voice waits until you have been quiet a moment (and a little of it is ready), so it does not play in pieces", from: mw, to: mw + held, color: "#fb923c" },
    ] : [{ name: "Gemini first translated sound", who: "service", detail: "from the end of your speech until the first sound left the server", from: 0, to: after, color: "#34d399" }]),
  ];
  return { rows, total: after, mark: after, markLabel: "first sound", goalFrom: 0 };
}

function Waterfall({ wf, direct, link }) {
  const goalAt = (wf.goalFrom || 0) + GOAL;
  const max = Math.max(wf.mark, goalAt, ...wf.rows.map((r) => r.to)) * 1.06;
  const step = max > 2.2 ? 1 : 0.5;
  const ticks = [];
  for (let x = 0; x <= max; x += step) ticks.push(x);
  const left = (v) => `${(v / max) * 100}%`;
  return (
    <div className="dbg-wf" role="table" aria-label="Waterfall of the selected sentence">
      <div className="dbg-wf-axis" aria-hidden="true">
        {ticks.map((x) => <span key={x} style={{ left: left(x) }}>{x === 0 ? "0" : `${x} s`}</span>)}
      </div>
      {wf.rows.map((r, i) => (
        <div className="dbg-wf-row" role="row" key={i}>
          <div className="dbg-wf-top">
            <span className="dbg-wf-name"><b>{r.name}</b><Tag who={r.who} /></span>
            <b className={`dbg-wf-ms${r.parallel ? " muted" : ""}`}>{r.parallel ? "parallel" : fmtT(r.to - r.from)}</b>
          </div>
          <div className="dbg-wf-track">
            {ticks.map((x) => <i key={x} className="dbg-wf-grid" style={{ left: left(x) }} />)}
            <i className="dbg-wf-goal" style={{ left: left(goalAt) }} />
            <span className={`dbg-wf-bar${r.parallel ? " parallel" : ""}`} style={{ left: left(r.from), width: `max(3px, ${((r.to - r.from) / max) * 100}%)`, background: r.color }} />
          </div>
          <small>{r.detail}</small>
        </div>
      ))}
      <div className="dbg-wf-foot">
        <span><i className="dbg-wf-goalkey" />Goal: {GOAL} s {direct ? "after you stopped" : "after you stopped"}</span>
        <b>{fmtT(wf.total)} {direct ? "after you stopped" : "total"}</b>
      </div>
      {(wf.notes || []).map((n, i) => <p key={i} className="dbg-note">{n}</p>)}
      <p className="dbg-note">{heardNote(wf, link)}</p>
    </div>
  );
}

// Saved reports: kept in this browser (localStorage), so closing the app does not lose them.
const KEY = "dbgReports";
const MAX_SAVED = 40;
export function loadSaved() {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || "[]");
    return Array.isArray(v) ? v : [];
  } catch { return []; }
}
function writeSaved(list) {
  let l = list.slice(0, MAX_SAVED);
  for (;;) {
    try { localStorage.setItem(KEY, JSON.stringify(l)); return l; } catch {
      if (l.length <= 1) return l; // the browser has no room: keep what is already there
      l = l.slice(0, l.length - 1); // drop the oldest and try again
    }
  }
}
// One record per session (id): saving again replaces it, so a long conversation is one entry that keeps growing.
export function saveReport(rec) {
  const rest = loadSaved().filter((r) => r.id !== rec.id);
  return writeSaved([rec, ...rest]);
}
export function deleteSaved(id) { return writeSaved(loadSaved().filter((r) => r.id !== id)); }
export function clearSaved() { try { localStorage.removeItem(KEY); } catch { /* nothing to clear */ } return []; }
const when = (at) => new Date(at).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

const TABS = [["saved", "Saved"], ["timeline", "Timeline"], ["components", "Components"], ["sentences", "Sentences"], ["system", "System"], ["findings", "Findings"]];

export default function DebugPanel({ onClose, log, pipeline, svc, ping, link, quality, mode, speed, langs, stamp, onCopy, copied, saved = [], sessionId, onDeleteSaved, onClearSaved }) {
  const [tab, setTab] = useState("timeline");
  const [openId, setOpenId] = useState(null);
  const [sure, setSure] = useState(false);
  const [pick, setPick] = useState(null);
  const st = debugStats(log);
  const metrics = metricStats(svc);
  const direct = pipeline?.engine === "direct";
  const names = st.vendors || {};
  const waits = pipeline?.waits;
  const otherLang = langs?.from && langs.from !== "en";
  const floor = waits ? waits.pause + waits.after_stop + waits.finished * (SPEED_SCALE[speed] ?? 1) + (otherLang ? waits.extra_other_languages * (SPEED_SCALE[speed] ?? 1) : 0) : null;
  const ttsMetric = metrics.find((m) => /TTS/i.test(m.service) && /byte|ttfb|first/i.test(m.kind || ""));
  const ttsFirst = ttsMetric && num(ttsMetric.avg) != null ? ttsMetric.avg : null;
  const hints = debugHints(st, pipeline, speed);
  const report = debugReport({ stats: st, metrics, pipeline, ping, link, quality, mode, speed, langs, stamp, log });

  const list = direct ? st.direct : st.withParts;
  const sel = list.length ? (pick != null && list[pick] ? pick : list.length - 1) : -1;
  const row = sel >= 0 ? list[sel] : null;
  const wf = row ? (direct ? waterfallDirect(row.parts) : waterfallStandard(row.parts, names)) : null;
  const afterStop = (r) => (direct ? r.parts.after_you_stopped : r.total);
  const totals = (direct ? st.direct.map((r) => r.parts.after_you_stopped) : st.std.map((r) => r.total)).filter((v) => num(v) != null);
  const lastV = totals.length ? totals[totals.length - 1] : null;
  const med = median(totals);
  const slow = totals.length ? Math.max(...totals) : null;
  const within = totals.filter((v) => v <= GOAL).length;
  const tn = goalTone(row ? afterStop(row) : lastV);

  return createPortal(
    <div className="dbg-back" role="dialog" aria-modal="true" aria-label="Latency inspector" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="dbg">
        <header className="dbg-head">
          <div className="dbg-title">
            <h2>Latency inspector</h2>
            <div className="dbg-badges">
              <span className={`dbg-badge ${pipeline ? "live" : ""}`}><i />{pipeline ? "Connected to server" : "Waiting for server"}</span>
              <span className="dbg-badge">{direct ? "Speech to speech" : "Cascading"}</span>
              {pipeline?.pipecat && <span className="dbg-badge">Pipecat {pipeline.pipecat}</span>}
            </div>
          </div>
          <div className="dbg-actions">
            <button type="button" className="dbg-copy" onClick={() => setTab("saved")}>Saved ({saved.length})</button>
            <button type="button" className="dbg-copy" onClick={() => onCopy(report)}>{copied ? "Copied" : "Copy report"}</button>
            <button type="button" className="dbg-x" onClick={onClose} aria-label="Close">×</button>
          </div>
        </header>

        <div className="dbg-kpis">
          <div className={`dbg-kpi ${tn}`}><small>Selected sentence</small><b>{row ? fmtT(afterStop(row)) : "n/a"}</b><span>{TONE_TEXT[tn]}</span></div>
          <div className="dbg-kpi"><small>Median</small><b>{fmtT(med)}</b><span>{totals.length} sentences</span></div>
          <div className="dbg-kpi"><small>Slowest</small><b>{fmtT(slow)}</b><span>goal {GOAL} s</span></div>
          <div className="dbg-kpi"><small>Within goal</small><b>{totals.length ? `${within}/${totals.length}` : "n/a"}</b><span>{totals.length ? pct(within / totals.length) : ""}</span></div>
        </div>

        <div className="dbg-tabs" role="tablist" aria-label="Panel sections">
          {TABS.map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{label}</button>
          ))}
        </div>

        <div className="dbg-body" role="tabpanel">
          {tab === "timeline" && (
            <>
              {list.length > 1 && (
                <div className="dbg-picks" aria-label="Choose a sentence">
                  {list.map((r, i) => {
                    const v = direct ? r.parts.after_you_stopped : r.total;
                    return <button key={r.n} type="button" className={`${i === sel ? "on " : ""}${goalTone(v)}`} onClick={() => setPick(i)}>#{r.n}<small>{fmtT(v)}</small></button>;
                  })}
                </div>
              )}
              {wf ? <Waterfall wf={wf} direct={direct} link={link} /> : (
                <p className="dbg-empty">{st.std.length && !direct ? "This sentence has a total but no breakdown (the clock could not be matched)." : "Say a sentence and wait for its translation. Its waterfall appears here."}</p>
              )}
              {!direct && floor != null && (
                <p className="dbg-note">Our own waiting (turn timer + dispatcher) is set in code to about <b>{fmtT(floor)}</b> at speed "{SPEED_NAME[speed] ?? speed}" ({waits.pause} s silence + {waits.after_stop} s + {(waits.finished * (SPEED_SCALE[speed] ?? 1)).toFixed(2)} s{otherLang ? ` + ${(waits.extra_other_languages * (SPEED_SCALE[speed] ?? 1)).toFixed(2)} s for this language` : ""}). This is calculated from the settings, not measured.</p>
              )}
              <details className="dbg-what">
                <summary>What this measures ({direct ? "Live voice" : "Standard"}, {mode})</summary>
                <ul>{measureLines({ direct, mode, speed }).map((l, k) => <li key={k}>{l}</li>)}</ul>
              </details>
            </>
          )}

          {tab === "saved" && (
            <>
              <p className="dbg-note">Every conversation is saved here automatically, in this browser, a few seconds after each sentence. Closing the app does not lose it. Clearing the browser's site data does.</p>
              {saved.length === 0 && <p className="dbg-empty">Nothing saved yet. Have a conversation and it appears here.</p>}
              {saved.map((r) => (
                <div key={r.id} className={`dbg-saved ${openId === r.id ? "open" : ""}`}>
                  <button type="button" className="dbg-saved-row" onClick={() => setOpenId(openId === r.id ? null : r.id)} aria-expanded={openId === r.id}>
                    <b>{when(r.at)}{r.id === sessionId ? " (this one, live)" : ""}</b>
                    <span>{r.engine === "direct" ? "Speech to speech" : "Cascading"} | {r.mode} | {r.n} sentence{r.n === 1 ? "" : "s"}{r.median != null ? ` | median ${fmtT(r.median)}` : ""}</span>
                  </button>
                  {openId === r.id && (
                    <>
                      <div className="dbg-saved-act">
                        <button type="button" className="dbg-copy" onClick={() => onCopy(r.text)}>{copied ? "Copied" : "Copy this report"}</button>
                        {r.id !== sessionId && <button type="button" className="dbg-del" onClick={() => { setOpenId(null); onDeleteSaved(r.id); }}>Delete</button>}
                      </div>
                      <pre className="dbg-saved-text">{r.text}</pre>
                    </>
                  )}
                </div>
              ))}
              {saved.length > 1 && (sure
                ? <p className="dbg-note">Delete all {saved.length} saved reports? <button type="button" className="dbg-del" onClick={() => { setSure(false); setOpenId(null); onClearSaved(); }}>Yes, delete all</button> <button type="button" className="dbg-copy" onClick={() => setSure(false)}>No</button></p>
                : <p className="dbg-note"><button type="button" className="dbg-del" onClick={() => setSure(true)}>Delete all saved reports</button></p>)}
            </>
          )}
          {tab === "components" && (
            <>
              {!direct && st.chains.length > 0 && (
                <>
                  <h3>Measured path (average over {st.chains.length} sentences)</h3>
                  <table className="dbg-t">
                    <thead><tr><th>Component</th><th>Last</th><th>Avg</th><th>Max</th><th>Share</th></tr></thead>
                    <tbody>
                      {CHAIN.map((c) => {
                        const a = st.chain[c.key];
                        const total = CHAIN.reduce((x, k) => x + (st.chain[k.key].avg || 0), 0) || 1;
                        const nm = c.key === "stt" ? names.recognise || c.name : c.key === "translate" ? names.translate || c.name : c.key === "voice" ? names.voice || c.name : c.name;
                        return (
                          <tr key={c.key}>
                            <td><i className="dbg-dot" style={{ background: c.color }} /><b>{nm}</b><Tag who={c.who} /><small>{c.what}</small></td>
                            <td>{fmtT(a.last)}</td><td>{fmtT(a.avg)}</td><td>{fmtT(a.max)}</td><td>{pct((a.avg || 0) / total)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </>
              )}
              {direct && st.direct.length > 0 && (
                <>
                  <h3>Gemini steps (average over {st.direct.length} sentences)</h3>
                  <table className="dbg-t">
                    <thead><tr><th>Step</th><th>Last</th><th>Avg</th><th>Max</th></tr></thead>
                    <tbody>
                      {DIRECT.map((d) => { const a = st.dstage[d.key]; return <tr key={d.key}><td><b>{d.label}</b><small>{d.note}</small></td><td>{fmtT(a.last)}</td><td>{fmtT(a.avg)}</td><td>{fmtT(a.max)}</td></tr>; })}
                    </tbody>
                  </table>
                </>
              )}
              {metrics.length > 0 && (
                <>
                  <h3>Pipecat's own timings</h3>
                  <table className="dbg-t">
                    <thead><tr><th>Service</th><th>Last</th><th>Avg</th><th>Max</th><th>Runs</th></tr></thead>
                    <tbody>
                      {metrics.map((m) => <tr key={m.service + m.kind}><td><b>{short(m.service)}</b><small>{m.kind}{m.model ? ` · ${m.model}` : ""}</small></td><td>{fmtT(m.last)}</td><td>{fmtT(m.avg)}</td><td>{fmtT(m.max)}</td><td>{m.n}</td></tr>)}
                    </tbody>
                  </table>
                  <p className="dbg-note">Measured by Pipecat inside the server. "First byte" is the time from sending work to a service until its first answer.</p>
                  {!direct && ttsFirst != null && <p className="dbg-note">Voice stage, split (approximate): the voice service's first byte is about <b>{fmtT(ttsFirst)}</b> (Pipecat's timing above); the rest of the Voice stage ({fmtT(Math.max(0, (st.chain.voice.avg || 0) - ttsFirst))} on average) is the translator finishing its first sentence, because the voice starts on a whole sentence.</p>}
                </>
              )}
              <h3>Pipeline (as the server built it)</h3>
              {!pipeline && <p className="dbg-empty">Start a call to see the components.</p>}
              <ol className="dbg-flow">
                {(pipeline?.components || []).map((c, i) => (
                  <li key={i}><span className="dbg-n">{i + 1}</span><div><b>{c.name}</b><Tag who={c.who} /><small>{c.detail}</small></div></li>
                ))}
              </ol>
            </>
          )}

          {tab === "sentences" && (
            st.rows.length ? (
              <table className="dbg-t num">
                <thead>{direct
                  ? <tr><th>#</th><th>After you stopped</th><th>Gemini</th><th>Held</th><th>Text (after stop)</th></tr>
                  : <tr><th>#</th><th>Total</th><th>VAD</th><th>Timer</th><th>Rec.</th><th>Disp.</th><th>Transl.</th><th>Voice</th></tr>}</thead>
                <tbody>
                  {direct
                    ? st.direct.slice(-30).map((r) => <tr key={r.n} className={goalTone(r.parts.after_you_stopped)} onClick={() => { setPick(st.direct.indexOf(r)); setTab("timeline"); }}><td>{r.n}</td><td>{fmtT(r.parts.after_you_stopped)}</td><td>{fmtT(r.parts.model_wait)}</td><td>{fmtT(r.parts.held)}</td><td>{fmtT(r.parts.text_after_stop)}</td></tr>)
                    : st.std.slice(-30).map((r) => { const c = r.parts ? chainOf(r.parts) : null; const i = st.withParts.indexOf(r); return (
                      <tr key={r.n} className={goalTone(r.total)} onClick={() => { if (i >= 0) { setPick(i); setTab("timeline"); } }}>
                        <td>{r.n}</td><td>{fmtT(r.total)}</td>
                        {c ? <><td>{fmtT(c.vad)}</td><td>{fmtT(c.timer)}</td><td>{fmtT(c.stt)}</td><td>{fmtT(c.dispatch)}</td><td>{fmtT(c.translate)}</td><td>{fmtT(c.voice)}</td></> : <td colSpan="6">no breakdown</td>}
                      </tr>); })}
                </tbody>
              </table>
            ) : <p className="dbg-empty">No sentence has been measured yet.</p>
          )}

          {tab === "system" && (
            <>
              <h3>Connection</h3>
              <dl className="dbg-kv">
                <div><dt>Signal</dt><dd>{quality}</dd></div>
                <div><dt>Ping (last)</dt><dd>{ping?.last != null ? `${Math.round(ping.last)} ms` : "n/a"}</dd></div>
                <div><dt>Ping (median)</dt><dd>{ping?.median != null ? `${Math.round(ping.median)} ms` : "n/a"}</dd></div>
                <div><dt>Call</dt><dd>{mode}</dd></div>
                <div><dt>Speed setting</dt><dd>{SPEED_NAME[speed] ?? speed}</dd></div>
                <div><dt>Languages</dt><dd>{langs?.from || "?"} to {langs?.to || "?"}</dd></div>
              </dl>
              <p className="dbg-note">Ping is the page asking the server a tiny question over plain HTTP. The voice itself travels over WebRTC; its own numbers are below.</p>
              <h3>Voice path (WebRTC, read from the browser)</h3>
              <dl className="dbg-kv">
                <div><dt>Round trip</dt><dd>{link?.rtt_ms != null ? `${link.rtt_ms} ms` : "n/a"}</dd></div>
                <div><dt>Playback buffer</dt><dd>{link?.buffer_ms != null ? `${link.buffer_ms} ms` : "n/a"}</dd></div>
                <div><dt>Jitter</dt><dd>{link?.jitter_ms != null ? `${link.jitter_ms} ms` : "n/a"}</dd></div>
                <div><dt>Route</dt><dd>{link?.path || "n/a"}</dd></div>
              </dl>
              <p className="dbg-note">Round trip: the speed of the voice connection itself. Playback buffer: audio the phone holds back so it plays smoothly (it adds to what you hear). Route "relay" means the audio goes through a relay server instead of directly. "n/a" means the browser did not give the number.</p>
              <h3>Server</h3>
              <dl className="dbg-kv">
                <div><dt>Busiest delay</dt><dd>{st.lastServer ? `${st.lastServer.lag_ms} ms` : "n/a"}</dd></div>
                <div><dt>Processor use</dt><dd>{st.lastServer?.cpu_pct == null ? "n/a" : `${st.lastServer.cpu_pct}% of one`}</dd></div>
                <div><dt>Cores</dt><dd>{st.lastServer?.cpus ?? "n/a"}</dd></div>
                <div><dt>Engine</dt><dd>{pipeline?.engine || "n/a"}</dd></div>
                <div><dt>Pipecat</dt><dd>{pipeline?.pipecat || "n/a"}</dd></div>
                <div><dt>Provider</dt><dd>{pipeline?.provider || "n/a"}</dd></div>
              </dl>
              <p className="dbg-note">"Busiest delay" is how late the server's clock ticked since the last sentence. A large value means the server was too busy to keep up with live audio.</p>
              <h3>Versions</h3>
              <dl className="dbg-kv one">
                <div><dt>Server</dt><dd>{pipeline?.version || "not received yet"}</dd></div>
                <div><dt>Page</dt><dd>{stamp}</dd></div>
              </dl>
              {waits && (
                <>
                  <h3>Built-in waits (settings in the code)</h3>
                  <dl className="dbg-kv">
                    <div><dt>Silence</dt><dd>{waits.pause} s</dd></div>
                    <div><dt>After stop</dt><dd>{waits.after_stop} s</dd></div>
                    <div><dt>Finished sentence</dt><dd>{waits.finished} s × speed</dd></div>
                    <div><dt>Extra, non-English</dt><dd>{waits.extra_other_languages} s</dd></div>
                    <div><dt>Unfinished sentence</dt><dd>{waits.incomplete} s</dd></div>
                  </dl>
                </>
              )}
            </>
          )}

          {tab === "findings" && (
            <>
              <h3>Findings</h3>
              <ul className="dbg-hints">{hints.map((h, i) => <li key={i}>{h}</li>)}</ul>
              <p className="dbg-note">Findings are rules of thumb that point at the biggest overrun. Decide from the measured numbers.</p>
              {!direct && st.withParts.length > 0 && (
                <>
                  <h3>Budget for a {GOAL} s goal</h3>
                  <table className="dbg-t">
                    <thead><tr><th>Stage</th><th>Avg</th><th>Budget</th><th>Status</th></tr></thead>
                    <tbody>
                      {STAGES.map((s) => { const a = st.stage[s.key]; const tn2 = tone(a.avg, s.budget); return <tr key={s.key}><td><i className="dbg-dot" style={{ background: s.color }} /><b>{names[s.key] || s.label}</b><small>{s.label}</small></td><td>{fmtT(a.avg)}</td><td>{fmtT(s.budget)}</td><td><span className={`dbg-pill ${tn2}`}>{tn2 === "ok" ? "OK" : tn2 === "warn" ? "Over" : tn2 === "bad" ? "Far over" : "n/a"}</span></td></tr>; })}
                    </tbody>
                  </table>
                  <p className="dbg-note">The budget is our proposed split of the goal (a target we chose, not a measurement).</p>
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}
