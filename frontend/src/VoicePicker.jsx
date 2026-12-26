import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { EngineIcon, engineOf } from "./DebugPanel.jsx";
import CloneCard, { MIC } from "./CloneCard.jsx";
import { fetchCatalog, onPreview, playPreview, previewKey, stopPreview, STD_LANGS } from "./voice.js";

// Choose the voice that speaks the translation, and hear it first. Icon-led, little text.
const I = (d, extra = {}) => <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" {...extra}><path d={d} /></svg>;
export const VOICE_ICON = I("M4 9.5v5h3.5L12 18.5v-13L7.5 9.5H4zM15.5 9a4 4 0 0 1 0 6M18.2 6.3a8 8 0 0 1 0 11.4"); // a speaker with sound waves (the microphone icon is the mute control)
const PLAY = <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="currentColor"><path d="M8 5v14l11-7z" /></svg>;
const STOP = <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="currentColor"><path d="M6 6h12v12H6z" /></svg>;
const SPIN = <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" className="vp-spin" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round"><path d="M12 3a9 9 0 1 0 9 9" /></svg>;
const FEMALE = <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><circle cx="12" cy="8" r="4.5" /><path d="M12 12.5V21M8.5 17.5h7" /></svg>;
const MALE = <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><circle cx="10" cy="14" r="4.5" /><path d="M13.5 10.5L20 4M15 4h5v5" /></svg>;
const LOCK = I("M7 11V8a5 5 0 0 1 10 0v3M6 11h12v9H6z", { width: 16, height: 16 });

