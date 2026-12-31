import { createPortal } from "react-dom";
import { alertBeep, unlockAlert } from "./alert.js";
import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { PipecatClient } from "@pipecat-ai/client-js";
import { SmallWebRTCTransport, WavMediaManager } from "@pipecat-ai/small-webrtc-transport";
import VoicePicker, { VOICE_ICON } from "./VoicePicker.jsx";
import { loadClones, saveClones, cloneBody, clonesLine } from "./clone.js";
import { setVoiceZone, loadVoicePrefs, saveVoicePrefs, voiceBody, pruneVoicePrefs, voicesLine, fetchCatalog } from "./voice.js";
import { loadHistory, saveConversation, deleteConversation, clearHistory, buildRecord, envBits } from "./history.js";
import HistoryPanel from "./HistoryPanel.jsx";
import { debugReport, debugStats, metricStats, loadSaved, saveReport, deleteSaved, clearSaved } from "./DebugPanel.jsx";
import { tr } from "./strings.js";
import { LANGUAGES, STANDARD_CODES, ENGLISH_ACCENTS, accentOfVoice, accentInfo, voiceForAccent, needsLive, offeredIn, pairOkFor, colorOf, isLive, nameOf, nativeOf } from "./languages.js";
import { MAX_RETRIES, retryDelayMs } from "./timing.js";
import { CLOSE_MAX_MS, CONNECT_MAX_MS, linkState, micAfterBack, planBack, planDrop, slowNote } from "./recovery.js";
const END_TURN_PAGE_MS = 450; // one device: how long after a Stop tap the page says "end of turn" (keep in step with END_TURN_PAGE_SECS in conversation.py)

// Development only (npm run dev, ?media=wav): skips a browser-library download that the sandbox cannot reach.
// Removed from the production build.
const TEST_WAV = import.meta.env.DEV && new URLSearchParams(window.location.search).get("media") === "wav";
// Development only: ?retryscale=0.05 shortens the waits between reconnect attempts so the "all attempts failed" screen can be tested in seconds.
const RETRY_SCALE = import.meta.env.DEV ? Number(new URLSearchParams(window.location.search).get("retryscale")) || 1 : 1;
// update JA: the same page code is deployed twice (India and US). VITE_REGION=us in the US Vercel project only adds a small tag in the footer so the two cannot be mixed up.
const REGION_TAG = import.meta.env.VITE_REGION ? ` · ${String(import.meta.env.VITE_REGION).toUpperCase()} region` : "";
const BOT_URL = (import.meta.env.VITE_BOT_URL || "http://localhost:7860").replace(/\/$/, "");

// Closing a connection that is already dead can wait for ever for an answer that never comes (no network). Never wait longer than CLOSE_MAX_MS.
const closeFast = (client) => Promise.race([
  Promise.resolve().then(() => client.disconnect()).catch(() => {}),
  new Promise((ok) => setTimeout(ok, CLOSE_MAX_MS)),
]);
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));

// One device: the language being spoken now and the language it is translated into. Two cards, and the person taps
// the card of whoever is about to speak: the same as the talk buttons on Google Translate and Pocketalk.

// One language list for every picker (see languages.js). A dropdown scales to any number of languages, and the
// phone's own list opens for it. Each language has its own colour, used again on the speaker buttons and the bubbles.

// Hello in many languages, one after the other: decoration only, so a screen reader skips it. Still when the person asked for less motion.
const GREETINGS = [
  ["en", "Hello"], ["hi", "नमस्ते"], ["te", "నమస్కారం"], ["ta", "வணக்கம்"], ["bn", "নমস্কার"], ["mr", "नमस्कार"], ["gu", "નમસ્તે"], ["kn", "ನಮಸ್ಕಾರ"],
  ["ml", "നമസ്കാരം"], ["ur", "السلام علیکم"], ["es", "Hola"], ["fr", "Bonjour"], ["de", "Hallo"], ["ar", "مرحبا"], ["ja", "こんにちは"], ["ko", "안녕하세요"],
  ["zh", "你好"], ["ru", "Здравствуйте"], ["pt", "Olá"], ["tr", "Merhaba"], ["th", "สวัสดี"], ["it", "Ciao"], ["id", "Halo"], ["sw", "Habari"],
].filter(([c]) => LANGUAGES.some((l) => l.code === c));

function Greeting({ mine, where }) {
  const [i, setI] = useState(0);
  useEffect(() => {
    let still = false;
    try { still = window.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch { /* animate */ }
    if (still) return undefined;
    const id = setInterval(() => setI((n) => (n + 1) % GREETINGS.length), 2600);
    return () => clearInterval(id);
  }, []);
  // Top bubble: somebody says hello in a language that changes. Bottom bubble: what you hear, in the language you speak. That is the whole app in one picture.
  const pool = GREETINGS.filter(([c]) => c !== mine);
  const [code, word] = pool[i % pool.length] || ["en", "Hello"];
  const heard = GREETINGS.find(([c]) => c === mine) || ["en", "Hello"];
  return (
    <div className={`duo-hero ${where || ""}`} aria-hidden="true">
      <div className="dh-row them" data-lang={code} style={colorOf(code)}>
        <span key={code} className="dh-bubble" lang={code}>{word}</span>
        <small className="dh-name" lang={code}>{nativeOf(code)}</small>
      </div>
      <i className="dh-swap">{ICONS.swap}</i>
      <div className="dh-row me" data-lang={heard[0]} style={colorOf(heard[0])}>
        <small className="dh-name" lang={heard[0]}>{nativeOf(heard[0])}</small>
        <span key={`${code}-${heard[0]}`} className="dh-bubble" lang={heard[0]}>{heard[1]}</span>
      </div>
      <small className="greet-count"><i className="gc-ico">{ICONS.globe}</i>{LANGUAGES.length}</small>
    </div>
  );
}

// First screen: every language the app offers, with a search box (a long list is hard to scan). The phone's language comes first.
// Like Google or Apple: the phone's language is already chosen, one tap confirms it, and "Other language" opens a short searchable list that scrolls inside its own box.
function WelcomePicker({ onPick, suggested }) {
  const [q, setQ] = useState("");
  const guess = LANGUAGES.find((l) => l.code === suggested) || LANGUAGES[0];
  const [open, setOpen] = useState(false);
  const needle = q.trim().toLowerCase();
  const list = LANGUAGES.filter((l) => !needle || l.name.toLowerCase().includes(needle) || l.native.toLowerCase().includes(needle) || l.code === needle);
  return (
    <>
      <button type="button" className="welcome-btn suggested big" lang={guess.code} style={colorOf(guess.code)} onClick={() => onPick(guess.code)} autoFocus>
        <span className="say" aria-hidden="true">{ICONS.bubble}</span>
        <strong>{guess.native}</strong>
        {guess.native !== guess.name && <span className="hello" lang="en">{guess.name}</span>}
      </button>
      {!open ? (
        <button type="button" className="welcome-other" onClick={() => setOpen(true)}>
          <i aria-hidden="true">{ICONS.globe}</i> Other language · {LANGUAGES.length - 1} more
        </button>
      ) : (
        <div className="welcome-pop">
          <label className="welcome-search">
            <span className="sr">Search</span>
            <i aria-hidden="true">{ICONS.search}</i>
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search languages" autoComplete="off" autoCapitalize="off" spellCheck="false" enterKeyHint="search" autoFocus />
          </label>
          <ul className="welcome-rows" role="listbox">
            {list.map((l) => (
              <li key={l.code}>
                <button type="button" role="option" aria-selected={l.code === guess.code} className="welcome-row" lang={l.code} onClick={() => onPick(l.code)}>
                  <strong>{l.native}</strong>
                  {l.native !== l.name && <span lang="en">{l.name}</span>}
                </button>
              </li>
            ))}
            {list.length === 0 && <li className="welcome-none" aria-live="polite">—</li>}
          </ul>
        </div>
      )}
    </>
  );
}

function LangSelect({ label, value, onPick, allow, glyph, accent, onAccent }) {
  const list = LANGUAGES.filter((l) => !allow || allow(l) || l.code === value);
  // update HM: English comes in several accents (shown as text: US, UK, AU, PH). The list shows one line per accent; the picture beside the chosen English says which.
  const acc = value === "en" && onAccent ? accentInfo(accent) : null;
  const selected = acc ? `en:${acc.id}` : value;
  const pick = (v) => {
    if (v.startsWith("en:")) { onPick("en"); onAccent && onAccent(v.slice(3)); } else onPick(v);
  };
  return (
    <label className="pick" data-lang={value} style={colorOf(value)}>
      <span className="picker-label">{label}</span>
      <span className="select">
        {glyph && <span className="pk-ico" aria-hidden="true">{glyph}</span>}
        <span className="chosen" lang={value}>
          {nativeOf(value)}{nativeOf(value) !== nameOf(value) && <small lang="en">{nameOf(value)}</small>}
          {acc && acc.id !== "IN" && <small lang="en">{acc.id === "GB" ? "UK" : acc.id}</small>}
        </span>
        <select value={selected} onChange={(e) => pick(e.target.value)} aria-label={label} title={label}>
          {list.flatMap((l) => (l.code === "en" && onAccent
            ? ENGLISH_ACCENTS.map((a) => <option key={`en:${a.id}`} value={`en:${a.id}`}>{`English (${a.label})`}</option>)
            : [<option key={l.code} value={l.code}>{l.native === l.name ? l.name : `${l.native} (${l.name})`}</option>]))}
        </select>
      </span>
    </label>
  );
}

// update GZ: "Other languages too" sits right under the two language cards: the left card is my MAIN language, this switch adds the rest.
function MultiRow({ on, onToggle, main, to, t, disabled }) {
  // update JI: the switch shows what it does: left chip = what is understood, right chip = what comes out. Off: only the main language. On: any language.
  return (
    <div className={`multi-row any-row${on ? " on" : ""}`}>
      <button type="button" role="switch" aria-checked={on} className="any-switch" onClick={onToggle} disabled={disabled} title={t("multiHelp")}>
        <span className="any-ico" aria-hidden="true">{ICONS.globe}</span>
        <span className="any-copy">
          <b>{t("multiHeading")}</b>
          <small className="any-note" role="status">{on ? t("multiOn", { main, to }) : t("multiOffNote", { main })}</small>
        </span>
        <span className="any-track" aria-hidden="true"><i /></span>
      </button>
    </div>
  );
}

const icon = (d) => (<svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" fill="currentColor"><path d={d} /></svg>);
// One shape per state, so the meaning never depends on colour or on being able to read.
const ICONS = {
  mic: icon("M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2z"),
  micOff: icon("M19 11h-1.7c0 .74-.16 1.43-.43 2.05l1.23 1.23c.56-.98.9-2.09.9-3.28zm-4.02.17c0-.06.02-.11.02-.17V5a3 3 0 0 0-5.94-.6l5.92 5.92zM4.27 3L3 4.27l6.01 6.01V11a3 3 0 0 0 3 3c.22 0 .44-.03.65-.08l1.66 1.66c-.71.33-1.5.52-2.31.52a5 5 0 0 1-5-5H5a7 7 0 0 0 6 6.92V21h2v-3.08c.91-.13 1.77-.45 2.54-.9L19.73 21 21 19.73 4.27 3z"),
  speed: icon("M20.38 8.57l-1.23 1.85a8 8 0 0 1-.22 7.58H5.07A8 8 0 0 1 15.58 6.85l1.85-1.23A10 10 0 0 0 3.35 19a2 2 0 0 0 1.72 1h13.85a2 2 0 0 0 1.74-1 10 10 0 0 0-.27-10.44zm-9.79 6.84a2 2 0 0 0 2.83 0l5.66-8.49-8.49 5.66a2 2 0 0 0 0 2.83z"),
  more: icon("M6 10c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm12 0c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm-6 0c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2z"),
  timer: icon("M15 1H9v2h6V1zm-4 13h2V8h-2v6zm8.03-6.61l1.42-1.42c-.43-.51-.9-.99-1.41-1.41l-1.42 1.42A8.962 8.962 0 0012 4c-4.97 0-9 4.03-9 9s4.02 9 9 9 9-4.03 9-9c0-2.12-.74-4.07-1.97-5.61zM12 20c-3.87 0-7-3.13-7-7s3.13-7 7-7 7 3.13 7 7-3.13 7-7 7z"),
  swap: icon("M6.99 11L3 15l3.99 4v-3H14v-2H6.99v-3zM21 9l-3.99-4v3H10v2h7.01v3L21 9z"),
  voice: icon("M9 13c2.67 0 8 1.34 8 4v2H1v-2c0-2.66 5.33-4 8-4zm0-2c-2.21 0-4-1.79-4-4s1.79-4 4-4 4 1.79 4 4-1.79 4-4 4zm7.76-9.64l-1.68 1.69c.84 1.18.84 2.71 0 3.89l1.68 1.69c2.02-2.02 2.02-5.07 0-7.27zM20.07 2l-1.63 1.63c2.77 3.02 2.77 7.56 0 10.74L20.07 16c3.9-3.89 3.91-9.95 0-14z"),
  bubble: icon("M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z"),
  edit: icon("M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zM20.71 7.04a1 1 0 0 0 0-1.41l-2.34-2.34a1 1 0 0 0-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z"),
  pause: icon("M6 19h4V5H6v14zm8-14v14h4V5h-4z"),
  wait: icon("M6 2v6l4 4-4 4v6h12v-6l-4-4 4-4V2H6zm10 14.5V20H8v-3.5l4-4 4 4zM12 11.5l-4-4V4h8v3.5l-4 4z"),
  ear: icon("M17 20c-.29 0-.56-.06-.76-.15-.71-.37-1.21-.88-1.71-2.38-.51-1.56-1.47-2.29-2.39-3-.79-.61-1.61-1.24-2.32-2.53C9.29 10.98 9 9.93 9 9c0-2.8 2.2-5 5-5s5 2.2 5 5h2c0-3.93-3.07-7-7-7S7 5.07 7 9c0 1.26.38 2.65 1.07 3.9.91 1.65 1.98 2.48 2.85 3.15.81.62 1.39 1.07 1.71 2.05.6 1.82 1.37 2.84 2.73 3.55.51.23 1.07.35 1.64.35 2.21 0 4-1.79 4-4h-2c0 1.1-.9 2-2 2zM7.64 2.64L6.22 1.22C4.23 3.21 3 5.96 3 9s1.23 5.79 3.22 7.78l1.41-1.41C6.01 13.74 5 11.49 5 9s1.01-4.74 2.64-6.36zM11.5 9a2.5 2.5 0 0 0 5 0 2.5 2.5 0 0 0-5 0z"),
  speaker: icon("M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 8v8a4.5 4.5 0 0 0 2.5-4zM14 3.23v2.06a7 7 0 0 1 0 13.42v2.06A9 9 0 0 0 14 3.23z"),
  person: icon("M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z"),
  leave: icon("M17 7l-1.41 1.41L18.17 11H8v2h10.17l-2.58 2.58L17 17l5-5zM4 5h8V3H4c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h8v-2H4V5z"),
  wifiOff: icon("M23.64 7c-.45-.34-4.93-4-11.64-4-1.5 0-2.89.19-4.15.48L18.18 13.8 23.64 7zm-6.6 8.22L3.27 1.44 2 2.72l2.05 2.06C1.91 5.76.59 6.82.36 7l11.63 14.49.01.01.01-.01 3.9-4.86 3.32 3.32 1.27-1.27-3.46-3.46z"),
  warn: icon("M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z"),
  invite: icon("M16 5l-1.42 1.42-1.59-1.59V16h-1.98V4.83L9.42 6.42 8 5l4-4 4 4zm4 5v11c0 1.1-.9 2-2 2H6c-1.11 0-2-.9-2-2V10c0-1.11.89-2 2-2h3v2H6v11h12V10h-3V8h3c1.1 0 2 .89 2 2z"),
  gear: icon("M19.14 12.94c.04-.3.06-.61.06-.94s-.02-.64-.07-.94l2.03-1.58a.49.49 0 0 0 .12-.61l-1.92-3.32a.49.49 0 0 0-.59-.22l-2.39.96a7.03 7.03 0 0 0-1.62-.94l-.36-2.54a.48.48 0 0 0-.48-.41h-3.84a.48.48 0 0 0-.48.41l-.36 2.54c-.59.24-1.13.57-1.62.94l-2.39-.96a.48.48 0 0 0-.59.22L2.74 8.87a.48.48 0 0 0 .12.61l2.03 1.58c-.05.3-.09.63-.09.94s.02.64.07.94l-2.03 1.58a.49.49 0 0 0-.12.61l1.92 3.32c.12.22.37.29.59.22l2.39-.96c.5.38 1.03.7 1.62.94l.36 2.54c.05.24.24.41.48.41h3.84c.24 0 .44-.17.48-.41l.36-2.54c.59-.24 1.13-.56 1.62-.94l2.39.96c.22.08.47 0 .59-.22l1.92-3.32a.49.49 0 0 0-.12-.61l-2.01-1.58zM12 15.6A3.6 3.6 0 1 1 12 8.4a3.6 3.6 0 0 1 0 7.2z"),
  hangup: icon("M12 9c-1.6 0-3.15.25-4.6.72v3.1c0 .39-.23.74-.56.9-.98.49-1.87 1.12-2.66 1.85-.18.18-.43.28-.7.28-.28 0-.53-.11-.71-.29L.29 13.08a.956.956 0 0 1-.29-.7c0-.28.11-.53.29-.71C3.34 8.78 7.46 7 12 7s8.66 1.78 11.71 4.67c.18.18.29.43.29.71 0 .28-.11.53-.29.71l-2.48 2.48c-.18.18-.43.29-.71.29-.27 0-.52-.11-.7-.28a11.27 11.27 0 0 0-2.67-1.85.996.996 0 0 1-.56-.9v-3.1C15.15 9.25 13.6 9 12 9z"),
  phone: icon("M17 1H7a2 2 0 0 0-2 2v18a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V3a2 2 0 0 0-2-2zm0 17H7V5h10v13zm-5 4a1 1 0 1 1 0-2 1 1 0 0 1 0 2z"),
  phones: icon("M9 3H3a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h6a1 1 0 0 0 1-1V4a1 1 0 0 0-1-1zM8 16H4V5h4v11zm13-9h-6a1 1 0 0 0-1 1v12a1 1 0 0 0 1 1h6a1 1 0 0 0 1-1V8a1 1 0 0 0-1-1zm-1 11h-4V9h4v9z"),
  bolt: icon("M7 2v11h3v9l7-12h-4l4-8z"),
  lines: icon("M3 18h6v-2H3v2zM3 6v2h18V6H3zm0 7h12v-2H3v2z"),
  copy: icon("M16 1H4a2 2 0 0 0-2 2v14h2V3h12V1zm3 4H8a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2zm0 16H8V7h11v14z"),
  check: icon("M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z"),
  tag: icon("M21.41 11.58l-9-9A2 2 0 0 0 11 2H4a2 2 0 0 0-2 2v7c0 .55.22 1.05.59 1.41l9 9c.36.36.86.59 1.41.59s1.05-.23 1.41-.59l7-7c.37-.36.59-.86.59-1.41s-.23-1.06-.59-1.42zM5.5 7C4.67 7 4 6.33 4 5.5S4.67 4 5.5 4 7 4.67 7 5.5 6.33 7 5.5 7z"),
  info: icon("M11 7h2v2h-2zm0 4h2v6h-2zm1-9C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm0 18c-4.41 0-8-3.59-8-8s3.59-8 8-8 8 3.59 8 8-3.59 8-8 8z"),
  search: icon("M15.5 14h-.79l-.28-.27A6.47 6.47 0 0 0 16 9.5 6.5 6.5 0 1 0 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z"),
  globe: icon("M11.99 2C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2zm6.93 6h-2.95a15.65 15.65 0 0 0-1.38-3.56A8.03 8.03 0 0 1 18.92 8zM12 4.04c.83 1.2 1.48 2.53 1.91 3.96h-3.82c.43-1.43 1.08-2.76 1.91-3.96zM4.26 14C4.1 13.36 4 12.69 4 12s.1-1.36.26-2h3.38c-.08.66-.14 1.32-.14 2s.06 1.34.14 2H4.26zm.82 2h2.95c.32 1.25.78 2.45 1.38 3.56A7.987 7.987 0 0 1 5.08 16zm2.95-8H5.08a7.987 7.987 0 0 1 4.33-3.56A15.65 15.65 0 0 0 8.03 8zM12 19.96c-.83-1.2-1.48-2.53-1.91-3.96h3.82c-.43 1.43-1.08 2.76-1.91 3.96zM14.34 14H9.66c-.09-.66-.16-1.32-.16-2s.07-1.35.16-2h4.68c.09.65.16 1.32.16 2s-.07 1.34-.16 2zm.25 5.56c.6-1.11 1.06-2.31 1.38-3.56h2.95a8.03 8.03 0 0 1-4.33 3.56zM16.36 14c.08-.66.14-1.32.14-2s-.06-1.34-.14-2h3.38c.16.64.26 1.31.26 2s-.1 1.36-.26 2h-3.38z"),
};

const CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"; // no 0/O or 1/I: easy to read out loud
const newCode = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), (n) => CODE_ALPHABET[n % CODE_ALPHABET.length]).join("");
const cleanCode = (raw) => String(raw || "").toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 8);
const validCode = (c) => c.length >= 4 && c.length <= 8;
// Shown in two groups ("K7P-4QX"), like a meeting code you read out loud. Typing it with or without the dash both work.
const showCode = (c) => (c.length > 4 ? `${c.slice(0, 3)}-${c.slice(3)}` : c);
const inviteLink = (code, from) =>
  `${window.location.origin}${window.location.pathname}?room=${code}${from ? `&from=${from}` : ""}`;
// The language of the person's phone or computer, when it is one the app speaks: a Telugu phone starts on Telugu.
// How long an alert stays: time to notice it (1.5 s) plus time to read it at a slow 2.5 words a second (about 150 words a minute,
// slower than the average adult), a little longer for Hindi and Telugu. Never shorter than 4 s or longer than 9 s; the x closes it sooner.
const readMs = (text, lang) => Math.round(Math.min(16000, Math.max(9000, (4000 + (String(text).trim().split(/\s+/).length / 2.5) * 1000) * (lang === "hi" || lang === "te" ? 1.3 : 1)))); // long enough to read twice: never under 9 seconds
const browserLang = () => {
  try {
    for (const l of navigator.languages?.length ? navigator.languages : [navigator.language]) {
      const c = String(l || "").slice(0, 2).toLowerCase();
      if (c === "en" || c === "hi" || c === "te") return c;
    }
  } catch { /* keep the default */ }
  return "en";
};
// The language this phone suggests the person speaks: the first of the browser's languages that the app offers (any of them, not only English, Hindi and Telugu).
const spokenFromBrowser = () => {
  try {
    for (const l of navigator.languages?.length ? navigator.languages : [navigator.language]) {
      const c = String(l || "").slice(0, 2).toLowerCase();
      if (LANGUAGES.some((x) => x.code === c)) return c;
    }
  } catch { /* keep the default */ }
  return "en";
};
const otherThan = (code) => (code === "en" ? "hi" : "en");
// What the person chose last time (kept in this browser, like any app's settings): the language they speak and the one they translate to.
const savedLang = (key) => { try { const v = localStorage.getItem(key); return LANGUAGES.some((x) => x.code === v) ? v : null; } catch { return null; } };
const startSource = () => savedLang("spokenLang") || spokenFromBrowser();
const startTarget = () => { const s = startSource(), t = savedLang("targetLang"); return t && t !== s ? t : otherThan(s); };
// Browsers that cannot do a live call at all (an old one, or a page not served over https).
const callUnsupported = () =>
  typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia || typeof RTCPeerConnection === "undefined" || window.isSecureContext === false;
// Apps that open links in their own small browser (Instagram, Facebook, LinkedIn...) often refuse the microphone.
const inAppBrowser = () => /FBAN|FBAV|FB_IAB|Instagram|Snapchat|MicroMessenger|LinkedInApp|Line\/|Twitter|; wv\)/i.test(navigator.userAgent || "");
const roomTarget = (source) => (source === "en" ? "hi" : "en"); // only the first guess; the server learns the real one when both join
const urlFrom = () => {
  try { return new URLSearchParams(window.location.search).get("from") || ""; } catch { return ""; }
};
const urlRoom = () => {
  try { return cleanCode(new URLSearchParams(window.location.search).get("room")); } catch { return ""; }
};
const urlWantsRoom = () => {
  try { return new URLSearchParams(window.location.search).get("mode") === "room"; } catch { return false; }
};

// Random per browser tab. Sent when joining a room, so that after a dropped connection the server knows the person who
// comes back is the same one, and replaces their old seat at once instead of waiting half a minute to notice the drop.
const TAB_ID = (() => {
  try {
    let v = sessionStorage.getItem("tabId");
    if (!v) { v = Math.random().toString(36).slice(2) + Date.now().toString(36); sessionStorage.setItem("tabId", v); }
    return v;
  } catch { return Math.random().toString(36).slice(2); }
})();
// The other person is shown by the first letter of their name in the circle (like Meet and Zoom): any length, any script.
const initialOf = (n) => { const s = String(n || "").trim(); if (!s) return ""; try { return [...new Intl.Segmenter(undefined, { granularity: "grapheme" }).segment(s)][0].segment.toUpperCase(); } catch { return Array.from(s)[0].toUpperCase(); } };
const PHASES = ["listening", "processing", "speaking"];
const PHASE_ICON = { listening: ICONS.mic, processing: ICONS.swap, speaking: ICONS.speaker };

// The language of the page (what the person says they speak). Read by explain(), which lives outside the component.
let uiLang = "en";
let lastErrorDetail = ""; // the latest unexplained error, for the Developer report only

// update JA: do the device names say headphones? Looks at the device the system uses by default (when the list has one), otherwise at all of them.
function looksLikeHeadphones(list) {
  const WORDS = /headphone|headset|earphone|earbud|ear-bud|airpod|buds|hands-?free|in-ear|over-ear/i;
  const NOT = /speaker|soundbar|hdmi|display|monitor|\btv\b|webcam|camera/i;
  const yes = (d) => WORDS.test(d.label || "") && !NOT.test(d.label || "");
  const outs = (list || []).filter((d) => d.kind === "audiooutput");
  const ins = (list || []).filter((d) => d.kind === "audioinput");
  const pick = (arr) => { const def = arr.find((d) => d.deviceId === "default") || arr.find((d) => d.deviceId === "communications"); return def ? yes(def) : arr.some(yes); };
  if (outs.length) return pick(outs);
  return ins.length ? pick(ins) : false;
}

