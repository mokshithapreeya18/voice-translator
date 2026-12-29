import { useState } from "react";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Button, CloseButton, IconButton, Toggle, Win } from "./ui.jsx";
import { historyText, entryText, download, timingLog, timingsText, timingsCsv, historyFullText, entryFullText } from "./history.js";
import { EngineIcon, engineOf, debugStats } from "./DebugPanel.jsx";

// Past conversations: a list, and one conversation to read, copy, download or delete. Icon-led, little text.
const I = (d) => <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" style={{ fill: "none" }} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>;
export const HISTORY_ICON = I("M3 12a9 9 0 1 0 3-6.7M3 4v5h5M12 7v5l3 2");
const BACK = I("M15 18l-6-6 6-6");
const COPY = I("M9 9h11v11H9zM5 15V5a1 1 0 0 1 1-1h10");
const SAVE = I("M12 4v11m0 0l-4-4m4 4l4-4M5 20h14");
const PULSE = I("M3 12h4l3-8 4 16 3-8h4");
const secs = (v) => (typeof v === "number" && Number.isFinite(v) ? `${v.toFixed(v < 10 ? 2 : 1)} s` : null);
const role = (name, job) => (name ? `${String(name).split(" ")[0]} ${job}` : "");
const TRASH = I("M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3");

