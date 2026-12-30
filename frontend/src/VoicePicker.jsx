import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { EngineIcon, engineOf } from "./DebugPanel.jsx";
import CloneCard, { MIC } from "./CloneCard.jsx";
import { fetchCatalog, onPreview, playPreview, previewKey, stopPreview, STD_LANGS, SARVAM_LANGS } from "./voice.js";

// Choose the voice that speaks the translation, and hear it first. Icon-led, little text.
const I = (d, extra = {}) => <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" {...extra}><path d={d} /></svg>;
export const VOICE_ICON = I("M4 9.5v5h3.5L12 18.5v-13L7.5 9.5H4zM15.5 9a4 4 0 0 1 0 6M18.2 6.3a8 8 0 0 1 0 11.4"); // a speaker with sound waves (the microphone icon is the mute control)
const PLAY = <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="currentColor"><path d="M8 5v14l11-7z" /></svg>;
const STOP = <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="currentColor"><path d="M6 6h12v12H6z" /></svg>;
const SPIN = <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" className="vp-spin" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round"><path d="M12 3a9 9 0 1 0 9 9" /></svg>;
const FEMALE = <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><circle cx="12" cy="8" r="4.5" /><path d="M12 12.5V21M8.5 17.5h7" /></svg>;
const MALE = <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><circle cx="10" cy="14" r="4.5" /><path d="M13.5 10.5L20 4M15 4h5v5" /></svg>;
const LOCK = I("M7 11V8a5 5 0 0 1 10 0v3M6 11h12v9H6z", { width: 16, height: 16 });

