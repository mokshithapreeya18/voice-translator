import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { TabList, Tab } from "@astryxdesign/core/TabList";
import { CloseButton, IconButton } from "./ui.jsx";
import { DebugBody, EngineIcon, debugStats } from "./DebugPanel.jsx";

// The right-hand drawer: this call's conversation with the time and the delay of each sentence, and what each part of the delay is made of,
// each part named by the service that did it. Earlier calls and the long developer view are one tap away. Icon-led, little text.
const I = (d) => <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>;
const CLOCK = I("M3 12a9 9 0 1 0 3-6.7M3 4v5h5M12 7v5l3 2");
const CLOSE = I("M6 6l12 12M18 6L6 18");

// "Sarvam Saaras" + "STT" -> "Sarvam STT": the company and the job, so it is clear at a glance which component this time belongs to
const role = (name, job) => (name ? `${String(name).split(" ")[0]} ${job}` : "");
const secs = (v) => (typeof v === "number" && Number.isFinite(v) ? `${v.toFixed(v < 10 ? 2 : 1)} s` : null);
const clock = (at) => { try { return new Date(at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }); } catch { return ""; } };

export default function HistoryPanel({ open, onToggle, label, t, nameOf, onEarlier, ...dev }) {
  const [showDev, setShowDev] = useState(false);
  useEffect(() => {
    if (!open) return undefined;
    const k = (e) => { if (e.key === "Escape") onToggle(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [open, onToggle]);
  useEffect(() => { if (!open) setShowDev(false); }, [open]);
  const { log = [], pipeline } = dev;
  const st = debugStats(log);
  const names = st.vendors || {};
  const direct = pipeline?.engine === "direct";
  const rows = log.filter((x) => x.original || x.translated);
  const parts = [
    ["recognise", role(names.recognise, "STT") || t("hxHear")],
    ["wait", t("hxWait")],
    ["translate", role(names.translate, "LLM") || t("hxTranslate")],
    ["voice", role(names.voice, "TTS") || t("hxVoice")],
  ];
  const typical = direct ? st.directMedian : st.median;
  return createPortal(
    <>
      <IconButton className={`dev-handle ${open ? "on" : ""}`} onClick={onToggle} aria-expanded={!!open} aria-controls="dev-drawer" label={label} tooltip={label} icon={CLOCK} />
      {open && !showDev && (
        <div id="dev-drawer" className="hx" role="dialog" aria-label={t("historyTitle")}>
          <header className="hx-head">
            <h2>{t("historyTitle")}</h2>
            <CloseButton label={t("closeSheet")} onClick={onToggle} />
          </header>
          <TabList value="this" onChange={(v) => { if (v === "calls") onEarlier(); if (v === "dev") setShowDev(true); }} layout="fill" hasDivider aria-label={t("historyTitle")}>
            <Tab value="this" label={t("hxThis")} />
            <Tab value="calls" label={t("hxCalls")} />
            <Tab value="dev" label={t("hxDev")} />
          </TabList>
          <div className="hx-body">
            {typical != null && (
              <section className="hx-sum" aria-label={t("hxTypical")}>
                <div className="hx-big"><b>{secs(typical)}</b><span>{t("hxTypical")}</span></div>
                {direct ? (
                  <p className="hx-part"><span>{pipeline?.provider || t("engineDirect")}</span><b>{secs(typical)}</b></p>
                ) : parts.map(([k, name]) => {
                  const v = st.stage[k]?.avg;
                  return v != null ? <p className="hx-part" key={k}><span>{name}</span><b>{secs(v)}</b></p> : null;
                })}
              </section>
            )}
            {rows.length === 0 && <EmptyState icon={CLOCK} title={t("hxEmpty")} />}
            <ol className="hx-list">
              {rows.map((x, i) => {
                const v = x.vendors || names;
                return (
                  <li key={i} className={x.who === "me" ? "me" : "other"}>
                    <div className="hx-meta">
                      <time>{clock(x.at)}</time>
                      <small>{x.from ? nameOf(x.from) : ""}{x.to ? ` → ${nameOf(x.to)}` : ""}</small>
                      <EngineIcon engine={x.engine} />
                      {secs(x.delay) && <b className="hx-delay">{secs(x.delay)}</b>}
                    </div>
                    <p className="hx-o">{x.original}</p>
                    {x.translated && <p className="hx-t">{x.translated}</p>}
                    {x.parts && x.engine !== "direct" && (
                      <p className="hx-chips">
                        {[["recognise", role(v.recognise, "STT")], ["wait", null], ["translate", role(v.translate, "LLM")], ["voice", role(v.voice, "TTS")], ["queued", null]].map(([k, nm]) =>
                          typeof x.parts[k] === "number" ? <span key={k} className={k === "queued" ? "hx-chip hx-queued" : "hx-chip"} title={k === "queued" ? t("hxQueuedTip") : undefined}><i>{nm || { recognise: t("hxHear"), wait: t("hxWait"), translate: t("hxTranslate"), voice: t("hxVoice"), queued: t("hxQueued") }[k]}</i>{secs(x.parts[k])}</span> : null)}
                      </p>
                    )}
                  </li>
                );
              })}
            </ol>
          </div>
        </div>
      )}
      {open && showDev && <DebugBody {...dev} t={t} live={dev.live} onClose={() => setShowDev(false)} />}
    </>,
    document.body
  );
}
