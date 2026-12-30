import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { EngineIcon, debugStats, engineOf, chainFor, chainOf } from "./DebugPanel.jsx";
import { buildRecord, timingLog, historyText, download, timingsCsv } from "./history.js";

// ONE history drawer. A list of every conversation (the one in progress first), each as a short summary. Tap one to open it:
// "Conversation" = the full text, to read and copy; "Latency" = how long each component took (voice detector, turn timer,
// speech recogniser, translator, voice), by name. Nothing else.
const I = (d) => <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>;
const CLOCK = I("M3 12a9 9 0 1 0 3-6.7M3 4v5h5M12 7v5l3 2");
const CLOSE = I("M6 6l12 12M18 6L6 18");
const BACK = I("M15 18l-6-6 6-6");
const COPY = I("M9 9h11v11H9zM5 15V5a1 1 0 0 1 1-1h10");
const TRASH = I("M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3");
const SAVE = I("M12 4v11m0 0l-4-4m4 4l4-4M5 20h14");

const COLORS = ["#d2bfff", "#f5a524", "#5eb6ff", "#ffb86b", "#8f7bff", "#3ddc97"];
const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const fmtT = (v) => (num(v) == null ? "n/a" : v >= 1 ? `${v.toFixed(2)} s` : `${Math.round(v * 1000)} ms`);
const clock = (at) => { try { return new Date(at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" }); } catch { return ""; } };
const when = (at) => { try { return new Date(at).toLocaleString([], { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }); } catch { return ""; } };

// Numbers of one conversation: median, fastest, slowest (after you stopped), by engine.
function summary(c) {
  const st = debugStats(timingLog(c));
  const direct = engineOf(c.engine) === "direct";
  const totals = (direct ? st.direct.map((r) => r.parts.after_you_stopped) : st.std.map((r) => r.total)).filter((v) => num(v) != null);
  return { st, direct, median: direct ? st.directMedian : st.median, fastest: totals.length ? Math.min(...totals) : null, slowest: totals.length ? Math.max(...totals) : null };
}

// The latency of one conversation, component by component, as plain rows (used by the screen and by Copy).
function latencyRows(c, idx = null) {
  const { st, direct, median } = summary(c);
  const names = st.vendors || {};
  const mean = (xs) => { const v = xs.filter((x) => num(x) != null); return v.length ? v.reduce((p, q) => p + q, 0) / v.length : null; };
  if (direct) {
    const rows = [
      ["Everything, until the first sound", "after_you_stopped"],
      ["Gemini's own time", "model_wait"],
      ["Held on purpose by us", "held"],
    ].map(([label, k]) => ({ label, start: 0, end: st.dstage[k].avg, ...st.dstage[k] })).filter((r) => r.n);
    return { direct, rows, median, st, names, kind: "direct" };
  }
  if (st.chains.length) {
    // Each sentence: when every component ended, counted from the moment you stopped talking (0).
    const every = st.chains.map((x) => { const vad = x.vad, turn = vad + x.timer, stt = turn + x.stt, disp = stt + x.dispatch, tr = disp + x.translate; return { vad, turn, words: x.wordsAt, stt, disp, tr, snd: tr + x.voice }; });
    const pick = idx != null && st.chains[idx] ? st.chains[idx] : null; // one sentence on its own, or null = all of them together
    const E = pick ? [every[idx]] : every;
    const m = (k) => mean(E.map((e) => e[k]));
    const A = (k) => (pick ? { avg: pick[k], max: pick[k], last: pick[k], n: 1 } : st.chain[k]);
    const mk = (label, vendor, key, s, e, extra = {}) => ({ label, vendor, start: s, end: e, avg: A(key)?.avg, max: A(key)?.max, last: A(key)?.last, n: A(key)?.n || 0, ...extra });
    const rows = [
      mk("Voice detector (VAD)", "Silero", "vad", 0, m("vad")),
      mk("Turn timer (your pause setting)", "", "timer", m("vad"), m("turn")),
      { label: "Speech recognition: words ready", vendor: names.recognise || "", start: 0, end: m("words"), avg: m("words"), max: Math.max(...E.map((e) => e.words)), n: E.length, overlap: true },
      mk("Speech recognition: extra wait", names.recognise || "", "stt", m("turn"), m("stt")),
      mk("Dispatcher (our code)", "", "dispatch", m("stt"), m("disp")),
      mk("Translation", names.translate || "", "translate", m("disp"), m("tr")),
      mk("Voice (TTS)", names.voice || "", "voice", m("tr"), m("snd")),
    ];
    return { direct, rows, median: pick ? pick.total : median, st, names, kind: "chain", pick };
  }
  // Older conversations: only the four big steps, one after the other.
  let at = 0;
  const rows = [["recognise", "Speech recognition", names.recognise], ["wait", "Built-in wait (our code)", ""], ["translate", "Translation", names.translate], ["voice", "Voice (TTS)", names.voice]]
    .map(([k, label, vendor]) => { const s = st.stage[k]; const r = { label, vendor, start: at, end: at + (s.avg || 0), ...s }; at = r.end; return r; }).filter((r) => r.n);
  return { direct, rows, median, st, names, kind: "coarse" };
}

// Why ONE sentence took as long as it did, in plain words (only from its own numbers).
function whySentence(ch) {
  const parts = [["Voice detector", ch.vad], ["Turn timer", ch.timer], ["Waiting for the speech recogniser's words", ch.stt], ["Dispatcher", ch.dispatch], ["Translation", ch.translate], ["Voice (TTS)", ch.voice]];
  const top = [...parts].sort((a, b) => b[1] - a[1])[0];
  const out = [`Longest part: ${top[0]} (${fmtT(top[1])}).`];
  if (ch.timer > 1.2) out.push(`The turn timer ran ${fmtT(ch.timer)}. It starts again every time the microphone hears sound after you stop (a breath, room noise, the next part of your sentence), so it can run longer than your pause setting.`);
  if (ch.wordsAt > 2) out.push(`The speech recogniser handed back the words ${fmtT(ch.wordsAt)} after you stopped. A long sentence, or a second check of an unsure one, takes longer; the turn cannot end before the words are there.`);
  return out;
}

// Everything else on the path that the server's clock does not cover, so nothing involved is left out.
function aroundRows(c) {
  const e = c.env || {};
  const ms = (v) => (num(v) == null ? "not measured" : fmtT(v / 1000));
  const out = [];
  out.push({ label: "Your device to our server (network)", vendor: "page ping, median", value: e.ping ? ms(e.ping.median ?? e.ping.last) : "not measured", note: "on top of the total: your voice travels to the server" });
  out.push({ label: "Voice path round trip (WebRTC)", vendor: e.link?.path ? `route ${e.link.path}` : "", value: e.link ? ms(e.link.rtt_ms) : "not measured", note: "on top of the total: the sound travels back to you" });
  out.push({ label: "Playback buffer in your browser", vendor: e.link?.jitter_ms != null ? `jitter ${ms(e.link.jitter_ms)}` : "", value: e.link ? ms(e.link.buffer_ms) : "not measured", note: "on top of the total: held before the sound plays" });
  for (const m of e.svc || []) out.push({ label: `${m.service} (${m.kind || "timing"})`, vendor: m.model || "service's own clock, as Pipecat measures it", value: `avg ${fmtT(m.avg)}, max ${fmtT(m.max)}`, note: "the service's own clock, from its request (not from when you stopped); already inside the rows above" });
  const q = (c.entries || []).map((x) => x.p && x.p.queued).filter((v) => num(v) != null);
  if (q.length) out.push({ label: "Queued behind the previous translation", vendor: `${q.length} sentence${q.length === 1 ? "" : "s"}`, value: `avg ${fmtT(q.reduce((a, b) => a + b, 0) / q.length)}`, note: "extra wait when you spoke before the last voice finished (not in the total)" });
  out.push({ label: "Microphone capture and speaker output", vendor: "your device", value: "not measured", note: "the app cannot see inside your hardware" });
  return out;
}

function latencyText(c, nameOf) {
  const { rows, median, st, direct, kind } = latencyRows(c);
  const head = `${when(c.at)} · ${[c.from, c.to].filter(Boolean).map(nameOf).join(" -> ") || "two devices"} · ${direct ? "Live voice" : "Standard"} · ${c.entries.length} sentences`;
  const lines = rows.map((r) => `${r.label}${r.vendor ? ` (${r.vendor})` : ""}: starts +${fmtT(r.start)}, takes ${fmtT(r.avg)} (slowest ${fmtT(r.max)}), ends +${fmtT(r.end)} after you stopped${r.overlap ? " (runs alongside the rows above)" : ""}`);
  const per = (direct ? st.direct : kind === "chain" ? st.withParts : st.std).map((r) => {
    if (direct) return `#${r.n}: first sound +${fmtT(r.parts.after_you_stopped)} after you stopped`;
    const ch = r.parts ? chainOf(r.parts) : null;
    if (!ch) return `#${r.n}: first sound +${fmtT(r.total)} after you stopped`; const turn = ch.vad + ch.timer, sent = turn + ch.stt + ch.dispatch, tr = sent + ch.translate; return `#${r.n}: after you stopped: VAD done +${fmtT(ch.vad)}, turn ended +${fmtT(turn)}, words ready +${fmtT(ch.wordsAt)}, sent +${fmtT(sent)}, translated +${fmtT(tr)}, first sound +${fmtT(tr + ch.voice)}`;
  });
  const around = aroundRows(c).map((r) => `${r.label}${r.vendor ? ` (${r.vendor})` : ""}: ${r.value} - ${r.note}`);
  return [head, `Median: ${fmtT(median)}`, "All times are counted from the moment you stopped talking (0).", ...lines, "", "Also involved:", ...around, "", ...per].join("\n");
}

export default function HistoryPanel({ open, onToggle, label, t, nameOf, items = [], onDelete, onClear, onCopy, copied, log = [], pipeline, env, langs, mode, live }) {
  const [openId, setOpenId] = useState(null);
  const [view, setView] = useState("chat");
  const [sure, setSure] = useState(false);
  const [sent, setSent] = useState(0); // which sentence the Latency tab shows (null = all of them together)
  useEffect(() => { setSent(0); }, [openId]);
  useEffect(() => {
    if (!open) return undefined;
    const k = (e) => { if (e.key === "Escape") onToggle(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [open, onToggle]);
  useEffect(() => { if (!open) { setOpenId(null); setSure(false); } }, [open]);

  // The call in progress is always in the list, even when saving to this browser is switched off.
  const liveId = log.length ? (log[0].at || null) : null;
  const all = useMemo(() => {
    const list = [...items];
    if (log.length && liveId != null && !list.some((c) => c.id === liveId)) {
      list.unshift(buildRecord({ id: liveId, log, engine: log[log.length - 1]?.engine || pipeline?.engine, mode: mode === "two devices" ? "room" : "one", from: langs?.from, to: langs?.to, env }));
    }
    return list;
  }, [items, log, liveId, pipeline, mode, langs, env]);
  const c = all.find((x) => x.id === openId) || null;
  const cn = (x) => (x ? nameOf(x) : "");
  const route = (x) => (x.mode === "two" ? t("historyTwo") : [x.from, x.to].filter(Boolean).map(cn).join(" → ") || t("historyOne"));

  const card = (x) => {
    const s = summary(x);
    const isLive = live && x.id === liveId;
    return (
      <li key={x.id}>
        <button type="button" className="hp-card" onClick={() => { setOpenId(x.id); setView("chat"); }}>
          <span className="hp-top"><b>{when(x.at)}</b>{isLive && <em className="hp-live"><i />live</em>}<EngineIcon engine={x.engine} /></span>
          <span className="hp-route">{route(x)}</span>
          <span className="hp-stats">
            <span><b>{x.entries.length}</b> {x.entries.length === 1 ? "sentence" : "sentences"}</span>
            {s.median != null && <span>median <b>{fmtT(s.median)}</b></span>}
            {s.fastest != null && s.slowest != null && <span>{fmtT(s.fastest)} to {fmtT(s.slowest)}</span>}
          </span>
          {x.entries[0] && <span className="hp-gist">{x.entries[0].o}</span>}
        </button>
      </li>
    );
  };

  const chat = (x) => (
    <>
      <div className="hp-tools">
        <button type="button" className="hx-btn" onClick={() => onCopy(historyText(x, cn))}>{COPY}<span>{copied ? "Copied" : "Copy conversation"}</span></button>
        <button type="button" className="hx-btn" onClick={() => download(`conversation-${new Date(x.at).toISOString().slice(0, 16).replace(/[T:]/g, "-")}.txt`, historyText(x, cn))}>{SAVE}<span>Download</span></button>
      </div>
      <ol className="hx-list">
        {x.entries.map((e, i) => (
          <li key={i} className={e.w === "me" ? "me" : "other"}>
            <div className="hx-meta">
              <time>{e.at ? clock(e.at) : ""}</time>
              <small>{e.f ? cn(e.f) : ""}{e.t ? ` → ${cn(e.t)}` : ""}</small>
              <button type="button" className="hx-ico hp-line-copy" onClick={() => onCopy(`${e.o}\n${e.r}`)} aria-label="Copy this sentence" title="Copy this sentence">{COPY}</button>
            </div>
            <p className="hx-o">{e.o}</p>
            {e.r && <p className="hx-t">{e.r}</p>}
          </li>
        ))}
      </ol>
    </>
  );

  const latency = (x) => {
    const base = latencyRows(x);
    const si = base.kind === "chain" && sent != null && base.st.chains.length ? Math.min(sent, base.st.chains.length - 1) : null;
    const { rows, kind, direct, st, median, pick } = si != null ? latencyRows(x, si) : base;
    const perRows = direct ? st.direct : kind === "chain" ? st.withParts : st.std;
    return (
      <>
        <div className="hp-tools">
          <button type="button" className="hx-btn" onClick={() => onCopy(latencyText(x, cn))}>{COPY}<span>{copied ? "Copied" : "Copy latency"}</span></button>
          <button type="button" className="hx-btn" onClick={() => download(`latency-${new Date(x.at).toISOString().slice(0, 16).replace(/[T:]/g, "-")}.txt`, latencyText(x, cn))}>{SAVE}<span>Download</span></button>
          <button type="button" className="hx-btn" onClick={() => download(`latency-${new Date(x.at).toISOString().slice(0, 16).replace(/[T:]/g, "-")}.csv`, timingsCsv(x), "text/csv")}>{SAVE}<span>CSV</span></button>
        </div>
        {rows.length === 0 ? <p className="hx-empty">No timings were recorded for this conversation.</p> : (
          <>
            {kind === "chain" && st.chains.length > 1 && (
              <div className="hp-sent" role="tablist" aria-label="Choose a sentence">
                {st.withParts.map((r, i) => (
                  <button key={r.n} type="button" role="tab" aria-selected={si === i} className={si === i ? "on" : ""} onClick={() => setSent(i)}>Sentence {i + 1}<small>+{fmtT(st.chains[i].total)}</small></button>
                ))}
                <button type="button" role="tab" aria-selected={si == null} className={si == null ? "on" : ""} onClick={() => setSent(null)}>Average<small>of all</small></button>
              </div>
            )}
            <p className="hx-note hp-zero"><b>0 = the moment you stopped talking.</b> Every time below is counted from there{pick ? ", for this one sentence." : ", averaged over all the sentences."}</p>
            <div className="hp-scroll">
            <table className="dbg-t hp-t">
              <thead><tr><th>Component</th><th className="hp-barh">Timeline</th><th>Starts</th><th>Takes</th><th>Ends</th></tr></thead>
              <tbody>
                {rows.map((r, i) => {
                  const scale = Math.max(...rows.map((q) => q.end || 0), 0.001);
                  return (
                    <tr key={i} className={r.overlap ? "hp-overlap" : ""}>
                      <td><b>{r.label}</b>{r.vendor && <small>{r.vendor}</small>}{r.overlap && <small>runs at the same time as the VAD and timer</small>}</td>
                      <td className="hp-bar"><span className="hp-lane"><i style={{ left: `${((r.start || 0) / scale) * 100}%`, width: `${Math.max(1.5, (((r.end || 0) - (r.start || 0)) / scale) * 100)}%`, background: COLORS[i % COLORS.length] }} /></span></td>
                      <td>+{fmtT(r.start)}</td><td>{fmtT(r.avg)}{num(r.max) != null && r.max > r.avg + 0.005 && <small>slowest {fmtT(r.max)}</small>}</td><td><b>+{fmtT(r.end)}</b></td>
                    </tr>
                  );
                })}
                <tr className="hp-total"><td colSpan={2}><b>First sound reaches the server</b><small>{pick ? "after you stopped, this sentence" : "after you stopped, median of the sentences"}</small></td><td></td><td>{!pick && <small>slowest {fmtT(summary(x).slowest)}</small>}</td><td><b>+{fmtT(median)}</b></td></tr>
                {!direct && num(x.env?.link?.rtt_ms) != null && <tr className="hp-total"><td colSpan={2}><b>About when you actually hear it</b><small>the above plus the voice path round trip ({fmtT(x.env.link.rtt_ms / 1000)})</small></td><td></td><td></td><td><b>+{fmtT(median + x.env.link.rtt_ms / 1000)}</b></td></tr>}
              </tbody>
            </table>
            </div>
            {pick && <ul className="hp-why">{whySentence(pick).map((w, i) => <li key={i}>{w}</li>)}</ul>}
            <h3 className="hp-h">Also involved (around the server)</h3>
            <table className="dbg-t hp-t hp-around">
              <tbody>
                {aroundRows(x).map((r, i) => (
                  <tr key={i}><td><b>{r.label}</b>{r.vendor && <small>{r.vendor}</small>}<small>{r.note}</small></td><td>{r.value}</td></tr>
                ))}
              </tbody>
            </table>
            {perRows.length > 0 && (
              <>
                <h3 className="hp-h">Each sentence (moments after you stopped)</h3>
                <div className="hp-scroll">
                  <table className="dbg-t num hp-t">
                    <thead>{direct
                      ? <tr><th>#</th><th>First sound</th><th>Gemini</th><th>Held</th></tr>
                      : <tr><th>#</th><th>VAD done</th><th>Turn ended</th><th>Words ready</th><th>Sent</th><th>Translated</th><th>First sound</th></tr>}</thead>
                    <tbody>
                      {perRows.slice(-40).map((r) => {
                        if (direct) return <tr key={r.n}><td>{r.n}</td><td>+{fmtT(r.parts.after_you_stopped)}</td><td>+{fmtT(r.parts.model_wait)}</td><td>+{fmtT(r.parts.held)}</td></tr>;
                        const ch = r.parts ? chainOf(r.parts) : null;
                        if (ch) { const turn = ch.vad + ch.timer, sent = turn + ch.stt + ch.dispatch, tr = sent + ch.translate; return <tr key={r.n}><td>{r.n}</td><td>+{fmtT(ch.vad)}</td><td>+{fmtT(turn)}</td><td>+{fmtT(ch.wordsAt)}</td><td>+{fmtT(sent)}</td><td>+{fmtT(tr)}</td><td><b>+{fmtT(tr + ch.voice)}</b></td></tr>; }
                        const w = r.parts?.recognise, s2 = (w || 0) + (r.parts?.wait || 0), t2 = s2 + (r.parts?.translate || 0);
                        return <tr key={r.n}><td>{r.n}</td><td>n/a</td><td>n/a</td><td>{w != null ? `+${fmtT(w)}` : "n/a"}</td><td>{w != null ? `+${fmtT(s2)}` : "n/a"}</td><td>{w != null ? `+${fmtT(t2)}` : "n/a"}</td><td><b>+{fmtT(r.total)}</b></td></tr>;
                      })}
                    </tbody>
                  </table>
                </div>
                {kind === "chain" && <p className="hx-note">Every column is a moment, counted from when you stopped talking. "Words ready" runs at the same time as the VAD and timer.</p>}
              </>
            )}
          </>
        )}
      </>
    );
  };

  return createPortal(
    <>
      <button type="button" className={`dev-handle ${open ? "on" : ""}`} onClick={onToggle} aria-expanded={!!open} aria-controls="dev-drawer" aria-label={label} title={label}>{CLOCK}</button>
      {open && (
        <div id="dev-drawer" className="hx" role="dialog" aria-label={t("historyTitle")}>
          <header className="hx-head">
            {c && <button type="button" className="hx-ico" onClick={() => setOpenId(null)} aria-label="Back to all conversations" title="Back">{BACK}</button>}
            <h2>{c ? when(c.at) : t("historyTitle")}</h2>
            {c && live && c.id === liveId ? null : c && <button type="button" className="hx-ico" onClick={() => { onDelete(c.id); setOpenId(null); }} aria-label="Delete this conversation" title="Delete">{TRASH}</button>}
            <button type="button" className="hx-ico" onClick={onToggle} aria-label={t("closeSheet")} title={t("closeSheet")}>{CLOSE}</button>
          </header>

          {!c && (
            <div className="hx-body">
              {all.length === 0 && <p className="hx-empty">{t("historyEmpty")}</p>}
              <ul className="hp-list">{all.map(card)}</ul>
              {items.length > 0 && (sure
                ? <p className="hx-note">Delete all saved conversations? <button type="button" className="hx-btn" onClick={() => { setSure(false); onClear(); }}>Yes, delete</button> <button type="button" className="hx-btn" onClick={() => setSure(false)}>No</button></p>
                : <button type="button" className="hx-btn hp-clear" onClick={() => setSure(true)}>{TRASH}<span>Delete all</span></button>)}
            </div>
          )}

          {c && (
            <>
              <p className="hp-meta">{route(c)} · {c.entries.length} {c.entries.length === 1 ? "sentence" : "sentences"} · <EngineIcon engine={c.engine} /></p>
              <nav className="hx-tabs" aria-label="View">
                <button type="button" className={view === "chat" ? "on" : ""} onClick={() => setView("chat")}>Conversation</button>
                <button type="button" className={view === "latency" ? "on" : ""} onClick={() => setView("latency")}>Latency</button>
              </nav>
              <div className="hx-body">{view === "chat" ? chat(c) : latency(c)}</div>
            </>
          )}
        </div>
      )}
    </>,
    document.body
  );
}
