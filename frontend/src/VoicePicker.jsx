import { useEffect, useState } from "react";
import { Collapsible } from "@astryxdesign/core/Collapsible";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Button, IconButton, Note, Win } from "./ui.jsx";
import { EngineIcon, engineOf } from "./DebugPanel.jsx";
import CloneCard, { MIC } from "./CloneCard.jsx";
import { fetchCatalog, onPreview, playPreview, previewKey, stopPreview, STD_LANGS, SARVAM_LANGS } from "./voice.js";

// Choose the voice that speaks the translation, and hear it first. Icon-led, little text.
const I = (d, extra = {}) => <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" {...extra}><path d={d} /></svg>;
export const VOICE_ICON = I("M4 9.5v5h3.5L12 18.5v-13L7.5 9.5H4zM15.5 9a4 4 0 0 1 0 6M18.2 6.3a8 8 0 0 1 0 11.4"); // a speaker with sound waves (the microphone icon is the mute control)
const PLAY = <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="currentColor"><path d="M8 5v14l11-7z" /></svg>;
const STOP = <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="currentColor"><path d="M6 6h12v12H6z" /></svg>;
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

  useEffect(() => {
    let alive = true;
    fetchCatalog(botUrl).then((c) => { if (alive) { setCat(c); setStatus("ok"); onCatalog && onCatalog(c); } }).catch(() => { if (alive) setStatus("failed"); });
    return () => { alive = false; };
  }, [botUrl]);
  useEffect(() => onPreview(setPv), []);
  useEffect(() => () => stopPreview(), []);                 // closing the window stops the sound
  useEffect(() => { if (busy) stopPreview(); }, [busy]);     // never talk over a translation that is being spoken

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
          <IconButton className="vp-play" onClick={() => tap(engine, lang, v.id)} isDisabled={busy} aria-pressed={playing}
            label={`${playing ? t("voiceStop") : t("voicePreview")}: ${name}`} tooltip={busy ? t("voiceBusy") : playing ? t("voiceStop") : t("voicePreview")}
            icon={busy ? LOCK : loading ? <Spinner size="sm" /> : playing ? STOP : PLAY} />
        ) : <span className="vp-play off" aria-hidden="true">{VOICE_ICON}</span>}
        <Button className="vp-pick" variant="ghost" label={name} aria-pressed={selected} onClick={() => { onPick(engine, lang, v.id); if (canPlay && !busy) tap(engine, lang, v.id); }}>
          <span className="vp-name"><b>{v.label}</b>{v.style && <small>{v.style}</small>}</span>
          {v.gender === "f" && <span className="vp-gender" title={t("voiceFemale")} role="img" aria-label={t("voiceFemale")}>{FEMALE}</span>}
          {v.gender === "m" && <span className="vp-gender" title={t("voiceMale")} role="img" aria-label={t("voiceMale")}>{MALE}</span>}
          {def === v.id && <span className="vp-tag">{t("voiceDefault")}</span>}
          <span className="vp-radio" aria-hidden="true" />
        </Button>
      </li>
    );
  };

  const genderBar = (
    <SegmentedControl label={`${t("voiceFemale")} / ${t("voiceMale")}`} value={gender || "any"} onChange={(g) => setGender(g === "any" ? "" : g)} layout="fill" size="md">
      <SegmentedControlItem value="any" label={t("voiceAny")} />
      <SegmentedControlItem value="f" label={t("voiceFemale")} icon={FEMALE} />
      <SegmentedControlItem value="m" label={t("voiceMale")} icon={MALE} />
    </SegmentedControl>
  );
  const chips = (label, value, onChange, items) => (
    <div className="chips" role="group" aria-label={label}>
      {items.map(([k, text]) => <Button key={k} variant={k === value ? "primary" : "secondary"} aria-pressed={k === value} label={text} onClick={() => onChange(k)} />)}
    </div>
  );

  return (
    <Win onClose={onClose} title={t("voiceTitle")} className="vp" width={520}>
          {status === "loading" && <div className="center" role="status"><Spinner size="lg" label={t("voiceLoading")} /></div>}
          {status === "failed" && <div role="status"><EmptyState icon={VOICE_ICON} title={t("voiceUnavailable")} /></div>}
          {status === "ok" && cat && (
            <>
              <div className="chips" role="group" aria-label={t("engineLabel")}>
                {(lockEngine ? [engineOf(startEngine)] : ["standard", "direct"]).filter((e) => e !== "direct" || modelHasVoices).map((e) => (
                  <Button key={e} className={`vp-tab eng-${e}`} variant={tab === e ? "primary" : "secondary"} aria-pressed={tab === e} icon={<EngineIcon engine={e} />}
                    label={`${t(e === "direct" ? "engineDirect" : "engineStandard")}${liveCall && engineOf(startEngine) === e ? ` · ${t("voiceNow")}` : ""}`}
                    onClick={() => { stopPreview(); setNote(""); setTab(e); }} />
                ))}
              </div>
              {busy && <Note status="warning" className="vp-busy" title={t("voiceBusy")} />}
              {!previewOn && <p className="vp-note" role="status">{cat.preview.reason || t("voiceNoPreview")}</p>}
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
                  <Collapsible className="vp-other" defaultIsOpen={false} trigger={t("voiceOtherLang")}>
                    {chips(t("voiceOtherLang"), lang, (l) => { stopPreview(); setPickLang(l); setRegion(""); }, rowLangs.map((l) => [l, nameOf(l)]))}
                  </Collapsible>
                )}
                {rowLangs.length === 0 && <p className="vp-note" role="status">{t("voiceNone")}</p>}
                {lang && providers.length > 1 && chips(t("voiceRegion"), prov, setRegion, providers.map((p) => [p, p === "deepgram" ? t("voiceUS") : t("voiceIndia")]))}
                {lang && (
                  <>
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
                      {genderBar}
                      <ul className="vp-list">{rest.map((v) => voiceRow("standard", lang, v, chosen, def))}</ul>
                      </>
                    )}
                  </div>
                  {canClone && (
                    <Collapsible className="cl" defaultIsOpen={!!clones.any} trigger={<span className="row">{MIC}{t("voiceMakeOwn")}</span>}>
                      {cat.cloning.enabled ? (<>
                        {liveCall && <Note status="warning" title={t("clLockedNote")} />}
                        <CloneCard botUrl={botUrl} lang={uiLang} hint={lang} cloning={cat.cloning} clone={clones.any} locked={!!liveCall} t={t}
                          onSaved={onCloneSaved} onUse={onCloneUse} onDelete={onCloneDelete} />
                        <p className="vp-note cl-foot">{t("clFallback")}{cat.cloning.priceNote ? ` ${cat.cloning.priceNote}` : ""}</p>
                      </>) : <p className="vp-note" role="status">{t("clOff")}</p>}
                    </Collapsible>
                  )}
                  </>
                )}
                </>
                );
              })()
              : (
                <>
                  {genderBar}
                  <h3 className="vp-sec">{t("engineDirect")} · {t("voiceLiveAll")}</h3>
                  {cat.live.length === 0 ? <p className="vp-note">{t("voiceNone")}</p> : (
                    <ul className="vp-list">{shown(cat.live, prefs.live, cat.defaults.live).map((v) => voiceRow("live", liveLang, v, prefs.live, cat.defaults.live))}</ul>
                  )}
                  <p className="vp-note cl-live">{MIC}<span>{t("clLiveNote")}</span></p>
                </>
              )}
              <p className="vp-foot" role="status" aria-live="polite">{note || applyNote || (limited ? t("voiceLimited") : "")}</p>
            </>
          )}
    </Win>
  );
}