export default function VoicePicker({ botUrl, prefs, onPick, onClose, t, nameOf, langs, inRoom, startEngine, busy, liveCall, liveModel = "gemini", onUseModel, lockEngine = false, onCatalog, applyNote, clones = {}, uiLang = "en", onCloneSaved, onCloneUse, onCloneDelete }) {
  const [cat, setCat] = useState(null);
  const [status, setStatus] = useState("loading"); // loading | ok | failed
  const [tab, setTab] = useState(engineOf(startEngine));
  const [pv, setPv] = useState({ key: null, phase: "idle" });
  const [note, setNote] = useState(""); // a short plain message after a failed preview
  const [limited, setLimited] = useState(false);
  const [gender, setGender] = useState(""); // "" = any | "f" | "m": shows only the voices of that kind (the chosen one always stays)
  const [off, setOff] = useState({ standard: false, live: false }); // the server said previews are off: hide the play buttons for that engine
  const closeRef = useRef(null);

  useEffect(() => {
    let alive = true;
    fetchCatalog(botUrl).then((c) => { if (alive) { setCat(c); setStatus("ok"); onCatalog && onCatalog(c); } }).catch(() => { if (alive) setStatus("failed"); });
    return () => { alive = false; };
  }, [botUrl]);
  useEffect(() => onPreview(setPv), []);
  useEffect(() => () => stopPreview(), []);                 // closing the window stops the sound
  useEffect(() => { if (busy) stopPreview(); }, [busy]);     // never talk over a translation that is being spoken
  useEffect(() => {
    const k = (e) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  useEffect(() => { try { closeRef.current && closeRef.current.focus(); } catch { /* ignore */ } }, []);

  const rows = inRoom ? [langs.source] : [...new Set([langs.target, langs.source])];
  const rowLangs = rows.filter((l) => STD_LANGS.includes(l));
  const voiceModels = cat ? (cat.voiceModels || []) : [];
  const otherModel = voiceModels.length > 0 && !voiceModels.includes(liveModel); // the model in use has no voice choice (OpenAI): the voices that exist are another model's
  const modelLabel = (m) => (m === "openai" ? "OpenAI" : "Gemini");
  const previewOn = cat ? (tab === "direct" ? cat.preview.live && !off.live : cat.preview.standard && !off.standard) : false;
  const liveLang = (inRoom ? langs.source : langs.target) || "en"; // a Live voice sample is spoken in the language the person translates into

  const tap = async (engine, lang, voice) => {
    if (busy) return;
    setNote("");
    const r = await playPreview(botUrl, engine, lang, voice);
    if (r && r.ok === false) {
      const reason = r.reason;
      if (reason === "limited" || reason === "slow" || reason === "daily") setLimited(reason === "limited");
      if (reason === "off") { setOff((o) => ({ ...o, [engine === "live" ? "live" : "standard"]: true })); setNote(t("voicePreviewOff")); return; }
      if (reason === "refused" || reason === "unknown") { // the voice is gone: reload the list (it no longer has the row)
        setNote(t("voiceRefused"));
        fetchCatalog(botUrl, { force: true }).then((c) => { setCat(c); onCatalog && onCatalog(c); }).catch(() => { /* keep the list */ });
        return;
      }
      setNote(t(reason === "slow" ? "voiceSlow" : reason === "daily" ? "voiceDaily" : reason === "limited" ? "voiceLimited" : reason === "offline" ? "voiceOffline" : "voicePreviewFailed"));
    }
  };

  const shown = (list, chosen, def) => list.filter((v) => !gender || v.gender === gender || v.noSample || v.id === chosen || (!chosen && v.id === def));
  const voiceRow = (engine, lang, v, chosen, def) => {
    const key = previewKey(engine, lang, v.id);
    const mine = pv.key === key;
    const loading = mine && pv.phase === "loading", playing = mine && pv.phase === "playing";
    const selected = chosen === v.id || (!chosen && def === v.id);
    const name = `${v.label}${v.style ? ` · ${v.style}` : ""}`;
    const canPlay = previewOn && !v.noSample; // "same as the speaker" has no sample to play
    return (
      <li key={v.id} className={`vp-row ${selected ? "on" : ""}`}>
        {canPlay ? (
          <button type="button" className="vp-play" onClick={() => tap(engine, lang, v.id)} disabled={busy} aria-pressed={playing}
            aria-label={`${playing ? t("voiceStop") : t("voicePreview")}: ${name}`} title={busy ? t("voiceBusy") : playing ? t("voiceStop") : t("voicePreview")}>
            {busy ? LOCK : loading ? SPIN : playing ? STOP : PLAY}
          </button>
        ) : <span className="vp-play off" aria-hidden="true">{VOICE_ICON}</span>}
        <label className="vp-pick">
          <input type="radio" name={`voice-${engine}-${engine === "live" ? "live" : lang}`} checked={selected} onChange={() => { if (engine === "live" && otherModel && onUseModel) onUseModel(voiceModels[0]); onPick(engine, lang, v.id); if (canPlay && !busy) tap(engine, lang, v.id); }} />
          <span className="vp-name"><b>{v.label}</b>{v.style && <small>{v.style}</small>}</span>
          {v.gender === "f" && <span className="vp-gender" title={t("voiceFemale")} role="img" aria-label={t("voiceFemale")}>{FEMALE}</span>}
          {v.gender === "m" && <span className="vp-gender" title={t("voiceMale")} role="img" aria-label={t("voiceMale")}>{MALE}</span>}
          {def === v.id && <span className="vp-tag">{t("voiceDefault")}</span>}
          <span className="vp-radio" aria-hidden="true" />
        </label>
      </li>
    );
  };

  return createPortal(
    <div className="hist-back" role="dialog" aria-modal="true" aria-label={t("voiceTitle")} onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <section className="hist vp">
        <header className="hist-head">
          <span className="vp-head-ico" aria-hidden="true">{VOICE_ICON}</span>
          <h2>{t("voiceTitle")}</h2>
          <button type="button" ref={closeRef} className="hist-ico" onClick={onClose} aria-label={t("closeSheet")} title={t("closeSheet")}>×</button>
        </header>
        <div className="hist-body">
          {status === "loading" && <p className="hist-empty" role="status"><span aria-hidden="true">{SPIN}</span>{t("voiceLoading")}</p>}
          {status === "failed" && <p className="hist-empty" role="status"><span aria-hidden="true">{VOICE_ICON}</span>{t("voiceUnavailable")}</p>}
          {status === "ok" && cat && (
            <>
              <div className="vp-tabs" role="tablist" aria-label={t("engineLabel")}>
                {(lockEngine ? [engineOf(startEngine)] : ["standard", "direct"]).filter((e) => e !== "direct" || voiceModels.length > 0).map((e) => (
                  <button key={e} type="button" role="tab" aria-selected={tab === e} className={`vp-tab eng-${e} ${tab === e ? "on" : ""}`} onClick={() => { stopPreview(); setNote(""); setTab(e); }}>
                    <EngineIcon engine={e} />{t(e === "direct" ? "engineDirect" : "engineStandard")}
                    {liveCall && engineOf(startEngine) === e && <small className="vp-now">{t("voiceNow")}</small>}
                  </button>
                ))}
              </div>
              {busy && <p className="vp-busy" role="status">{LOCK}<span>{t("voiceBusy")}</span></p>}
              {!previewOn && <p className="vp-note" role="status">{cat.preview.reason || t("voiceNoPreview")}</p>}
              {tab === "standard" ? (
                <>
                <p className="vp-choose">{t("voiceChooseHint")}</p>
                {cat.cloning && (
                  <section className="cl" aria-label={t("clTitle")}>
                    <h3 className="cl-h"><span aria-hidden="true">{MIC}</span>{t("voiceMakeOwn")}</h3>
                    {cat.cloning.enabled ? (<>
                      {liveCall && <p className="vp-busy" role="status">{MIC}<span>{t("clLockedNote")}</span></p>}
                      <CloneCard botUrl={botUrl} lang={uiLang} hint={langs.source && STD_LANGS.includes(langs.source) ? langs.source : "en"} cloning={cat.cloning} clone={clones.any} locked={!!liveCall} t={t}
                        onSaved={onCloneSaved} onUse={onCloneUse} onDelete={onCloneDelete} />
                      <p className="vp-note cl-foot">{t("clFallback")}{cat.cloning.priceNote ? ` ${cat.cloning.priceNote}` : ""}</p>
                    </>) : <p className="vp-note" role="status">{t("clOff")}</p>}
                  </section>
                )}
                <h3 className="vp-sec">{t("voiceReadyTitle")}</h3>
                {clones.any && clones.any.use !== false && <p className="vp-note vp-own-on" role="status">{MIC}<span>{t("voiceOwnOn")}</span></p>}
              <div className="vp-gender-bar" role="radiogroup" aria-label={`${t("voiceFemale")} / ${t("voiceMale")}`}>
                {[["", t("voiceAny"), null], ["f", t("voiceFemale"), FEMALE], ["m", t("voiceMale"), MALE]].map(([g, label, icon]) => (
                  <button key={g || "any"} type="button" role="radio" aria-checked={gender === g} className={`vp-gchip ${gender === g ? "on" : ""}`} onClick={() => setGender(g)}>
                    {icon && <span aria-hidden="true">{icon}</span>}{label}
                  </button>
                ))}
              </div>
                <div className={clones.any && clones.any.use !== false ? "vp-dim" : ""}>
                {rowLangs.length === 0 && <p className="vp-note" role="status">{t("voiceNone")}</p>}
                {rowLangs.map((l) => (
                  <fieldset key={l} className="vp-group">
                    <legend><span className="vp-lang" lang={l}>{nameOf(l)}</span><small>{t("voiceSpeaks", { lang: nameOf(l) })}</small></legend>
                    {cat.standard[l].length === 0 ? <p className="vp-note">{t("voiceNone")}</p> : (
                      <ul className="vp-list">{shown(cat.standard[l], prefs.standard?.[l], cat.defaults.standard[l]).map((v) => voiceRow("standard", l, v, prefs.standard?.[l], cat.defaults.standard[l]))}</ul>
                    )}
                  </fieldset>
                ))}
                </div>
                </>
              ) : (
                <>
              <div className="vp-gender-bar" role="radiogroup" aria-label={`${t("voiceFemale")} / ${t("voiceMale")}`}>
                {[["", t("voiceAny"), null], ["f", t("voiceFemale"), FEMALE], ["m", t("voiceMale"), MALE]].map(([g, label, icon]) => (
                  <button key={g || "any"} type="button" role="radio" aria-checked={gender === g} className={`vp-gchip ${gender === g ? "on" : ""}`} onClick={() => setGender(g)}>
                    {icon && <span aria-hidden="true">{icon}</span>}{label}
                  </button>
                ))}
              </div>
                <fieldset className="vp-group">
                  <legend><span className="vp-lang">{t("engineDirect")}</span><small>{t("voiceLiveAll")}</small></legend>
                  {otherModel && <p className="vp-note" role="status">{t("voiceOnlyModel", { model: modelLabel(liveModel), only: modelLabel(voiceModels[0]) })}</p>}
                  {cat.live.length === 0 ? <p className="vp-note">{t("voiceNone")}</p> : (
                    <ul className="vp-list">{shown(cat.live, prefs.live, cat.defaults.live).map((v) => voiceRow("live", liveLang, v, prefs.live, cat.defaults.live))}</ul>
                  )}
                  <p className="vp-note cl-live">{MIC}<span>{t("clLiveNote")}</span></p>
                </fieldset>
                </>
              )}
              <p className="vp-foot" role="status" aria-live="polite">{note || applyNote || (limited ? t("voiceLimited") : "")}</p>
            </>
          )}
        </div>
      </section>
    </div>,
    document.body
  );
}
