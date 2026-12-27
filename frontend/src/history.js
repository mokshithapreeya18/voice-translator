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

export function buildRecord({ id, log, engine, mode, from, to, me, peer, voices }) {
  const entries = log
    .filter((x) => x.original || x.translated)
    .map((x) => ({ w: x.who === "me" ? "me" : "other", f: x.from || null, t: x.to || null, o: x.original || "", r: x.translated || "", at: x.at || null, d: typeof x.delay === "number" ? Math.round(x.delay * 100) / 100 : null }));
  return { id, at: id, end: Date.now(), engine: engine || "standard", mode: mode === "room" ? "two" : "one", from: from || null, to: to || null, me: me || "", peer: peer || "", voices: typeof voices === "string" ? voices.slice(0, 300) : "", entries };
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
