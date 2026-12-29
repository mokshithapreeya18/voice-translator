import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { EngineIcon, debugStats, engineOf, chainFor, chainOf } from "./DebugPanel.jsx";
import { buildRecord, timingLog, historyText, download } from "./history.js";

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
function latencyRows(c) {
  const { st, direct, median } = summary(c);
  const names = st.vendors || {};
  if (direct) {
    const rows = [
      ["After you stopped, until the first sound", "after_you_stopped"],
      ["Gemini's own time", "model_wait"],
      ["Held on purpose by us", "held"],
    ].map(([label, k]) => ({ label, ...st.dstage[k] })).filter((r) => r.n);
    return { direct, rows, median, st, names, kind: "direct" };
  }
  if (st.chains.length) {
    const ch = chainFor(null);
    const rows = [];
    const arr = (k) => st.chain[k];
    for (const part of ch) {
      const a = arr(part.key);
      const label = part.key === "translate" ? (names.translate || "Translation") : part.key === "voice" ? (names.voice || "Voice") : part.key === "stt" ? `${names.recognise || "Speech recognition"} (extra wait)` : part.name;
      rows.push({ label, who: part.who, last: a.last, avg: a.avg, max: a.max, n: a.n });
      if (part.key === "timer") {
        const words = st.chains.map((x) => x.wordsAt).filter((v) => num(v) != null);
        if (words.length) rows.push({ label: `${names.recognise || "Speech recognition"} ready`, who: "service", last: words[words.length - 1], avg: words.reduce((x, y) => x + y, 0) / words.length, max: Math.max(...words), n: words.length, overlap: true });
      }
    }
    return { direct, rows, median, st, names, kind: "chain" };
  }
  const stage = [["recognise", names.recognise || "Speech recognition"], ["wait", "Built-in wait"], ["translate", names.translate || "Translation"], ["voice", names.voice || "Voice"]];
  const rows = stage.map(([k, label]) => ({ label, ...st.stage[k] })).filter((r) => r.n);
  return { direct, rows, median, st, names, kind: "coarse" };
}

function latencyText(c, nameOf) {
  const { rows, median, st, direct, kind } = latencyRows(c);
  const head = `${when(c.at)} · ${[c.from, c.to].filter(Boolean).map(nameOf).join(" -> ") || "two devices"} · ${direct ? "Live voice" : "Standard"} · ${c.entries.length} sentences`;
  const lines = rows.map((r) => `${r.label}: avg ${fmtT(r.avg)}, max ${fmtT(r.max)}, last ${fmtT(r.last)}${r.overlap ? " (runs alongside the rows above)" : ""}`);
  const per = (direct ? st.direct : kind === "chain" ? st.withParts : st.std).map((r) => {
    if (direct) return `#${r.n}: ${fmtT(r.parts.after_you_stopped)}`;
    const ch = r.parts ? chainOf(r.parts) : null;
    return ch ? `#${r.n}: ${fmtT(r.total)} = VAD ${fmtT(ch.vad)} + timer ${fmtT(ch.timer)} + recogniser extra ${fmtT(ch.stt)} + dispatcher ${fmtT(ch.dispatch)} + translation ${fmtT(ch.translate)} + voice ${fmtT(ch.voice)} (recogniser ready ${fmtT(ch.wordsAt)})` : `#${r.n}: ${fmtT(r.total)}`;
  });
  return [head, `Median: ${fmtT(median)}`, "", ...lines, "", ...per].join("\n");
}

export default function HistoryPanel({ open, onToggle, label, t, nameOf, items = [], onDelete, onClear, onCopy, copied, log = [], pipeline, langs, mode, live }) {
  const [openId, setOpenId] = useState(null);
  const [view, setView] = useState("chat");
  const [sure, setSure] = useState(false);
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
      list.unshift(buildRecord({ id: liveId, log, engine: log[log.length - 1]?.engine || pipeline?.engine, mode: mode === "two devices" ? "room" : "one", from: langs?.from, to: langs?.to }));
    }
    return list;
  }, [items, log, liveId, pipeline, mode, langs]);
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
    const { rows, kind, direct, st, median } = latencyRows(x);
    const perRows = direct ? st.direct : kind === "chain" ? st.withParts : st.std;
    return (
      <>
        <div className="hp-tools">
          <button type="button" className="hx-btn" onClick={() => onCopy(latencyText(x, cn))}>{COPY}<span>{copied ? "Copied" : "Copy latency"}</span></button>
        </div>
        {rows.length === 0 ? <p className="hx-empty">No timings were recorded for this conversation.</p> : (
          <>
            <table className="dbg-t hp-t">
              <thead><tr><th>Component</th><th>Average</th><th>Slowest</th></tr></thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={i} className={r.overlap ? "hp-overlap" : ""}>
                    <td><b>{r.label}</b>{r.overlap && <small>runs alongside the two rows above</small>}</td>
                    <td>{fmtT(r.avg)}</td><td>{fmtT(r.max)}</td>
                  </tr>
                ))}
                <tr className="hp-total"><td><b>{direct ? "Total after you stopped" : "Total until the first sound"}</b></td><td><b>{fmtT(median)}</b><small>median</small></td><td><b>{fmtT(summary(x).slowest)}</b></td></tr>
              </tbody>
            </table>
            {perRows.length > 0 && (
              <>
                <h3 className="hp-h">Each sentence</h3>
                <div className="hp-scroll">
                  <table className="dbg-t num hp-t">
                    <thead>{direct
                      ? <tr><th>#</th><th>Total</th><th>Gemini</th><th>Held</th></tr>
                      : kind === "chain"
                        ? <tr><th>#</th><th>Total</th><th>VAD</th><th>Timer</th><th>STT</th><th>Disp.</th><th>Transl.</th><th>Voice</th></tr>
                        : <tr><th>#</th><th>Total</th><th>STT</th><th>Wait</th><th>Transl.</th><th>Voice</th></tr>}</thead>
                    <tbody>
                      {perRows.slice(-40).map((r) => {
                        if (direct) return <tr key={r.n}><td>{r.n}</td><td>{fmtT(r.parts.after_you_stopped)}</td><td>{fmtT(r.parts.model_wait)}</td><td>{fmtT(r.parts.held)}</td></tr>;
                        const ch = kind === "chain" && r.parts ? chainOf(r.parts) : null;
                        return ch
                          ? <tr key={r.n}><td>{r.n}</td><td>{fmtT(r.total)}</td><td>{fmtT(ch.vad)}</td><td>{fmtT(ch.timer)}</td><td>{fmtT(ch.wordsAt)}</td><td>{fmtT(ch.dispatch)}</td><td>{fmtT(ch.translate)}</td><td>{fmtT(ch.voice)}</td></tr>
                          : <tr key={r.n}><td>{r.n}</td><td>{fmtT(r.total)}</td><td>{fmtT(r.parts?.recognise)}</td><td>{fmtT(r.parts?.wait)}</td><td>{fmtT(r.parts?.translate)}</td><td>{fmtT(r.parts?.voice)}</td></tr>;
                      })}
                    </tbody>
                  </table>
                </div>
                {kind === "chain" && <p className="hx-note">STT is when the recogniser's final words were ready, counted from when you stopped. It overlaps the VAD and Timer columns.</p>}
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
