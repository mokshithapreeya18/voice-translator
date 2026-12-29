// Conversation history, kept in this browser only (localStorage). Every call is one record, saved as it happens.
// Rules: saving must never disturb a call (everything is in try/catch), the store has a size cap, and the oldest
// conversation is dropped first. Separate from the developer reports (key "dbgReports").
const KEY = "convHistory";
export const MAX_CONVERSATIONS = 60;
export const MAX_SENTENCES = 400;
const MAX_BYTES = 1_500_000;

export function loadHistory() {
  try {
    const list = JSON.parse(localStorage.getItem(KEY) || "[]");
    return Array.isArray(list) ? list.filter((c) => c && c.id && Array.isArray(c.entries)) : [];
  } catch { return []; }
}

function writeHistory(list) {
  let keep = list.slice(0, MAX_CONVERSATIONS); // newest first
  for (;;) {
    try {
      const text = JSON.stringify(keep);
      if (text.length > MAX_BYTES && keep.length > 1) throw new Error("too big");
      localStorage.setItem(KEY, text);
      return keep;
    } catch {
      if (keep.length <= 1) { try { localStorage.removeItem(KEY); } catch { /* nothing */ } return []; }
      keep = keep.slice(0, -1); // drop the oldest
    }
  }
}

// log: the page's list of sentences. Returns the new list (newest first), or the unchanged one when there is nothing to save.
export function saveConversation(rec) {
  try {
    if (!rec || !rec.id || !rec.entries.length) return loadHistory();
    const entries = rec.entries.slice(-MAX_SENTENCES);
    const rest = loadHistory().filter((c) => c.id !== rec.id);
    return writeHistory([{ ...rec, entries }, ...rest].sort((a, b) => b.id - a.id));
  } catch { return []; }
}
export function deleteConversation(id) { try { return writeHistory(loadHistory().filter((c) => c.id !== id)); } catch { return []; } }
export function clearHistory() { try { localStorage.removeItem(KEY); } catch { /* nothing */ } return []; }

// update GZ: the timing details of one sentence are kept with the saved conversation (small numbers and service names only), for its Timings tab.
function timingBits(x) {
  const out = {};
  if (x.basis) out.b = String(x.basis).slice(0, 12);
  if (x.parts && typeof x.parts === "object") {
    const p = {};
    for (const [k, v] of Object.entries(x.parts)) {
      if (typeof v === "number" && Number.isFinite(v)) p[String(k).slice(0, 24)] = Math.round(v * 100) / 100;
      else if (k === "t" && v && typeof v === "object") { // the clock marks (voice detector, turn timer, words, sent, translated, audio): kept, so the Latency view can name every component
        const t = {};
        for (const [tk, tv] of Object.entries(v)) if (typeof tv === "number" && Number.isFinite(tv)) t[String(tk).slice(0, 16)] = Math.round(tv * 1000) / 1000;
        if (Object.keys(t).length) p.t = t;
      }
    }
    if (Object.keys(p).length) out.p = p;
  }
  if (x.vendors && typeof x.vendors === "object") {
    const v = {};
    for (const [k, val] of Object.entries(x.vendors)) if (typeof val === "string") v[String(k).slice(0, 24)] = val.slice(0, 40);
    if (Object.keys(v).length) out.v = v;
  }
  return out;
}

// What surrounds the server's own steps: your network, the voice path, each service's own timing (small numbers only).
export function envBits({ ping, link, metrics } = {}) {
  const r = (v) => (typeof v === "number" && Number.isFinite(v) ? Math.round(v * 1000) / 1000 : null);
  const env = {};
  if (ping && (r(ping.last) != null || r(ping.median) != null)) env.ping = { last: r(ping.last), median: r(ping.median) };
  if (link && typeof link === "object") env.link = { rtt_ms: r(link.rtt_ms), buffer_ms: r(link.buffer_ms), jitter_ms: r(link.jitter_ms), path: typeof link.path === "string" ? link.path.slice(0, 16) : null };
  if (Array.isArray(metrics) && metrics.length) env.svc = metrics.slice(0, 8).map((m) => ({ service: String(m.service || "").replace(/^.*\./, "").slice(0, 40), kind: String(m.kind || "").slice(0, 24), model: m.model ? String(m.model).slice(0, 40) : null, avg: r(m.avg), max: r(m.max), last: r(m.last), n: m.n || 0 }));
  return Object.keys(env).length ? env : null;
}

export function buildRecord({ id, log, engine, mode, from, to, me, peer, voices, env }) {
  const entries = log
    .filter((x) => x.original || x.translated)
    .map((x) => ({ w: x.who === "me" ? "me" : "other", f: x.from || null, t: x.to || null, o: x.original || "", r: x.translated || "", at: x.at || null, d: typeof x.delay === "number" ? Math.round(x.delay * 100) / 100 : null, ...timingBits(x) }));
  return { id, at: id, end: Date.now(), engine: engine || "standard", mode: mode === "room" ? "two" : "one", from: from || null, to: to || null, me: me || "", peer: peer || "", voices: typeof voices === "string" ? voices.slice(0, 300) : "", env: env || null, entries };
}