function explain(e) {
  const name = e?.name || "";
  let raw = e?.message ?? e?.data?.error ?? e?.data?.message ?? e;
  if (typeof raw === "object") {
    try { raw = JSON.stringify(raw); } catch { raw = ""; }
  }
  const msg = String(raw || "");
  if (name === "NotAllowedError" || /permission|denied|not allowed/i.test(msg))
    return tr(uiLang, "micBlocked");
  if (name === "NotFoundError" || /no (audio|microphone)|requested device not found/i.test(msg))
    return tr(uiLang, "noMic");
  if (name === "NotSupportedError" || name === "SecurityError") return tr(uiLang, "unsupported"); // update HC: a page opened over plain http (not https) or a browser without microphone support
  if (name === "NotReadableError" || /could not start (audio|video) source|not readable|track start/i.test(msg))
    return tr(uiLang, "errMicBusy");
  if (/room_gone/i.test(msg)) return tr(uiLang, "errRoomGone");
  if (/room_full/i.test(msg)) return tr(uiLang, "errRoomFull");
  if (/engine_mismatch/i.test(msg)) return tr(uiLang, "errEngine");
  if (/room code is not valid/i.test(msg)) return tr(uiLang, "errBadCode");
  if (/restart_needed/i.test(msg))
    return tr(uiLang, "errRestart");
  if (/too_many_sessions/i.test(msg))
    return tr(uiLang, "errTooMany");
  if (/server_busy|\b503\b|service unavailable/i.test(msg))
    return tr(uiLang, "errBusy");
  if (/credit|exhaust|insufficient|payment required|\b402\b|quota_exceeded/i.test(msg))
    return tr(uiLang, "errCredits"); // a paid service ran out of credit: say so, not "Listening" forever
  if (/429|rate.?limit|quota|too many requests/i.test(msg))
    return tr(uiLang, "errLimit");
  if (/deepgram|speech recognition/i.test(msg))
    return tr(uiLang, "errSpeech");
  if (/failed to load call object bundle/i.test(msg))
    return tr(uiLang, "errLibrary"); // the server may be fine: the browser could not download the microphone part from Daily (blocked network, ad blocker)
  if (/failed to fetch|networkerror|load failed|timeout|timed out/i.test(msg))
    return tr(uiLang, "errNetwork");
  lastErrorDetail = msg || "unknown error"; // the plain sentence is for the person; the exact text goes into the Developer report
  return tr(uiLang, "errGeneric");
}

// One entry per thing a person said: what they said and its translation. Everything comes from the server,
// so both people see the same transcript. `who` is "me" or "peer".
function turns(state, action) {
  const lastOf = (who) => {
    for (let i = state.length - 1; i >= 0; i--) if (state[i].who === who) return i;
    return -1;
  };
  const patch = (i, change) => state.map((t, j) => (j === i ? { ...t, ...change } : t));
  switch (action.type) {
    case "original": {
      const i = lastOf(action.who);
      // Words whose translation has not arrived yet belong to the same entry (the speaker only paused).
      if (i === state.length - 1 && i >= 0 && !state[i].translated) {
        return patch(i, { original: `${state[i].original} ${action.text}` });
      }
      return [...state, { id: action.id, who: action.who, original: action.text, translated: "", from: action.lang, to: null, delay: null, engine: action.engine || "standard", at: Date.now() }];
    }
    case "translation": {
      const i = lastOf(action.who);
      if (i < 0) return state;
      const t = state[i];
      // A translation into ANOTHER language than the one already shown is the same sentence translated again after a language change:
      // it replaces the old one (otherwise Hindi and Telugu pile up in one bubble). Same language: the next piece of the same thought.
      const again = t.translated && t.to && action.lang && t.to !== action.lang;
      return patch(i, { translated: t.translated && !again ? `${t.translated} ${action.text}` : action.text, to: action.lang, ...(action.voice ? { voice: action.voice } : {}) });
    }
    case "latency": {
      for (let i = state.length - 1; i >= 0; i--) {
        if (state[i].who === action.who && state[i].delay == null) return patch(i, { delay: action.secs, basis: action.basis === "start" ? "start" : "stop", parts: action.parts || null, vendors: action.vendors || null, server: action.server || null });
      }
      return state;
    }
    case "dropHalf": {
      const i = lastOf(action.who);
      return i >= 0 && !state[i].translated ? state.filter((_, j) => j !== i) : state; // a line that was cut off and never translated
    }
    case "remove":
      return state.filter((t) => t.id !== action.id);
    case "clear":
      return [];
    default:
      return state;
  }
}

function median(values) {
  if (!values.length) return null;
  const s = [...values].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

// The real voice path, read from the browser's own WebRTC statistics (the same numbers chrome://webrtc-internals shows):
// round-trip time of the connection in use, the playback buffer (the "jitter buffer", audio held back so it plays smoothly),
// jitter, and the kind of route. Returns null when the browser or the library does not give them, and the panel then says so.
async function readLink(client) {
  try {
    const pc = client && client.transport && client.transport.pc;
    if (!pc || pc.connectionState === "closed" || typeof pc.getStats !== "function") return null;
    const stats = await pc.getStats();
    const byId = {};
    stats.forEach((r) => { byId[r.id] = r; });
    let pair = null, inbound = null;
    stats.forEach((r) => {
      if (r.type === "transport" && r.selectedCandidatePairId && byId[r.selectedCandidatePairId]) pair = byId[r.selectedCandidatePairId];
      if (r.type === "inbound-rtp" && (r.kind === "audio" || r.mediaType === "audio")) inbound = r;
    });
    if (!pair) stats.forEach((r) => { if (r.type === "candidate-pair" && r.state === "succeeded" && (r.nominated || r.selected)) pair = r; });
    const out = { rtt_ms: null, jitter_ms: null, buffer_ms: null, path: null };
    if (pair && typeof pair.currentRoundTripTime === "number") out.rtt_ms = Math.round(pair.currentRoundTripTime * 1000);
    if (pair && byId[pair.localCandidateId]) out.path = byId[pair.localCandidateId].candidateType || null;
    if (inbound) {
      if (typeof inbound.jitter === "number") out.jitter_ms = Math.round(inbound.jitter * 1000);
      if (inbound.jitterBufferEmittedCount > 0 && typeof inbound.jitterBufferDelay === "number") out.buffer_ms = Math.round((inbound.jitterBufferDelay / inbound.jitterBufferEmittedCount) * 1000);
    }
    return out.rtt_ms == null && out.buffer_ms == null ? null : out;
  } catch { return null; }
}

// Turn timer choices (like video quality: one default, the person can change it). The number is how long a pause must last before
// the sentence is sent for translation; the levels are the ids the server knows (3 is the old "tap Done" mode, not shown here).
const SPEED_LEVELS = [0, 1, 2, 4, 5];
const TIMER_SECS = { 0: "0.1", 1: "0.2", 2: "0.5", 4: "1", 5: "2" };
const CUSTOM_MIN = 100, CUSTOM_MAX = 3000; // the person may type their own turn timer, in milliseconds (a saved level of 100 or more is such a value)
const isCustom = (level) => Number.isInteger(level) && level >= CUSTOM_MIN && level <= CUSTOM_MAX;
const TIMER_NAME = { 0: "pauseVeryFast", 1: "pauseFast", 2: "pauseNormal", 4: "pauseSlow", 5: "pauseVerySlow" };
const timerLabel = (level, t) => isCustom(level) ? `${level} ms` : `${t && TIMER_NAME[level] ? t(TIMER_NAME[level]) + " · " : ""}${TIMER_SECS[level] ?? "0.2"} s${level === 1 && t ? " · " + t("timerDefault") : ""}`;
const nextLevel = (level) => { const i = SPEED_LEVELS.indexOf(level); return i >= 0 && i < SPEED_LEVELS.length - 1 ? SPEED_LEVELS[i + 1] : null; };

// The turn timer: a list of choices plus "Custom", where the person types the milliseconds themselves.
function CustomMs({ value, onChange, t }) {
  const [text, setText] = useState(String(isCustom(value) ? value : 300));
  useEffect(() => { if (isCustom(value)) setText(String(value)); }, [value]);
  const commitText = () => { const n = Math.round(Number(text)); const v = Number.isFinite(n) && n > 0 ? Math.min(CUSTOM_MAX, Math.max(CUSTOM_MIN, n)) : 300; setText(String(v)); onChange(v); };
  return (
    <span className="timer-ms">
      <input type="number" inputMode="numeric" min={CUSTOM_MIN} max={CUSTOM_MAX} step="50" value={text} aria-label={t("timerCustomMs")} onChange={(e) => setText(e.target.value)} onBlur={commitText} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commitText(); } }} />
      <em>ms</em>
    </span>
  );
}
function TimerSelect({ value, onChange, t, label }) {
  const custom = isCustom(value);
  return (
    <span className="timer-select">
      <select value={custom ? "custom" : value} onChange={(e) => { const v = e.target.value; onChange(v === "custom" ? 300 : Number(v)); }} aria-label={label} title={label}>
        {SPEED_LEVELS.map((level) => <option key={level} value={level}>{timerLabel(level, t)}</option>)}
        <option value="custom">{t("timerCustom")}</option>
      </select>
      {custom && <CustomMs value={value} onChange={onChange} t={t} />}
    </span>
  );
}