export default function VoicePicker({ botUrl, prefs, onPick, onClose, t, nameOf, langs, inRoom, startEngine, busy, liveCall, liveModel = "gemini", lockEngine = false, onCatalog, applyNote, clones = {}, uiLang = "en", onCloneSaved, onCloneUse, onCloneDelete }) {
  const [cat, setCat] = useState(null);
  const [status, setStatus] = useState("loading"); // loading | ok | failed
  const [tab, setTab] = useState(engineOf(startEngine));
  const [pv, setPv] = useState({ key: null, phase: "idle" });
  const [note, setNote] = useState(""); // a short plain message after a failed preview
  const [limited, setLimited] = useState(false);
  const [pickLang, setPickLang] = useState(null); // update GQ: the language whose voices are shown (chosen first)
  const [region, setRegion] = useState("");        // English only: "sarvam" (India) or "deepgram" (US)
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
  // update GQ: every language with voices can be chosen; the ones of this call come first and the one that speaks the translation is selected
  const rowLangs = [...rows.filter((l) => STD_LANGS.includes(l)), ...STD_LANGS.filter((l) => !rows.includes(l))];
  const voiceModels = cat ? (cat.voiceModels || []) : [];
  const modelHasVoices = voiceModels.includes(liveModel); // update GF: the voices shown are the ones of the model in use; a model with none (OpenAI) shows none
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
          <input type="radio" name={`voice-${engine}-${engine === "live" ? "live" : lang}`} checked={selected} onChange={() => { onPick(engine, lang, v.id); if (canPlay && !busy) tap(engine, lang, v.id); }} />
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
              {(() => { const tabsList = (lockEngine ? [engineOf(startEngine)] : ["standard", "direct"]).filter((e) => e !== "direct" || modelHasVoices); return (tabsList.length > 1 || liveCall) ? (
              <div className="vp-tabs" role="tablist" aria-label={t("engineLabel")}>
                {tabsList.map((e) => (
                  <button key={e} type="button" role="tab" aria-selected={tab === e} className={`vp-tab eng-${e} ${tab === e ? "on" : ""}`} onClick={() => { stopPreview(); setNote(""); setTab(e); }}>
                    <EngineIcon engine={e} />{t(e === "direct" ? "engineDirect" : "engineStandard")}
                    {liveCall && engineOf(startEngine) === e && <small className="vp-now">{t("voiceNow")}</small>}
                  </button>
                ))}
              </div>
              ) : null; })()}
              {busy && <p className="vp-busy" role="status">{LOCK}<span>{t("voiceBusy")}</span></p>}
              {tab === "standard" ? (() => {
                const lang = rowLangs.includes(pickLang) ? pickLang : rowLangs[0]; // (the first one is the language the translation is spoken in)
                const all = lang ? (cat.standard[lang] || []) : [];
                const providers = [...new Set(all.map((v) => v.provider))];
                const prov = providers.includes(region) ? region : (all.find((v) => v.id === (prefs.standard?.[lang] || cat.defaults.standard[lang]))?.provider || providers[0]);
                const list = all.filter((v) => v.provider === prov);
                const chosen = prefs.standard?.[lang], def = cat.defaults.standard[lang];
                const recs = list.filter((v) => v.recommended), rest = shown(list.filter((v) => !v.recommended), chosen, def);
                const canClone = cat.cloning && SARVAM_LANGS.includes(lang) && prov === "sarvam";
                const own = clones.any && clones.any.use !== false && canClone;
                return (
                <>
                <h3 className="vp-choose vp-for">{lang ? t("voiceFor", { lang: nameOf(lang) }) : ""}</h3>
                {rowLangs.length > 1 && (
                  <details className="vp-other">
                    <summary>{t("voiceOtherLang")}</summary>
                    <div className="vp-langs" role="tablist" aria-label={t("voiceOtherLang")}>
                      {rowLangs.map((l) => (
                        <button key={l} type="button" role="tab" aria-selected={l === lang} className={`vp-lchip ${l === lang ? "on" : ""}`} onClick={() => { stopPreview(); setPickLang(l); setRegion(""); }}>{nameOf(l)}</button>
                      ))}
                    </div>
                  </details>
                )}
                {rowLangs.length === 0 && <p className="vp-note" role="status">{t("voiceNone")}</p>}
                {lang && providers.length > 1 && (
                  <div className="vp-region" role="radiogroup" aria-label={t("voiceRegion")}>
                    {providers.map((p) => (
                      <button key={p} type="button" role="radio" aria-checked={p === prov} className={`vp-gchip ${p === prov ? "on" : ""}`} onClick={() => setRegion(p)}>
                        {p === "deepgram" ? t("voiceUS") : t("voiceIndia")}
                      </button>
                    ))}
                  </div>
                )}
                {lang && (
                  <>
                  {canClone && (
                    <details className="cl" open={!!clones.any}>
                      <summary className="cl-h"><span aria-hidden="true">{MIC}</span>{t("voiceMakeOwn")}</summary>
                      {cat.cloning.enabled ? (<>
                        {liveCall && <p className="vp-busy" role="status">{MIC}<span>{t("clLockedNote")}</span></p>}
                        <CloneCard botUrl={botUrl} lang={uiLang} hint={lang} cloning={cat.cloning} clone={clones.any} locked={!!liveCall} t={t}
                          onSaved={onCloneSaved} onUse={onCloneUse} onDelete={onCloneDelete} />
                        <p className="vp-note cl-foot">{t("clFallback")}{cat.cloning.priceNote ? ` ${cat.cloning.priceNote}` : ""}</p>
                      </>) : <p className="vp-note" role="status">{cat.cloning.reason === "no_key" ? t("clOffKey") : t("clOff")}</p>}
                    </details>
                  )}
                  {own && <p className="vp-note vp-own-on" role="status">{MIC}<span>{t("voiceOwnOn")}</span></p>}
                  <div className={own ? "vp-dim" : ""}>
                    {recs.length > 0 && (
                      <>
                      <h3 className="vp-sec">{t("voiceRecommended")}</h3>
                      <ul className="vp-list vp-rec">{recs.map((v) => voiceRow("standard", lang, v, chosen, def))}</ul>
                      </>
                    )}
                    {rest.length > 0 && (
                      <>
                      <h3 className="vp-sec">{t("voiceMore")}</h3>
                      <div className="vp-gender-bar" role="radiogroup" aria-label={`${t("voiceFemale")} / ${t("voiceMale")}`}>
                        {[["", t("voiceAny"), null], ["f", t("voiceFemale"), FEMALE], ["m", t("voiceMale"), MALE]].map(([g, label, icon]) => (
                          <button key={g || "any"} type="button" role="radio" aria-checked={gender === g} className={`vp-gchip ${gender === g ? "on" : ""}`} onClick={() => setGender(g)}>
                            {icon && <span aria-hidden="true">{icon}</span>}{label}
                          </button>
                        ))}
                      </div>
                      <ul className="vp-list">{rest.map((v) => voiceRow("standard", lang, v, chosen, def))}</ul>
                      </>
                    )}
                  </div>
                  </>
                )}
                </>
                );
              })()
              : (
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
                  {cat.live.length === 0 ? <p className="vp-note">{t("voiceNone")}</p> : (
                    <ul className="vp-list">{shown(cat.live, prefs.live, cat.defaults.live).map((v) => voiceRow("live", liveLang, v, prefs.live, cat.defaults.live))}</ul>
                  )}
                  <p className="vp-note cl-live">{MIC}<span>{t("clLiveNote")}</span></p>
                </fieldset>
                </>
              )}
              {!previewOn && <p className="vp-note vp-nopreview" role="status">{cat.preview.reason || t("voiceNoPreview")}</p>}
              <p className="vp-foot" role="status" aria-live="polite">{note || applyNote || (limited ? t("voiceLimited") : "")}</p>
            </>
          )}
        </div>
      </section>
    </div>,
    document.body
  );
}
