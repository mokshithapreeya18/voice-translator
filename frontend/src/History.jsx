import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { historyText, entryText, download, timingLog, timingsText, timingsCsv } from "./history.js";
import { EngineIcon, engineOf, debugStats } from "./DebugPanel.jsx";

// Past conversations: a list, and one conversation to read, copy, download or delete. Icon-led, little text.
const I = (d) => <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" style={{ fill: "none" }} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>;
export const HISTORY_ICON = I("M3 12a9 9 0 1 0 3-6.7M3 4v5h5M12 7v5l3 2");
const BACK = I("M15 18l-6-6 6-6");
const COPY = I("M9 9h11v11H9zM5 15V5a1 1 0 0 1 1-1h10");
const SAVE = I("M12 4v11m0 0l-4-4m4 4l4-4M5 20h14");
const CHAT = I("M4 5h16v11H8l-4 4V5z");
const PULSE = I("M3 12h4l3-8 4 16 3-8h4");
const secs = (v) => (typeof v === "number" && Number.isFinite(v) ? `${v.toFixed(v < 10 ? 2 : 1)} s` : null);
const role = (name, job) => (name ? `${String(name).split(" ")[0]} ${job}` : "");
const TRASH = I("M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3");

export default function History({ items, onClose, onDelete, onClear, onCopy, copied, t, nameOf, lang }) {
  const [openId, setOpenId] = useState(null);
  const [sure, setSure] = useState(false);
  const [tab, setTab] = useState("chat"); // update GZ: a saved conversation has two tabs: what was said, and the timings
  useEffect(() => {
    const k = (e) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  const c = items.find((x) => x.id === openId) || null;
  const when = (at) => new Date(at).toLocaleString(lang || undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
  const langs = (x) => (x.mode === "two" ? t("historyTwo") : [x.from, x.to].filter(Boolean).map(nameOf).join(" → ") || t("historyOne"));
  const stamp = (x) => new Date(x.at).toISOString().slice(0, 16).replace(/[T:]/g, "-");

  const chatTab = (c) => (
    <>
      <div className="hist-tools">
        <button type="button" className="hist-btn" onClick={() => onCopy(historyText(c, nameOf))}>{COPY}<span>{copied ? t("copied") : t("historyCopy")}</span></button>
        <button type="button" className="hist-btn" onClick={() => download(`conversation-${stamp(c)}.txt`, historyText(c, nameOf))}>{SAVE}<span>{t("historyTxt")}</span></button>
        <button type="button" className="hist-btn" onClick={() => download(`conversation-${stamp(c)}.json`, JSON.stringify(c, null, 2), "application/json")}>{SAVE}<span>JSON</span></button>
        <button type="button" className="hist-del" onClick={() => { onDelete(c.id); setOpenId(null); }}>{TRASH}<span>{t("historyDelete")}</span></button>
      </div>
      <ol className="hist-turns">
        {c.entries.map((x, i) => (
          <li key={i} className={x.w === "me" ? "me" : "other"}>
            <small className="hist-line-head">
              <span>{x.at ? <time dateTime={new Date(x.at).toISOString()}>{new Date(x.at).toLocaleTimeString(lang || undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" })}</time> : null}{typeof x.d === "number" ? ` · ${x.d} s` : ""}</span>
              <button type="button" className="hist-ico hist-line-copy" onClick={() => onCopy(entryText(x, nameOf))} aria-label={t("historyCopy")} title={t("historyCopy")}>{COPY}</button>
            </small>
            <p>{x.o}</p>
            <p className="tr"><small>{nameOf(x.t)}</small>{x.r}</p>
          </li>
        ))}
      </ol>
    </>
  );
  const timesTab = (c) => {
    const st = debugStats(timingLog(c));
    const direct = engineOf(c.engine) === "direct";
    const names = st.vendors || {};
    const parts = [["recognise", role(names.recognise, "STT") || t("hxHear")], ["wait", t("hxWait")], ["translate", role(names.translate, "LLM") || t("hxTranslate")], ["voice", role(names.voice, "TTS") || t("hxVoice")]];
    const typical = direct ? st.directMedian : st.median;
    const rows = c.entries.filter((x) => typeof x.d === "number");
    return (
      <>
        <div className="hist-tools">
          <button type="button" className="hist-btn" onClick={() => onCopy(timingsText(c, nameOf))}>{COPY}<span>{copied ? t("copied") : t("historyCopy")}</span></button>
          <button type="button" className="hist-btn" onClick={() => download(`timings-${stamp(c)}.csv`, timingsCsv(c), "text/csv")}>{SAVE}<span>CSV</span></button>
          <button type="button" className="hist-btn" onClick={() => download(`timings-${stamp(c)}.txt`, timingsText(c, nameOf))}>{SAVE}<span>{t("historyTxt")}</span></button>
        </div>
        {rows.length === 0 && <p className="hist-empty"><span aria-hidden="true">{PULSE}</span>{t("histNoTimes")}</p>}
        {typical != null && (
          <section className="hx-sum" aria-label={t("hxTypical")}>
            <div className="hx-big"><b>{secs(typical)}</b><span>{t("hxTypical")}</span></div>
            {!direct && parts.map(([k, name]) => { const v = st.stage[k]?.avg; return v != null ? <p className="hx-part" key={k}><span>{name}</span><b>{secs(v)}</b></p> : null; })}
            <p className="hx-part"><span>{t("histFastest")}</span><b>{secs(st.fastest)}</b></p>
            <p className="hx-part"><span>{t("histSlowest")}</span><b>{secs(st.slowest)}</b></p>
            <p className="hx-part"><span>{t("histOver3")}</span><b>{st.over3}</b></p>
          </section>
        )}
        <section className="hist-dev" aria-label={t("hxDev")}>
          <p className="hx-part"><span>{t("histServices")}</span><b>{Object.values(names).filter(Boolean).join(" · ") || "-"}</b></p>
          {c.voices && <p className="hx-part"><span>{t("histVoices")}</span><b className="hist-voices">{String(c.voices).replace(/^VOICES:\s*/, "")}</b></p>}
        </section>
        <ol className="hx-list">
          {rows.map((x, i) => {
            const v = x.v || names;
            return (
              <li key={i} className={x.w === "me" ? "me" : "other"}>
                <div className="hx-meta">
                  <time>{x.at ? new Date(x.at).toLocaleTimeString(lang || undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" }) : ""}</time>
                  <small>{x.f ? nameOf(x.f) : ""}{x.t ? ` → ${nameOf(x.t)}` : ""}</small>
                  <b className="hx-delay">{secs(x.d)}</b>
                </div>
                <p className="hx-o">{x.o}</p>
                {x.p && !direct && (
                  <p className="hx-chips">
                    {[["recognise", role(v.recognise, "STT")], ["wait", null], ["translate", role(v.translate, "LLM")], ["voice", role(v.voice, "TTS")]].map(([k, nm]) =>
                      typeof x.p[k] === "number" ? <span key={k} className="hx-chip"><i>{nm || { recognise: t("hxHear"), wait: t("hxWait"), translate: t("hxTranslate"), voice: t("hxVoice") }[k]}</i> {secs(x.p[k])}</span> : null)}
                  </p>
                )}
              </li>
            );
          })}
        </ol>
      </>
    );
  };

  return createPortal(
    <div className="hist-back" role="dialog" aria-modal="true" aria-label={t("historyTitle")} onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <section className="hist">
        <header className="hist-head">
          {c && <button type="button" className="hist-ico" onClick={() => setOpenId(null)} aria-label={t("historyBack")} title={t("historyBack")}>{BACK}</button>}
          <h2>{c ? when(c.at) : t("historyTitle")}</h2>
          <button type="button" className="hist-ico" onClick={onClose} aria-label={t("closeSheet")} title={t("closeSheet")}>×</button>
        </header>

        {!c && (
          <div className="hist-body">
            {items.length === 0 && <p className="hist-empty"><span aria-hidden="true">{HISTORY_ICON}</span>{t("historyEmpty")}</p>}
            <ul className="hist-list">
              {items.map((x) => (
                <li key={x.id}>
                  <button type="button" className="hist-row" onClick={() => { setTab("chat"); setOpenId(x.id); }}>
                    <b>{when(x.at)}</b>
                    <span>{langs(x)}</span>
                    <small className="hist-eng"><span className={`eng-badge eng-${engineOf(x.engine)}`}><EngineIcon engine={x.engine} />{engineOf(x.engine) === "direct" ? t("historyLive") : t("historyStd")}</span> {x.entries.length}</small>
                    {x.entries[0] && <em>{x.entries[0].o}</em>}
                  </button>
                </li>
              ))}
            </ul>
            {items.length > 0 && (sure
              ? <p className="hist-sure">{t("historySure")} <button type="button" className="hist-del" onClick={() => { setSure(false); onClear(); }}>{t("historyYes")}</button> <button type="button" className="hist-btn" onClick={() => setSure(false)}>{t("historyNo")}</button></p>
              : <button type="button" className="hist-del" onClick={() => setSure(true)}>{TRASH}<span>{t("historyClear")}</span></button>)}
          </div>
        )}

        {c && (
          <div className="hist-body">
            <div className="hist-tabs" role="tablist" aria-label={t("historyTitle")}>
              <button type="button" role="tab" aria-selected={tab === "chat"} className={tab === "chat" ? "on" : ""} onClick={() => setTab("chat")}>{CHAT}<span>{t("histTabChat")}</span></button>
              <button type="button" role="tab" aria-selected={tab === "times"} className={tab === "times" ? "on" : ""} onClick={() => setTab("times")}>{PULSE}<span>{t("histTabTimes")}</span></button>
            </div>
            <p className="hist-meta">{langs(c)} · <span className={`eng-badge eng-${engineOf(c.engine)}`}><EngineIcon engine={c.engine} />{engineOf(c.engine) === "direct" ? t("historyLive") : t("historyStd")}</span></p>
            {tab === "chat" ? chatTab(c) : timesTab(c)}
          </div>
        )}
      </section>
    </div>,
    document.body
  );
}
