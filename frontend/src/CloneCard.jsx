import { useEffect, useRef, useState } from "react";
import { createClone, deleteClone, playClonePreview, stopClonePreview, startRecorder } from "./clone.js";

// "My voice" for one language: a guided enrol-once flow. Steps: quiet place -> OK -> read aloud -> listen back -> saved.
const I = (d, extra = {}) => <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" {...extra}><path d={d} /></svg>;
export const MIC = I("M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM6 11a6 6 0 0 0 12 0M12 17v4");
const TRASH = I("M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13");
const CHECK = I("M5 12.5l4.5 4.5L19 7.5");
const PLAYI = <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="currentColor"><path d="M8 5v14l11-7z" /></svg>;
const SPIN = <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" className="vp-spin" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round"><path d="M12 3a9 9 0 1 0 9 9" /></svg>;
const LOCKI = I("M7 11V8a5 5 0 0 1 10 0v3M6 11h12v9H6z");
const STEPS = ["quiet", "ok", "read", "check"];

export default function CloneCard({ botUrl, lang, langName, cloning, clone, locked, t, onSaved, onUse, onDelete }) {
  const [step, setStep] = useState(clone ? "ready" : "idle"); // idle | quiet | ok | read | recording | check | saving | ready
  const [agreed, setAgreed] = useState(false);
  const [secs, setSecs] = useState(0);
  const [level, setLevel] = useState(0);
  const [take, setTake] = useState(null); // { url, wav }
  const [err, setErr] = useState("");
  const [hearing, setHearing] = useState(false);
  const rec = useRef(null);
  const wavRef = useRef(null);
  const alive = useRef(true);

  useEffect(() => { alive.current = true; return () => { alive.current = false; try { rec.current && rec.current.cancel(); } catch { /* ignore */ } stopClonePreview(); }; }, []);
  useEffect(() => { if (clone && (step === "idle")) setStep("ready"); if (!clone && step === "ready") setStep("idle"); }, [clone]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => { if (take && take.url) { try { URL.revokeObjectURL(take.url); } catch { /* ignore */ } } }, [take]);

  const consentText = cloning.consent[lang] || cloning.consent.en || t("clConsentDefault");
  const passage = cloning.passage[lang] || cloning.passage.en || "";
  const stepNo = Math.max(0, STEPS.indexOf(step === "recording" ? "read" : step === "saving" ? "check" : step)) + 1;
  const reasonKey = { bad: "clBad", short: "clShort", long: "clLong", silent: "clSilent", consent: "clNoConsentErr", slow: "clSlow", daily: "clDaily", off: "clOffErr", failed: "clFailed", offline: "clOffline", mic: "clNoMic" };
  const fail = (r) => { if (alive.current) setErr(t(reasonKey[r] || "clFailed")); };

  const begin = () => { setErr(""); setAgreed(false); setTake(null); setStep("quiet"); };
  const record = async () => {
    if (locked) return;
    setErr(""); setSecs(0); setLevel(0);
    try {
      rec.current = await startRecorder({ onLevel: (v) => alive.current && setLevel(v), onSecs: (s) => alive.current && setSecs(s) });
      if (!alive.current) { rec.current.cancel(); return; }
      setStep("recording");
    } catch { fail("mic"); setStep("read"); }
  };
  const stop = async () => {
    const r = rec.current; rec.current = null;
    if (!r) return;
    try {
      const out = await r.stop();
      if (!alive.current) return;
      if (out.silent) { fail("silent"); setStep("read"); return; }
      if (out.secs < cloning.min) { fail("short"); setStep("read"); return; }
      wavRef.current = out.wav;
      setTake({ url: URL.createObjectURL(new Blob([out.wav], { type: "audio/wav" })), secs: out.secs });
      setStep("check");
    } catch { fail("failed"); setStep("read"); }
  };
  useEffect(() => { if (step === "recording" && secs >= cloning.max) stop(); }, [secs, step]); // eslint-disable-line react-hooks/exhaustive-deps
  const cancel = () => { try { rec.current && rec.current.cancel(); } catch { /* ignore */ } rec.current = null; setErr(""); setTake(null); setStep(clone ? "ready" : "idle"); };

  const save = async () => {
    if (!wavRef.current) return;
    setErr(""); setStep("saving");
    const r = await createClone(botUrl, wavRef.current, lang);
    if (!alive.current) return;
    if (!r.ok) { fail(r.reason); setStep(r.reason === "short" || r.reason === "silent" || r.reason === "bad" || r.reason === "long" ? "read" : "check"); return; }
    wavRef.current = null; setTake(null);
    onSaved(lang, r.clone, r.ttl);
    setStep("ready");
  };
  const del = async () => {
    stopClonePreview();
    const c = clone; onDelete(lang); setStep("idle");
    if (c) deleteClone(botUrl, c);
  };
  const hear = async () => {
    if (!clone || hearing) return;
    setErr(""); setHearing(true);
    const r = await playClonePreview(botUrl, clone.voice_id);
    if (alive.current) { setHearing(false); if (!r.ok) fail(r.reason); }
  };

  const meter = <span className="cl-meter" aria-hidden="true"><i style={{ transform: `scaleX(${Math.max(0.04, level)})` }} /></span>;
  const left = Math.max(0, Math.ceil(cloning.min - secs));
  const pct = Math.min(100, Math.round((secs / cloning.min) * 100));

  return (
    <fieldset className="vp-group cl-card" data-step={step}>
      <legend><span className="vp-lang" lang={lang}>{langName}</span><small>{t("clWho")}</small></legend>
      {step === "idle" && (
        <div className="cl-idle">
          <p className="cl-line">{t("clIntro")}</p>
          <button type="button" className="cl-btn main" onClick={begin} disabled={locked}>{locked ? LOCKI : MIC}<span>{locked ? t("clLocked") : t("clSetUp")}</span></button>
        </div>
      )}
      {["quiet", "ok", "read", "recording", "check", "saving"].includes(step) && (
        <div className="cl-flow">
          <ol className="cl-dots" aria-label={t("clStepOf", { n: stepNo, total: 4 })}>
            {STEPS.map((s, i) => <li key={s} className={i + 1 < stepNo ? "done" : i + 1 === stepNo ? "now" : ""} aria-current={i + 1 === stepNo ? "step" : undefined}>{i + 1}</li>)}
          </ol>
          {step === "quiet" && (<>
            <p className="cl-big">{t("clQuiet")}</p><p className="cl-line">{t("clQuietHint")}</p>
            <div className="cl-actions"><button type="button" className="cl-btn" onClick={cancel}>{t("clCancel")}</button><button type="button" className="cl-btn main" onClick={() => setStep("ok")}>{t("clNext")}</button></div>
          </>)}
          {step === "ok" && (<>
            <p className="cl-big">{t("clOkTitle")}</p>
            <label className="cl-consent"><input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} /><span lang={lang}>{consentText}</span></label>
            <p className="cl-line cl-priv">{LOCKI}<span>{t("clPrivacy", { h: cloning.ttl })}</span></p>
            <div className="cl-actions"><button type="button" className="cl-btn" onClick={cancel}>{t("clCancel")}</button><button type="button" className="cl-btn main" disabled={!agreed} onClick={() => setStep("read")}>{t("clNext")}</button></div>
          </>)}
          {step === "read" && (<>
            <p className="cl-big">{t("clRead", { n: cloning.min })}</p>
            {passage && <blockquote className="cl-passage" lang={lang}>{passage}</blockquote>}
            <div className="cl-actions"><button type="button" className="cl-btn" onClick={cancel}>{t("clCancel")}</button><button type="button" className="cl-btn rec" onClick={record} disabled={locked}>{MIC}<span>{t("clRecord")}</span></button></div>
          </>)}
          {step === "recording" && (<>
            <p className="cl-big" role="status"><span className="cl-dot" aria-hidden="true" />{t("clRecording")}</p>
            {passage && <blockquote className="cl-passage" lang={lang}>{passage}</blockquote>}
            {meter}
            <div className="cl-prog" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label={t("clRecording")}><i style={{ width: `${pct}%` }} /></div>
            <p className="cl-line" role="status">{left > 0 ? t("clKeepGoing", { n: left }) : t("clEnough")}</p>
            <div className="cl-actions"><button type="button" className="cl-btn" onClick={cancel}>{t("clCancel")}</button><button type="button" className="cl-btn main" onClick={stop} disabled={left > 0}>{t("clStop")}</button></div>
          </>)}
          {(step === "check" || step === "saving") && (<>
            <p className="cl-big">{t("clListen")}</p>
            {take && <audio className="cl-audio" controls src={take.url} aria-label={t("clListen")} />}
            <div className="cl-actions">
              <button type="button" className="cl-btn" onClick={() => { setErr(""); setStep("read"); }} disabled={step === "saving"}>{t("clAgain")}</button>
              <button type="button" className="cl-btn main" onClick={save} disabled={step === "saving"}>{step === "saving" ? SPIN : CHECK}<span>{step === "saving" ? t("clSaving") : t("clSave")}</span></button>
            </div>
          </>)}
        </div>
      )}
      {step === "ready" && clone && (
        <div className="cl-ready">
          <p className="cl-big cl-ok">{CHECK}<span>{t("clReady")}</span></p>
          <label className="cl-use"><input type="checkbox" checked={clone.use !== false} onChange={(e) => onUse(lang, e.target.checked)} /><span>{t("clUse")}</span></label>
          <div className="cl-actions">
            <button type="button" className="cl-btn" onClick={hear} disabled={hearing}>{hearing ? SPIN : PLAYI}<span>{t("clHear")}</span></button>
            <button type="button" className="cl-btn danger" onClick={del}>{TRASH}<span>{t("clDelete")}</span></button>
          </div>
        </div>
      )}
      {err && <p className="cl-err" role="alert">{err}</p>}
    </fieldset>
  );
}