export default function App() {
  const [mode, setMode] = useState(() => (urlRoom() || urlWantsRoom() ? "room" : "solo"));
  const [source, setSource] = useState(startSource);
  const [target, setTarget] = useState(startTarget); // one device: the right-hand card. Two devices: not used (the other person's language comes from the server)
  const [patience, setPatience] = useState(() => {
    try { const v = localStorage.getItem("patience"); return v !== null && (SPEED_LEVELS.includes(Number(v)) || isCustom(Number(v))) ? Number(v) : 1; } catch { return 1; }
  }); // how long to wait when the speaker pauses: 0 short, 1 normal, 2 long. People speak at very different speeds.
  // One device: the microphone listens by itself and a turn ends by itself, a short pause after the person stops (the speed is the same
  // Fast / Normal / Slowly as in a room). The old "I tap Stop myself" way was removed: nothing is tapped on one device any more except Mute.
  const [engine, setEngine] = useState(() => {
    if (import.meta.env.DEV && new URLSearchParams(window.location.search).get("engine") === "direct") return "direct"; // development preview only
    return "standard"; // never remembered: every visit starts with Cascading, and speech-to-speech only runs if it is tapped this time
  }); // "standard": recogniser + translator + voice. "direct": one speech-to-speech model.
  const [notice, setNotice] = useState(() =>
    import.meta.env.DEV && new URLSearchParams(window.location.search).get("notice") ? tr("en", "directFailed_limit") : ""
  ); // why the engine is not the one that was chosen
  const [inApp, setInApp] = useState(inAppBrowser);
  const [heard, setHeard] = useState(null); // one device: the language the server last heard ({ lang, at }); lights up that language
  const [voiceOn, setVoiceOn] = useState(false); // the server hears the person making sound right now
  const [myName, setMyName] = useState(() => { try { return (localStorage.getItem("myName") || "").slice(0, 24); } catch { return ""; } }); // two devices: shown to the other person
  const myNameRef = useRef(myName);
  // Names and special words the speech recogniser should listen for ("Radhika, Hyderabad"). Remembered on this device; sent with the start and with every language change.
  const [words] = useState(""); // no visible box any more: only the two names (yours and the other person's) are passed on automatically
  const wordsRef = useRef(words);
  const peerNameRef = useRef("");
  // The browser's own noise filter on the microphone (off by default: speech-to-text vendors say it can clip the first words and names). Echo cancelling always stays on.
  // update HM: OFF unless the person switches it on. Deepgram's own guide says a noise filter in front of speech-to-text clips the first words of a sentence and hurts short
  // phrases and names most, and its models are trained on noisy audio. (It used to be on by default; the older saved choice "micFilter2" is no longer read.)
  // update JA: three states. null = never chosen: the app decides (on in a two-device call, where noise on one side holds the other person back; off on one device, where it can clip a soft voice).
  // A choice made by the person always wins and is remembered. (The older saved choice "micFilter3" is still honoured.)
  const [micFilterPref, setMicFilterPref] = useState(() => { try { return localStorage.getItem("micFilter4") ?? localStorage.getItem("micFilter3"); } catch { return null; } });
  const chooseMicFilter = (on) => { setMicFilterPref(on ? "1" : "0"); try { localStorage.setItem("micFilter4", on ? "1" : "0"); } catch { /* private mode */ } };
  const nameInput = useRef(null);
  const [langChosen, setLangChosen] = useState(() => {
    try { return localStorage.getItem("langChosen") === "1" || (import.meta.env.DEV && !!new URLSearchParams(window.location.search).get("demo")); } catch { return true; }
  }); // the very first screen: choose a language, shown in every language so anyone can read it
  const chooseFirstLanguage = (code) => {
    setUiLanguage(LANGUAGES.some((l) => l.code === code) ? code : "en"); // every language can be chosen; words not yet translated show in English
    try { localStorage.setItem("langChosen", "1"); } catch { /* private mode: it is asked again next time */ }
    setLangChosen(true);
    if (code !== langsRef.current.source) pickSource(code); // the language they read is the language they speak, until they say otherwise
  };
  const [nameDialog, setNameDialog] = useState(false); // the small "What's your name?" window
  const [nameDraft, setNameDraft] = useState("");
  const [langDraft, setLangDraft] = useState("en");
  const [speedDraft, setSpeedDraft] = useState(1);
  const langChangedInDialog = useRef(false); // only a language chosen in the name window may change the language; never a stale copy
  const welcomed = useRef(false); // the window opens once per page load
  const [inviteSheet, setInviteSheet] = useState(false); // the Share window: Copy link and Share invite
  const [sheetNote, setSheetNote] = useState("");
  const [ended, setEnded] = useState(null); // after I leave: {secs, code, mode, who} for the "Call ended" card
  const callStart = useRef(0);
  // No name window any more: the name field is on the page, and an empty name is sent as "Guest" (see the room payload).
  const closeNameDialog = () => setNameDialog(false);
  const backToOneDevice = () => { setNameDialog(false); pickMode("solo"); }; // changed their mind: nobody is stuck in this window
  const saveNameDialog = () => { if (!nameDraft.trim() || (invite?.state === "waiting" && invite.partner_lang === langDraft)) return; changeName(nameDraft.trim()); if (langChangedInDialog.current && langDraft !== langsRef.current.source) pickSource(langDraft); if (speedDraft !== langsRef.current.patience) choosePatience(speedDraft); closeNameDialog(); };
  const changeName = (v) => { const n = v.slice(0, 24); setMyName(n); myNameRef.current = n; try { localStorage.setItem("myName", n); } catch { /* private mode */ } };
  const [sameRoom, setSameRoom] = useState(false); // two devices in one room
  const [conn, setConn] = useState("idle");
  const [phase, setPhase] = useState("listening");
  const phaseRef = useRef("listening");
  phaseRef.current = phase;
  const [micOn, setMicOn] = useState(true);
  const lastOk = useRef({ source: startSource(), target: startTarget() }); // the last pair with two different languages: the only one the server ever gets
  // One device is manual: tap a card to start speaking, tap it again to stop, then the other person taps theirs.
  const [rec, setRec] = useState(null); // which card is recording now (0 or 1), or null
  const recRef = useRef(null); // a copy of `rec`, for code that runs later (what was recording when the connection dropped)
  recRef.current = rec;

  const recTimers = useRef([]);
  const [quality, setQuality] = useState("good"); // my connection to the server: good | fair | weak | offline (two devices only)
  const [weakWarn, setWeakWarn] = useState(false);
  const [signalTip, setSignalTip] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [bigText, setBigText] = useState(() => { try { return localStorage.getItem("bigText") === "1"; } catch { return false; } });
  useEffect(() => {
    document.documentElement.classList.toggle("big-text", bigText);
    try { localStorage.setItem("bigText", bigText ? "1" : "0"); } catch { /* private mode */ }
  }, [bigText]);
  useEffect(() => { if (!signalTip) return undefined; const id = setTimeout(() => setSignalTip(false), 6000); return () => clearTimeout(id); }, [signalTip]);
  const [micLost, setMicLost] = useState(false); // the microphone itself stopped: headphones unplugged, another app took it
  const [pipeline, setPipeline] = useState(null); // what the server says it is made of (developer panel)
  const [ping, setPing] = useState(null); // my page to the server: last and median, in milliseconds
  const [cutTip, setCutTip] = useState(null); // the speed level to suggest after the server saw you carry on right after a translation twice
  const cutTipShown = useRef(false);
  const [cuts, setCuts] = useState({ likely: 0, maybe: 0 }); // sentences the server saw you carry on after (Standard); see the Developer panel
  const [latQ, setLatQ] = useState([]); // delay measurements that arrived before their line on screen
  const [link, setLink] = useState(null); // the voice path itself (WebRTC): round trip, playback buffer, route. null = not available
  // The developer drawer: always reachable from its edge tab; open or closed is remembered.
  const [debugOpen, setDebugOpen] = useState(() => { try { return localStorage.getItem("devDrawer") === "1"; } catch { return false; } });
  useEffect(() => {
    try { localStorage.setItem("devDrawer", debugOpen ? "1" : "0"); } catch { /* private mode */ }
    document.documentElement.classList.toggle("dev-open", debugOpen);
  }, [debugOpen]);
  // Past conversations, saved in this browser as they happen.
  const [histOpen, setHistOpen] = useState(false);
  // Voice choice: what the person picked (only explicit choices) and the server's catalog once the picker has loaded it.
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [modeOpen, setModeOpen] = useState(false);
  const [modeTop, setModeTop] = useState(0);  // where the engine list opens: right under the Engine row, over what is below, so Start never moves
  useEffect(() => {
    if (!modeOpen) return undefined;
    const away = (e) => { if (!e.target.closest?.(".mode-panel, .engine-chip")) setModeOpen(false); };
    const esc = (e) => { if (e.key === "Escape") setModeOpen(false); };
    document.addEventListener("pointerdown", away, true); window.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", away, true); window.removeEventListener("keydown", esc); };
  }, [modeOpen]);
  const [voicePrefs, setVoicePrefs] = useState(() => loadVoicePrefs());
  const [voiceCat, setVoiceCat] = useState(null);
  // update GQ: the region (India or US) decides which servers listen and speak (Deepgram's India or US endpoint) and which voice service is preferred
  const zone = "india"; // update JB: the page no longer decides the zone (the server ignores this value); US and India are two servers
  const zoneRef = { current: zone };
  setVoiceZone(zone);
  useEffect(() => { let off = false; fetchCatalog(BOT_URL).then((c) => { if (!off) { setVoiceCat(c); const { prefs, changed } = pruneVoicePrefs(voicePrefsRef.current, c); if (changed) setVoicePrefs(saveVoicePrefs(prefs)); } }).catch(() => { /* no list yet: the Voice window tries again */ }); return () => { off = true; }; }, [zone]);
  // Live voice can run on Gemini or OpenAI (update FN); the server says which of the two have a key. The choice is remembered in the browser.
  const [liveProvider, setLiveProvider] = useState(() => { try { return localStorage.getItem("liveProvider") === "openai" ? "openai" : "gemini"; } catch { return "gemini"; } });
  const liveProviderRef = useRef(liveProvider);
  liveProviderRef.current = liveProvider;
  // The layout follows the width the app really has (the Developer panel narrows it), not the width of the window: phone under 700, tablet 700-999, wide from 1000.
  useEffect(() => {
    const root = document.getElementById("root"), html = document.documentElement;
    const set = () => {
      const w = Math.round((root || html).clientWidth || window.innerWidth);
      html.style.setProperty("--app-w", `${w}px`);
      html.classList.toggle("app-wide", w >= 1000);
      html.classList.toggle("app-tab", w >= 700 && w < 1000);
    };
    set();
    let ro = null;
    try { if (root && window.ResizeObserver) { ro = new ResizeObserver(set); ro.observe(root); } } catch { /* the window event below is enough */ }
    window.addEventListener("resize", set);
    return () => { try { ro && ro.disconnect(); } catch { /* ignore */ } window.removeEventListener("resize", set); };
  }, []);
  const chooseLiveProviderRef = useRef(null);
  const chooseLiveProvider = (value) => { setLiveProvider(value); liveProviderRef.current = value; try { localStorage.setItem("liveProvider", value); } catch { /* not remembered */ } };
  chooseLiveProviderRef.current = chooseLiveProvider;
  const [clones, setClones] = useState(() => loadClones());
  const clonesRef = useRef(clones);
  clonesRef.current = clones;
  const voicePrefsRef = useRef(voicePrefs);
  voicePrefsRef.current = voicePrefs;
  const [histItems, setHistItems] = useState(() => loadHistory());
  const convId = useRef(null);
  const histNow = useRef(null);
  const [techOpen, setTechOpen] = useState(false); // the "technical details" window opened from the gear in the header (before a call)
  useEffect(() => {
    if (!techOpen) return undefined;
    const esc = (e) => { if (e.key === "Escape") setTechOpen(false); };
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [techOpen]);
  const [savedReports, setSavedReports] = useState(() => loadSaved());
  const sessionId = useRef(Date.now()).current;
  const saveNow = useRef(null);
  const repId = useRef(null);
  const [liveRepId, setLiveRepId] = useState(null);
  const [svc, setSvc] = useState({}); // Pipecat's own timing of each service (developer panel)
  const [sayAgain, setSayAgain] = useState(false); // a language was changed while this person was speaking: the half sentence is sent as it was, they are asked to say the rest again
  const sayAgainTimer = useRef(null);
  const [switching, setSwitching] = useState(false); // the speech recogniser is changing language: the microphone is closed for a moment
  const switchTimer = useRef(0);
  const [mutedSpeech, setMutedSpeech] = useState(false); // like Zoom: "you are speaking, but your mic is muted"
  const [hintSeen, setHintSeen] = useState(() => { try { return localStorage.getItem("hintSeen") === "1"; } catch { return false; } });
  const [confirmLeave, setConfirmLeave] = useState(false);
  const [holding, setHolding] = useState(false); // muted, and the person is holding the button or Space to talk

  const [interim, setInterim] = useState("");
  const [liveTr, setLiveTr] = useState(""); // Live voice: the translation so far, shown while the speaker is still talking
  const liveTrTimer = useRef(null);
  const interimRef = useRef("");
  interimRef.current = interim;
  const [error, setError] = useState(null);
  const [copied, setCopied] = useState(null);
  const [room, setRoom] = useState("");
  const [roomState, setRoomState] = useState(null);
  const [codeInput, setCodeInput] = useState(""); // only what the person types; a code from a link is kept apart (linkCode)
  const [log, dispatch] = useReducer(turns, []);
  const logRef = useRef(log);
  logRef.current = log;
  const [soundBlocked, setSoundBlocked] = useState(false);
  const [floor, setFloor] = useState("free"); // two devices: free | you | them
  const floorRef = useRef("free");
  floorRef.current = floor;
  const missedAt = useRef(0); // when the "not heard" notice was last shown
  const [waitAlert, setWaitAlert] = useState(null); // spoke out of turn: "them" (they have the floor) or "you" (my last sentence is still being translated)
  const waitAlertTimer = useRef(null);
  const [invite, setInvite] = useState(null); // what the server says about the code in the link: {state, partner_lang}
  const [menu, setMenu] = useState(null); // the open top dropdown: "lang" | "pause" | null
  const [goneSeen, setGoneSeen] = useState(false); // the "left the call" window was answered
  const [peerEvent, setPeerEvent] = useState(null); // a popup about the other person: {kind: "joined" | "back" | "left" | "lost"}
  const [uiLanguage, setUiLanguage] = useState(() => {
    try { const v = localStorage.getItem("uiLanguage"); if (LANGUAGES.some((l) => l.code === v)) return v; } catch { /* private mode */ }
    return browserLang();
  }); // the language of the screen itself. It is not the language the person speaks: someone may speak Telugu and read English.
  const showDelays = false; // update GQ: the delay of each sentence is in the History drawer now
  const [, bumpVoices] = useState(0); // browsers load their speech voices late: draw again when they are ready
  const [now, setNow] = useState(() => Date.now());
  const freshRef = useRef(false);     // the next set-languages request starts a new conversation (nothing is replayed)
  const prevPartner = useRef(false);
  const everHad = useRef(false);      // the other person has been in this conversation
  const silentNext = useRef(false);   // my own connection dropped and came back: the other person did not just "arrive"
  const [peerLink, setPeerLink] = useState("good"); // the other person's connection, as seen by the server
  const [savedMax, setSavedMax] = useState(30); // how many seconds the server keeps of what is said out of turn
  const [dropped, setDropped] = useState([]); // words the server set aside as an echo: shown so nothing is lost silently
  const [savedSecs, setSavedSecs] = useState(0);
  const [saved, setSaved] = useState(""); // two devices: "saving" | "full" while what I say out of turn is being kept
  const [caption, setCaption] = useState(""); // two devices: the words the other person is saying right now
  const startedLive = useRef(true); // was the language at the start one the streaming recogniser handles?
  const captionTimer = useRef(null);
  const presetFor = useRef("");
  const engineSwitched = useRef(false); // the engine was already changed once to follow the room's creator
  const engineFailed = useRef(false); // Speech-to-speech stopped working in this call: a reconnect says so, so the room can carry on with Cascading
  const createRef = useRef(false); // true only for the person who starts a conversation; joining never creates a room
  const linkCode = useRef(urlRoom()); // the code this page was opened with (an invite); a host starts without one

  const clientRef = useRef(null);
  const audioRef = useRef(null);
  const listRef = useRef(null);
  // update JA: Headphones are found automatically (see detectHeadphones). A choice the person makes in Settings always wins; "Auto" gives control back.
  // Only a clear match counts (a wrong "headphones" would let the voice into the microphone), so when unsure the answer is "no" and the microphone waits while the voice plays.
  const [hpPref, setHpPref] = useState(() => { try { const v = localStorage.getItem("headphones2"); return v === "1" || v === "0" ? v : null; } catch { return null; } });
  const [hpDetected, setHpDetected] = useState(false);
  const headphones = hpPref === null ? hpDetected : hpPref === "1";
  const setHeadphones = (v) => { const p = v ? "1" : "0"; setHpPref(p); try { localStorage.setItem("headphones2", p); } catch { /* private mode */ } };
  // Settings a normal app has: voice volume, text size, keep-history switch, reset. All saved in this browser only.
  const [voiceVol, setVoiceVol] = useState(() => { try { const v = parseFloat(localStorage.getItem("voiceVolume")); return v >= 0 && v <= 1 ? v : 1; } catch { return 1; } });
  const voiceVolRef = useRef(voiceVol); voiceVolRef.current = voiceVol;
  const chooseVoiceVol = (v) => { setVoiceVol(v); try { localStorage.setItem("voiceVolume", String(v)); } catch { /* private mode */ } if (audioRef.current) audioRef.current.volume = v; };
  const [textSize, setTextSize] = useState(() => { try { return localStorage.getItem("textSize") || "m"; } catch { return "m"; } });
  useEffect(() => { document.documentElement.style.fontSize = { s: "14px", m: "", l: "18px" }[textSize] ?? ""; try { localStorage.setItem("textSize", textSize); } catch { /* private mode */ } }, [textSize]);
  const [keepHistory, setKeepHistory] = useState(() => { try { return localStorage.getItem("saveHistory") !== "0"; } catch { return true; } });
  const keepHistoryRef = useRef(keepHistory); keepHistoryRef.current = keepHistory;
  const chooseKeepHistory = (on) => { setKeepHistory(on); try { localStorage.setItem("saveHistory", on ? "1" : "0"); } catch { /* private mode */ } };
  const resetSettings = () => { try { ["headphones2", "micFilter4", "micFilter3", "voiceVolume", "textSize", "saveHistory", "micId", "speakerId"].forEach((k) => localStorage.removeItem(k)); } catch { /* private mode */ } window.location.reload(); };
  // Microphone and speaker pickers. "" = the system default. Saved in this browser; an unplugged device falls back to the default by itself.
  const [devices, setDevices] = useState({ mics: [], speakers: [] });
  const [micId, setMicId] = useState(() => { try { return localStorage.getItem("micId") || ""; } catch { return ""; } });
  const [speakerId, setSpeakerId] = useState(() => { try { return localStorage.getItem("speakerId") || ""; } catch { return ""; } });
  const micIdRef = useRef(micId); micIdRef.current = micId;
  const speakerIdRef = useRef(speakerId); speakerIdRef.current = speakerId;
  const canPickSpeaker = typeof HTMLMediaElement !== "undefined" && "setSinkId" in HTMLMediaElement.prototype;
  const applySpeaker = useCallback(() => { const el = audioRef.current; if (el && canPickSpeaker) el.setSinkId(speakerIdRef.current || "").catch(() => { /* gone or refused: the default plays */ }); }, [canPickSpeaker]);
  const chooseMic = (id) => { setMicId(id); micIdRef.current = id; try { localStorage.setItem("micId", id); } catch { /* private mode */ } const c = clientRef.current; if (c && !c.retired) c.updateMic(id || undefined).catch(() => {}); };
  const chooseSpeaker = (id) => { setSpeakerId(id); speakerIdRef.current = id; try { localStorage.setItem("speakerId", id); } catch { /* private mode */ } applySpeaker(); };
  const detectHeadphones = async () => {
    try {
      const list = await navigator.mediaDevices.enumerateDevices();
      setHpDetected(looksLikeHeadphones(list));
      setDevices({ mics: list.filter((d) => d.kind === "audioinput" && d.deviceId !== "default" && d.deviceId !== "communications"), speakers: list.filter((d) => d.kind === "audiooutput" && d.deviceId !== "default" && d.deviceId !== "communications") });
    } catch { /* no device list: stays as it is */ }
  };
  useEffect(() => {
    if (!navigator.mediaDevices?.addEventListener) return undefined;
    const on = () => { detectHeadphones(); };
    navigator.mediaDevices.addEventListener("devicechange", on);
    on();
    return () => navigator.mediaDevices.removeEventListener("devicechange", on);
  }, []);

  const [multi, setMulti] = useState(() => { try { return localStorage.getItem("multiLang") === "1"; } catch { return false; } }); // update GQ: "any language": whatever is spoken is translated into the other language
  const multiRef = useRef(multi);
  multiRef.current = multi;
  const headphonesRef = useRef(headphones);
  headphonesRef.current = headphones;
  const langsRef = useRef({});
  const modeRef = useRef(mode);
  const engineRef = useRef(engine);
  const noticed = useRef(false);
  const roomRef = useRef("");
  const endedByUser = useRef(false);
  const endedInfoRef = useRef(null); // what the "Call ended" card needs when the call ends by itself (updated on every render)
  const endedBy = (why) => { const i = endedInfoRef.current || {}; const secs = callStart.current ? Math.round((Date.now() - callStart.current) / 1000) : 0; callStart.current = 0; setEnded({ ...i, secs, why }); };
  const retries = useRef(0);       // automatic reconnect attempts since the last good start
  const connectRef = useRef(null);
  const retryTimer = useRef(null);
  const lastN = useRef(0);          // the newest numbered line of a two-person conversation this page has seen
  const connRef = useRef("disconnected");
  const resumeRef = useRef(null);  // what was going on when the connection dropped: { plan, recWas, at } (see recovery.js)
  const readyGaveUp = useRef(false);
  const readyWatch = useRef(null); // QA: gives up when the translator never becomes ready after the connection opened
  const lastBeat = useRef(0);      // when the server last sent its sign of life (every 3 s)
  const beatsSeen = useRef(false); // at least one sign of life arrived on this connection (an older server sends none: then nothing is judged)
  const recovering = useRef(false);// a forced reconnect is running
  const downCount = useRef(0);     // restarts in a row because the speech recogniser stopped for good (reset by the first sentence that works)
  const replayCount = useRef(0);   // lines a two-person catch-up delivered after a reconnect
  const mutedAtDrop = useRef(false); // one device: the microphone was muted when the connection dropped: it stays muted after the reconnect
  const afterBack = useRef(null);  // set on every render: opens a card's microphone again (the callbacks of a connection are older than the page)

  const wasLive = useRef(false);   // a call is (or was a moment ago) running: used to reconnect as soon as the network is back
  const forcing = useRef(false);   // we are closing a dead connection on purpose, so its disconnect must not start another retry
  const [retrying, setRetrying] = useState(0); // 0 = not reconnecting, otherwise the attempt number
  const [restarting, setRestarting] = useState(false); // a planned restart (engine change) is about to reconnect: the start screen must not flash up
  const waitTimer = useRef(null);
  const idRef = useRef(0);

  const inRoom = mode === "room";
  const micFilter = micFilterPref === null ? inRoom : micFilterPref === "1"; // update JA: the choice, or the smart default
  // Said twice in one call: the translator started before the person finished (the server saw them carry on right after a sentence that did not
  // look finished). One gentle suggestion, once per call: a longer wait. Only where the setting is automatic and not already the longest.
  useEffect(() => {
    if (cutTipShown.current || cuts.likely < 2 || nextLevel(patience) == null) return;
    cutTipShown.current = true;
    setCutTip(nextLevel(patience));
  }, [cuts.likely, patience]);
  const debugSpeed = patience; // what the developer panel calls the speed
  const wordsPending = useRef(false); // one device: something was said that has not been sent for translation yet
  uiLang = uiLanguage;
  const [server, setServer] = useState("waking"); // check the server as soon as the page opens (a sleeping free fallback host can take up to a minute)
  const [slowFor, setSlowFor] = useState(""); // "waking" | "connecting": that step has taken longer than it should, and the person is told why
  const endReason = useRef(""); // set when the server ends the call on purpose: "idle" (nobody spoke) or "max"
  const t = (key, vars) => tr(uiLanguage, key, vars);
  const uiRef = useRef(uiLanguage); uiRef.current = uiLanguage;
  useEffect(() => { try { localStorage.setItem("uiLanguage", uiLanguage); } catch { /* private mode */ } }, [uiLanguage]);
  useEffect(() => {
    try {
      const synth = window.speechSynthesis;
      if (!synth) return undefined;
      synth.getVoices();
      const again = () => bumpVoices((n) => n + 1);
      synth.addEventListener?.("voiceschanged", again);
      return () => synth.removeEventListener?.("voiceschanged", again);
    } catch { return undefined; }
  }, []);
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(id);
  }, []);
  const [offline, setOffline] = useState(() => typeof navigator !== "undefined" && navigator.onLine === false);
  // A note about the engine is a heads-up, not a blocker: it goes away by itself. Errors stay until they are closed.
  useEffect(() => {
    if (!notice) return undefined;
    const id = setTimeout(() => setNotice(""), 15000);
    return () => clearTimeout(id);
  }, [notice]);
  useEffect(() => {
    let stop = false;
    const ctl = new AbortController();
    const began = Date.now();
    (async () => {
      while (!stop && Date.now() - began < 100000) {
        try {
          const r = await fetch(`${BOT_URL}/health`, { signal: ctl.signal, cache: "no-store" });
          if (r.ok) { if (!stop) setServer("ready"); return; }
        } catch { /* still asleep, or offline: try again */ }
        await new Promise((ok) => setTimeout(ok, 3000));
      }
      if (!stop) setServer("down");
    })();
    return () => { stop = true; ctl.abort(); };
  }, []);
  // Development only (npm run dev, ?demo=1): shows the page as it looks during a call, to check the layout without a server.
  useEffect(() => {
    if (!import.meta.env.DEV || !new URLSearchParams(window.location.search).get("demo") || idRef.current > 0) return;
    setServer("ready");
    setConn("connected");
    const demoDirect = new URLSearchParams(window.location.search).get("demo") === "direct";
    if (demoDirect) { engineRef.current = "direct"; setEngine("direct"); if (modeRef.current !== "room") setRoomState({ type: "room", engine: "direct" }); }
    if (modeRef.current === "room") { setRoom("K7M2QX"); roomRef.current = "K7M2QX"; setRoomState({ type: "room", partner: true, partner_lang: "hi", partner_name: new URLSearchParams(window.location.search).get("peername") || "" }); const dn = new URLSearchParams(window.location.search).get("myname"); if (dn) changeName(dn); }
    const say = (whoGiven, from, to, original, translated, delay) => {
      const who = modeRef.current === "room" ? whoGiven : "me"; // the real server labels every one-device sentence "me"
      const id = ++idRef.current;
      dispatch({ type: "original", who, id, text: original, lang: from, engine: engineRef.current });
      dispatch({ type: "translation", who, text: translated, lang: to });
      const dq = new URLSearchParams(window.location.search);
      const isDirectDemo = dq.get("demo") === "direct";
      const demoParts = dq.get("debug") !== "1" ? undefined : isDirectDemo // sample numbers, demo only
        ? { hears_first_words: +(delay * 0.5).toFixed(2), first_translated_text: +(delay * 1.7).toFixed(2), first_sound: +(delay * 2.4).toFixed(2), you_talked: +(delay * 1.4).toFixed(2), after_you_stopped: +delay.toFixed(2), model_wait: +(delay * 0.45).toFixed(2), held: +(delay * 0.55).toFixed(2) }
        : { recognise: +(delay * 0.2).toFixed(2), wait: +(delay * 0.45).toFixed(2), translate: +(delay * 0.2).toFixed(2), voice: +(delay * 0.15).toFixed(2), tap_gap: dq.get("tap") ? 1.3 : undefined, t: { vad: 0.2, turn: +(delay * 0.42).toFixed(2), words: +(delay * 0.2).toFixed(2), sent: +(delay * 0.65).toFixed(2), translated: +(delay * 0.85).toFixed(2), audio: delay } };
      const demoVendors = dq.get("debug") === "1" && !isDirectDemo ? { recognise: "Deepgram Nova-3", wait: "our code (turn timer)", translate: "Groq openai/gpt-oss-120b", voice: "Cartesia" } : undefined;
      dispatch({ type: "latency", who, secs: delay, basis: "stop", parts: demoParts, vendors: demoVendors, server: demoParts ? { lag_ms: 38, cpu_pct: 12, cpus: 4 } : undefined });
    };
    say("me", "en", "hi", "Where is the nearest pharmacy?", "सबसे नज़दीकी दवा की दुकान कहाँ है?", 1.9);
    say("peer", "hi", "en", "सीधे जाइए, फिर दाएँ मुड़िए।", "Go straight, then turn right.", 2.2);
    say("me", "en", "hi", "How far is it from here?", "यहाँ से यह कितनी दूर है?", 1.7);
    const q = new URLSearchParams(window.location.search);
    if (q.get("debug") === "1") setSvc({ a: { service: "DeepgramSTTService#0", kind: "first byte", model: "nova-3", n: 3, sum: 0.62, max: 0.3, last: 0.21 }, b: { service: "GroqLLMService#0", kind: "first byte", model: "openai/gpt-oss-120b", n: 3, sum: 1.5, max: 0.7, last: 0.48 }, c: { service: "CartesiaTTSService#0", kind: "first byte", model: null, n: 3, sum: 0.6, max: 0.25, last: 0.19 } });
    if (q.get("debug") === "1") setPipeline({ version: "SAMPLE (demo page)", pipecat: "1.19.0", engine: q.get("demo") === "direct" ? "direct" : "standard", provider: "deepgram", waits: { pause: 0.7, after_stop: 0.25, finished: 0.9, extra_other_languages: 0.65, incomplete: 2.0 }, components: [{ who: "browser", name: "Microphone", detail: "WebRTC audio, echo cancellation on" }, { who: "our code", name: "Microphone gate", detail: "closes the microphone while a translation plays or it is not your turn" }, { who: "model", name: "Silero VAD", detail: "hears when you start and stop making sound" }, { who: "service", name: "Deepgram Nova-3 (streaming)", detail: "turns your voice into words", stage: "recognise" }, { who: "our code", name: "Turn timer", detail: "silence that ends a turn: 0.7 s, then the Dispatcher waits to see if you go on", stage: "wait" }, { who: "service", name: "Groq: openai/gpt-oss-120b", detail: "translates the sentence", stage: "translate" }, { who: "service", name: "Voice: Cartesia > Sarvam > Edge", detail: "first one that works speaks; the next takes over if it fails", stage: "voice" }, { who: "our code", name: "Handoff", detail: "sends the voice to the other person's speaker" }, { who: "browser", name: "Speaker", detail: "WebRTC audio" }] });
    if (q.get("debug") === "1") setLink({ rtt_ms: 38, buffer_ms: 62, jitter_ms: 4, path: "srflx" }); // sample numbers, demo only
    if (q.get("debug") === "1") setCuts({ likely: 1, maybe: 2 }); // sample numbers, demo only
    if (q.get("cuttip") === "1") setCuts({ likely: 2, maybe: 0 }); // demo only: shows the one-time "switch to Slowly" suggestion
    if (q.get("floor")) setFloor(q.get("floor"));
    if (q.get("alone")) setRoomState({ type: "room", partner: false });
    if (q.get("host")) createRef.current = true;
    if (q.get("pending")) dispatch({ type: "original", who: "peer", id: ++idRef.current, text: "हां, गलतियां नहीं हैं, है. मगर यह user interface जो भी है ना", lang: "hi", engine: "standard" });
    if (q.get("peer")) setPeerEvent({ kind: q.get("peer") });
    if (q.get("waitalert")) setWaitAlert(q.get("waitalert"));
    if (q.get("caption")) setCaption(q.get("caption"));
    if (q.get("live")) { setInterim("Where is the nearest pharmacy"); setLiveTr("सबसे नज़दीकी दवा की दुकान"); }
    if (q.get("notr")) setDropped([{ id: 9001, text: q.get("notr") === "1" ? "" : q.get("notr"), kind: "notranslation" }]);
    // Previews of the interruption notes (demo only): ?back=resent|repeat|mic|tap|room|catchup, ?slow=1, ?offlinenote=1, ?problem=translation|backup|voice, ?stalled=1
    if (q.get("back")) {
      const b = q.get("back");
      if (b === "resent") { setDropped([{ id: 9002, text: "How far is it from here?", kind: "resent" }]); setNotice(tr(uiLang, "backResent")); }
      else if (b === "repeat") { setDropped([{ id: 9002, text: "How far is it from", kind: "repeat" }]); setNotice(tr(uiLang, "backRepeat")); }
      else if (b === "mic") setNotice(tr(uiLang, "backMicOpen"));
      else if (b === "tap") setNotice(tr(uiLang, "backTap"));
      else if (b === "catchup") setNotice(`${tr(uiLang, "backRoom")} ${tr(uiLang, "catchUp", { n: 3 })}`);
      else setNotice(tr(uiLang, "backRoom"));
    }
    if (q.get("slow")) dispatch({ type: "original", who: modeRef.current === "room" ? "me" : "me", id: ++idRef.current, text: "Can you show me the way to the bus stop please", lang: "en", engine: "standard" });
    if (q.get("offlinenote")) setOffline(true);
    if (q.get("problem")) setNotice(tr(uiLang, q.get("problem") === "voice" ? "problemVoice" : q.get("problem") === "backup" ? "problemTranslationBackup" : "problemTranslation"));
    if (q.get("stalled")) { setNotice(tr(uiLang, "stalled")); setRetrying(1); }
    if (q.get("miclost")) setTimeout(() => setMicLost(true), 900);
    if (modeRef.current !== "room") setTimeout(() => { setRec(q.get("muted") ? null : 0); setMicOn(!q.get("muted")); }, 300); // one device: the microphone is listening from the start (demo: after the page is "live")
    if (q.get("muted")) setMicOn(false);
    if (q.get("phase") === "processing" || q.get("phase") === "speaking") setPhase(q.get("phase")); // demo only: shows the microphone while translating / playing
    if (q.get("hearing")) { setVoiceOn(true); setInterim("Where is the nearest"); }
    if (q.get("heard")) setHeard({ lang: q.get("heard"), at: Date.now() + 600000 }); // demo only: which language was heard last
    if (q.get("notinpair")) setDropped((d) => [...d, { id: 9005, text: q.get("notinpair") === "1" ? "" : q.get("notinpair"), kind: "notinpair" }]);
    if (q.get("mutedspeech")) setTimeout(() => setMutedSpeech(true), 900);
  }, []);
  // Messages are stored as finished text in the language that was on screen when they appeared: when the screen language changes, drop them
  // so nothing stays behind in the old language (the next one appears in the new language).
  const firstUi = useRef(true);
  useEffect(() => { if (firstUi.current) { firstUi.current = false; return; } setNotice(""); setError(null); }, [uiLanguage]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { document.documentElement.lang = uiLanguage; document.title = tr(uiLanguage, "title"); }, [uiLanguage]);
  const peerLang = roomState?.partner_lang || null;
  const liveName = (roomState?.partner ? roomState?.partner_name : invite?.partner_name) || "";
  const [rememberedPeer, setRememberedPeer] = useState({ room: null, name: "" }); // keeps the name for "Ravi left the call", when the server no longer lists them
  useEffect(() => { if (liveName) setRememberedPeer({ room, name: liveName }); }, [liveName, room]);
  const peerName = liveName || (rememberedPeer.room === room ? rememberedPeer.name : "");
  peerNameRef.current = roomState?.partner ? peerName : "";
  endedInfoRef.current = { code: modeRef.current === "room" ? roomRef.current : "", mode: modeRef.current, who: modeRef.current === "room" ? peerName : "", partner: !!roomState?.partner };
  const peerWho = peerName || t("otherPerson");
  const myWho = myName.trim() ? t("youNamed", { name: myName.trim() }) : t("you");
  const sameSolo = !inRoom && source === target; // one device: both sides picked the same language (a draft, see commit)
  if (!sameSolo) lastOk.current = { source, target };
  langsRef.current = { source: lastOk.current.source, target: lastOk.current.target, sameRoom, patience };
  modeRef.current = mode;
  engineRef.current = engine;

  connRef.current = conn;
  // Also true in the pauses between automatic reconnect attempts: the page must not look like a fresh start screen then (a tap on
  // Start or on a card would begin a NEW call, wipe the transcript, and leave the old retry running next to it).
  // Safety net: whatever path ended the attempts (the call ended, or a failure that stops the retries), the page is never left "busy"
  // with nothing running. A plain error while a retry is still waiting (the dropped line often reports one) does not count.
  useEffect(() => {
    if (conn !== "connecting" && retrying > 0 && (ended || (error && endedByUser.current))) setRetrying(0);
  }, [error, ended, conn, retrying]);
  const busy = conn === "connecting" || restarting || (retrying > 0 && conn !== "connected");
  const live = conn === "connected";
  useEffect(() => {
    const step = conn === "connecting" ? "connecting" : !live && server === "waking" ? "waking" : "";
    setSlowFor("");
    if (!step) return undefined;
    const id = setTimeout(() => setSlowFor(step), step === "waking" ? 15000 : 12000);
    return () => clearTimeout(id);
  }, [conn, live, server]);
  useEffect(() => { if (live && new URLSearchParams(window.location.search).get("debug") === "1") setDebugOpen(true); }, [live]);
  // The delay is measured when the first translated sound leaves the server. In Standard the sentence's line is already on screen by
  // then; in Live voice the line only appears when the sentence is finished (the words of the original are only complete then), so
  // the measurement waits here until its line exists, then is attached to it. One that finds no line within a minute is dropped.
  useEffect(() => {
    if (!latQ.length) return;
    const left = [];
    let changed = false;
    for (const m of latQ) {
      const row = [...log].reverse().find((x) => x.who === m.who && x.delay == null);
      if (row) { dispatch({ type: "latency", who: m.who, secs: m.secs, basis: m.basis, parts: m.parts, vendors: m.vendors, server: m.server }); changed = true; }
      else if (Date.now() - m.at < 60000) left.push(m); else changed = true;
    }
    if (changed) setLatQ(left);
  }, [latQ, log]);
  // Every call is one history record: it starts with its first sentence and is kept up to date as sentences arrive.
  useEffect(() => {
    if (!log.length) { convId.current = null; histNow.current = null; return undefined; }
    if (!convId.current) convId.current = log[0].at || Date.now();
    const id = convId.current;
    const write = () => {
      if (!keepHistoryRef.current) return;
      try {
        const eng = log[log.length - 1]?.engine || engine;
        setHistItems(saveConversation(buildRecord({ id, log, engine: eng, mode, from: source, to: inRoom ? null : target, me: myName.trim(), peer: peerName, voices: `${voicesLine(voicePrefsRef.current, null)}\n${clonesLine(clonesRef.current)}`, env: envBits({ ping, link, metrics: metricStats(svc) }) })));
      } catch { /* saving must never disturb a call */ }
    };
    histNow.current = write;
    const timer = setTimeout(write, 1200);
    return () => clearTimeout(timer);
  }, [log, engine, mode, source, target, inRoom, myName, peerName, ping, link, svc]);
  useEffect(() => {
    const flush = () => { if (histNow.current) histNow.current(); };
    window.addEventListener("pagehide", flush);
    return () => window.removeEventListener("pagehide", flush);
  }, []);
  // Every conversation is saved for the developer panel, so closing the app does not lose its report.
  const PAGE_STAMP = "Page version: 29 Dec 2026, update JI (Two devices + More languages: each person always hears their own chosen language, and changing a language no longer reconnects the call; More languages: the output is ALWAYS the They-hear language, even if you speak that language; More languages one way: your own words are never turned back; call screen in amber and teal; History: one view, timings on each sentence; More languages: Hindi in Latin letters and wrong-language guesses are checked again)";
  useEffect(() => {
    if (!log.length || !pipeline) { repId.current = null; return undefined; }
    // One report per CONVERSATION (not per page visit): a second call in the same visit no longer overwrites the first.
    if (!repId.current) repId.current = log[0].at || Date.now();
    const id = repId.current;
    setLiveRepId(id);
    const write = () => {
      try {
        const stats = debugStats(log);
        const direct = pipeline.engine === "direct";
        const text = debugReport({ stats, cuts, metrics: metricStats(svc), pipeline, ping, link, quality, mode: inRoom ? "two devices" : "one device", speed: debugSpeed, langs: { from: source, to: inRoom ? null : target }, stamp: PAGE_STAMP, log, lastError: lastErrorDetail, voices: voiceLine });
        const rec = { id, at: id, end: Date.now(), engine: pipeline.engine === "direct" ? "direct" : "standard", from: source, to: inRoom ? null : target, mode: inRoom ? "two devices" : "one device", n: direct ? stats.direct.length : stats.std.length, median: direct ? stats.directMedian : stats.median, text };
        setSavedReports(saveReport(rec));
      } catch { /* saving the report must never disturb a conversation */ }
    };
    saveNow.current = write;
    const timer = setTimeout(write, 1200);
    return () => clearTimeout(timer);
  }, [log, pipeline, svc, ping, link, quality, inRoom, debugSpeed, source, target, sessionId]);
  useEffect(() => {
    const flush = () => { if (saveNow.current) saveNow.current(); };
    window.addEventListener("pagehide", flush);
    return () => window.removeEventListener("pagehide", flush);
  }, []);
  useEffect(() => {
    if (!live) return undefined;
    const id = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(id);
  }, [live]);
  useEffect(() => { if (roomState?.partner || !live) setGoneSeen(false); }, [roomState?.partner, live]);
  useEffect(() => {
    document.body.classList.toggle("in-call", !!(live && inRoom));
    return () => document.body.classList.remove("in-call");
  }, [live, inRoom]);
  useEffect(() => { // Escape closes the Settings window during a call
    const onKey = (e) => { if (e.key !== "Escape") return; const sp = document.getElementById("settings-panel"); if (sp && sp.open && sp.closest(".app.is-live")) sp.open = false; };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);
  useEffect(() => {
    if (!menu) return undefined;
    const onKey = (e) => { if (e.key === "Escape") setMenu(null); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [menu]);
  useEffect(() => { if (import.meta.env.DEV) window.__setRoom = setRoomState; }, []); // development only: lets a test change what the server reports
  useEffect(() => { if (live) setNameDialog(false); }, [live]); // a call that resumes by itself must not sit behind the setup window

  // The server is told when this microphone is switched off or on: a muted microphone sends no audio, and that must not look like a bad connection.
  useEffect(() => {
    if (!live) return;
    try { clientRef.current?.sendClientMessage("mic-state", { on: micOn }); } catch { /* not connected */ }
  }, [micOn, live]);

  // A swipe-back, a refresh or a closed tab during a call would end it by accident: the browser asks first (it shows its own words).
  useEffect(() => {
    if (!live) return undefined;
    const ask = (e) => { e.preventDefault(); e.returnValue = ""; };
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [live]);

  // Somebody speaks while this page is in the background (another tab or app): the tab title shows a dot and the phone buzzes once,
  // so the person knows to come back. Both go away as soon as the page is visible again.
  const seenLines = useRef(0);
  useEffect(() => {
    const n = log.length;
    if (live && n > seenLines.current && document.hidden) {
      try { document.title = `● ${tr(uiRef.current, "title")}`; } catch { /* ignore */ }
      try { navigator.vibrate?.(120); } catch { /* not supported */ }
    }
    seenLines.current = n;
  }, [log.length, live]);
  useEffect(() => {
    const back = () => { if (!document.hidden) document.title = tr(uiRef.current, "title"); };
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, []);

  // A phone that goes to sleep stops the microphone, and a conversation has long silences: keep the screen on during a call.
  useEffect(() => {
    if (!live || !navigator.wakeLock) return undefined;
    let lock = null;
    let stopped = false;
    const take = async () => {
      if (lock && !lock.released) return; // already held: asking again would leave the first one behind
      try {
        const got = await navigator.wakeLock.request("screen");
        if (stopped) got.release().catch(() => {}); // the call ended while the browser was answering: do not keep the screen on
        else lock = got;
      } catch { /* not allowed (low battery, background): the call still works */ }
    };
    take();
    const again = () => { if (document.visibilityState === "visible" && !stopped) take(); }; // the lock is dropped when the tab is hidden
    document.addEventListener("visibilitychange", again);
    return () => {
      stopped = true;
      document.removeEventListener("visibilitychange", again);
      lock?.release?.().catch(() => {});
    };
  }, [live]);

  // What the server really runs (it falls back to Standard when Direct voice is not set up there).
  const directOn = (live ? roomState?.engine ?? engine : engine) === "direct";
  // Step by step (Standard) speaks only the languages Sarvam has for listening, translating and speaking. Any other language is Live voice only:
  // choosing one switches to Live voice by itself and the Standard card is hidden; choosing back switches back (if it was this that moved it).
  const forcedLive = needsLive(source, target);
  const autoMoved = useRef(false);
  useEffect(() => {
    if (live || (inRoom && invite?.engine)) return; // a room someone else started keeps its engine
    if (forcedLive && engineRef.current !== "direct") { autoMoved.current = true; engineRef.current = "direct"; setEngine("direct"); }
    else if (!forcedLive && autoMoved.current) { autoMoved.current = false; engineRef.current = "standard"; setEngine("standard"); }
  }, [forcedLive, live, inRoom, invite?.engine]);
  // Live voice has two models (Gemini, OpenAI) with their own language lists; the one in use decides which languages the pickers offer.
  const providersList = voiceCat?.providers?.length ? voiceCat.providers : ["gemini"];
  const liveModel = providersList.includes(liveProvider) ? liveProvider : providersList[0];
  const modelTakes = (m) => pairOkFor(m, source, target);
  const modelLabel = (m) => (m === "openai" ? "OpenAI" : "Gemini");
  const lacking = (m) => nameOf([source, target].find((l) => !offeredIn(l, "direct", m)) || target);
  const noPairText = (m) => t("modelNoPair", { model: modelLabel(m), lang: lacking(m) });
  const anyModelTakes = providersList.some(modelTakes);
  const noLiveVoices = !!voiceCat && !(voiceCat.voiceModels || []).includes(liveModel); // update GF: the Live model in use has no voice to choose (OpenAI): no voice button; the voices shown are always the ones of the model in use
  const pairBlocked = !live && forcedLive && !anyModelTakes; // e.g. Odia with a language that only Live voice has
  const onlyStandardLanguages = !directOn && (live || (inRoom && !!invite?.engine)) ? (l) => STANDARD_CODES.includes(l.code)
    : directOn && (live || engine === "direct") ? (l) => offeredIn(l.code, "direct", liveModel) : null;
  // Update GH: nothing is switched behind the person's back. If the model they chose cannot take the two languages, they are told and Start waits.
  const modelBlocked = !live && engine === "direct" && !forcedLive && !modelTakes(liveModel);
  // A visitor (a link or a code) never chooses the engine: the person who created the room did.
  const aloneNow = inRoom && live && !roomState?.partner; // two devices: nobody else is in the room (yet, or any more)
  const sameAsPartner = inRoom && !live && invite?.state === "waiting" && !!invite.partner_lang && invite.partner_lang === source; // joining a room where the host speaks my language
  const engineLocked = inRoom && ((!live && invite?.state === "waiting" && !!invite.engine) || (live && !createRef.current));
  // What the card that has the turn says: waiting for the translation to finish is part of taking turns.
  const turnLabel = phase === "processing" ? t("translatingNow") : phase === "speaking" ? t("playingNow") : t("listeningNow");

  // What the server needs to know about the languages (and, once, the room).
  // update JI: only the words the person typed in 'special words' are given to the recogniser. Their own name used to be added too, and recognisers then wrote it out of noise, coughs and silence.
  const termsList = () => [...wordsRef.current.split(/[,;\n]/) ].map((x) => x.trim()).filter(Boolean).slice(0, 30);
  const settings = (withRoom) => {
    const l = langsRef.current;
    if (modeRef.current === "room") {
      return { source: l.source, terms: termsList(), patience: l.patience, headphones: false, same_room: l.sameRoom, name: myNameRef.current.trim() || "Guest", client_id: TAB_ID, since: lastN.current, ...(freshRef.current ? { fresh: true } : {}), ...(withRoom ? { room: roomRef.current, create: createRef.current, ...(engineFailed.current ? { engine_failed: true } : {}) } : {}) };
    }
    // One device: always the pair as chosen (source = the first language, target = the second). The server tells which of the two was spoken, per sentence.
    return { source: l.source, target: l.target, terms: termsList(), patience: l.patience, auto: false, headphones: headphonesRef.current };
  };

  // Plays the translated voice. Browsers may refuse to start sound on their own; then the person gets a button,
  // because a click always allows it. Called again whenever the voice starts, so a refusal is never final.
  const playVoice = useCallback(() => {
    const el = audioRef.current;
    if (!el || !el.srcObject) return;
    el.muted = false;
    el.volume = voiceVolRef.current;
    if (speakerIdRef.current && "setSinkId" in el) el.setSinkId(speakerIdRef.current).catch(() => {});
    el.play().then(() => setSoundBlocked(false)).catch((e) => {
      console.warn("The browser did not start the voice:", e);
      setSoundBlocked(true);
    });
  }, []);

  // What was going on when the connection dropped, remembered so it can be carried on afterwards (see recovery.js for the rule):
  //  - a sentence the page had fully recognised whose translation never arrived is translated AGAIN by itself when the connection is back;
  //  - a sentence the person was still saying (only part of it is known), or any sentence in Live voice (no words to send), must be said again,
  //    and the person is told which words;
  //  - one device: the card whose microphone was open gets its microphone back.
  const rememberUnfinished = () => {
    if (resumeRef.current) return;
    const entries = logRef.current.filter((e) => modeRef.current !== "room" || e.who === "me");
    const plan = planDrop({
      entry: entries[entries.length - 1],
      interim: interimRef.current,
      phase: phaseRef.current,
      wordsPending: wordsPending.current,
      voiceAgeMs: Date.now() - voiceStartedAt.current,
      engine: engineRef.current,
    });
    resumeRef.current = { plan, recWas: recRef.current, at: Date.now(), mic: micOnRef.current || aloneMuted.current };
    mutedAtDrop.current = modeRef.current !== "room" && recRef.current === null; // one device: the person had muted the microphone when the line dropped
  };
  const continueUnfinished = async (client) => {
    const r = resumeRef.current;
    resumeRef.current = null;
    if (!r) return;
    const droppedFor = Date.now() - r.at;
    const entryNow = r.plan.id != null ? logRef.current.find((e) => e.id === r.plan.id) : null;
    let plan = planBack(r.plan, { entryNow, droppedFor });
    const lines = replayCount.current;
    replayCount.current = 0;
    const solo = modeRef.current !== "room";
    const mic = micAfterBack({ recWas: r.recWas, inRoom: !solo });
    let resent = false;
    if (plan.kind === "resend") {
      try {
        await client.sendClientRequest("resend", { text: plan.text }, 8000);
        resent = true;
        setDropped((d) => [...d.slice(-2), { id: ++idRef.current, text: plan.text.slice(0, 300), kind: "resent" }]);
      } catch {
        plan = { ...plan, kind: "repeat" }; // an older server, or the person started talking again: ask instead
      }
    }
    if (plan.kind === "repeat") {
      if (plan.id != null) dispatch({ type: "remove", id: plan.id });
      setDropped((d) => [...d.slice(-2), { id: ++idRef.current, text: (plan.text || "").slice(0, 300), kind: "repeat" }]);
    }
    if (solo && !resent && mic !== null) afterBack.current?.(mic); // the microphone that was open is open again: nothing to tap
    const text = resent
      ? tr(uiLang, "backResent")
      : plan.kind === "repeat" ? tr(uiLang, "backRepeat")
      : solo ? tr(uiLang, mic !== null ? "backMicOpen" : "backTap") : tr(uiLang, "backRoom");
    setNotice(lines > 0 ? `${text} ${tr(uiLang, "catchUp", { n: lines })}` : text);
  };

  // The translation always plays to the end. If the browser or the system pauses the voice by itself (some headsets and
  // call settings do), it is started again at once.
  const onVoicePaused = () => {
    const el = audioRef.current;
    if (el && el.srcObject && !el.ended) setTimeout(() => playVoice(), 0);
  };

  const cleanup = useCallback(() => {
    clientRef.current = null;
    clearTimeout(waitTimer.current);
    setPhase("listening");
    setInterim("");
    setRoomState(null);
    setFloor("free");
    setSaved("");
    setPeerLink("good");
    setCaption("");
    setSoundBlocked(false);
    if (audioRef.current) audioRef.current.srcObject = null;
  }, []);

  const cancelledRef = useRef(false);
  // update HC: Cancel while it is still connecting (before, the only way out was to wait for the time limit or reload the page)
  const cancelConnect = async () => {
    cancelledRef.current = true;
    endedByUser.current = true;
    clearTimeout(retryTimer.current);
    setRestarting(false); setRetrying(0); setConn("disconnected");
    const c = clientRef.current;
    if (c) { c.retired = true; try { await closeFast(c); } catch { /* already closed */ } }
    cleanup();
  };
  const connect = useCallback(async (isRetry = false) => {
    if (isRetry !== true) { retries.current = 0; setRetrying(0); resumeRef.current = null; mutedAtDrop.current = false; lastN.current = 0; engineFailed.current = false; engineSwitched.current = false; }
    if (isRetry !== true) {
      // A new conversation starts clean: nothing from the last one stays on the screen or is replayed from the server.
      unlockAlert();
      dispatch({ type: "clear" });
      setCuts({ likely: 0, maybe: 0 }); setCutTip(null); cutTipShown.current = false;
      setDropped([]); setInterim(""); setCaption(""); setLiveTr("");
      freshRef.current = true; everHad.current = false; silentNext.current = false; prevPartner.current = false;
      setPeerEvent(null);
      setSvc({}); // the timings of the services of an earlier call (maybe the other engine) must not appear in this call's report
    }
    setError(null);
    if (callUnsupported()) {
      setError(tr(uiLang, "unsupported"));
      return;
    }
    setConn("connecting");
    readyGaveUp.current = false;
    setRestarting(false);
    cancelledRef.current = false;
    endedByUser.current = false;
    setEnded(null);
    noticed.current = false;

    // Ask for the microphone first, so a blocked microphone is reported as exactly that.
    try {
      const probe = await navigator.mediaDevices.getUserMedia({ audio: true });
      probe.getTracks().forEach((t) => t.stop());
      await detectHeadphones(); // device names are only readable once the microphone is allowed
    } catch (e) {
      setError(explain(e));
      setConn("disconnected");
      setRetrying(0); // a failed attempt (microphone refused or busy) ends the automatic retries: the person decides what next
      return;
    }

    startedLive.current = isLive(langsRef.current.source);
    const client = new PipecatClient({
      transport: new SmallWebRTCTransport(TEST_WAV ? { mediaManager: new WavMediaManager() } : undefined),
      enableMic: true,
      enableCam: false,
      callbacks: {
        onConnected: () => {
          wasLive.current = true; lastBeat.current = Date.now(); beatsSeen.current = false; setConn("connected");
          // QA: a server that accepts the connection but whose translator never starts (a missing key, a crash while starting) used to leave the page on
          // "Connected / Muted" for ever. If the translator is not ready within 25 s, say so and stop, instead of pretending.
          clearTimeout(readyWatch.current);
          readyWatch.current = setTimeout(() => {
            if (client.retired || endedByUser.current) return;
            readyGaveUp.current = true;
            setError(tr(uiLang, "serverDown"));
            endedByUser.current = true;
            client.disconnect().catch(() => {});
          }, 25000);
        },
        onDisconnected: () => {
          clearTimeout(readyWatch.current);
          if (forcing.current || client.retired) return; // closed on purpose just before a fresh connection (a late goodbye of a retired connection counts too)
          if (!endedByUser.current && !endReason.current) rememberUnfinished();
          setConn("disconnected");
          cleanup();
          if (endedByUser.current) { wasLive.current = false; return; }
          // The server ended the call on purpose (nobody spoke for a while). That is not a drop: do not start another one.
          if (endReason.current) {
            wasLive.current = false;
            endedBy(endReason.current === "idle" ? "endedIdle" : "endedLimit");
            endReason.current = "";
            return;
          }
          if (retries.current < MAX_RETRIES) {
            retries.current += 1;
            setRetrying(retries.current);
                        clearTimeout(retryTimer.current);
            retryTimer.current = setTimeout(() => {
              if (navigator.onLine === false) return; // no network: the "online" event reconnects at once, no attempt is wasted
              connectRef.current?.(true);
            }, Math.round(retryDelayMs(retries.current) * RETRY_SCALE));
            return;
          }
          setRetrying(0);
          { const r = resumeRef.current; if (r && r.plan.kind !== "none" && r.plan.text) setDropped((d) => [...d.slice(-2), { id: ++idRef.current, text: r.plan.text.slice(0, 300), kind: "repeat" }]); } // the last words are not lost: they are shown to be said again
          endedBy("endedLost");
        },
        onBotReady: () => {
          clearTimeout(readyWatch.current);
          setPhase("listening");
          // First message: languages, and the room when there is one. A refused room (full, bad code) ends the call.
          client.sendClientRequest("set-languages", settings(true), 10000).then(() => {
            freshRef.current = false;
            retries.current = 0;
            setRetrying(0);
            continueUnfinished(client).catch(() => {});
          }).catch((e) => {
            // The room's creator chose the other engine (this page did not know yet): switch to theirs and join again.
            const mismatch = /engine_mismatch:(standard|direct)/.exec(String(e?.message ?? e?.data?.error ?? e?.data?.message ?? JSON.stringify(e ?? "")));
            if (mismatch && !engineSwitched.current) {
              engineSwitched.current = true; // once: a second refusal is shown as an error instead of looping
              engineRef.current = mismatch[1];
              setEngine(mismatch[1]);
              alertBeep();
              setNotice(tr(uiLang, "engineSwitched", { engine: tr(uiLang, mismatch[1] === "direct" ? "engineDirect" : "engineStandard") }));
              endedByUser.current = true; // a planned restart, not a dropped connection
              setRestarting(true);
              client.disconnect().catch(() => {});
              clearTimeout(retryTimer.current);
              retryTimer.current = setTimeout(() => connectRef.current?.(true), 600);
              return;
            }
            setError(explain(e));
            endedByUser.current = true;
            client.disconnect().catch(() => {});
          });
        },
        onError: (m) => {
          let detail = "";
          try { detail = JSON.stringify(m?.data ?? m).slice(0, 300); } catch { /* not printable */ }
          console.error("Pipecat error:", detail);
          // An error the server calls non-fatal (a service had a moment of trouble and has its own note, see service_problem) must not turn
          // into "Press Start to try again" while the call is working. Fatal ones, and anything unclassified, are shown as before.
          if (m?.data?.fatal === false) {
            if (/credit|exhaust|insufficient|payment required|\b402\b|quota_exceeded/i.test(String(m?.data?.error || ""))) { setNotice(tr(uiLang, "errCredits")); return; }
            if (/stt|recogni|deepgram|realtime/i.test(String(m?.data?.error || ""))) { setNotice(tr(uiLang, "problemListeningSoft")); }
            return;
          }
          setError(explain(m));
        },
        onDeviceError: (e) => setError(explain(e)),
        onServerMessage: (m) => {
          if (!m || typeof m !== "object") return;
          if (m.type === "hb") { lastBeat.current = Date.now(); beatsSeen.current = true; return; } // the server's sign of life (every 3 s)
          if (m.replayed && (m.type === "original" || m.type === "translation")) replayCount.current += 1;
          if (m.type === "service_down") {
            // The speech recogniser stopped for good: the server ends this session, and the page reconnects by itself (a fresh recogniser).
            downCount.current += 1;
            if (downCount.current > 3) {
              // Three restarts in a row and still no recogniser: it is down (key, limit, outage). Stop going round in circles, say so.
              downCount.current = 0;
              setNotice("");
              endedByUser.current = true;
              setRetrying(0);
              setError(tr(uiLang, "problemListeningGiveUp"));
              alertBeep();
              client.disconnect().catch(() => {});
              return;
            }
            setNotice(tr(uiLang, "problemListening")); alertBeep();
            return;
          }
          if (m.type === "service_problem") {
            // A service the translation depends on failed just now. Said once in a while, so a failing service is not a silent wait.
            setNotice(tr(uiLang, m.stage === "voice" ? "problemVoice" : m.backup ? "problemTranslationBackup" : "problemTranslation"));
            alertBeep();
            return;
          }
          if (m.type === "room") {
            setRoomState(m);
            if (m.engine === "standard" && engineRef.current === "direct" && !noticed.current) {
              noticed.current = true;
              setNotice(tr(uiLang, "directUnavailable")); alertBeep();
            }
          } else if (m.type === "multi_off") {
            setMulti(false); try { localStorage.setItem("multiLang", "0"); } catch { /* ignore */ }
            setNotice(tr(uiLang, "multiOff")); alertBeep();
          } else if (m.type === "clone_lost") {
            setClones((p) => saveClones({}));
            setNotice(tr(uiLang, "cloneLost")); alertBeep();
          } else if (m.type === "live_model_changed") {
            if (m.model === "gemini" || m.model === "openai") { chooseLiveProviderRef.current?.(m.model); setNotice(tr(uiLang, "voiceModelChanged")); }
          } else if (m.type === "engine_failed") {
            // Direct voice stopped working (key refused, free limit reached, not available): carry on with Standard,
            // keeping everything said so far on the page.
            const why = ["key", "limit", "model", "region", "network", "silent"].includes(m.reason) ? m.reason : "network";
            setNotice(tr(uiLang, `directFailed_${why}`)); alertBeep();
            engineRef.current = "standard";
            setEngine("standard");
            engineFailed.current = true;
            endedByUser.current = true; // this is a planned restart, not a dropped connection
            setRestarting(true);
            client.disconnect().catch(() => {});
            clearTimeout(retryTimer.current);
            retryTimer.current = setTimeout(() => connectRef.current?.(true), 600);
          } else if (m.type === "pipeline") {
            const info = { ...m };
            delete info.type;
            setPipeline(info);
          } else if (m.type === "switching") {
            setSwitching(true);
            clearTimeout(switchTimer.current);
            switchTimer.current = setTimeout(() => setSwitching(false), 5000); // never stuck
          } else if (m.type === "restart_language") {
            // The new language needs the other speech recogniser: reconnect to the same room with it. Same steps as the engine change above.
            if (!endedByUser.current) {
              setNotice(tr(uiLang, "switchingLang"));
              setTimeout(() => setNotice(""), 10000);
              rememberUnfinished();
              endedByUser.current = true; // a planned restart, not a dropped connection
              setRestarting(true);
              (clientRef.current || client).disconnect().catch(() => {});
              clearTimeout(retryTimer.current);
              retryTimer.current = setTimeout(() => connectRef.current?.(true), 600);
            }
          } else if (m.type === "say_again") {
            setSayAgain(true);
            clearTimeout(sayAgainTimer.current);
            sayAgainTimer.current = setTimeout(() => setSayAgain(false), 10000);
          } else if (m.type === "lang_ready") { setSwitching(false); clearTimeout(switchTimer.current);
          } else if (m.type === "speaker") {
            // One device: the server says which of the two languages it heard in the last sentence. The page only shows it (the direction is the server's).
            const l = langsRef.current;
            if (m.lang === l.source || m.lang === l.target) setHeard({ lang: m.lang, at: Date.now() });
          } else if (m.type === "call_end") endReason.current = m.reason === "idle" ? "idle" : "max";
          else if (m.type === "peer_cut") {
            dispatch({ type: "dropHalf", who: "peer" });
            setDropped((d) => [...d.slice(-2), { id: ++idRef.current, text: "", kind: "peercut" }]);
          } else if (m.type === "peer_link") setPeerLink(m.state === "bad" ? "bad" : "good");
          else if (m.type === "voice") { if (m.state === "started") { voiceStartedAt.current = Date.now(); wordsPending.current = true; setVoiceOn(true); } else if (m.state === "stopped") { voiceStoppedAt.current = Date.now(); setVoiceOn(false); } } // speech to speech: when the server hears the person start or stop
          else if (m.type === "live_translation") {
            const text = typeof m.text === "string" ? m.text.slice(0, 600) : "";
            setLiveTr(text);
            clearTimeout(liveTrTimer.current);
            if (text) liveTrTimer.current = setTimeout(() => setLiveTr(""), 8000); // if the server never clears it, it does not stay for ever
          }
          else if (m.type === "dropped" && (m.reason === "not_in_pair" || (m.reason === "no_translation" && (m.why === "other_language" || m.why === "unsupported_language")))) {
            // One device: the sentence was in neither of the two chosen languages: nothing was translated, and the person is told which two to use.
            setLiveTr("");
            setPhase((p) => (p === "processing" ? "listening" : p));
            setDropped((d) => [...d.slice(-2), { id: ++idRef.current, text: typeof m.text === "string" ? m.text.slice(0, 300) : "", kind: m.why === "unsupported_language" ? "unsupported" : "notinpair" }]);
          }
          else if (m.type === "quiet") {
            // Update IN: the voice stays too soft or too far however much it is lifted: ask the person to speak up or come closer. Nothing was dropped, so no phase change; it goes by itself after a while.
            const qid = ++idRef.current;
            setDropped((d) => [...d.filter((x) => x.kind !== "quiet").slice(-2), { id: qid, text: "", kind: "quiet" }]);
            setTimeout(() => setDropped((d) => d.filter((x) => x.id !== qid)), 9000);
          }
          else if (m.type === "unclear") {
            // Update IE: the listener only guessed (soft or unclear speech): nothing was translated; ask for it again.
            setLiveTr("");
            setPhase((p) => (p === "processing" ? "listening" : p));
            setDropped((d) => [...d.filter((x) => x.kind !== "unclear").slice(-2), { id: ++idRef.current, text: "", kind: "unclear" }]);
          }
          else if (m.type === "dropped" && m.reason === "no_translation") {
            // Something was said and nothing came back: say so, instead of "translating" and then silence.
            setLiveTr("");
            setPhase((p) => (p === "processing" ? "listening" : p));
            setDropped((d) => [...d.slice(-2), { id: ++idRef.current, text: typeof m.text === "string" ? m.text.slice(0, 300) : "", kind: "notranslation" }]);
          }
          else if (m.type === "dropped") { if (m.reason === "cut") dispatch({ type: "dropHalf", who: "me" }); if (typeof m.text === "string" && m.text) setDropped((d) => [...d.slice(-2), { id: ++idRef.current, text: m.text.slice(0, 300), kind: m.reason === "cut" ? "repeat" : "echo" }]); }
          else if (m.type === "missed") {
            // Spoke while it was not my turn: the server does not keep it. Say so (the microphone is closed, so a phrase is safe).
            // At most once every 20 seconds: a second notice about the same stretch is only noise.
            if (Date.now() - missedAt.current < 20000) return;
            missedAt.current = Date.now();
            setWaitAlert(modeRef.current !== "room" ? "play" : floorRef.current === "you_wait" || floorRef.current === "you" ? "you" : floorRef.current === "them_wait" ? "play" : "them");
            clearTimeout(waitAlertTimer.current);
            const kind = modeRef.current !== "room" ? "waitPlay" : floorRef.current === "you_wait" || floorRef.current === "you" ? "waitYou" : floorRef.current === "them_wait" ? "waitPlay" : "waitThem";
            waitAlertTimer.current = setTimeout(() => setWaitAlert(null), readMs(tr(uiLang, kind, { name: "" }), uiLang));
            alertBeep();
          }
          else if (m.type === "saved") { setSaved(m.state === "saving" || m.state === "full" ? m.state : ""); if (Number(m.max) > 0) setSavedMax(Number(m.max)); setSavedSecs(Number(m.secs) > 0 ? Number(m.secs) : 0); }
          else if (m.type === "caption") {
            setCaption(m.text);
            clearTimeout(captionTimer.current);
            captionTimer.current = setTimeout(() => setCaption(""), 4000);
          } else if (m.type === "floor") setFloor(["you", "them", "you_wait", "them_wait"].includes(m.state) ? m.state : "free");
          else if (m.type === "interim") setInterim(m.text);
          else if ((m.type === "original" || m.type === "translation") && Number.isInteger(m.n) && m.n <= lastN.current) {
            /* already shown: a catch-up after a reconnect repeats some lines */
          } else if (m.type === "original") {
            downCount.current = 0; // something was recognised: the recogniser works
            if (Number.isInteger(m.n)) lastN.current = m.n;
            if (m.who === "me") setInterim("");
            else setCaption("");
            dispatch({ type: "original", who: m.who, id: ++idRef.current, text: m.text, lang: m.lang, engine: engineRef.current });
          } else if (m.type === "translation") {
            if (Number.isInteger(m.n)) lastN.current = m.n;
            dispatch({ type: "translation", who: m.who, text: m.text, lang: m.lang, voice: m.voice });
            // With two devices my own translation is played to the other person, so nothing is heard here.
            if (m.who === "me" && modeRef.current === "room") setPhase((p) => (p === "processing" ? "listening" : p));
          } else if (m.type === "cut") { if (m.who === "me" && Number.isInteger(m.likely) && Number.isInteger(m.maybe)) setCuts({ likely: m.likely, maybe: m.maybe }); }
          else if (m.type === "latency") setLatQ((q) => [...q.slice(-6), { type: "latency", who: m.who, secs: m.secs, basis: m.basis, parts: m.parts, vendors: m.vendors, server: m.server, at: Date.now() }]); // see the effect below: Live voice sends it before the sentence's line exists
          else if (m.type === "metrics") {
            setSvc((cur) => {
              const next = { ...cur };
              for (const it of m.items || []) {
                const k = `${it.service}|${it.kind}`;
                const o = next[k] || { service: it.service, model: it.model, kind: it.kind, n: 0, sum: 0, max: 0, last: null };
                next[k] = { ...o, model: it.model || o.model, n: o.n + 1, sum: o.sum + it.secs, max: Math.max(o.max, it.secs), last: it.secs };
              }
              return next;
            });
          }
        },
        onTrackStarted: (track, participant) => {
          if (track.kind === "audio" && !participant?.local && audioRef.current) {
            audioRef.current.srcObject = new MediaStream([track]);
            playVoice();
          }
        },
        onUserStartedSpeaking: () => { voiceStartedAt.current = Date.now(); wordsPending.current = true; setVoiceOn(true); setPhase("listening"); },
        onUserStoppedSpeaking: () => {
          voiceStoppedAt.current = Date.now();
          setVoiceOn(false);
          setPhase("processing");
          // If no translated voice ever comes (a failed translation, nothing to hear), do not stay on "Processing".
          clearTimeout(waitTimer.current);
          waitTimer.current = setTimeout(() => setPhase((p) => (p === "processing" ? "listening" : p)), 9000);
        },
        onBotStartedSpeaking: () => {
          clearTimeout(waitTimer.current);
          setPhase("speaking");
          playVoice();
        },
        onBotStoppedSpeaking: () => setPhase("listening"),
      },
    });
    clientRef.current = client;

    try {
      // update HC: the microphone part comes from daily.co. When that download hangs (a blocked or very slow network), this step used to wait without any
      // limit and the page stayed on "Connecting…" for ever. Now it ends after 20 s with the plain message that says what to try.
      await Promise.race([client.initDevices(), new Promise((_, no) => setTimeout(() => no(new Error("failed to load call object bundle (timed out)")), 20000))]);
      if (cancelledRef.current) throw new Error("cancelled");
      if (micIdRef.current) { try { await client.updateMic(micIdRef.current); } catch { /* the saved microphone is gone: the default stays */ } }
      // A connection attempt must end: with no answer from the server it would otherwise wait for ever, with the page on "connecting".
      const attemptEnds = new Promise((_, no) => setTimeout(() => no(new Error("connection timed out")), CONNECT_MAX_MS));
      await Promise.race([attemptEnds, client.startBotAndConnect({
        endpoint: `${BOT_URL}/start`,
        requestData: {
          createDailyRoom: false,
          enableDefaultIceServers: true,
          transport: "webrtc",
          // Pipecat hands the bot only what is inside `body`. Fields placed next to it never reach the bot.
          body: {
            source: langsRef.current.source,
            mode: modeRef.current === "room" ? "room" : "solo", // update GQ: one device = one direction (my language to theirs); the other person joins from their own phone // one device: "pair" = two languages, the server decides the direction of each sentence
            engine: engineRef.current === "direct" ? "direct" : "standard",
            multi: multiRef.current,
            zone: zoneRef.current,
            live_provider: liveProviderRef.current,
            terms: termsList(),
            ...cloneBody(clonesRef.current), // "My voice": the voices this person enrolled and switched on
            ...voiceBody(voicePrefsRef.current), // only voices the person chose; the server uses its own defaults for the rest
            target: modeRef.current === "room" ? roomTarget(langsRef.current.source) : langsRef.current.target,
          },
        },
      })]);
      setMicOn(true);
      // Two devices: a person who had muted themselves stays muted after a reconnect (the microphone is never opened behind their back).
      if (modeRef.current === "room" && isRetry === true && resumeRef.current && resumeRef.current.mic === false) { try { clientRef.current?.enableMic(false); } catch { /* not connected */ } setMicOn(false); }
      if (modeRef.current !== "room") {
        // One device: the microphone listens from the start. Only a person who had muted it stays muted after a reconnect.
        const stayMuted = isRetry === true && mutedAtDrop.current;
        mutedAtDrop.current = false;
        if (stayMuted) { try { clientRef.current?.enableMic(false); } catch { /* not connected */ } setMicOn(false); setRec(null); }
        else { try { clientRef.current?.enableMic(true); } catch { /* not connected */ } setMicOn(true); recStart.current = Date.now(); setRec(0); }
      }
      callStart.current = Date.now();
    } catch (e) {
      console.error("Connect failed:", e);
      if (readyGaveUp.current) { readyGaveUp.current = false; setError(tr(uiLang, "serverDown")); setConn("disconnected"); setRetrying(0); cleanup(); return; } // the translator never started (see readyWatch)
      // An automatic attempt that fails only because the network or the server is not back yet (a restart, a weak spot) is not the
      // end: try again, up to MAX_RETRIES, the same as after a dropped line. Anything else (room gone, microphone, a real refusal) stops here.
      const why = explain(e);
      if (isRetry === true && !endedByUser.current && retries.current < MAX_RETRIES && (why === tr(uiLang, "errNetwork") || why === tr(uiLang, "errBusy") || why === tr(uiLang, "errLibrary"))) {
        client.retired = true;
        forcing.current = true; // closing this half-open client on purpose: its disconnect must not start a second retry
        await closeFast(client);
        forcing.current = false;
        setConn("disconnected");
        cleanup();
        retries.current += 1;
        setRetrying(retries.current);
        clearTimeout(retryTimer.current);
        retryTimer.current = setTimeout(() => {
          if (navigator.onLine === false) return; // no network: the "online" event reconnects at once
          connectRef.current?.(true);
        }, Math.round(retryDelayMs(retries.current) * RETRY_SCALE));
        return;
      }
      endedByUser.current = true; // show the real reason, not "connection lost"
      await closeFast(client);
      setConn("disconnected");
      setRetrying(0);
      cleanup();
      if (!cancelledRef.current) setError(explain(e)); // a person who pressed Cancel wants no error message
    }
  }, [cleanup, playVoice]);
  connectRef.current = connect;
  if (import.meta.env.DEV) window.__client = () => clientRef.current; // development only (removed from the production build): lets the browser tests talk to the server

  // Gets back into the call after the connection died. Used when the internet comes back (the browser says "online"), when the server's signs of
  // life stop arriving while the browser still thinks the call is open (the internet went and came back, or the phone changed network), and when
  // a tab that was asleep wakes up to a dead connection. `why`: "online" | "stalled".
  const recover = useCallback(async (why) => {
    if (recovering.current || endedByUser.current || !wasLive.current) return;
    if (connRef.current === "connecting") return; // an attempt is running (it has its own time limit)
    recovering.current = true;
    try {
      clearTimeout(retryTimer.current);
      const old = clientRef.current;
      rememberUnfinished();
      if (why === "stalled") { setNotice(tr(uiLang, "stalled")); alertBeep(); }
      if (old) {
        old.retired = true; // its disconnect event may arrive late, after a new connection exists: it must not start another retry
        forcing.current = true;
        await closeFast(old); // a dead connection never answers the goodbye: do not wait for it
        await sleep(150);
        forcing.current = false;
        setConn("disconnected"); // the page no longer pretends to be in a call: the reconnect note shows, and what was open is closed
        cleanup();
      }
      retries.current = 0;
      setRetrying(1);
      // Nothing to try while the browser says there is no network: the "online" event comes back here.
      if (navigator.onLine === false) return;
      // The free server may have gone to sleep meanwhile: wait until it answers (up to 90 s) instead of failing fast.
      const began = Date.now();
      while (Date.now() - began < 90000 && !endedByUser.current && navigator.onLine !== false) {
        try { const r = await fetch(`${BOT_URL}/health`, { cache: "no-store", signal: AbortSignal.timeout(4000) }); if (r.ok) break; } catch { /* still waking, or no internet yet */ }
        await sleep(2000);
      }
      if (!endedByUser.current && navigator.onLine !== false) connectRef.current?.(true);
    } finally {
      recovering.current = false;
    }
  }, [cleanup]); // eslint-disable-line react-hooks/exhaustive-deps -- rememberUnfinished only reads refs
  useEffect(() => {
    const down = () => setOffline(true);
    const up = () => { setOffline(false); recover("online"); };
    window.addEventListener("offline", down);
    window.addEventListener("online", up);
    return () => { window.removeEventListener("offline", down); window.removeEventListener("online", up); };
  }, [recover]);
  // The server sends a sign of life every 3 s. When four in a row are missing while the browser still calls the connection open, it is dead
  // (or carries nothing): reconnect now, instead of leaving the person talking into a call that translates nothing.
  useEffect(() => {
    if (!live) return undefined;
    const wake = () => { if (document.visibilityState === "visible") lastBeat.current = Date.now(); }; // a tab that slept: a fresh 12 s for the beats to come
    document.addEventListener("visibilitychange", wake);
    const id = setInterval(() => {
      const state = linkState({ now: Date.now(), lastBeat: lastBeat.current, beatsSeen: beatsSeen.current, hidden: document.hidden });
      if (state === "stalled") recover("stalled");
    }, 2000);
    return () => { clearInterval(id); document.removeEventListener("visibilitychange", wake); };
  }, [live, recover]);

  const disconnect = useCallback(async () => {
    endedByUser.current = true;
    resumeRef.current = null;
    clearTimeout(retryTimer.current);
    retries.current = 0;
    setRetrying(0);
    setRestarting(false);
    // Tell the server this is on purpose, so the other person is told "left" and not "connection lost".
    try { clientRef.current?.sendClientMessage("bye", {}); await new Promise((ok) => setTimeout(ok, 250)); } catch { /* ignore */ }
    if (clientRef.current) await closeFast(clientRef.current);
    setConn("disconnected");
    cleanup();
    // A host who ends the conversation must not reuse the old code next time: the next start makes a new one.
    if (!linkCode.current && modeRef.current === "room") {
      roomRef.current = "";
      setRoom("");
    }
  }, [cleanup]);

  // The person ends or leaves: remember what the "Call ended" card needs, then hang up.
  const endCall = async () => {
    const secs = callStart.current ? Math.round((Date.now() - callStart.current) / 1000) : 0;
    const info = { secs, code: modeRef.current === "room" ? roomRef.current : "", mode: modeRef.current, who: modeRef.current === "room" ? peerName : "", partner: !!roomState?.partner };
    await disconnect();
    callStart.current = 0;
    if (modeRef.current === "room") setEnded(info); // one device is not a call: after Stop the page is simply ready again
  };

  // One device: the microphone is open from the start and listens by itself. The only control is Mute. `rec` is 0 while the microphone is
  // listening and null while it is muted. Nobody taps who speaks: the server works out the language of each sentence (and so the direction).
  const clearRecTimers = () => { recTimers.current.forEach(clearTimeout); recTimers.current = []; };
  const recStart = useRef(0);
  const voiceStartedAt = useRef(0), voiceStoppedAt = useRef(0); // when the server last heard the person start / stop making sound
  const openMic = () => {
    clearRecTimers();
    try { clientRef.current?.enableMic(true); } catch { /* not connected */ }
    setMicOn(true);
    recStart.current = Date.now();
    setRec(0);
  };
  // Mute. If the person was in the middle of a sentence, that sentence is still sent (a moment later, so the last words arrive), then the microphone closes.
  const muteMic = (nothingToSend = false) => {
    const midSentence = nothingToSend !== true && phaseRef.current === "listening" && (wordsPending.current || !!interimRef.current || voiceStartedAt.current > voiceStoppedAt.current);
    setRec(null);
    clearRecTimers();
    const close = () => { try { clientRef.current?.enableMic(false); } catch { /* not connected */ } setMicOn(false); };
    if (midSentence) {
      recTimers.current.push(setTimeout(() => { try { clientRef.current?.sendClientMessage("end-turn", {}); } catch { /* not connected */ } }, END_TURN_PAGE_MS));
      recTimers.current.push(setTimeout(close, END_TURN_PAGE_MS + 400));
    } else close();
  };
  const toggleSoloMic = () => { if (!live || inRoom) return; if (rec === null) openMic(); else muteMic(); };
  afterBack.current = () => openMic(); // a microphone that was open when the connection dropped is open again: nothing to tap
  // One device, automatic: words recognised mean something is waiting to be sent; once the translation starts, nothing is waiting. After every
  // translation the clock for the 5 minute limit starts again (the limit is for a microphone left open for ever, not for a long conversation).
  useEffect(() => { if (interim) wordsPending.current = true; }, [interim]);
  useEffect(() => {
    if (phase !== "listening") wordsPending.current = false;
    else if (!inRoom) recStart.current = Date.now();
  }, [phase, inRoom]);
  // One device: a microphone nobody muted. It listens for ever, so one limit keeps a forgotten phone from sending sound to the listening service
  // (paid by the hour) all night: if nobody spoke and nothing was translated for REC_IDLE seconds, it mutes itself and says so. 4 minutes is my own
  // choice (the server's own idle limit is 5 minutes). A television or people talking in the room count as speaking, so there is no maximum.
  // `?recidle=` (seconds) changes it for testing.
  const lastActive = useRef(0);
  useEffect(() => {
    if (rec === null || inRoom) return undefined;
    const q = new URLSearchParams(window.location.search);
    const idleMs = (Number(q.get("recidle")) || 240) * 1000;
    lastActive.current = Date.now();
    let seenInterim = interimRef.current;
    const id = setInterval(() => {
      const now = Date.now();
      if (phaseRef.current !== "listening") lastActive.current = now; // a translation is being made or played: that is activity
      if (interimRef.current !== seenInterim) { seenInterim = interimRef.current; lastActive.current = now; } // words are still being recognised
      if (voiceStartedAt.current > voiceStoppedAt.current) lastActive.current = now; // the person is speaking right now
      else lastActive.current = Math.max(lastActive.current, Math.min(voiceStoppedAt.current, now));
      if (now - lastActive.current >= idleMs) { muteMic(true); setNotice(tr(uiLang, "micIdleOff")); }
    }, 1000);
    return () => clearInterval(id);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rec, inRoom]);
  // One device: the microphone is open only while it is listening (not muted), also after a reconnect. Not while a mute is still sending the last words.
  useEffect(() => {
    if (!live || inRoom || rec !== null || recTimers.current.length) return;
    if (micOn) { try { clientRef.current?.enableMic(false); } catch { /* not connected */ } setMicOn(false); }
  }, [live, inRoom, rec, micOn]);
  useEffect(() => { if (!live) { setRec(null); clearRecTimers(); } }, [live]); // eslint-disable-line react-hooks/exhaustive-deps

  // How long this line has been waiting for its translation.
  const waitedFor = (x) => now - x.at;
  const chatText = () =>
    log.map((x) => {
      const who = inRoom ? (x.who === "me" ? (myName.trim() || "Me") : (peerName || "Other")) + " (" + nameOf(x.from) + ")" : nameOf(x.from);
      return `${who}: ${x.original}\n${nameOf(x.to)}: ${x.translated}`;
    }).join("\n\n");

  const micOnRef = useRef(true);
  micOnRef.current = micOn;
  // Two devices, alone in the room: the page keeps the microphone OFF so nothing is heard, written down or counted against the free
  // quotas while nobody is there to hear a translation. It switches it on by itself when the other person arrives (only if the page,
  // not the person, had switched it off: `aloneMuted`). The person can still choose to speak anyway (`aloneOk`).
  const [aloneOk, setAloneOk] = useState(false);
  const aloneMuted = useRef(false);
  useEffect(() => {
    if (!inRoom || !live) { aloneMuted.current = false; setAloneOk(false); return; }
    if (roomState?.partner) {
      setAloneOk(false);
      if (aloneMuted.current) {
        aloneMuted.current = false;
        try { clientRef.current?.enableMic(true); } catch { /* not connected */ }
        setMicOn(true);
      }
      return;
    }
    if (aloneOk) return;
    if (micOnRef.current) {
      aloneMuted.current = true;
      try { clientRef.current?.enableMic(false); } catch { /* not connected */ }
      setMicOn(false);
    }
  }, [inRoom, live, roomState?.partner, aloneOk]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggleMic = () => {
    const next = !micOn;
    if (next) { aloneMuted.current = false; if (aloneNow) setAloneOk(true); } // the person chose to speak although nobody is here
    clientRef.current?.enableMic(next);
    setMicOn(next);
  };

  // Push to talk, like Zoom: while the microphone is muted, holding the mic button (or the Space bar on a computer) opens it for as
  // long as it is held. Letting go sends what was said to be translated right away and mutes again. A normal tap still
  // mutes or unmutes. So someone who prefers to control the microphone by hand has a way, without a second mode to choose.
  const ptt = useRef({ on: false, timer: null, muteTimer: null, swallow: false });
  const pttStart = (delay) => {
    const r = ptt.current;
    if (!live || modeRef.current !== "room") return; // one device is manual: cards start and stop it
    if (r.muteTimer) { clearTimeout(r.muteTimer); r.muteTimer = null; r.on = true; setHolding(true); return; } // pressed again at once
    if (micOnRef.current || r.on || r.timer) return;
    r.timer = setTimeout(() => {
      r.timer = null;
      r.on = true;
      try { clientRef.current?.enableMic(true); } catch { /* not connected */ }
      setMicOn(true);
      setHolding(true);
    }, delay);
  };
  const pttEnd = () => {
    const r = ptt.current;
    if (r.timer) { clearTimeout(r.timer); r.timer = null; return; } // a short press: the click toggles as usual
    if (!r.on) return;
    r.on = false;
    r.swallow = true; // the click that follows letting go must not toggle the microphone again
    setTimeout(() => { r.swallow = false; }, 300);
    setHolding(false);
    try { clientRef.current?.sendClientMessage("end-turn", {}); } catch { /* not connected */ }
    r.muteTimer = setTimeout(() => { // a moment later, so the last words are not cut off
      r.muteTimer = null;
      try { clientRef.current?.enableMic(false); } catch { /* not connected */ }
      setMicOn(false);
    }, 500);
  };
  useEffect(() => {
    if (live) return undefined;
    const r = ptt.current;
    clearTimeout(r.timer); clearTimeout(r.muteTimer);
    r.on = false; r.timer = r.muteTimer = null;
    setHolding(false);
    return undefined;
  }, [live]);
  useEffect(() => {
    // Space is push-to-talk everywhere except where it already means something else (typing, other buttons). On the mic button itself it is
    // push-to-talk too, so it does not depend on where the focus happens to be.
    const typing = (el) => el && (/^(INPUT|SELECT|TEXTAREA|SUMMARY)$/.test(el.tagName) || (el.tagName === "BUTTON" && !el.classList.contains("cb-mic") && !el.classList.contains("mic") && !el.classList.contains("automic")));
    // One device: Space is Mute / Unmute (there is no push to talk: the microphone is already open). Two devices: push to talk as before.
    const down = (e) => { if (e.code === "Space" && !e.repeat && !typing(e.target)) { e.preventDefault(); if (modeRef.current !== "room") toggleSoloMic(); else pttStart(0); } };
    const up = (e) => { if (e.code === "Space" && !typing(e.target)) { e.preventDefault(); if (modeRef.current === "room") pttEnd(); } };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => { window.removeEventListener("keydown", down); window.removeEventListener("keyup", up); };
  });
  // Connection strength, like the bars in a meeting app. Every 4 seconds the page asks the server's health address and times the answer.
  // That measures the same internet path the voice uses (to the same server), though not the voice stream itself; the voice
  // path's own numbers come from readLink above. It looks at the last 8 answers: how many came back, and how long they took.
  // One or two devices, and not while the page is in the background.
  useEffect(() => {
    if (!live) { setQuality("good"); setWeakWarn(false); return undefined; }
    const demoQ = new URLSearchParams(window.location.search).get("signal");
    if (demoQ) { setQuality(demoQ); if (demoQ === "weak" || demoQ === "offline") setWeakWarn(true); return undefined; }
    const samples = []; // milliseconds, or null when there was no answer
    let bad = 0, warned = false, stopped = false;
    const judge = () => {
      const ok = samples.filter((x) => x !== null).sort((x, y) => x - y);
      const lost = samples.length - ok.length;
      const median = ok.length ? ok[Math.floor(ok.length / 2)] : Infinity;
      const lastThree = samples.slice(-3);
      if (!navigator.onLine || (lastThree.length === 3 && lastThree.every((x) => x === null))) return "offline";
      if (lost >= 3 || median > 800) return "weak";
      if (lost >= 1 || median > 350) return "fair";
      return "good";
    };
    const tick = async () => {
      if (stopped || document.hidden) return;
      const ctl = new AbortController();
      const timer = setTimeout(() => ctl.abort(), 3000);
      const t0 = performance.now();
      let ms = null;
      try { const r = await fetch(`${BOT_URL}/health`, { cache: "no-store", signal: ctl.signal }); if (r.ok) ms = performance.now() - t0; } catch { /* no answer */ }
      clearTimeout(timer);
      if (stopped) return;
      if (!new URLSearchParams(window.location.search).get("demo")) readLink(clientRef.current).then((l) => { if (!stopped) setLink(l); }); // a demo page has no real connection
      samples.push(ms);
      if (samples.length > 8) samples.shift();
      { const okMs = samples.filter((x) => x !== null).sort((x, y) => x - y); setPing({ last: ms, median: okMs.length ? okMs[Math.floor(okMs.length / 2)] : null }); }
      const q = judge();
      setQuality(q);
      if (q === "weak" || q === "offline") {
        bad += 1;
        if (bad >= 2 && !warned) { warned = true; setWeakWarn(true); alertBeep(); } // after about 8 seconds, once per bad spell
      } else {
        bad = 0;
        if (q === "good") { warned = false; setWeakWarn(false); }
      }
    };
    tick();
    const id = setInterval(tick, 4000);
    return () => { stopped = true; clearInterval(id); };
  }, [live]);

  // The microphone itself stopping (headphones or Bluetooth unplugged, another app or a phone call took it) is not the same as muting.
  useEffect(() => {
    if (!live) { setMicLost(false); return undefined; }
    let tr;
    try { tr = clientRef.current?.tracks?.()?.local?.audio; } catch { tr = null; }
    if (!tr || typeof tr.addEventListener !== "function") return undefined;
    const lost = () => { setMicLost(true); alertBeep(); };
    const back = () => setMicLost(false);
    tr.addEventListener("ended", lost);
    tr.addEventListener("mute", lost);
    tr.addEventListener("unmute", back);
    return () => { tr.removeEventListener("ended", lost); tr.removeEventListener("mute", lost); tr.removeEventListener("unmute", back); };
  }, [live, micOn]);
  // Zoom's "you seem to be speaking, but you are muted". Only while muted, only when nobody else has the floor, and only on this
  // device: the sound is measured here and never sent anywhere. It uses its own short microphone stream (echo cancelled), because
  // the call's own stream is switched off while muted. iPhones and iPads are left out: a second stream can interrupt the call there.
  const mutedHintAt = useRef(0);
  const voicePlaying = !inRoom && phase === "speaking"; // one device: the translated voice is coming out of this speaker
  const [rearm, setRearm] = useState(0); // the detector stops after it fires; this starts it again once the pause is over
  useEffect(() => {
    const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    let callTrack = null;
    try { callTrack = clientRef.current?.tracks?.()?.local?.audio || null; } catch { callTrack = null; }
    const copyOk = ios && !!callTrack && callTrack.readyState === "live" && typeof callTrack.clone === "function"; // iPhone: a 2nd microphone stream can cut the call, so listen through a copy
    const solo = modeRef.current !== "room";
    // One device: the mic is meant to be off between taps, so "speaking without a mic on" is the same slip as being muted in a call.
    // While the translated voice plays out of this same speaker it would hear itself, so it rests then.
    if (!live || micOn || holding || (ios && !copyOk) || Date.now() < mutedHintAt.current) return undefined;
    if (solo ? (rec !== null || voicePlaying) : (floor !== "free" && floor !== "you")) return undefined;
    let stopped = false, stream = null, ctx = null, timer = null;
    (async () => {
      try {
        if (copyOk) { const cp = callTrack.clone(); cp.enabled = true; stream = new MediaStream([cp]); }
        else stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }); // auto-gain: phone microphones are quiet
        if (stopped) { stream.getTracks().forEach((tk) => tk.stop()); return; }
        ctx = new (window.AudioContext || window.webkitAudioContext)();
        try { await ctx.resume(); } catch { /* starts on the next tap */ }
        const an = ctx.createAnalyser();
        an.fftSize = 1024;
        ctx.createMediaStreamSource(stream).connect(an);
        const buf = new Float32Array(an.fftSize);
        let noise = 0.01, loud = 0, ticks = 0, sumNoise = 0; // `loud` builds up while there is sound and drains slowly in the gaps between words
        timer = setInterval(() => {
          an.getFloatTimeDomainData(buf);
          let sum = 0;
          for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
          const rms = Math.sqrt(sum / buf.length);
          if (ticks < 4) { ticks++; sumNoise += rms; if (ticks === 4) noise = Math.min(0.02, Math.max(0.003, sumNoise / 4)); return; } // the room's own quiet level, first 0.2 s
          const limit = Math.max(0.012, noise * 3.5); // phones are quieter than laptops, so no fixed high limit
          if (rms < limit) noise = noise * 0.95 + rms * 0.05; // learns the room's quiet level
          loud = rms > limit ? loud + 100 : Math.max(0, loud - 30);
          if (loud >= 300) { // speech (words with small gaps), not a cough or a door
            mutedHintAt.current = Date.now() + 12000; // not again for 12 seconds
            setMutedSpeech(true);
            setTimeout(() => setRearm((n) => n + 1), 12500);
            clearInterval(timer);
          }
        }, 50);
      } catch { /* no second microphone stream: the muted status still tells the person */ }
    })();
    return () => {
      stopped = true;
      clearInterval(timer);
      try { stream?.getTracks().forEach((tk) => tk.stop()); } catch { /* already stopped */ }
      try { ctx?.close(); } catch { /* already closed */ }
    };
  }, [live, micOn, holding, floor, rearm, rec, voicePlaying]);
  useEffect(() => {
    const solo = modeRef.current !== "room";
    if (!live || holding || (solo ? (rec !== null || voicePlaying) : (floor !== "free" && floor !== "you"))) setMutedSpeech(false);
  }, [live, holding, floor, rec, voicePlaying]);
  useEffect(() => {
    if (!mutedSpeech) return undefined;
    const id = setTimeout(() => setMutedSpeech(false), readMs(t("mutedSpeak"), uiLang));
    return () => clearTimeout(id);
  }, [mutedSpeech]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (micOn) setMutedSpeech(false); }, [micOn]);
  // One beep with each alert that appears on screen.
  useEffect(() => { if (offline && live) alertBeep(); }, [offline]); // eslint-disable-line react-hooks/exhaustive-deps -- the network went while a call was running
  useEffect(() => { if (error) alertBeep(); }, [error]); // call ended, connection lost, microphone refused, bad code...
  useEffect(() => { if (mutedSpeech) alertBeep(); }, [mutedSpeech]); // "you are muted" while speaking
  const lastDrop = dropped[dropped.length - 1];
  useEffect(() => { if (lastDrop && lastDrop.kind !== "echo") alertBeep(); }, [lastDrop?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  // ...a sentence that was cut off and has to be said again (echo notes are only information: no beep)
  useEffect(() => { if (peerLink === "bad") alertBeep(); }, [peerLink]); // the other person's connection is weak
  const wasRetrying = useRef(0);
  useEffect(() => {
    if (retrying === 1) alertBeep(); // my connection dropped, trying again
    else if (retrying === 0 && wasRetrying.current > 0 && live && !error) alertBeep(); // and it is back
    wasRetrying.current = retrying;
  }, [retrying]); // eslint-disable-line react-hooks/exhaustive-deps
  // First call on this device: say once that nothing needs pressing.
  const dismissHint = () => { setHintSeen(true); try { localStorage.setItem("hintSeen", "1"); } catch { /* private mode */ } };
  useEffect(() => {
    if (!live || hintSeen) return undefined;
    const id = setTimeout(dismissHint, 20000);
    return () => clearTimeout(id);
  }, [live, hintSeen]);
  // A voice was picked: remember it, and tell the server so the NEXT sentence uses it (a call in progress is never interrupted).
  const [voiceApply, setVoiceApply] = useState("");
  // The name of the voice that is (or will be) speaking, for the Voice chip.
  const voiceNow = (() => {
    try {
      if (!voiceCat) return "";
      const direct = (live ? directOn : engine === "direct");
      if (direct) {
        if (liveModel === "openai") return "OpenAI";
        const id = voicePrefs.live || voiceCat.defaults.live;
        return voiceCat.live.find((v) => v.id === id)?.label || "";
      }
      if (clones.any && clones.any.use !== false && clones.any.voice_id) return t("clTitle"); // update GI: own voice on = say so (Standard only)
      const lang = (mode === "room" ? source : target) || target; // update GY: two devices speak to me in MY language, like the picker (it used the one-device target and showed a stale voice)
      const id = voicePrefs.standard?.[lang] || voiceCat.defaults.standard?.[lang];
      return voiceCat.standard?.[lang]?.find((v) => v.id === id)?.label || "";
    } catch { return ""; }
  })();
  // Mid-call: use the other speech model (Gemini / OpenAI) from the next sentence.
  const switchLiveModel = async (model) => {
    setMenu(null);
    if (model === liveModel) return;
    if (!live) { chooseLiveProvider(model); return; }
    if (!modelTakes(model)) { setNotice(noPairText(model)); return; }
    try {
      await clientRef.current?.sendClientRequest("set-live-model", { model }, 6000);
      chooseLiveProvider(model);
      setNotice(t("modelSwitched"));
    } catch { setNotice(t("modelFailed")); }
  };
  const pickVoice = async (eng, lang, voice) => {
    setVoicePrefs((p) => {
      const n = eng === "live" ? { ...p, live: voice } : { ...p, standard: { ...p.standard, [lang]: voice } };
      return saveVoicePrefs(n);
    });
    setVoiceApply("");
    if (!live) return; // before a call the choice travels in the start request
    try {
      const res = await clientRef.current?.sendClientRequest("set-voice", eng === "live" ? { engine: "live", voice } : { engine: "standard", lang, voice }, 6000);
      const applies = res && (res.applies ?? res.data?.applies);
      setVoiceApply(t(applies === "next_connection" ? "voiceAppliesLive" : "voiceAppliesNext"));
    } catch { setVoiceApply(t("voiceNextCall")); } // not connected, or the server could not change it now: used from the next call
  };
  // update HM: the English accent is the accent of the chosen English voice (so the voice window and this list always agree); picking an accent picks that accent's voice.
  const enVoiceNow = voicePrefs.standard?.en || voiceCat?.defaults?.standard?.en;
  const enAccent = accentOfVoice(enVoiceNow);
  const pickAccent = (id) => { const v = voiceForAccent(id, enVoiceNow); if (v) pickVoice("standard", "en", v); };
  // "My voice": remember it on this device, and (mid-call) tell the server so the NEXT sentence of that speaker uses it.
  const tellClone = async (lang, voiceId) => {
    if (!live) return;
    try {
      const res = await clientRef.current?.sendClientRequest("set-voice", { engine: "standard", clone: { lang: lang === "any" ? "all" : lang, voice_id: voiceId } }, 6000); // update GB: the one voice is used for every language
      const applies = res && (res.applies ?? res.data?.applies);
      setVoiceApply(t(applies === "next_connection" ? "voiceAppliesLive" : "voiceAppliesNext"));
    } catch { setVoiceApply(t("voiceNextCall")); }
  };
  const cloneSaved = (lang, c) => { setClones((p) => saveClones({ ...p, [lang]: c })); tellClone(lang, c.voice_id); };
  const cloneUse = (lang, on) => {
    setClones((p) => (p[lang] ? saveClones({ ...p, [lang]: { ...p[lang], use: on } }) : p));
    const c = clonesRef.current[lang]; if (c) tellClone(lang, on ? c.voice_id : null);
  };
  const cloneDelete = (lang) => { setClones((p) => { const n = { ...p }; delete n[lang]; return saveClones(n); }); tellClone(lang, null); };
  // update GR: "Any language" can also be switched during a call: the call reconnects once (same steps as a planned restart) so the listener is rebuilt
  const toggleMultiInCall = async () => {
    const v = !multiRef.current;
    multiRef.current = v; setMulti(v);
    try { localStorage.setItem("multiLang", v ? "1" : "0"); } catch { /* ignore */ }
    if (!clientRef.current || endedByUser.current) return;
    // update HO: the switch happens inside the running call (the server hands the microphone to the other listener). Nothing disconnects.
    try {
      await clientRef.current.sendClientRequest("set-multi", { on: v }, 6000);
      return;
    } catch { /* this server cannot switch inside a call: the call reconnects once, the old way (below) */ }
    if (!clientRef.current || endedByUser.current) return;
    setNotice(tr(uiLang, "switchingLang")); setTimeout(() => setNotice(""), 10000);
    rememberUnfinished();
    endedByUser.current = true; setRestarting(true);
    clientRef.current.disconnect().catch(() => {});
    clearTimeout(retryTimer.current);
    retryTimer.current = setTimeout(() => connectRef.current?.(true), 600);
  };
  const onVoiceCatalog = (cat) => {
    setVoiceCat(cat);
    if (cat && cat.cloning && cat.cloning.ttl) setClones((p) => { const n = loadClones(cat.cloning.ttl); return Object.keys(n).length === Object.keys(p).length ? p : saveClones(n); }); // expired on the server: forget
    const { prefs, changed } = pruneVoicePrefs(voicePrefsRef.current, cat); // a saved voice the server no longer has is forgotten
    if (changed) setVoicePrefs(saveVoicePrefs(prefs));
  };
  const voiceLine = `${voicesLine(voicePrefs, voiceCat)}\n${clonesLine(clones)}`;
  const openSettings = () => {
    const el = document.getElementById("settings-panel");
    if (!el) return;
    el.open = !el.open;
    if (el.open) el.scrollIntoView({ block: "center", behavior: "smooth" });
  };
  useEffect(() => {
    if (!live) setConfirmLeave(false);
    if (!confirmLeave) return undefined;
    const onKey = (e) => { if (e.key === "Escape") setConfirmLeave(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [confirmLeave, live]);
  const toggleHeadphones = () => {
    const v = !headphonesRef.current;
    headphonesRef.current = v;
    setHeadphones(v);
    send(); // tells the server at once (the next sentence)
  };
  const headphonesAuto = () => {
    setHpPref(null);
    try { localStorage.removeItem("headphones2"); } catch { /* private mode */ }
    headphonesRef.current = hpDetected;
    send();
  };
  useEffect(() => { if (conn === "connected") send(); }, [headphones]); // detected or chosen: the server follows at once
  const micClick = () => { if (ptt.current.swallow) return; toggleMic(); };

  // Language changes during a conversation apply from the next sentence.
  const send = () => {
    if (conn === "connected") {
      clientRef.current?.sendClientRequest("set-languages", settings(false), 10000).catch((e) => {
        // This language needs the other speech recogniser (Telugu <-> English/Hindi in a two-device call), which is chosen when the connection starts:
        // the page reconnects to the same room by itself with the new language. The person only sees a short "Switching language" note.
        if (/restart_needed/i.test(String(e?.message ?? e?.data?.error ?? e?.data?.message ?? JSON.stringify(e ?? ""))) && !endedByUser.current) { setNotice(tr(uiLang, "switchingLang")); recover("language"); setTimeout(() => setNotice(""), 8000); return; }
        setError(explain(e));
      });
    }
  };
  // The list of names changed (typed, or the other person joined with a name): the server gets it a moment later, once typing has paused.
  // Chrome ignores a change of these filters on a microphone that is already open, so the microphone is asked again through Daily (the library that opens it), with the filter set.
  const [micFilterSeen, setMicFilterSeen] = useState("");
  useEffect(() => {
    if (!live) return undefined;
    let stopped = false;
    const read = () => { try { const tr = clientRef.current?.tracks?.()?.local?.audio; const v = tr?.getSettings?.().noiseSuppression; if (!stopped) setMicFilterSeen(v === undefined ? "" : v ? "on" : "off"); return v; } catch { return undefined; } };
    const apply = async () => {
      try {
        const daily = clientRef.current?.transport?.mediaManager?._daily;
        if (!daily || typeof daily.updateInputSettings !== "function") { read(); return; }
        if (read() === micFilter || read() === undefined) return;
        await daily.updateInputSettings({ audio: { settings: { echoCancellation: true, noiseSuppression: micFilter, autoGainControl: true } } });
        await new Promise((ok) => setTimeout(ok, 600));
        console.info("Microphone filter is now", read());
      } catch (e) { console.warn("Could not change the microphone filter:", e); }
    };
    const first = setTimeout(apply, 300); // update HM: the microphone setting is applied as soon as the call is up, not 1.5 s later (the first words of a call were spoken before it)
    const check = setInterval(read, 4000);
    return () => { stopped = true; clearTimeout(first); clearInterval(check); };
  }, [live, micFilter]);
  const termsKey = termsList().join("|");
  useEffect(() => {
    if (conn !== "connected") return undefined;
    const id = setTimeout(() => send(), 800);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [termsKey]);
  const apply = (s, t) => {
    langsRef.current = { ...langsRef.current, source: s, target: t };
    setSource(s);
    setTarget(t);
    try { localStorage.setItem("spokenLang", s); localStorage.setItem("targetLang", t); } catch { /* private mode: just not remembered */ }
    send();
  };
  // Never the same language on both sides: choosing the other side's language trades places with it.
  // The same language on both sides is allowed while choosing (so a language can be changed at any time, even in the middle of a
  // conversation, one side after the other) but it is never USED: the pair is kept as a draft, a warning explains it, nothing is sent
  // to the server and nothing can be started or spoken until the two sides differ (`sameSolo`, `lastOk`).
  const commit = (s, t) => { if (inRoom || s !== t) apply(s, t); else { setSource(s); setTarget(t); } };
  const pickSource = (code) => commit(code, target);
  const pickTarget = (code) => commit(source, code);
  const choosePatience = (level) => {
    langsRef.current = { ...langsRef.current, patience: level };
    setPatience(level);
    try { localStorage.setItem("patience", String(level)); } catch { /* private mode: it just is not remembered */ }
    send();
  };
  const chooseEngine = (value) => {
    if (live || busy || value === engine) return;
    engineRef.current = value;
    setEngine(value);
    setNotice("");
  };
  const toggleSameRoom = (on) => {
    langsRef.current = { ...langsRef.current, sameRoom: on };
    setSameRoom(on);
    send();
  };

  const startFromRoom = () => (["full", "open", "invalid"].includes(invite?.state) && urlRoom() ? startRoom("") : startRoom(linkCode.current || ""));
  const pickMode = (m) => {
    if (live || busy || m === mode) return;
    setMode(m);
    setEnded(null);
    setError(null);
    dispatch({ type: "clear" });
    setCuts({ likely: 0, maybe: 0 });
    setDropped([]);
  };
  const startRoom = (code) => {
    const c = code || newCode();
    createRef.current = !code;
    roomRef.current = c;
    setRoom(c);
    // The host's code is not put in the address bar, so reloading the page never brings the old code back.
    connect();
  };
  const joinWithCode = () => {
    const c = cleanCode(codeInput);
    if (!validCode(c)) return setError(t("errBadCode"));
    startRoom(c);
  };
  const copy = async (what, text) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(what);
      setTimeout(() => setCopied(null), 2000);
    } catch {
      setError(t("copyFailed"));
    }
  };

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [log, interim, phase]);

  useEffect(() => {
    const leave = () => { try { clientRef.current?.sendClientMessage("bye", {}); } catch { /* ignore */ } clientRef.current?.disconnect(); };
    window.addEventListener("pagehide", leave);
    return () => window.removeEventListener("pagehide", leave);
  }, []);

  // A page opened from an invite link: ask the server who is waiting, so the joiner sees it before pressing anything.
  const wantedCode = inRoom && !live ? cleanCode(codeInput) || linkCode.current : "";
  useEffect(() => {
    setInvite(null);
    if (!wantedCode || !validCode(wantedCode)) return undefined;
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), 8000);
    fetch(`${BOT_URL}/room/${wantedCode}`, { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : null))
      .then((info) => {
        if (!info || typeof info.state !== "string") return;
        setInvite(info);
        if (info.state === "waiting" && (info.engine === "standard" || info.engine === "direct")) {
          engineRef.current = info.engine; // the creator chose: a visitor follows
          setEngine(info.engine);
          setNotice("");
        }
        // Someone is waiting: the joiner speaks the other language, unless they already chose one.
        const theirs = info.partner_lang || urlFrom();
        if (info.state === "waiting" && theirs && presetFor.current !== wantedCode) {
          presetFor.current = wantedCode;
          const own = startSource();
          const mine = own !== theirs ? own : otherThan(theirs);
          langsRef.current = { ...langsRef.current, source: mine };
          setSource(mine);
        }
      })
      .catch(() => { /* the server may be asleep: the page works without this, joining just takes longer */ })
      .finally(() => clearTimeout(timer));
    return () => { ctl.abort(); clearTimeout(timer); };
  }, [wantedCode]);

  // Tell the person when the other one joins, leaves or drops, with a popup.
  useEffect(() => {
    if (!live || !inRoom) {
      prevPartner.current = false;
      if (inRoom && everHad.current) silentNext.current = true; // my own connection dropped: when it is back, nobody "arrived"
      setPeerEvent(null); // a note about the other person means nothing once my own call is over
      return;
    }
    const has = !!roomState?.partner;
    if (has && !prevPartner.current) {
      const first = !everHad.current;
      everHad.current = true;
      if (silentNext.current || (first && !createRef.current)) silentNext.current = false; // a joiner knows who they joined
      else {
        const kind = first ? "joined" : "back";
        setPeerEvent({ kind });
        alertBeep();
      }
    } else if (!has && prevPartner.current) {
      const kind = roomState?.gone === "left" ? "left" : "lost";
      setPeerEvent({ kind });
      alertBeep();
    }
    prevPartner.current = has;
    setPeerLink("good"); // a new or returning partner: their connection starts fresh
  }, [roomState?.partner, roomState?.gone, live, inRoom]);
  useEffect(() => {
    if (!peerEvent || (peerEvent.kind !== "joined" && peerEvent.kind !== "back")) return undefined;
    const id = setTimeout(() => setPeerEvent(null), readMs(t(peerEvent.kind === "joined" ? "peerJoined" : "peerBack", { name: peerWho }), uiLang));
    return () => clearTimeout(id);
  }, [peerEvent]); // eslint-disable-line react-hooks/exhaustive-deps

  // The message that goes to the other person: the link and the code together. The code is shown on screen only to
  // whoever invited (and only behind "Show code"), like a meeting app that gives you "invitation" text to paste.
  const inviteMessage = () => {
    const vars = { link: inviteLink(room, source), code: showCode(room), name: myName.trim() };
    const key = vars.name ? "inviteMsgNamed" : "inviteMsg"; // "Mokshitha invites you to…" when she has typed a name
    return uiLanguage === "en" ? tr("en", key, vars) : `${tr(uiLanguage, key, vars)}\n\n${tr("en", key, vars)}`;
  };
  const openInvite = () => { setSheetNote(""); setInviteSheet(true); };
  const copyLink = async () => {
    try { await navigator.clipboard.writeText(inviteLink(room, source)); setSheetNote(t("linkCopied")); } catch { setSheetNote(t("copyFailed")); }
  };
  const copyCode = async () => { // update GZ: the code on its own, for people who read it out or type it in
    try { await navigator.clipboard.writeText(showCode(room)); setSheetNote(t("codeCopied")); } catch { setSheetNote(t("copyFailed")); }
  };
  const shareInvite = async () => {
    const text = inviteMessage();
    try {
      if (navigator.share) {
        await navigator.share({ title: "Live Voice Translator", text });
        return;
      }
    } catch (e) {
      if (e && e.name === "AbortError") return;
    }
    // This browser has no share window (most laptops): copy the whole invite, and say so
    try { await navigator.clipboard.writeText(text); setSheetNote(t("inviteCopied")); } catch { setSheetNote(t("copyFailed")); }
  };

  const basisNow = "stop"; // both engines count from when the speaker stopped; a sentence counted another way (no end of speech seen) is left out
  const delays = log.filter((t) => t.delay != null && (t.basis || "stop") === basisNow).map((t) => t.delay);
  const med = median(delays);
  const delayText = () => {
    const sorted = [...delays].sort((a, b) => a - b);
    return (
      `${directOn ? "Speech-to-speech" : "Cascading engine"}, measured from when the speaker stopped: ` +
      `${delays.length} sentences, median ${med.toFixed(2)} s, fastest ${sorted[0].toFixed(2)} s, ` +
      `slowest ${sorted[sorted.length - 1].toFixed(2)} s. Each: ${delays.map((d) => d.toFixed(2)).join(", ")} s`
    );
  };

  const name = nameOf;

  // The bar across the top of the page: whose turn it is (two devices) or what the app is doing (one device).
  const heardRecently = !!heard && (phase !== "listening" || now - heard.at < 4000);
  const spoke = heard && heard.lang === target ? target : source; // one device: the language of the last sentence, as the server heard it
  const [speaking, hearing] = spoke === source ? [source, target] : [target, source]; // who talked, and the language it becomes
  // One device: what the single microphone shows. Muted comes first (it is the only thing the person controls), then what the app is doing.
  const micStateKey = !live || inRoom ? "off" : rec === null ? "muted" : phase === "speaking" ? "speaking" : phase === "processing" ? "translating" : (voiceOn || interim) ? "hearing" : "listening";
  const micStateText = { muted: t("micMutedNow"), speaking: t("playingNow"), translating: t("translatingNow"), hearing: t("hearingNow"), listening: t("listeningNow"), off: "" }[micStateKey];
  // The ring around the microphone follows how loud the person is, from a copy of the call's own audio track (it listens only; nothing is sent
  // anywhere). Skipped when the person asked for less motion, or when the browser gives no track: the ring then pulses by state alone.
  const levelEl = useRef(null);
  useEffect(() => {
    if (!live || inRoom || rec === null) return undefined;
    if (typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return undefined;
    let track = null, ctx = null, raf = 0, stopped = false, clone = null;
    try {
      track = clientRef.current?.tracks?.()?.local?.audio || null;
      if (!track || typeof track.clone !== "function" || track.readyState !== "live") return undefined;
      clone = track.clone();
      clone.enabled = true;
      ctx = new (window.AudioContext || window.webkitAudioContext)();
      const an = ctx.createAnalyser();
      an.fftSize = 512;
      ctx.createMediaStreamSource(new MediaStream([clone])).connect(an);
      const buf = new Float32Array(an.fftSize);
      let level = 0;
      const tick = () => {
        if (stopped) return;
        an.getFloatTimeDomainData(buf);
        let sum = 0;
        for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
        const rms = Math.sqrt(sum / buf.length);
        level = level * 0.7 + Math.min(1, rms * 9) * 0.3;
        levelEl.current?.style.setProperty("--lvl", level.toFixed(3));
        raf = requestAnimationFrame(tick);
      };
      tick();
    } catch { /* no level: the ring pulses by state alone */ }
    return () => {
      stopped = true;
      cancelAnimationFrame(raf);
      try { clone?.stop(); } catch { /* already stopped */ }
      try { ctx?.close(); } catch { /* already closed */ }
      levelEl.current?.style.setProperty("--lvl", "0");
    };
  }, [live, inRoom, rec !== null]); // eslint-disable-line react-hooks/exhaustive-deps
  const waiting = floor === "you_wait" || floor === "them_wait"; // a sentence is being translated or played: the bar shows work in progress
  const barState = !live ? "off" : inRoom ? (waiting ? "processing" : floor) : phase;
  const barLang = !live
    ? ""
    : inRoom
      ? floor === "them" || floor === "them_wait" ? peerLang : floor === "you" || floor === "you_wait" ? source : ""
      : phase === "speaking" ? hearing : speaking;


  // Settings. Before a call they are all in sight (the person is choosing). During a call they fold into one line, so the
  // conversation gets the screen: nobody needs the wait time or the engine details while they are talking.
  const patienceGroup = (
    <label className="opt">
      <span className="opt-cap">{t("patienceLabel")}</span>
      <TimerSelect value={patience} onChange={choosePatience} t={t} label={t("patienceLabel")} />
    </label>
  );
  const sameRoomOption = inRoom && (
    <label className="check" title={t("sameRoomTip")}>
      <input type="checkbox" checked={sameRoom} onChange={(e) => toggleSameRoom(e.target.checked)} />
      {t("sameRoom")}
    </label>
  );
  // update JA: Headphones and Noise filter were two buttons in the middle of the call screen. They are settings, so they live in Settings now.
  const quickOptions = (
    <div className="quick-opts">
      {!inRoom && (
        <label className="qo-row" title={t("hpHelp")}>
          <span className="qo-ico" aria-hidden="true">{ICONS.speaker}</span>
          <span className="qo-text"><b>{t("hpLabel")}</b>{hpPref === null ? <small>{t("hpAuto")}</small> : <button type="button" className="qo-auto" onClick={(e) => { e.preventDefault(); headphonesAuto(); }}>{t("hpAuto")}</button>}</span>
          <input type="checkbox" role="switch" checked={!!headphones} onChange={toggleHeadphones} />
        </label>
      )}
      <label className="qo-row" title={t("nfHelp")}>
        <span className="qo-ico" aria-hidden="true">{ICONS.mic}</span>
        <span className="qo-text"><b>{t("nfLabel")}</b></span>
        <input type="checkbox" role="switch" checked={micFilter} onChange={(e) => chooseMicFilter(e.target.checked)} />
      </label>
      <label className="qo-row qo-pick">
        <span className="qo-ico" aria-hidden="true">{ICONS.mic}</span>
        <span className="qo-text"><b>{t("micPick")}</b>
          <select value={devices.mics.some((d) => d.deviceId === micId) ? micId : ""} onChange={(e) => chooseMic(e.target.value)} aria-label={t("micPick")}>
            <option value="">{t("devDefault")}</option>
            {devices.mics.map((d, i) => <option key={d.deviceId} value={d.deviceId}>{d.label || `${t("micPick")} ${i + 1}`}</option>)}
          </select></span>
      </label>
      {canPickSpeaker && (
        <label className="qo-row qo-pick">
          <span className="qo-ico" aria-hidden="true">{ICONS.speaker}</span>
          <span className="qo-text"><b>{t("speakerPick")}</b>
            <select value={devices.speakers.some((d) => d.deviceId === speakerId) ? speakerId : ""} onChange={(e) => chooseSpeaker(e.target.value)} aria-label={t("speakerPick")}>
              <option value="">{t("devDefault")}</option>
              {devices.speakers.map((d, i) => <option key={d.deviceId} value={d.deviceId}>{d.label || `${t("speakerPick")} ${i + 1}`}</option>)}
            </select></span>
        </label>
      )}
      <label className="qo-row" title={t("volLabel")}>
        <span className="qo-ico" aria-hidden="true">{ICONS.speaker}</span>
        <span className="qo-text"><b>{t("volLabel")}</b><input type="range" min="0" max="1" step="0.05" value={voiceVol} onChange={(e) => chooseVoiceVol(parseFloat(e.target.value))} aria-label={t("volLabel")} className="qo-range" /></span>
      </label>
      <div className="qo-row" role="group" aria-label={t("textSizeLabel")}>
        <span className="qo-ico" aria-hidden="true">Aa</span>
        <span className="qo-text"><b>{t("textSizeLabel")}</b></span>
        <span className="qo-seg">{[["s", "A−"], ["m", "A"], ["l", "A+"]].map(([k, lab]) => <button key={k} type="button" aria-pressed={textSize === k} className={textSize === k ? "on" : ""} onClick={() => setTextSize(k)}>{lab}</button>)}</span>
      </div>
      <label className="qo-row" title={t("keepHistHelp")}>
        <span className="qo-ico" aria-hidden="true">{ICONS.lines}</span>
        <span className="qo-text"><b>{t("keepHistLabel")}</b><small>{t("keepHistHelp")}</small></span>
        <input type="checkbox" role="switch" checked={keepHistory} onChange={(e) => chooseKeepHistory(e.target.checked)} />
      </label>
      <button type="button" className="qo-reset" onClick={resetSettings}>{t("resetSettings")}</button>
    </div>
  );
  const techGroup = (popup) => (

    <details className="tech" open={popup || undefined}>
      <summary className="group-label">{t("techDetails")}</summary>
          {live && (
            <p className="engine-live" data-engine={directOn ? "direct" : "standard"}>
              <strong>{t("engineRunning")}: {directOn ? t("engineDirect") : t("engineStandard")}</strong>
              <span>{directOn ? t("pipeDirect") : t("pipeStandard")}</span>
            </p>
          )}
          {live && inRoom && roomState?.partner && roomState.partner_engine && (
            <p className="engine-pair">
              {t("engineRunning")}: <b>{roomState.engine === "direct" ? t("engineDirect") : t("engineStandard")}</b> ({t("enginesYou")}) · <b>{roomState.partner_engine === "direct" ? t("engineDirect") : t("engineStandard")}</b> ({t("enginesThem")})
            </p>
          )}
          {/* update JI: the developer panel lives in ONE place (the History drawer, Details tab); it is no longer repeated in Settings */}
          {popup && quickOptions}
      <div className="measure-wrap">
        <div className="measure">
          {med == null ? (
            <span>{t("measureNone")}</span>
          ) : (
            <>
              <span>
                {t("medianDelay", { x: med.toFixed(1), n: delays.length })}
              </span>
              <button onClick={() => copy("delay", delayText())}>{copied === "delay" ? t("copied") : t("copyResults")}</button>
            </>
          )}
        </div>
        {med != null && (
          <p className="note">
            {directOn
              ? "Delay is measured on the server: from the moment you stopped speaking to the moment the first translated sound leaves it. Live voice translates while you talk, so part of the wait is the model's own time and part is a short hold so the voice does not play in pieces. Network time is not included (the Developer panel estimates it)."
              : `Delay is measured on the server: from the moment you stopped speaking (including the short wait to be sure you finished) to the moment the translated voice leaves it. Network time is not included (the Developer panel estimates it).`}
          </p>
        )}
      </div>
          <p className="build-stamp" title="English accents; noise filter off by default; calmer set-up page; More languages: unlisted languages get the alert">Page version: 29 Dec 2026, update JI{REGION_TAG}</p>
    </details>
  );
  // Every alert can be closed. A closed alert stays closed while its cause lasts and comes back if the cause goes away and happens again.
  const [gone, setGone] = useState({});
  const alertOn = { switching: live && switching, sayagain: live && sayAgain, link: !!roomState?.partner && peerLink === "bad", same: roomState?.problem === "same", sound: soundBlocked && live, offline, waking: !live && !offline && server === "waking", slow: conn === "connecting" && !offline && slowFor === "connecting", down: !live && !offline && server === "down", retry: retrying > 0 && conn !== "connected" };
  const alertKey = Object.keys(alertOn).filter((k) => gone[k] && !alertOn[k]).join(",");
  useEffect(() => {
    if (alertKey) setGone((g) => { const n = { ...g }; alertKey.split(",").forEach((k) => { delete n[k]; }); return n; });
  }, [alertKey]);
  const closeBtn = (key) => <button type="button" className="x" onClick={() => setGone((g) => ({ ...g, [key]: true }))} aria-label={t("closeSheet")} title={t("dismiss")}>{t("closeSheet")}</button>;
  const settingsBlock = live ? (
    <details className="more all-settings" id="settings-panel">
      <summary>{t("settings")}</summary>
      {log.length > 0 && (
        <button type="button" className="savechat" onClick={() => copy("chat", chatText())}>
          {copied === "chat" ? t("copied") : t("copyChat")}
        </button>
      )}
      {!inRoom && sameRoomOption}
      {quickOptions}
      {techGroup()}
      {live && <button type="button" className="sheet-close" onClick={() => { const el = document.getElementById("settings-panel"); if (el) el.open = false; }}>{t("closeSheet")}</button>}
    </details>
  ) : (
    <>
      {sameRoomOption}
    </>
  );

  return (
    <main className={`app ${live ? "is-live" : ""} ${live && !inRoom ? "solo-live" : ""}`}>
      <div className="turnbar" data-state={barState} data-lang={barLang || ""} aria-hidden="true" />
      {!langChosen && createPortal(
        <section className="welcome" role="dialog" aria-modal="true" aria-labelledby="welcome-title">
          <div className="welcome-card">
            <span className="welcome-ico" aria-hidden="true">{ICONS.bubble}</span>
            <h1 id="welcome-title">
              {(() => {
                const g = spokenFromBrowser();
                const H = {
                  en: "Which language do you speak?", hi: "आप कौन सी भाषा बोलते हैं?", te: "మీరు ఏ భాష మాట్లాడతారు?",
                  ta: "நீங்கள் எந்த மொழி பேசுகிறீர்கள்?", bn: "আপনি কোন ভাষায় কথা বলেন?", mr: "तुम्ही कोणती भाषा बोलता?",
                  gu: "તમે કઈ ભાષા બોલો છો?", kn: "ನೀವು ಯಾವ ಭಾಷೆ ಮಾತನಾಡುತ್ತೀರಿ?", ml: "നിങ്ങൾ ഏത് ഭാഷയാണ് സംസാരിക്കുന്നത്?",
                  pa: "ਤੁਸੀਂ ਕਿਹੜੀ ਭਾਸ਼ਾ ਬੋਲਦੇ ਹੋ?", or: "ଆପଣ କେଉଁ ଭାଷା କହନ୍ତି?", ur: "آپ کون سی زبان بولتے ہیں؟",
                  es: "¿Qué idioma hablas?", fr: "Quelle langue parlez-vous ?", de: "Welche Sprache sprichst du?",
                  it: "Che lingua parli?", pt: "Que idioma você fala?", nl: "Welke taal spreek je?",
                  ru: "На каком языке вы говорите?", ja: "あなたが話す言語は何ですか？", ko: "어떤 언어를 사용하시나요?",
                  zh: "你说哪种语言？", tr: "Hangi dili konuşuyorsunuz?", id: "Bahasa apa yang Anda gunakan?",
                  pl: "Jakim językiem mówisz?", bg: "Какъв език говорите?", ca: "Quina llengua parles?",
                  hr: "Kojim jezikom govorite?", cs: "Jakým jazykem mluvíte?", da: "Hvilket sprog taler du?",
                  et: "Mis keelt sa räägid?", fi: "Mitä kieltä puhut?", el: "Ποια γλώσσα μιλάτε;",
                  hu: "Milyen nyelven beszél?", lv: "Kādā valodā jūs runājat?", lt: "Kuria kalba kalbate?",
                  ms: "Bahasa apakah yang anda gunakan?", no: "Hvilket språk snakker du?", ro: "Ce limbă vorbiți?",
                  sk: "Akým jazykom hovoríte?", sl: "Kateri jezik govorite?", sv: "Vilket språk talar du?",
                  tl: "Anong wika ang sinasalita mo?", uk: "Якою мовою ви розмовляєте?", vi: "Bạn nói ngôn ngữ nào?",
                };
                return <span lang={g} dir={g === "ur" ? "rtl" : undefined}>{H[g] || H.en}</span>;
              })()}
            </h1>
            <WelcomePicker onPick={chooseFirstLanguage} suggested={spokenFromBrowser()} />
          </div>
        </section>,
        document.body
      )}
      <header className="top">
        <h1>{t("title")}</h1>
        <label className="uilang">
          <span className="ico" aria-hidden="true">{ICONS.globe}</span>
          <span className="sr">{t("screenLang")}</span>
          <span className="uicap" aria-hidden="true">{t("screenShort")}</span>
          <span className="uicode" aria-hidden="true">{{ en: "EN", hi: "हिं", te: "తె" }[uiLanguage] || String(uiLanguage).toUpperCase()}<i>▾</i></span>
          <select value={uiLanguage} onChange={(e) => setUiLanguage(e.target.value)} aria-label={t("screenLang")} title={t("screenLang")}>
            {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.native}{l.native !== l.name ? ` · ${l.name}` : ""}</option>)}
          </select>
        </label>
        <span className={`status ${conn}`} role="status" aria-live="polite">
          <i aria-hidden="true" />
          <span className="st">{t(conn)}</span>
        </span>
        {!live && (
          <span className="tech-wrap">
            <button type="button" className="tech-btn" aria-haspopup="dialog" aria-expanded={techOpen} aria-label={t("techDetails")} title={t("techDetails")} onClick={() => setTechOpen(!techOpen)}>{ICONS.gear}</button>
            {techOpen && (
              <>
                <div className="tb-scrim" onClick={() => setTechOpen(false)} />
                <div className="tech-pop" role="dialog" aria-label={t("techDetails")}>
                  <button type="button" className="tech-x" onClick={() => setTechOpen(false)} aria-label={t("closeSheet")}>×</button>
                  <h2 className="tech-title">{t("techDetails")}</h2>
                  {techGroup(true)}
                </div>
              </>
            )}
          </span>
        )}
        {live && (() => {
          const secs = callStart.current ? Math.max(0, Math.floor((nowMs - callStart.current) / 1000)) : 0;
          const mm = String(Math.floor(secs / 60)).padStart(2, "0"), ss = String(secs % 60).padStart(2, "0");
          const clock = new Date(nowMs).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
          return (
            <>
              {inRoom && <span className="timechip" role="timer" aria-label={t("callTime", { clock, elapsed: `${mm}:${ss}` })} title={t("callTime", { clock, elapsed: `${mm}:${ss}` })}>
                <b>{clock}</b><i aria-hidden="true">·</i><span>{mm}:{ss}</span>
              </span>}
              <span className="cb-wrap sigwrap">
                <button type="button" className={`sigbtn ${quality}`} onClick={() => setSignalTip(!signalTip)} aria-label={`${t(`sig_${quality}`)}: ${t(`signal_${quality}`)}`} title={t(`signal_${quality}`)}>
                  <span className={`signal hdr ${quality}`} aria-hidden="true"><i /><i /><i /><i /></span>
                  <span className="sigword">{t(`sig_${quality}`)}</span>
                </button>
                {signalTip && <span className="signal-tip down" role="status" onClick={() => setSignalTip(false)}>{t(`signal_${quality}`)}</span>}
              </span>
            </>
          );
        })()}
      </header>

      {ended && !live && !busy && createPortal(
        <section className="ended-card" role="status" aria-live="polite">
          <span className="ended-ico" aria-hidden="true">{ICONS.check}</span>
          <strong>{t(ended.mode === "room" ? "endedTitle" : "soloStoppedTitle")}</strong>
          {ended.why && <p className="ended-why">{t(ended.why)}</p>}
          {ended.mode === "room" && <p>{ended.who ? t("endedWith", { name: ended.who }) + " · " : ""}{t("endedFor", { time: `${Math.floor(ended.secs / 60)}:${String(ended.secs % 60).padStart(2, "0")}` })}</p>}
          <div className="ended-actions">
            {ended.code ? <button type="button" className="go" onClick={() => startRoom(ended.code)}>{t("endedRejoin")}</button> : <button type="button" className="go" onClick={() => { setEnded(null); connect(); }}>{t("endedAgain")}</button>}
            {log.length > 0 && <button type="button" className="stay" onClick={() => copy("chat", chatText())}>{copied === "chat" ? t("copied") : t("copyChat")}</button>}
            <button type="button" className="stay" onClick={() => setEnded(null)}>{t("endedDone")}</button>
          </div>
        </section>,
        document.body
      )}
      {voiceOpen && (
        <VoicePicker
          botUrl={BOT_URL}
          prefs={voicePrefs}
          onPick={pickVoice}
          clones={clones}
          uiLang={uiLanguage}
          onCloneSaved={cloneSaved}
          onCloneUse={cloneUse}
          onCloneDelete={cloneDelete}
          onClose={() => setVoiceOpen(false)}
          onCatalog={onVoiceCatalog}
          applyNote={voiceApply}
          t={t}
          nameOf={(c) => (c ? nativeOf(c) : "")}
          langs={{ source, target }}
          inRoom={inRoom}
          startEngine={live ? (directOn ? "direct" : "standard") : engine}
          liveCall={live}
          lockEngine={live}
          liveModel={liveModel}
          busy={(live && (phase === "speaking" || phase === "processing")) || (import.meta.env.DEV && new URLSearchParams(window.location.search).get("voicebusy") === "1")}
        />
      )}
      {true && (
        <HistoryPanel
          t={t}
          nameOf={(c) => (c ? nameOf(c) : "")}
          open={debugOpen}
          live={live}
          label={t(debugOpen ? "devDrawerClose" : "devDrawerOpen")}
          onToggle={() => setDebugOpen((v) => !v)}
          items={histItems}
          onDelete={(id) => setHistItems(deleteConversation(id))}
          onClear={() => setHistItems(clearHistory())}
          onCopy={(text) => copy("history", text)}
          copied={copied === "history"}
          log={log}
          pipeline={pipeline}
          env={envBits({ ping, link, metrics: metricStats(svc) })}
          mode={inRoom ? "two devices" : "one device"}
          langs={{ from: source, to: inRoom ? null : target }}
        />
      )}
      <div className="popups" aria-live="assertive">
        {inApp && (
          <p className="warn-note" role="status">
            {t("inApp")}
            <button className="x" onClick={() => setInApp(false)} aria-label={t("closeSheet")} title={t("dismiss")}>{t("closeSheet")}</button>
          </p>
        )}
        {live && sayAgain && !gone.sayagain && <p className="pop switching" role="status">{t("sayAgain")}{closeBtn("sayagain")}</p>}
        {live && switching && !gone.switching && <p className="pop switching" role="status"><span className="spin" aria-hidden="true" />{t("switchingLang")}{closeBtn("switching")}</p>}
        {roomState?.partner && peerLink === "bad" && !gone.link && <p className="warn pop" role="status">{t("peerLinkBad")}{closeBtn("link")}</p>}
        {peerEvent && (peerEvent.kind === "joined" || peerEvent.kind === "back") && (
          <p className={`pop peer ${peerEvent.kind}`} role={peerEvent.kind === "left" || peerEvent.kind === "lost" ? "alert" : "status"}>
            <span className="ico" aria-hidden="true">{{ joined: ICONS.person, back: ICONS.person, left: ICONS.leave, lost: ICONS.wifiOff }[peerEvent.kind]}</span>
            <span>{t({ joined: "peerJoined", back: "peerBack", left: "peerLeft", lost: "peerLost" }[peerEvent.kind], { name: peerWho })}</span>
            <button className="x" onClick={() => setPeerEvent(null)} aria-label={t("closeSheet")} title={t("dismiss")}>{t("closeSheet")}</button>
          </p>
        )}
        {live && micLost && (
          <p className="pop wait" role="alert">
            <span className="ico" aria-hidden="true">{ICONS.micOff}</span>
            <span>{t("micLost")}</span>
            <button className="x" onClick={() => setMicLost(false)} aria-label={t("closeSheet")} title={t("dismiss")}>{t("closeSheet")}</button>
          </p>
        )}
        {live && cutTip != null && nextLevel(patience) != null && (
          <p className="pop wait tip" role="status">
            <span className="ico" aria-hidden="true">{ICONS.pause}</span>
            <span>{t("cutTip", { level: timerLabel(cutTip) })}</span>
            <button className="x" onClick={() => setCutTip(null)} aria-label={t("closeSheet")} title={t("dismiss")}>{t("closeSheet")}</button>
            <button type="button" className="act" onClick={() => { choosePatience(cutTip); setCutTip(null); }}>{t("cutTipBtn", { level: timerLabel(cutTip) })}</button>
          </p>
        )}
        {waitAlert && (
          <p className="pop wait" role="alert">
            <span className="ico" aria-hidden="true">{ICONS.pause}</span>
            <span>{t(waitAlert === "solo" ? "waitSolo" : waitAlert === "you" ? "waitYou" : waitAlert === "play" ? "waitPlay" : "waitThem", { name: peerWho })}</span>
            <button className="x" onClick={() => setWaitAlert(null)} aria-label={t("closeSheet")} title={t("dismiss")}>{t("closeSheet")}</button>
          </p>
        )}
        {roomState?.problem === "same" && !gone.same && (
          <p className="warn pop">{t("warnSame", { lang: name(source) })}{closeBtn("same")}</p>
        )}
      {notice && (
        <p className="warn-note" role="status">
          {notice}
          <button className="x" onClick={() => setNotice("")} aria-label={t("closeSheet")} title={t("dismiss")}>{t("closeSheet")}</button>
        </p>
      )}
      {soundBlocked && live && !gone.sound && (
        <p className="error" role="alert">
          {t("soundBlocked")}
          <button className="sound" onClick={playVoice}>{t("soundOn")}</button>
          {closeBtn("sound")}
        </p>
      )}
      {offline && !gone.offline && <p className="error" role="alert">{t("offline")}{closeBtn("offline")}</p>}
      {!live && !offline && server === "waking" && !gone.waking && <p className="warn-note" role="status">{t(slowFor === "waking" ? "wakingLong" : "waking")}{closeBtn("waking")}</p>}
      {conn === "connecting" && !offline && slowFor === "connecting" && !gone.slow && <p className="warn-note" role="status">{t("connectSlow")}{closeBtn("slow")}</p>}
      {!live && !offline && server === "down" && !gone.down && <p className="error" role="alert">{t("serverDown")}{closeBtn("down")}</p>}
      {retrying > 0 && conn !== "connected" && !gone.retry && <p className="warn-note" role="status">{t("reconnecting", { n: retrying, max: MAX_RETRIES })}{closeBtn("retry")}</p>}
      {error && !(retrying > 0 && conn !== "connected") && ( // while it reconnects by itself, the "reconnecting" note says it; the error of the dropped line would only confuse
        <p className="error" role="alert">
          {error}
          <button type="button" className="x" onClick={() => setError(null)} aria-label={t("closeSheet")} title={t("dismiss")}>{t("closeSheet")}</button>
        </p>
      )}
      </div>

      {!live && <Greeting mine={source} where="phone" />}
      {!live && (
        <aside className="showcase" aria-hidden="true">
          <h2>{t(inRoom ? "showTitleRoom" : "showTitle")}</h2>
          <p className="show-sub">{t(inRoom ? "showSubRoom" : "showSub", { n: LANGUAGES.length })}</p>
          <Greeting mine={source} where="wide" />
        </aside>
      )}

      {!live && (
      <>
      <div className="modes" role="group" aria-label={t("regionMode")}>
        {[["solo", t("solo")], ["room", t("room")]].map(([m, label]) => (
          <button key={m} className={mode === m ? "on" : ""} aria-pressed={mode === m} onClick={() => pickMode(m)} disabled={live || busy}>
            <span className="mode-ico" aria-hidden="true">{m === "solo" ? ICONS.phone : ICONS.phones}</span>
            {label}
          </button>
        ))}
      </div>
      {inRoom && !live && !linkCode.current && (
        <div className="join" role="group" aria-label={t("codeLabel")} title={t("codeTip")}>
          <span className="picker-label sr">{t("codeLabel")}</span>
          <div className="join-row">
            <input
              value={codeInput}
              onChange={(e) => setCodeInput(cleanCode(e.target.value))}
              onKeyDown={(e) => { if (e.key === "Enter" && codeInput) joinWithCode(); }}
              placeholder={t("codeHint")}
              aria-label={t("codeLabel")}
              autoCapitalize="characters"
              autoComplete="off"
              enterKeyHint="go"
              maxLength={8}
            />
            <button type="button" onClick={joinWithCode} disabled={busy || !cleanCode(codeInput)}>{t("join")}</button>
          </div>
        </div>
      )}

      {inRoom && !live && (
        <label className="name-field">
          <span className="picker-label">{t("yourName")}</span>
          <input
            type="text"
            value={myName}
            onChange={(e) => changeName(e.target.value)}
            maxLength={24}
            ref={nameInput}
          autoComplete="given-name"
            enterKeyHint="done"
            placeholder={t("yourName")}
            title={t("yourNameHint")}
            aria-label={t("yourName")}
          />
        </label>
      )}

      {forcedLive && !live && !pairBlocked && <p className="engine-lock live-only" role="status">{ICONS.bolt}<span>{t("liveOnlyHere")}</span></p>}
      {pairBlocked && <p className="engine-lock live-only" role="alert">{ICONS.bolt}<span>{t("pairBlocked")}</span></p>}
      {modelBlocked && <p className="engine-lock live-only" role="alert">{ICONS.bolt}<span>{noPairText(liveModel)}</span></p>}
      {engine === "direct" && liveModel === "openai" && !live && <p className="engine-lock live-only" role="status"><span>{t("openaiLimit")}</span></p>}
      {engineLocked && (
        <p className="engine-lock locked" role="status">{t("engineLocked", { engine: engine === "direct" ? t("engineDirect") : t("engineStandard") })}</p>
      )}
      <div className="more-opts split">
        <div className="setup-chips-row">
          {!live && !(engine === "direct" && noLiveVoices) && (
            <button type="button" className="setup-chip" onClick={() => setVoiceOpen(true)} title={t("voiceTitle")} aria-label={t("voiceTitle")}>
              <span className="mo-ico" aria-hidden="true">{VOICE_ICON}</span><span className="mo-text"><small>{t("voiceBtn")}</small><b>{voiceNow || t("voiceUsual")}</b></span><span className="mo-chev" aria-hidden="true">▾</span>
            </button>
          )}
          <button type="button" className="setup-chip engine-chip" aria-expanded={modeOpen} onClick={(e) => { setModeTop(e.currentTarget.offsetTop + e.currentTarget.offsetHeight + 4); setModeOpen((o) => !o); }}>
            <span className="mo-ico" aria-hidden="true">{engine === "direct" ? ICONS.bolt : ICONS.lines}</span><span className="mo-text"><small>{t("engineLabel")}</small><b>{engine === "direct" ? t("engineDirect") : t("engineStandard")}</b></span><span className="mo-chev" aria-hidden="true">▾</span>
          </button>
          {modeOpen && (
            <div className="mode-panel" style={{ top: modeTop }}>
      <div className="engine-pick" role="radiogroup" aria-label={t("engineLabel")}>
          {(forcedLive ? ["direct"] : ["standard", "direct"]).map((value) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={engine === value}
              className={`engine-card ${engine === value ? "on" : ""}`}
              data-engine={value}
              title={t(value === "direct" ? "engineLineDirect" : "engineLineStandard")}
              onClick={() => chooseEngine(value)}
              disabled={live || busy || engineLocked || (value === "direct" && !anyModelTakes)}
            >
              <span className="eng-ico" aria-hidden="true">{value === "direct" ? ICONS.bolt : ICONS.lines}</span>
              <span className="eng-text">
                <strong>{t(value === "direct" ? "engineDirect" : "engineStandard")}</strong>
                <small>{t(value === "direct" ? "engineLineDirect" : "engineLineStandard").split(/[:：]/)[0]}</small>
              </span>
            </button>
          ))}
      </div>
      {engine === "direct" && (voiceCat?.providers?.length ?? 0) > 1 && (
          <div className="opts live-model">
            <span className="opt-cap">{t("liveModel")}</span>
            <select value={voiceCat.providers.includes(liveProvider) ? liveProvider : voiceCat.providers[0]} onChange={(e) => chooseLiveProvider(e.target.value)} disabled={live || busy} aria-label={t("liveModel")} title={t("liveModel")}>
              {voiceCat.providers.map((p) => <option key={p} value={p}>{modelLabel(p)}{!modelTakes(p) ? ` · ${t("liveCannot", { lang: lacking(p) })}` : ""}</option>)}
            </select>
          </div>
      )}
            </div>
          )}
          <label className="setup-chip wait-chip" title={t("patienceTip")}>
            <span className="mo-ico" aria-hidden="true">{ICONS.timer}</span>
            <span className="mo-text"><small>{t("patienceShort")}</small><TimerSelect value={patience} onChange={choosePatience} t={t} label={t("patienceLabel")} /></span>
          </label>
        </div>
      </div>
      </>
      )}
      {live && !hintSeen && inRoom && micOn && (
        <div className="auto-hint" role="note">
          <span>{t("autoHint")}</span>
          <button type="button" onClick={dismissHint}>{t("hintGotIt")}</button>
        </div>
      )}
      {live && weakWarn && (quality === "weak" || quality === "offline") && (
        <div className="weak-warn" role="alert">
          <span className="ico" aria-hidden="true">{ICONS.wifiOff}</span>
          <div>
            <strong>{t(quality === "offline" ? "signal_offline" : "weakTitle")}</strong>
          </div>
          <button type="button" className="x" onClick={() => setWeakWarn(false)} aria-label={t("closeSheet")} title={t("dismiss")}>{t("closeSheet")}</button>
        </div>
      )}
      {live && mutedSpeech && !micOn && !aloneNow && (
        <div className="muted-speech" role="alert">
          <span className="ico" aria-hidden="true">{ICONS.micOff}</span>
          <strong>{t("mutedSpeak")}</strong>
          <button type="button" onClick={() => { setMutedSpeech(false); if (inRoom) toggleMic(); else openMic(); }}>{t("mutedUnmute")}</button>
        </div>
      )}
      {live && saved && <p className={`note kept${saved === "saving" ? " rec" : ""}`} role="status" aria-live="polite">{saved === "full" ? t("keptFull", { s: savedMax }) : <><i className="rec-dot" aria-hidden="true" />{t("keptRec", { n: Math.round(savedSecs) })}</>}</p>}
      {inRoom && live && roomState?.partner && (() => {
        // The icons and colours say it for people who see; this says it for screen readers, and the live words the other person is saying.
        const muted = !micOn && (floor === "free" || floor === "you");
        const key = muted ? "stMuted" : { you: "stYou", you_wait: "stYouWait", them: "stThem", them_wait: "stThemWait" }[floor] || "stFree";
        return (
          <>
            <p className="sr-only" role="status" aria-live="assertive">{t(key, { name: peerWho })}</p>
            {floor === "them" && caption && <p className="them-caption">{t("theySaying", { text: caption })}</p>}
          </>
        );
      })()}
      {inRoom && live && !roomState?.partner && (
        <section className="invite-card" aria-label={t("inviteTitle")}>
          <span className="ico" aria-hidden="true">{ICONS.person}</span>
          <div>
            <strong>{everHad.current ? t("goneWait") : createRef.current && room ? t("inviteTitle") : t("inviteWaiting")}</strong>
            {!everHad.current && <p className="soft" aria-live="polite">{createRef.current && room ? t("inviteWaiting") : t("waitingPartner")}</p>}
            {!everHad.current && createRef.current && room && <button type="button" className="invite-btn" onClick={openInvite}>{t("inviteShareBtn")}</button>}
            <p className="alone-note" role="status">{aloneOk && micOn ? t("aloneMicOnNote") : t("aloneMicOff")}</p>
            {!(aloneOk && micOn) && <button type="button" className="alone-btn" onClick={() => { aloneMuted.current = false; setAloneOk(true); try { clientRef.current?.enableMic(true); } catch { /* not connected */ } setMicOn(true); }}>{t("aloneMicOn")}</button>}
          </div>
        </section>
      )}
      <section className={`sides ${inRoom ? "room" : "solo"} `} aria-label={t("regionLanguages")} hidden={live}>
        <div className="side" data-lang={source} style={colorOf(source)}>
          <LangSelect
            label={inRoom && myName.trim() ? myWho : t("labelISpeak")}
            glyph={ICONS.mic}
            value={source}
            onPick={pickSource}
            allow={onlyStandardLanguages}
            accent={enAccent}
            onAccent={pickAccent}
          />
        </div>
        {inRoom ? (
          <div className="side" data-lang={peerLang || ""} style={colorOf(peerLang)}>
            <div className="pick fixed" aria-live="polite">
              <span className="picker-label">{peerName ? t("nameSpeaks", { name: peerName }) : t("theySpeak")}</span>
              <span className="select">
                <span className="pk-ico" aria-hidden="true">{ICONS.speaker}</span>
                <span className="chosen" lang={peerLang || undefined}>
                  {peerLang ? nativeOf(peerLang) : t("waiting")}
                  {peerLang && nativeOf(peerLang) !== nameOf(peerLang) && <small lang="en">{nameOf(peerLang)}</small>}
                </span>
              </span>
            </div>
          </div>
        ) : (
          <>
          {!live && <button type="button" className="swap-btn" onClick={() => commit(target, source)} disabled={busy} aria-label={t("swapLabel")} title={t("swapLabel")}>{ICONS.swap}</button>}
          <div className="side" data-lang={target} style={colorOf(target)}>
            <LangSelect label={t("labelTheyHear")} glyph={ICONS.speaker} value={target} onPick={pickTarget} allow={onlyStandardLanguages} accent={enAccent} onAccent={pickAccent} />
          </div>
          </>
        )}
      </section>
      {!live && <MultiRow on={multi} main={nameOf(source)} to={inRoom ? (peerLang ? nameOf(peerLang) : t("otherPerson").toLowerCase()) : nameOf(target)} t={t} disabled={busy}
        onToggle={() => { const v = !multi; setMulti(v); try { localStorage.setItem("multiLang", v ? "1" : "0"); } catch { /* ignore */ } }} />}
      {sameSolo && !live && <p className="warn same-note" role="alert">{t("sameSolo", { lang: nameOf(source) })}</p>}

      {settingsBlock}

      <section className={`stage ${inRoom && live ? "with-duo" : ""}`} aria-label={t("regionConversation")}>
        {inRoom && live && (() => {
          const mutedNow = !micOn && (floor === "free" || floor === "you");
          const state = mutedNow ? "off" : floor === "you" ? "talking" : floor === "free" ? "ready" : "";
          const midState = floor === "you_wait" ? "busy" : floor === "them_wait" ? "play" : "";
          return (
            <div className="duo" role="group" aria-label={t("railLabel")}>
              <div className={`duo-card me ${state}`}>
                <span className="avatar" aria-hidden="true">{initialOf(myName) || ICONS.mic}{mutedNow && <i className="mbadge">{ICONS.micOff}</i>}</span>
                <strong>{myName.trim() || t("railYou")}</strong>
                <small lang={source}>{nativeOf(source)}</small>
              </div>
              <div className={`duo-mid ${midState || (mutedNow ? "muted" : floor)}`}><span className="pill"><span className="chip" aria-hidden="true">{midState === "play" ? ICONS.speaker : midState === "busy" ? ICONS.swap : mutedNow ? ICONS.micOff : floor === "them" ? ICONS.voice : ICONS.mic}</span><span className="word">{midState === "busy" ? t("translatingNow") : midState === "play" ? t("bandPlay") : mutedNow ? t("bandMuted") : floor === "them" ? t("bandThem") : floor === "you" ? t("bandYou") : t("bandFree")}</span></span></div>
              <div className={`duo-card peer ${floor === "them" ? "talking" : ""} ${roomState?.partner ? "" : "away"}`}>
                <span className="avatar" aria-hidden="true">{initialOf(peerName) || ICONS.person}</span>
                <strong>{peerName || t("railThem")}</strong>
                <small lang={peerLang || undefined}>{peerLang ? nativeOf(peerLang) : t("waiting")}</small>
              </div>
            </div>
          );
        })()}
        {!inRoom && (
          <>
          {live && <ol className="phases" aria-live="polite">
            {PHASES.map((p) => (
              <li key={p} className={live && phase === p ? "on" : ""} aria-current={live && phase === p ? "step" : undefined}>
                <span className="ico" aria-hidden="true">{PHASE_ICON[p]}</span>
                {t(p)}
              </li>
            ))}
          </ol>}
          </>
        )}

        {live && log.length > 0 && (
          <button type="button" className="copy-chat" onClick={() => copy("chat", chatText())} aria-label={t("copyChat")} title={t("copyChat")}>
            {copied === "chat" ? ICONS.check : ICONS.copy}
          </button>
        )}
        <div className="transcript" ref={listRef} role="log" aria-live="polite" aria-label={t("regionTranscript")} tabIndex={0}>
          {log.length === 0 && !interim ? (
            <div className="empty">
              {live && !inRoom && (
                <div className="call-hint">
                  <strong lang={source}>{nativeOf(source)} <i aria-hidden="true">→</i> <span lang={target}>{nativeOf(target)}</span></strong>
                  <span>{t("callHint")}</span>
                </div>
              )}
              <details className="how">
              <summary><span className="how-ico" aria-hidden="true">{ICONS.info}</span>{t("howItWorks")}</summary>
              <ol>
                {inRoom ? (
                  <>
                    <li>{t("roomStep1")}</li>
                    <li>{t("roomStep2")}</li>
                    <li>{t("roomStep3")}</li>
                  </>
                ) : (
                  <>
                    <li>{t("soloStep1")}</li>
                    <li>{t("soloStep2")}</li>
                    <li>{t("soloStep3")}</li>
                  </>
                )}
              </ol>
              {!live && <p className="privacy">{t(engine === "direct" ? "privacyDirect" : "privacy")}</p>}
              </details>
            </div>
          ) : (
            log.filter((x) => String(x.original || "").trim() || String(x.translated || "").trim()).map((x) => (  // update JA: an empty line is never shown
              <article
                className={`turn ${inRoom ? x.who : "solo"}`}
                key={x.id}
                data-lang={x.from || ""}
                data-side={(inRoom ? x.who === "me" : x.from === source || !x.from) ? "a" : "b"}
                style={colorOf(x.from)}
              >
                {inRoom && <p className="who">{x.who === "me" ? myWho : peerName || t("other")}</p>}
                <p className="orig" lang={x.from || undefined}><small lang="en">{name(x.from)}</small>{x.original}</p>
                {x.translated ? (
                  <p className="trans" lang={x.to || undefined}><small lang="en">{name(x.to)}</small>{x.translated}</p>
                ) : inRoom && x.who === "peer" && !roomState?.partner ? (
                  <p className="trans pending failed"><span className="ico" aria-hidden="true">{ICONS.wifiOff}</span>{t("pendingPeerLost", { name: peerWho })}</p>
                ) : x.engine === "standard" && waitedFor(x) > 30000 ? (
                  <p className="trans pending failed"><span className="ico" aria-hidden="true">{ICONS.warn}</span>{t("pendingFailed")}</p>
                ) : x.engine === "standard" && !offline && slowNote({ phase: "processing", waitedMs: waitedFor(x) }) ? (
                  <p className="trans pending slow" role="status"><span className="spin" aria-hidden="true" />{t("slowTranslating")}</p>
                ) : (
                  <p className="trans pending"><span className="spin" aria-hidden="true" />{t("translatingNow")}</p>
                )}
                {showDelays && (
                  <p className="delay">
                    <b>{x.engine === "direct" ? t("engineDirect") : t("engineStandard")}</b>
                    {x.delay != null && <> · {t(x.basis === "start" ? "delayFromStart" : "delayFromStop", { s: x.delay.toFixed(1) })}</>}
                  </p>
                )}
                {showDelays && x.parts && (
                  <p className="delay parts">
                    {t("delayParts", { r: x.parts.recognise.toFixed(1), w: x.parts.wait.toFixed(1), t: x.parts.translate.toFixed(1), v: x.parts.voice.toFixed(1) })}
                  </p>
                )}
              </article>
            ))
          )}
          {dropped.map((d) => (
            <p key={d.id} className="dropped" role="status">
              {t(d.kind === "resent" ? "resumeResent" : d.kind === "lost" ? "resumeLost" : d.kind === "repeat" ? (d.text ? "resumeRepeat" : "resumeRepeatBlind") : d.kind === "peercut" ? "peerCut" : d.kind === "notinpair" ? "notInPair" : d.kind === "unsupported" ? "unsupportedLang" : d.kind === "notranslation" ? (d.text ? "noTranslation" : "noTranslationBlind") : d.kind === "unclear" ? "unclearHeard" : d.kind === "quiet" ? "quietHeard" : "droppedEcho", { text: d.text, a: nameOf(source), b: nameOf(target) })}
              <button type="button" onClick={() => setDropped((list) => list.filter((x) => x.id !== d.id))} aria-label={t("dismiss")} title={t("dismiss")}>×</button>
            </p>
          ))}
          {interim && <p className="interim">{interim}</p>}
          {liveTr && <p className="interim live-tr" aria-live="off">{t("liveTranslation", { text: liveTr })}</p>}
        </div>
      </section>

      {!live && log.length > 0 && (
        <button className="savechat" onClick={() => copy("chat", chatText())}>
          {copied === "chat" ? t("copied") : t("copyChat")}
        </button>
      )}

      {!live && <p className="build-stamp" title="English accents; noise filter off by default; calmer set-up page; More languages: unlisted languages get the alert">Page version: 29 Dec 2026, update JI{REGION_TAG}</p>}
      <footer className="controls">
        <div className="actions">
        {!live ? (
          inRoom ? (
            <>
              {invite?.state === "waiting" && (
                <p className="invite" aria-live="polite">
                  {invite.partner_name ? t("waitingForNamed", { who: invite.partner_name, them: name(invite.partner_lang), me: name(source) }) : t("waitingFor", { them: name(invite.partner_lang), me: name(source) })}
                </p>
              )}
              {sameAsPartner && <p className="warn" role="alert">{t("sameLangHint", { who: invite.partner_name || t("otherPerson"), lang: name(invite.partner_lang) })}</p>}
              {invite?.state === "open" && urlRoom() && (
                <p className="warn" role="alert">{t("linkExpired")}</p>
              )}
              {invite?.state === "full" && (
                <p className="warn" role="alert">{t("linkFull")}</p>
              )}
              {invite?.state === "invalid" && urlRoom() && (
                <p className="warn" role="alert">{t("linkInvalid")}</p>
              )}
              <button
                className="start"
                onClick={startFromRoom}
                disabled={busy || sameAsPartner || pairBlocked || modelBlocked}
              >
                {busy
                  ? t("connectingLong")
                  : invite?.state === "waiting" || (linkCode.current && !invite)
                    ? t("join")
                    : ["full", "open", "invalid"].includes(invite?.state) && urlRoom()
                      ? t("startNew")
                      : t("startRoom")}
              </button>
              {conn === "connecting" && <button type="button" className="cancel-connect" onClick={cancelConnect}>{t("cancelConnect")}</button>}
            </>
          ) : (
            <>
              <button className="start" onClick={connect} disabled={busy || sameSolo || pairBlocked || modelBlocked}>
                {busy ? t("connectingLong") : t("startSolo")}
              </button>
              {conn === "connecting" && <button type="button" className="cancel-connect" onClick={cancelConnect}>{t("cancelConnect")}</button>}
            </>
          )
        ) : (
          <>
            {!inRoom && sameSolo && <p className="warn same-note" role="alert">{t("sameSolo", { lang: nameOf(source) })}</p>}
            {!inRoom && (
              <div className={`solo-auto ${micStateKey}`} role="group" aria-label={t("callControls")}>
                <div className="pair-row">
                  <div className={`pair-side${heardRecently && heard.lang === source ? " heard" : ""}`} data-lang={source} style={colorOf(source)}>
                    <LangSelect label={t("labelISpeak")} glyph={ICONS.mic} value={source} onPick={pickSource} accent={enAccent} onAccent={pickAccent} />
                  </div>
                  <button type="button" className="swap-btn live-swap" onClick={() => commit(target, source)} aria-label={t("swapLabel")} title={t("swapLabel")}>{ICONS.swap}</button>
                  <div className={`pair-side${heardRecently && heard.lang === target ? " heard" : ""}`} data-lang={target} style={colorOf(target)}>
                    <LangSelect label={t("labelTheyHear")} glyph={ICONS.speaker} value={target} onPick={pickTarget} accent={enAccent} onAccent={pickAccent} />
                  </div>
                </div>
              </div>
            )}
            <nav className="callbar" aria-label={t("callControls")}>
              {!inRoom && (
                <div className="auto-mic">
                  <button
                    type="button"
                    className={`automic ${micStateKey}`}
                    style={{ "--lvl": 0 }}
                    ref={levelEl}
                    aria-pressed={rec === null}
                    aria-label={`${rec === null ? t("cbUnmute") : t("cbMute")}. ${micStateText}`}
                    title={rec === null ? t("cbUnmute") : t("cbMute")}
                    disabled={busy || sameSolo}
                    onClick={toggleSoloMic}
                  >
                    <span className="ring" aria-hidden="true" />
                    <span className="ring r2" aria-hidden="true" />
                    <span className="disc" aria-hidden="true">{rec === null ? ICONS.micOff : ICONS.mic}</span>
                  </button>
                  <p className="mic-status" role="status" aria-live="polite">{micStateText}</p>
                </div>
              )}
              {inRoom && (
              <button
                className={`cb cb-mic ${micOn ? "" : "off"} ${holding ? "holding" : ""}`}
                onClick={micClick}
                onPointerDown={() => pttStart(350)}
                onPointerUp={pttEnd}
                onPointerCancel={pttEnd}
                onPointerLeave={pttEnd}
                onContextMenu={(e) => e.preventDefault()}
                aria-pressed={!micOn}
                aria-label={micOn ? t("tipMute") : t("tipUnmute")}
                title={micOn ? t("tipMute") : t("tipUnmute")}
              >
                <span className="disc">{micOn ? ICONS.mic : ICONS.micOff}</span>
                <span className="cb-label">{holding ? t("cbTalking") : micOn ? t("cbMute") : t("cbUnmute")}</span>
              </button>
              )}
              {menu && <div className="tb-scrim" onClick={() => setMenu(null)} />}
              {inRoom && (
                <>
                  <span className="cb-wrap">
                    <button type="button" className="cb" aria-haspopup="listbox" aria-expanded={menu === "lang"} onClick={() => setMenu(menu === "lang" ? null : "lang")} title={t("myLang")} aria-label={`${t("cbLang")}: ${t("myLang")}`}>
                      <span className="disc code" lang={source}>{{ en: "EN", hi: "हिं", te: "తె" }[source] || String(source).toUpperCase()}</span>
                      <span className="cb-label">{t("cbLang")}</span>
                    </button>
                    {menu === "lang" && (<ul className="tb-menu up" role="listbox" aria-label={t("myLang")}>
                  {LANGUAGES.filter((l) => (onlyStandardLanguages ? onlyStandardLanguages(l) : true) || l.code === source).map((l) => (
                    <li key={l.code}>
                      <button type="button" role="option" aria-selected={l.code === source} className={l.code === source ? "on" : ""} onClick={() => { if (l.code !== source) pickSource(l.code); setMenu(null); }}>
                        <span className="tick" aria-hidden="true">{l.code === source ? "✓" : ""}</span>
                        <span lang={l.code}>{l.native}</span>{l.native !== l.name && <small>{l.name}</small>}
                      </button>
                    </li>
                  ))}
                </ul>)}
                  </span>
                </>
              )}
                  {/* update GR: the voice is chosen on the start page only, not during a call */}
                  {directOn && providersList.length > 1 && (
                    <span className="cb-wrap">
                      <button type="button" className="cb" aria-haspopup="listbox" aria-expanded={menu === "model"} onClick={() => setMenu(menu === "model" ? null : "model")} title={t("liveModel")} aria-label={t("liveModel")}>
                        <span className="disc code">{liveModel === "openai" ? "AI" : "G"}</span>
                        <span className="cb-label">{t("cbModel")}</span>
                      </button>
                      {menu === "model" && (<ul className="tb-menu up" role="listbox" aria-label={t("liveModel")}>
                        <li className="tb-head">{t("liveModel")}</li>
                        {providersList.map((m) => (
                          <li key={m}>
                            <button type="button" role="option" aria-selected={m === liveModel} className={m === liveModel ? "on" : ""} disabled={!modelTakes(m)} onClick={() => switchLiveModel(m)}>
                              <span className="tick" aria-hidden="true">{m === liveModel ? "✓" : ""}</span>
                              {m === "openai" ? "OpenAI" : "Gemini"}{!modelTakes(m) && <span className="why">{t("liveCannot", { lang: lacking(m) })}</span>}
                            </button>
                          </li>
                        ))}
                      </ul>)}
                    </span>
                  )}
                  {!directOn && (
                    <span className="cb-wrap">
                      <button type="button" className={`cb cb-multi${multi ? " multi-on" : ""}`} aria-haspopup="dialog" aria-expanded={menu === "multi"} onClick={() => setMenu(menu === "multi" ? null : "multi")}
                        title={t("multiTitle")} aria-label={`${t("multiTitle")}: ${multi ? t("hpOn") : t("hpOff")}`}>
                        <span className="disc">{ICONS.globe}</span>
                        <span className="cb-label">{t("cbMulti")}</span>
                      </button>
                      {menu === "multi" && (
                        <div className="tb-menu up multi-pop" role="dialog" aria-label={t("multiTitle")}>
                          <button type="button" role="switch" aria-checked={multi} className={`multi-switch${multi ? " on" : ""}`} disabled={restarting} onClick={toggleMultiInCall}>
                            <span className="multi-ico" aria-hidden="true">{ICONS.globe}</span>
                            <b>{t("multiTitle")}</b>
                            <span className="multi-track" aria-hidden="true"><i /></span>
                          </button>
                          <small className="multi-note" role="status">{multi ? t("multiOn", { main: nameOf(source), to: inRoom ? (peerLang ? nameOf(peerLang) : t("otherPerson").toLowerCase()) : nameOf(target) }) : t("multiOffNote", { main: nameOf(source) })}</small>
                          <button type="button" className="multi-done" onClick={() => setMenu(null)}>{t("menuDone")}</button>
                        </div>
                      )}
                    </span>
                  )}
                  <span className="cb-wrap">
                    <button type="button" className="cb" aria-haspopup="listbox" aria-expanded={menu === "pause"} onClick={() => setMenu(menu === "pause" ? null : "pause")} title={t("waitAfter")} aria-label={`${t("cbSpeed")}: ${t("waitAfter")}`}>
                      <span className="disc">{ICONS.timer}</span>
                      <span className="cb-label">{t("cbSpeed")}</span>
                    </button>
                    {menu === "pause" && (<ul className="tb-menu up right" role="listbox" aria-label={t("waitAfter")}>
                  <li className="tb-head">{t("patienceLabel")}</li>
                  {SPEED_LEVELS.map((level) => (
                    <li key={level}>
                      <button type="button" role="option" aria-selected={patience === level} className={patience === level ? "on" : ""} onClick={() => choosePatience(level)}>
                        <span className="tick" aria-hidden="true">{patience === level ? "✓" : ""}</span>{timerLabel(level, t)}
                      </button>
                    </li>
                  ))}
                  <li className="tb-custom"><span className="tick" aria-hidden="true">{isCustom(patience) ? "✓" : ""}</span>{t("timerCustom")} <CustomMs value={patience} onChange={choosePatience} t={t} /></li>
                  <li className="tb-done"><button type="button" onClick={() => setMenu(null)}>{t("menuDone")}</button></li>
                </ul>)}
                  </span>
              {inRoom && room && (
                <button className="cb" onClick={openInvite} title={t("tipShare")} aria-label={t("tipShare")}>
                  <span className="disc">{ICONS.invite}</span>
                  <span className="cb-label">{copied === "invite" ? t("copied") : t("cbShare")}</span>
                </button>
              )}
              {inRoom ? (
                <span className="cb-wrap">
                  <button type="button" className="cb" aria-haspopup="menu" aria-expanded={menu === "more"} onClick={() => setMenu(menu === "more" ? null : "more")} title={t("cbMore")} aria-label={t("cbMore")}>
                    <span className="disc">{ICONS.more}</span>
                    <span className="cb-label">{t("cbMore")}</span>
                  </button>
                  {menu === "more" && (
                    <ul className="tb-menu up right" role="menu" aria-label={t("cbMore")}>
                      <li><button type="button" role="menuitem" onClick={() => { setMenu(null); setDebugOpen(true); }}><span className="tick" aria-hidden="true" />{t("historyTitle")}</button></li>
                      {log.length > 0 && <li><button type="button" role="menuitem" onClick={() => { copy("chat", chatText()); setMenu(null); }}><span className="tick" aria-hidden="true" />{t("copyChat")}</button></li>}
                      <li><button type="button" role="menuitemcheckbox" aria-checked={sameRoom} className={sameRoom ? "stack on" : "stack"} onClick={() => toggleSameRoom(!sameRoom)}><span className="tick" aria-hidden="true">{sameRoom ? "✓" : ""}</span>{t("sameRoom")}<small>{t("sameRoomTip")}</small></button></li>
                      <li><button type="button" role="menuitemcheckbox" aria-checked={micFilter} className={micFilter ? "on" : ""} title={t("nfHelp")} onClick={() => chooseMicFilter(!micFilter)}><span className="tick" aria-hidden="true">{micFilter ? "✓" : ""}</span>{t("nfLabel")}</button></li>
                      <li><button type="button" role="menuitemcheckbox" aria-checked={bigText} className={bigText ? "on" : ""} onClick={() => setBigText(!bigText)}><span className="tick" aria-hidden="true">{bigText ? "✓" : ""}</span>{t("bigText")}</button></li>
                      <li><button type="button" role="menuitem" onClick={() => { setMenu(null); const el = document.getElementById("settings-panel"); if (el) el.open = true; }}><span className="tick" aria-hidden="true" />{t("techDetails")}</button></li>
                    </ul>
                  )}
                </span>
              ) : (
              <button className="cb" onClick={openSettings} title={t("tipSettings")} aria-label={`${t("settings")}: ${t("tipSettings")}`}>
                <span className="disc">{ICONS.gear}</span>
                <span className="cb-label">{t("settings")}</span>
              </button>
              )}
              {!inRoom && (
              <span className="cb-wrap">
                <button className="cb cb-net" onClick={() => setSignalTip(true)} title={t(`signal_${quality}`)} aria-label={`${t("cbNetwork")}: ${t(`signal_${quality}`)}`}>
                  <span className="disc"><span className={`signal ${quality}`} aria-hidden="true"><i /><i /><i /><i /></span></span>
                  <span className="cb-label">{t("cbNetwork")}</span>
                </button>
                {signalTip && <span className="signal-tip up" role="status">{t(`signal_${quality}`)}</span>}
              </span>
              )}
              <button className={`cb ${inRoom ? "cb-leave" : "cb-end"}`} onClick={() => (inRoom ? setConfirmLeave(true) : endCall())} title={inRoom ? t("tipLeave") : t("tipStop")} aria-label={inRoom ? t("tipLeave") : t("tipStop")}>
                {inRoom ? (
                  <>
                    <span className="disc">{ICONS.hangup}</span>
                    <span className="cb-label">{t("cbLeave")}</span>
                  </>
                ) : (
                  <span className="end-word">{t("stopSolo")}</span>
                )}
              </button>
            </nav>
          </>
        )}
        </div>
      </footer>

      {confirmLeave && createPortal(
        <div className="leave-backdrop" onClick={() => setConfirmLeave(false)}>
          <div className="leave-dialog" role="alertdialog" aria-modal="true" aria-labelledby="leave-title" onClick={(e) => e.stopPropagation()}>
            <strong id="leave-title">{t("leaveTitle")}</strong>
            <p>{inRoom && roomState?.partner ? t("leaveRoom") : t("leaveSolo")}</p>
            <div className="leave-actions">
              <button type="button" className="stay" autoFocus onClick={() => setConfirmLeave(false)}>{t("leaveStay")}</button>
              <button type="button" className="go" onClick={() => { setConfirmLeave(false); endCall(); }}>{t("cbLeave")}</button>
            </div>
          </div>
        </div>,
        document.body
      )}
      {inRoom && live && !roomState?.partner && everHad.current && !goneSeen && !confirmLeave && createPortal(
        <div className="leave-backdrop">
          <div className="leave-dialog gone-dialog" role="alertdialog" aria-modal="true" aria-labelledby="gone-title">
            <span className="gone-ico" aria-hidden="true">{roomState?.gone === "left" ? ICONS.leave : ICONS.wifiOff}</span>
            <strong id="gone-title">{t(roomState?.gone === "left" ? "peerLeft" : "peerLostShort", { name: peerWho })}</strong>
            <p>{t("goneWait")}</p>
            <div className="leave-actions">
              <button type="button" className="stay" autoFocus onClick={() => setGoneSeen(true)}>{t("goneStay")}</button>
              <button type="button" className="go" onClick={endCall}>{t("goneEnd")}</button>
            </div>
          </div>
        </div>,
        document.body
      )}
      {inviteSheet && createPortal(
        <div className="leave-backdrop" onClick={() => setInviteSheet(false)}>
          <div className="leave-dialog invite-sheet" role="dialog" aria-modal="true" aria-labelledby="invite-sheet-title" onClick={(e) => e.stopPropagation()}
            onKeyDown={(e) => { if (e.key === "Escape") setInviteSheet(false); }}>
            <strong id="invite-sheet-title">{t("inviteTitle")}</strong>
            <div className="invite-code-big" aria-label={`${t("codeWord")}: ${showCode(room)}`}>
              <small>{t("codeWord")}</small><b>{showCode(room)}</b>
            </div>
            <p className="invite-link">{inviteLink(room, source)}</p>
            <div className="leave-actions invite-three">
              <button type="button" className="stay" onClick={copyCode}>{t("copyCode")}</button>
              <button type="button" className="stay" onClick={copyLink}>{t("copyLink")}</button>
              <button type="button" className="go" onClick={shareInvite}>{t("shareInvite")}</button>
            </div>
            <p className="sheet-note" role="status" aria-live="polite">{sheetNote}</p>
            <button type="button" className="sheet-close" onClick={() => setInviteSheet(false)}>{t("closeSheet")}</button>
          </div>
        </div>,
        document.body
      )}
      {nameDialog && createPortal(
        <div className="leave-backdrop">
          <form className="leave-dialog name-dialog" role="dialog" aria-modal="true" aria-labelledby="name-title" onClick={(e) => e.stopPropagation()}
            onSubmit={(e) => { e.preventDefault(); saveNameDialog(); }}
            onKeyDown={(e) => { if (e.key === "Escape") backToOneDevice(); }}
            >
            <button type="button" className="dlg-x" onClick={backToOneDevice} aria-label={t("closeSheet")} title={t("closeSheet")}>×</button>
            <strong id="name-title">{t("nameTitle")}</strong>
            <p>{t("nameAskBody")}</p>
            <span className="picker-label">{t("yourName")}</span>
            <input
              type="text"
              value={nameDraft}
              onChange={(e) => setNameDraft(e.target.value.slice(0, 24))}
              maxLength={24}
              autoComplete="given-name"
              enterKeyHint="done"
              placeholder={t("yourNameHint")}
              aria-label={t("yourName")}
              ref={(el) => { if (el && !el.dataset.f) { el.dataset.f = "1"; setTimeout(() => el.focus(), 50); } }}
            />
            {invite?.state === "waiting" && <label className="dlg-field">
              <span className="picker-label">{t("iSpeak")}</span>
              <select value={langDraft} onChange={(e) => { langChangedInDialog.current = true; setLangDraft(e.target.value); }} aria-label={t("iSpeak")}>
                {LANGUAGES.filter((l) => l.code === langDraft || (invite?.engine === "standard" ? STANDARD_CODES.includes(l.code) : invite?.engine === "direct" ? offeredIn(l.code, "direct", liveModel) : true)).map((l) => (
                  <option key={l.code} value={l.code}>{l.native === l.name ? l.name : `${l.native} (${l.name})`}</option>
                ))}
              </select>
            </label>}
            <label className="dlg-field">
              <span className="picker-label">{t("patienceLabel")}</span>
              <TimerSelect value={speedDraft} onChange={setSpeedDraft} t={t} label={t("patienceLabel")} />
            </label>
            {((speedDraft >= 2 && speedDraft < CUSTOM_MIN) || speedDraft >= 600) && <small className="soft">{t("speedHint")}</small>}
            {invite?.state === "waiting" && invite.partner_lang === langDraft && <small className="need-note" role="status">{t("sameLangHint", { who: invite.partner_name || t("otherPerson"), lang: name(langDraft) })}</small>}
            <div className="leave-actions">
              <button type="submit" className="go" disabled={!nameDraft.trim() || (invite?.state === "waiting" && invite.partner_lang === langDraft)}>{t("nameContinue")}</button>
            </div>
          </form>
        </div>,
        document.body
      )}
      <audio ref={audioRef} autoPlay onPause={onVoicePaused} />
    </main>
  );
}