// Plain text of one conversation. `name(code)` turns a language code into its name.
export function historyText(c, name = (x) => x) {
  const head = `${new Date(c.at).toLocaleString()} · ${c.mode === "two" ? "2" : "1"} · ${c.engine === "direct" ? "Live voice" : "Standard"}`;
  const lines = c.entries.map((x) => {
    const who = c.mode === "two" ? `${x.w === "me" ? (c.me || "Me") : (c.peer || "Other")} (${name(x.f)})` : name(x.f);
    const time = x.at ? new Date(x.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" }) : "";
    const delay = typeof x.d === "number" ? ` · ${x.d} s` : "";
    return `${time ? `[${time}${delay}] ` : ""}${who}: ${x.o}\n${name(x.t)}: ${x.r}`;
  });
  return [head, ...(c.voices ? [c.voices] : []), ...lines].join("\n\n");
}

// One line of a conversation (time, both texts), for the copy button beside it.
export function entryText(x, name = (v) => v) {
  const time = x.at ? new Date(x.at).toLocaleString() : "";
  return `${time ? `[${time}] ` : ""}${name(x.f)}: ${x.o}\n${name(x.t)}: ${x.r}`;
}

export function download(filename, text, type = "text/plain") {
  try {
    const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
    const a = document.createElement("a");
    a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    return true;
  } catch { return false; }
}


// The saved sentences in the shape the timing summary expects (delay, parts, vendors).
export function timingLog(c) {
  return (c.entries || []).map((x) => ({ who: x.w, original: x.o, translated: x.r, from: x.f, to: x.t, at: x.at, delay: x.d, basis: x.b, parts: x.p || null, vendors: x.v || null }));
}

// The timings of one conversation as plain text / CSV (for Copy and Download on the Timings tab).
export function timingsText(c, name = (x) => x) {
  const head = `${new Date(c.at).toLocaleString()} · ${c.mode === "two" ? "2 devices" : "1 device"} · ${c.engine === "direct" ? "Live voice" : "Standard"}`;
  const lines = (c.entries || []).map((x, i) => {
    const parts = x.p ? Object.entries(x.p).map(([k, v]) => `${k} ${v}s`).join(", ") : "";
    const vend = x.v ? Object.entries(x.v).map(([k, v]) => `${k}=${v}`).join(", ") : "";
    return `${i + 1}. ${x.at ? new Date(x.at).toLocaleTimeString() : ""} ${name(x.f)} -> ${name(x.t)}: ${typeof x.d === "number" ? `${x.d}s` : "no delay recorded"}${parts ? ` (${parts})` : ""}${vend ? ` [${vend}]` : ""}`;
  });
  return [head, ...(c.voices ? [c.voices] : []), ...lines].join("\n");
}
export function timingsCsv(c) {
  const keys = [...new Set((c.entries || []).flatMap((x) => Object.keys(x.p || {})))];
  const q = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const rows = (c.entries || []).map((x, i) => [i + 1, x.at ? new Date(x.at).toISOString() : "", x.f || "", x.t || "", x.d ?? "", ...keys.map((k) => x.p?.[k] ?? ""), x.v ? Object.entries(x.v).map(([k, v]) => `${k}=${v}`).join(" ") : ""].map(q).join(","));
  return [["n", "time", "from", "to", "delay_s", ...keys, "services"].map(q).join(","), ...rows].join("\n");
}


// update HS: one conversation, each sentence WITH its own timing (what the Copy button gives while "Timings" is on).
export function timingLine(x, vendors = {}) {
  const bits = [];
  if (typeof x.d === "number") bits.push(`${x.d} s`);
  if (x.p) bits.push("(" + Object.entries(x.p).map(([k, v]) => `${k} ${v}s`).join(", ") + ")");
  const v = x.v || vendors;
  const names = Object.values(v || {}).filter(Boolean).join(", ");
  if (names) bits.push(`[${names}]`);
  return bits.length ? `timing: ${bits.join(" ")}` : "";
}
export function entryFullText(x, name = (v) => v, vendors = {}) {
  const line = timingLine(x, vendors);
  return entryText(x, name) + (line ? `\n${line}` : "");
}
export function historyFullText(c, name = (x) => x) {
  const head = `${new Date(c.at).toLocaleString()} · ${c.mode === "two" ? "2" : "1"} · ${c.engine === "direct" ? "Live voice" : "Standard"}`;
  const lines = c.entries.map((x) => {
    const who = c.mode === "two" ? `${x.w === "me" ? (c.me || "Me") : (c.peer || "Other")} (${name(x.f)})` : name(x.f);
    const time = x.at ? new Date(x.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" }) : "";
    const tl = timingLine(x, c.vendors || {});
    return `${time ? `[${time}] ` : ""}${who}: ${x.o}\n${name(x.t)}: ${x.r}${tl ? `\n${tl}` : ""}`;
  });
  return [head, ...(c.voices ? [c.voices] : []), ...lines].join("\n\n");
}