export default function History({ items, onClose, onDelete, onClear, onCopy, copied, t, nameOf, lang }) {
  const [openId, setOpenId] = useState(null);
  const [sure, setSure] = useState(false);
  const [withTimes, setWithTimes] = useState(true); // update HS: ONE view per conversation: each sentence carries its own timing; Copy and downloads include the timings while this is on
  const c = items.find((x) => x.id === openId) || null;
  const when = (at) => new Date(at).toLocaleString(lang || undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
  const langs = (x) => (x.mode === "two" ? t("historyTwo") : [x.from, x.to].filter(Boolean).map(nameOf).join(" → ") || t("historyOne"));
  const stamp = (x) => new Date(x.at).toISOString().slice(0, 16).replace(/[T:]/g, "-");

  const oneView = (c) => {
    const st = debugStats(timingLog(c));
    const direct = engineOf(c.engine) === "direct";
    const names = st.vendors || {};
    const typical = direct ? st.directMedian : st.median;
    const text = (x) => (withTimes ? entryFullText(x, nameOf, names) : entryText(x, nameOf));
    return (
      <>
        <div className="hist-tools">
          <Button variant="primary" label={copied ? t("copied") : t("historyCopy")} icon={COPY} onClick={() => onCopy(withTimes ? historyFullText(c, nameOf) : historyText(c, nameOf))} />
          <Button label={t("historyTxt")} icon={SAVE} onClick={() => download(`conversation-${stamp(c)}.txt`, withTimes ? historyFullText(c, nameOf) : historyText(c, nameOf))} />
          <Button label="JSON" icon={SAVE} onClick={() => download(`conversation-${stamp(c)}.json`, JSON.stringify(c, null, 2), "application/json")} />
          {withTimes && <Button label="CSV" icon={SAVE} onClick={() => download(`timings-${stamp(c)}.csv`, timingsCsv(c), "text/csv")} />}
          <Button variant="destructive" label={t("historyDelete")} icon={TRASH} onClick={() => { onDelete(c.id); setOpenId(null); }} />
        </div>
        <Toggle label={t("histTabTimes")} value={withTimes} onChange={setWithTimes} />
        {withTimes && typical != null && (
          <p className="hist-sum">
            <span><b>{secs(typical)}</b> {t("hxTypical")}</span>
            <span>{t("histFastest")} <b>{secs(st.fastest)}</b></span>
            <span>{t("histSlowest")} <b>{secs(st.slowest)}</b></span>
            {Object.values(names).filter(Boolean).length > 0 && <span className="hist-svc">{Object.values(names).filter(Boolean).join(" · ")}</span>}
          </p>
        )}
        {withTimes && !c.entries.some((x) => typeof x.d === "number") && <p className="hist-note">{t("histNoTimes")}</p>}
        <ol className="hist-turns">
          {c.entries.map((x, i) => {
            const v = x.v || names;
            return (
              <li key={i} className={x.w === "me" ? "me" : "other"}>
                <small className="hist-line-head">
                  <span>{x.at ? <time dateTime={new Date(x.at).toISOString()}>{new Date(x.at).toLocaleTimeString(lang || undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" })}</time> : null}{withTimes && typeof x.d === "number" ? <b className="hist-delay">{secs(x.d)}</b> : null}</span>
                  <IconButton variant="ghost" className="hist-line-copy" label={t("historyCopy")} tooltip={t("historyCopy")} icon={COPY} onClick={() => onCopy(text(x))} />
                </small>
                <p>{x.o}</p>
                <p className="tr"><small>{nameOf(x.t)}</small>{x.r}</p>
                {withTimes && x.p && !direct && (
                  <p className="hx-chips">
                    {[["recognise", role(v.recognise, "STT")], ["wait", null], ["translate", role(v.translate, "LLM")], ["voice", role(v.voice, "TTS")], ["queued", null]].map(([k, nm]) =>
                      typeof x.p[k] === "number" ? <span key={k} className={k === "queued" ? "hx-chip hx-queued" : "hx-chip"} title={k === "queued" ? t("hxQueuedTip") : undefined}><i>{nm || { recognise: t("hxHear"), wait: t("hxWait"), translate: t("hxTranslate"), voice: t("hxVoice"), queued: t("hxQueued") }[k]}</i> {secs(x.p[k])}</span> : null)}
                  </p>
                )}
              </li>
            );
          })}
        </ol>
      </>
    );
  };

  return (
    <Win onClose={onClose} label={t("historyTitle")} className="hist" width={560}>
      <header className="win-head">
        {c && <IconButton variant="ghost" label={t("historyBack")} tooltip={t("historyBack")} icon={BACK} onClick={() => setOpenId(null)} />}
        <h2>{c ? when(c.at) : t("historyTitle")}</h2>
        <CloseButton label={t("closeSheet")} onClick={onClose} />
      </header>

      {!c && (
        <>
          {items.length === 0 && <EmptyState icon={HISTORY_ICON} title={t("historyEmpty")} />}
          <ul className="hist-list">
            {items.map((x) => (
              <li key={x.id}>
                <Button className="hist-row" label={`${when(x.at)} · ${langs(x)}`} onClick={() => setOpenId(x.id)}>
                  <span className="hist-row-in">
                    <b>{when(x.at)}</b>
                    <span>{langs(x)}</span>
                    <small className="hist-eng"><span className={`eng-badge eng-${engineOf(x.engine)}`}><EngineIcon engine={x.engine} />{engineOf(x.engine) === "direct" ? t("historyLive") : t("historyStd")}</span> {x.entries.length}</small>
                    {x.entries[0] && <em>{x.entries[0].o}</em>}
                  </span>
                </Button>
              </li>
            ))}
          </ul>
          {items.length > 0 && (sure
            ? <div className="hist-sure"><p>{t("historySure")}</p><Button variant="destructive" label={t("historyYes")} onClick={() => { setSure(false); onClear(); }} /><Button label={t("historyNo")} onClick={() => setSure(false)} /></div>
            : <Button variant="ghost" label={t("historyClear")} icon={TRASH} onClick={() => setSure(true)} />)}
        </>
      )}

      {c && (
        <>
          <p className="hist-meta">{langs(c)} · <span className={`eng-badge eng-${engineOf(c.engine)}`}><EngineIcon engine={c.engine} />{engineOf(c.engine) === "direct" ? t("historyLive") : t("historyStd")}</span></p>
          {oneView(c)}
        </>
      )}
    </Win>
  );
}
