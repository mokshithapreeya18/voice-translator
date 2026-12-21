import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { PipecatClient } from "@pipecat-ai/client-js";
import { SmallWebRTCTransport, WavMediaManager } from "@pipecat-ai/small-webrtc-transport";
import { tr } from "./strings.js";
import { LANGUAGES, colorOf, isLive, nameOf, nativeOf } from "./languages.js";

// Development only (npm run dev, ?media=wav): skips a browser-library download that the sandbox cannot reach.
// Removed from the production build.
const TEST_WAV = import.meta.env.DEV && new URLSearchParams(window.location.search).get("media") === "wav";
const MAX_RETRIES = 6; // automatic reconnect attempts after a dropped call (each waits a little longer, up to 6 s)
const BOT_URL = (import.meta.env.VITE_BOT_URL || "http://localhost:7860").replace(/\/$/, "");

// One device: the language being spoken now and the language it is translated into. Two cards, and the person taps
// the card of whoever is about to speak: the same as the talk buttons on Google Translate and Pocketalk.
const speakingPair = (l) => (l.side === 1 ? [l.target, l.source] : [l.source, l.target]);

// One language list for every picker (see languages.js). A dropdown scales to any number of languages, and the
// phone's own list opens for it. Each language has its own colour, used again on the speaker buttons and the bubbles.
function LangSelect({ label, value, onPick, allow }) {
  const list = LANGUAGES.filter((l) => !allow || allow(l) || l.code === value);
  return (
    <label className="pick" data-lang={value} style={colorOf(value)}>
      <span className="picker-label">{label}</span>
      <span className="select">
        <span className="chosen" lang={value}>{nativeOf(value)}{nativeOf(value) !== nameOf(value) && <small lang="en">{nameOf(value)}</small>}</span>
        <select value={value} onChange={(e) => onPick(e.target.value)} aria-label={label}>
          {list.map((l) => (
            <option key={l.code} value={l.code}>{l.native === l.name ? l.name : `${l.native} (${l.name})`}</option>
          ))}
        </select>
      </span>
    </label>
  );
}

const MIC_OFF = (
  <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
    <rect x="9" y="3" width="6" height="11" rx="3" fill="currentColor" stroke="none" />
    <path d="M5 11a7 7 0 0 0 14 0M12 18v3M4 4l16 16" />
  </svg>
);
const MIC = (
  <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
    <rect x="9" y="3" width="6" height="11" rx="3" fill="currentColor" stroke="none" />
    <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
  </svg>
);

const CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"; // no 0/O or 1/I: easy to read out loud
const newCode = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), (n) => CODE_ALPHABET[n % CODE_ALPHABET.length]).join("");
const cleanCode = (raw) => String(raw || "").toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 8);
const validCode = (c) => c.length >= 4 && c.length <= 8;
const inviteLink = (code, from) =>
  `${window.location.origin}${window.location.pathname}?room=${code}${from ? `&from=${from}` : ""}`;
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
const PHASES = ["listening", "processing", "speaking"];

// The language of the page (what the person says they speak). Read by explain(), which lives outside the component.
let uiLang = "en";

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
  if (/room_gone/i.test(msg)) return "This conversation has ended or the link is old. Ask for a new link, or start your own conversation.";
  if (/room_full/i.test(msg)) return "This conversation already has two people. Ask for a new code.";
  if (/engine_mismatch/i.test(msg)) return "This conversation uses the other engine, chosen by the person who started it. Press Join again.";
  if (/room code is not valid/i.test(msg)) return "That code is not valid. Use 4 to 8 letters or numbers.";
  if (/restart_needed/i.test(msg))
    return "That language needs a new call. Press Stop, choose the language and press Start again.";
  if (/too_many_sessions/i.test(msg))
    return "You have started many conversations in the last hour. Please wait a little before starting another one.";
  if (/server_busy|\b503\b|service unavailable/i.test(msg))
    return "The free server is busy with other conversations. Try again in a minute.";
  if (/429|rate.?limit|quota|too many requests/i.test(msg))
    return "A free service limit was reached. Wait a moment and try again.";
  if (/deepgram|speech recognition/i.test(msg))
    return "Speech recognition could not connect. Press Start to try again. If it keeps happening, the free service may be at its limit.";
  if (/failed to fetch|networkerror|load failed|timeout|timed out/i.test(msg))
    return "Could not reach the server. The free server may be waking up (it can take up to a minute). Check your connection and press Start again.";
  return `Something went wrong: ${msg || "unknown error"}. Press Start to try again.`;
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
      return [...state, { id: action.id, who: action.who, original: action.text, translated: "", from: action.lang, to: null, delay: null, engine: action.engine || "standard" }];
    }
    case "translation": {
      const i = lastOf(action.who);
      if (i < 0) return state;
      const t = state[i];
      return patch(i, { translated: t.translated ? `${t.translated} ${action.text}` : action.text, to: action.lang });
    }
    case "latency": {
      for (let i = state.length - 1; i >= 0; i--) {
        if (state[i].who === action.who && state[i].delay == null) return patch(i, { delay: action.secs, basis: action.basis === "start" ? "start" : "stop", parts: action.parts || null });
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

export default function App() {
  const [mode, setMode] = useState(() => (urlRoom() || urlWantsRoom() ? "room" : "solo"));
  const [source, setSource] = useState("en");
  const [target, setTarget] = useState("hi"); // one device: the right-hand card. Two devices: not used (the other person's language comes from the server)
  const [patience, setPatience] = useState(() => {
    try { const v = localStorage.getItem("patience"); return v === "0" ? 0 : v === "2" ? 2 : v === "3" ? 3 : 1; } catch { return 1; }
  }); // how long to wait when the speaker pauses: 0 short, 1 normal, 2 long. People speak at very different speeds.
  const [engine, setEngine] = useState(() => {
    if (import.meta.env.DEV && new URLSearchParams(window.location.search).get("engine") === "direct") return "direct"; // development preview only
    return "standard"; // never remembered: every visit starts with Cascading, and speech-to-speech only runs if it is tapped this time
  }); // "standard": recogniser + translator + voice. "direct": one speech-to-speech model.
  const [notice, setNotice] = useState(() =>
    import.meta.env.DEV && new URLSearchParams(window.location.search).get("notice") ? tr("en", "directFailed_limit") : ""
  ); // why the engine is not the one that was chosen
  const [side, setSide] = useState(0); // one device: which card is speaking now. 0 = left ("I speak"), 1 = right ("They speak")
  const [sameRoom, setSameRoom] = useState(false); // two devices in one room
  const [conn, setConn] = useState("idle");
  const [phase, setPhase] = useState("listening");
  const phaseRef = useRef("listening");
  phaseRef.current = phase;
  const [micOn, setMicOn] = useState(true);

  const [interim, setInterim] = useState("");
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
  const [invite, setInvite] = useState(null); // what the server says about the code in the link: {state, partner_lang}
  const [leftNote, setLeftNote] = useState(false);
  const [peerLink, setPeerLink] = useState("good"); // the other person's connection, as seen by the server
  const [savedMax, setSavedMax] = useState(30); // how many seconds the server keeps of what is said out of turn
  const [dropped, setDropped] = useState([]); // words the server set aside as an echo: shown so nothing is lost silently
  const [saved, setSaved] = useState(""); // two devices: "saving" | "full" while what I say out of turn is being kept
  const [caption, setCaption] = useState(""); // two devices: the words the other person is saying right now
  const startedLive = useRef(true); // was the language at the start one the streaming recogniser handles?
  const captionTimer = useRef(null);
  const hadPartner = useRef(false);
  const presetFor = useRef("");
  const engineSwitched = useRef(false); // the engine was already changed once to follow the room's creator
  const engineFailed = useRef(false); // Speech-to-speech stopped working in this call: a reconnect says so, so the room can carry on with Cascading
  const createRef = useRef(false); // true only for the person who starts a conversation; joining never creates a room
  const linkCode = useRef(urlRoom()); // the code this page was opened with (an invite); a host starts without one

  const clientRef = useRef(null);
  const audioRef = useRef(null);
  const listRef = useRef(null);
  const langsRef = useRef({});
  const modeRef = useRef(mode);
  const engineRef = useRef(engine);
  const noticed = useRef(false);
  const roomRef = useRef("");
  const endedByUser = useRef(false);
  const retries = useRef(0);       // automatic reconnect attempts since the last good start
  const connectRef = useRef(null);
  const retryTimer = useRef(null);
  const lastN = useRef(0);          // the newest numbered line of a two-person conversation this page has seen
  const connRef = useRef("disconnected");
  const resumeRef = useRef(null);  // the sentence that was in the middle of being translated when the connection dropped
  const wasLive = useRef(false);   // a call is (or was a moment ago) running: used to reconnect as soon as the network is back
  const forcing = useRef(false);   // we are closing a dead connection on purpose, so its disconnect must not start another retry
  const [retrying, setRetrying] = useState(0); // 0 = not reconnecting, otherwise the attempt number
  const waitTimer = useRef(null);
  const idRef = useRef(0);

  const inRoom = mode === "room";
  uiLang = source;
  const [server, setServer] = useState("waking"); // the free server sleeps when idle: wake it as soon as the page opens
  const endReason = useRef(""); // set when the server ends the call on purpose: "idle" (nobody spoke) or "max"
  const t = (key, vars) => tr(source, key, vars);
  const [offline, setOffline] = useState(() => typeof navigator !== "undefined" && navigator.onLine === false);
  // A note about the engine is a heads-up, not a blocker: it goes away by itself. Errors stay until they are closed.
  useEffect(() => {
    if (!notice) return undefined;
    const id = setTimeout(() => setNotice(""), 15000);
    return () => clearTimeout(id);
  }, [notice]);
  useEffect(() => {
    const down = () => setOffline(true);
    const up = () => {
      setOffline(false);
      // The network is back. Do not wait for the browser to notice the dead connection (that can take half a minute):
      // if a call was running or a retry was waiting for the network, start a fresh connection right now.
      if (wasLive.current && !endedByUser.current && connRef.current !== "connecting") {
        clearTimeout(retryTimer.current);
        const old = clientRef.current;
        rememberUnfinished();
        (async () => {
          if (old) {
            forcing.current = true;
            try { await old.disconnect(); } catch { /* it was dead already */ }
            await new Promise((ok) => setTimeout(ok, 150));
            forcing.current = false;
          }
          retries.current = 0;
          setRetrying(1);
          // The free server may have gone to sleep meanwhile: wait until it answers (up to 90 s) instead of failing fast.
          const began = Date.now();
          while (Date.now() - began < 90000 && !endedByUser.current) {
            try { const r = await fetch(`${BOT_URL}/health`, { cache: "no-store" }); if (r.ok) break; } catch { /* still waking or offline */ }
            await new Promise((ok) => setTimeout(ok, 2000));
          }
          if (!endedByUser.current && navigator.onLine !== false) connectRef.current?.(true);
        })();
      }
    };
    window.addEventListener("offline", down);
    window.addEventListener("online", up);
    return () => { window.removeEventListener("offline", down); window.removeEventListener("online", up); };
  }, []);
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
    setSide(1);
    const demoDirect = new URLSearchParams(window.location.search).get("demo") === "direct";
    if (demoDirect) { engineRef.current = "direct"; setEngine("direct"); if (modeRef.current !== "room") setRoomState({ type: "room", engine: "direct" }); }
    if (modeRef.current === "room") { setRoom("K7M2QX"); roomRef.current = "K7M2QX"; setRoomState({ type: "room", partner: true, partner_lang: "hi" }); }
    const say = (who, from, to, original, translated, delay) => {
      const id = ++idRef.current;
      dispatch({ type: "original", who, id, text: original, lang: from, engine: engineRef.current });
      dispatch({ type: "translation", who, text: translated, lang: to });
      dispatch({ type: "latency", who, secs: delay, basis: new URLSearchParams(window.location.search).get("demo") === "direct" ? "start" : "stop" });
    };
    say("me", "en", "hi", "Where is the nearest pharmacy?", "सबसे नज़दीकी दवा की दुकान कहाँ है?", 1.9);
    say("peer", "hi", "en", "सीधे जाइए, फिर दाएँ मुड़िए।", "Go straight, then turn right.", 2.2);
    say("me", "en", "hi", "How far is it from here?", "यहाँ से यह कितनी दूर है?", 1.7);
  }, []);
  useEffect(() => { document.documentElement.lang = source; document.title = tr(source, "title"); }, [source]);
  const peerLang = roomState?.partner_lang || null;
  langsRef.current = { source, target, side, sameRoom, patience };
  modeRef.current = mode;
  engineRef.current = engine;

  connRef.current = conn;
  const busy = conn === "connecting";
  const live = conn === "connected";
  // What the server really runs (it falls back to Standard when Direct voice is not set up there).
  const directOn = (live ? roomState?.engine ?? engine : engine) === "direct";
  // A visitor (a link or a code) never chooses the engine: the person who created the room did.
  const engineLocked = inRoom && ((!live && invite?.state === "waiting" && !!invite.engine) || (live && !createRef.current));
  // What the card that has the turn says: waiting for the translation to finish is part of taking turns.
  const turnLabel = phase === "processing" ? t("translatingNow") : phase === "speaking" ? t("playingNow") : t("listeningNow");

  // Keep the screen awake during a call: on a phone, a locked screen stops the microphone.
  useEffect(() => {
    if (!live || !("wakeLock" in navigator)) return undefined;
    let lock = null;
    let gone = false;
    const take = async () => {
      try { lock = await navigator.wakeLock.request("screen"); if (gone) lock.release().catch(() => {}); } catch { /* not allowed (low battery, old browser): the call still works */ }
    };
    const again = () => { if (document.visibilityState === "visible") take(); };
    take();
    document.addEventListener("visibilitychange", again);
    return () => { gone = true; document.removeEventListener("visibilitychange", again); lock?.release().catch(() => {}); };
  }, [live]);

  // What the server needs to know about the languages (and, once, the room).
  const settings = (withRoom) => {
    const l = langsRef.current;
    if (modeRef.current === "room") {
      return { source: l.source, patience: l.patience, headphones: false, same_room: l.sameRoom, client_id: TAB_ID, since: lastN.current, ...(withRoom ? { room: roomRef.current, create: createRef.current, ...(engineFailed.current ? { engine_failed: true } : {}) } : {}) };
    }
    const [from, to] = speakingPair(l);
    return { source: from, target: to, patience: l.patience, auto: false, headphones: false };
  };

  // Plays the translated voice. Browsers may refuse to start sound on their own; then the person gets a button,
  // because a click always allows it. Called again whenever the voice starts, so a refusal is never final.
  const playVoice = useCallback(() => {
    const el = audioRef.current;
    if (!el || !el.srcObject) return;
    el.muted = false;
    el.volume = 1;
    el.play().then(() => setSoundBlocked(false)).catch((e) => {
      console.warn("The browser did not start the voice:", e);
      setSoundBlocked(true);
    });
  }, []);

  // Remembers what was being translated when the connection dropped, so it can be carried on afterwards: a sentence
  // whose translation had not arrived, one whose voice was still playing, and words still being recognised.
  // One simple rule: if the connection drops, the last thing the person said that has not been translated yet is dropped,
  // wherever it had got to, and they are asked to say it again. (A sentence whose translation already arrived is left alone.)
  const rememberUnfinished = () => {
    if (resumeRef.current) return;
    const entries = logRef.current.filter((e) => modeRef.current !== "room" || e.who === "me");
    const last = entries[entries.length - 1];
    const spoken = (interimRef.current || "").trim();
    if (last && !last.translated) resumeRef.current = { text: `${last.original} ${spoken}`.trim(), id: last.id };
    else if (spoken) resumeRef.current = { text: spoken, id: null };
  };
  const continueUnfinished = () => {
    const r = resumeRef.current;
    resumeRef.current = null;
    if (!r) return;
    if (r.id != null) dispatch({ type: "remove", id: r.id });
    setDropped((d) => [...d.slice(-2), { id: ++idRef.current, text: (r.text || "").slice(0, 300), kind: "repeat" }]);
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

  const connect = useCallback(async (isRetry = false) => {
    if (isRetry !== true) { retries.current = 0; setRetrying(0); resumeRef.current = null; lastN.current = 0; engineFailed.current = false; engineSwitched.current = false; }
    setError(null);
    setConn("connecting");
    endedByUser.current = false;
    noticed.current = false;

    // Ask for the microphone first, so a blocked microphone is reported as exactly that.
    try {
      const probe = await navigator.mediaDevices.getUserMedia({ audio: true });
      probe.getTracks().forEach((t) => t.stop());
    } catch (e) {
      setError(explain(e));
      setConn("disconnected");
      return;
    }

    startedLive.current = isLive(modeRef.current === "room" ? langsRef.current.source : speakingPair(langsRef.current)[0]);
    const client = new PipecatClient({
      transport: new SmallWebRTCTransport(TEST_WAV ? { mediaManager: new WavMediaManager() } : undefined),
      enableMic: true,
      enableCam: false,
      callbacks: {
        onConnected: () => { wasLive.current = true; setConn("connected"); },
        onDisconnected: () => {
          if (forcing.current) return; // closed on purpose just before a fresh connection
          if (!endedByUser.current && !endReason.current) rememberUnfinished();
          setConn("disconnected");
          cleanup();
          if (endedByUser.current) { wasLive.current = false; return; }
          // The server ended the call on purpose (nobody spoke for a while). That is not a drop: do not start another one.
          if (endReason.current) {
            wasLive.current = false;
            setError(tr(uiLang, endReason.current === "idle" ? "idleEnded" : "sessionEnded"));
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
            }, Math.min(6000, 2000 * retries.current));
            return;
          }
          setRetrying(0);
          setError(tr(uiLang, "connectionLost"));
        },
        onBotReady: () => {
          setPhase("listening");
          // First message: languages, and the room when there is one. A refused room (full, bad code) ends the call.
          client.sendClientRequest("set-languages", settings(true), 10000).then(() => {
            retries.current = 0;
            setRetrying(0);
            continueUnfinished(client);
          }).catch((e) => {
            // The room's creator chose the other engine (this page did not know yet): switch to theirs and join again.
            const mismatch = /engine_mismatch:(standard|direct)/.exec(String(e?.message ?? e?.data?.error ?? e?.data?.message ?? JSON.stringify(e ?? "")));
            if (mismatch && !engineSwitched.current) {
              engineSwitched.current = true; // once: a second refusal is shown as an error instead of looping
              engineRef.current = mismatch[1];
              setEngine(mismatch[1]);
              setNotice(tr(uiLang, "engineSwitched", { engine: tr(uiLang, mismatch[1] === "direct" ? "engineDirect" : "engineStandard") }));
              endedByUser.current = true; // a planned restart, not a dropped connection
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
          console.error("Pipecat error:", m);
          setError(explain(m));
        },
        onDeviceError: (e) => setError(explain(e)),
        onServerMessage: (m) => {
          if (!m || typeof m !== "object") return;
          if (m.type === "room") {
            setRoomState(m);
            if (m.engine === "standard" && engineRef.current === "direct" && !noticed.current) {
              noticed.current = true;
              setNotice(tr(uiLang, "directUnavailable"));
            }
          } else if (m.type === "engine_failed") {
            // Direct voice stopped working (key refused, free limit reached, not available): carry on with Standard,
            // keeping everything said so far on the page.
            const why = ["key", "limit", "model", "region", "network"].includes(m.reason) ? m.reason : "network";
            setNotice(tr(uiLang, `directFailed_${why}`));
            engineRef.current = "standard";
            setEngine("standard");
            engineFailed.current = true;
            endedByUser.current = true; // this is a planned restart, not a dropped connection
            client.disconnect().catch(() => {});
            clearTimeout(retryTimer.current);
            retryTimer.current = setTimeout(() => connectRef.current?.(true), 600);
          } else if (m.type === "speaker") {
            // One device: the server passed the turn to the other card after a translation was spoken.
            const l = langsRef.current;
            const next = m.lang === l.source ? 0 : m.lang === l.target ? 1 : null;
            if (next !== null && next !== l.side) { langsRef.current = { ...l, side: next }; setSide(next); }
          } else if (m.type === "call_end") endReason.current = m.reason === "idle" ? "idle" : "max";
          else if (m.type === "peer_cut") {
            dispatch({ type: "dropHalf", who: "peer" });
            setDropped((d) => [...d.slice(-2), { id: ++idRef.current, text: "", kind: "peercut" }]);
          } else if (m.type === "peer_link") setPeerLink(m.state === "bad" ? "bad" : "good");
          else if (m.type === "dropped") { if (m.reason === "cut") dispatch({ type: "dropHalf", who: "me" }); if (typeof m.text === "string" && m.text) setDropped((d) => [...d.slice(-2), { id: ++idRef.current, text: m.text.slice(0, 300), kind: m.reason === "cut" ? "repeat" : "echo" }]); }
          else if (m.type === "saved") { setSaved(m.state === "saving" || m.state === "full" ? m.state : ""); if (Number(m.max) > 0) setSavedMax(Number(m.max)); }
          else if (m.type === "caption") {
            setCaption(m.text);
            clearTimeout(captionTimer.current);
            captionTimer.current = setTimeout(() => setCaption(""), 4000);
          } else if (m.type === "floor") setFloor(["you", "them", "you_wait", "them_wait"].includes(m.state) ? m.state : "free");
          else if (m.type === "interim") setInterim(m.text);
          else if ((m.type === "original" || m.type === "translation") && Number.isInteger(m.n) && m.n <= lastN.current) {
            /* already shown: a catch-up after a reconnect repeats some lines */
          } else if (m.type === "original") {
            if (Number.isInteger(m.n)) lastN.current = m.n;
            if (m.who === "me") setInterim("");
            else setCaption("");
            dispatch({ type: "original", who: m.who, id: ++idRef.current, text: m.text, lang: m.lang, engine: engineRef.current });
          } else if (m.type === "translation") {
            if (Number.isInteger(m.n)) lastN.current = m.n;
            dispatch({ type: "translation", who: m.who, text: m.text, lang: m.lang });
            // With two devices my own translation is played to the other person, so nothing is heard here.
            if (m.who === "me" && modeRef.current === "room") setPhase((p) => (p === "processing" ? "listening" : p));
          } else if (m.type === "latency") dispatch({ type: "latency", who: m.who, secs: m.secs, basis: m.basis, parts: m.parts });
        },
        onTrackStarted: (track, participant) => {
          if (track.kind === "audio" && !participant?.local && audioRef.current) {
            audioRef.current.srcObject = new MediaStream([track]);
            playVoice();
          }
        },
        onUserStartedSpeaking: () => setPhase("listening"),
        onUserStoppedSpeaking: () => {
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
      await client.initDevices();
      await client.startBotAndConnect({
        endpoint: `${BOT_URL}/start`,
        requestData: {
          createDailyRoom: false,
          enableDefaultIceServers: true,
          transport: "webrtc",
          // Pipecat hands the bot only what is inside `body`. Fields placed next to it never reach the bot.
          body: {
            source: modeRef.current === "room" ? langsRef.current.source : speakingPair(langsRef.current)[0],
            mode: modeRef.current === "room" ? "room" : "solo",
            engine: engineRef.current === "direct" ? "direct" : "standard",
            target: modeRef.current === "room" ? roomTarget(langsRef.current.source) : speakingPair(langsRef.current)[1],
          },
        },
      });
      setMicOn(true);
    } catch (e) {
      console.error("Connect failed:", e);
      endedByUser.current = true; // show the real reason, not "connection lost"
      try { await client.disconnect(); } catch { /* already closed */ }
      setConn("disconnected");
      cleanup();
      setError(explain(e));
    }
  }, [cleanup, playVoice]);
  connectRef.current = connect;

  const disconnect = useCallback(async () => {
    endedByUser.current = true;
    resumeRef.current = null;
    clearTimeout(retryTimer.current);
    retries.current = 0;
    setRetrying(0);
    try { await clientRef.current?.disconnect(); } catch { /* ignore */ }
    setConn("disconnected");
    cleanup();
    // A host who ends the conversation must not reuse the old code next time: the next start makes a new one.
    if (!linkCode.current && modeRef.current === "room") {
      roomRef.current = "";
      setRoom("");
    }
  }, [cleanup]);

  // One device: the person taps the card of whoever speaks next. Applies from the next sentence.
  const chooseSide = (i) => {
    if (!live) {
      // Before the call: tapping a microphone starts it, with that side as the first speaker.
      if (busy) return;
      langsRef.current = { ...langsRef.current, side: i };
      setSide(i);
      connect();
      return;
    }
    if (i === side) return;
    langsRef.current = { ...langsRef.current, side: i };
    setSide(i);
    send();
  };

  const chatText = () =>
    log.map((x) => `${nameOf(x.from)}: ${x.original}\n${nameOf(x.to)}: ${x.translated}`).join("\n\n");

  const toggleMic = () => {
    const next = !micOn;
    clientRef.current?.enableMic(next);
    setMicOn(next);
  };

  // Language changes during a conversation apply from the next sentence.
  const send = () => {
    if (conn === "connected") {
      clientRef.current?.sendClientRequest("set-languages", settings(false), 10000).catch((e) => setError(explain(e)));
    }
  };
  const apply = (s, t) => {
    langsRef.current = { ...langsRef.current, source: s, target: t };
    setSource(s);
    setTarget(t);
    send();
  };
  // Never the same language on both sides: choosing the other side's language trades places with it.
  const pickSource = (code) => apply(code, code === target ? source : target);
  const pickTarget = (code) => apply(code === source ? target : source, code);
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
    setError(null);
    dispatch({ type: "clear" });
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
    if (!validCode(c)) return setError("That code is not valid. Use 4 to 8 letters or numbers.");
    startRoom(c);
  };
  const copy = async (what, text) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(what);
      setTimeout(() => setCopied(null), 2000);
    } catch {
      setError("Could not copy. Select the text and copy it by hand.");
    }
  };

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [log, interim]);

  useEffect(() => {
    const leave = () => clientRef.current?.disconnect();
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
          const mine = theirs === "en" ? "hi" : "en";
          langsRef.current = { ...langsRef.current, source: mine };
          setSource(mine);
        }
      })
      .catch(() => { /* the server may be asleep: the page works without this, joining just takes longer */ })
      .finally(() => clearTimeout(timer));
    return () => { ctl.abort(); clearTimeout(timer); };
  }, [wantedCode]);

  // Tell the person when the other one leaves.
  useEffect(() => {
    if (!live || !inRoom) { hadPartner.current = false; return; }
    if (roomState?.partner) { hadPartner.current = true; setLeftNote(false); }
    else if (hadPartner.current) { hadPartner.current = false; setLeftNote(true); }
    setPeerLink("good"); // a new or returning partner: their connection starts fresh
  }, [roomState?.partner, live, inRoom]);

  const share = async () => {
    const url = inviteLink(room, source);
    try {
      if (navigator.share) {
        await navigator.share({ title: "Voice Interpreter", text: "Join my translated conversation:", url });
        return;
      }
    } catch (e) {
      if (e && e.name === "AbortError") return;
    }
    copy("link", url);
  };

  const basisNow = directOn ? "start" : "stop"; // delays measured two different ways are never mixed
  const delays = log.filter((t) => t.delay != null && (t.basis || "stop") === basisNow).map((t) => t.delay);
  const med = median(delays);
  const delayText = () => {
    const sorted = [...delays].sort((a, b) => a - b);
    return (
      `${directOn ? "Speech-to-speech, measured from when the speaker started" : "Cascading engine, measured from when the speaker stopped"}: ` +
      `${delays.length} sentences, median ${med.toFixed(2)} s, fastest ${sorted[0].toFixed(2)} s, ` +
      `slowest ${sorted[sorted.length - 1].toFixed(2)} s. Each: ${delays.map((d) => d.toFixed(2)).join(", ")} s`
    );
  };

  const name = nameOf;
  const partnerLine = !live
    ? null
    : !roomState?.partner
      ? t("waitingPartner")
      : t("connectedPartner", { lang: name(peerLang) });

  // The bar across the top of the page: whose turn it is (two devices) or what the app is doing (one device).
  const [speaking, hearing] = speakingPair({ side, source, target }); // one device: who talks now, and the language it becomes
  const waiting = floor === "you_wait" || floor === "them_wait"; // a sentence is being translated or played: the bar shows work in progress
  const barState = !live ? "off" : inRoom ? (waiting ? "processing" : floor) : phase;
  const barLang = !live
    ? ""
    : inRoom
      ? floor === "them" || floor === "them_wait" ? peerLang : floor === "you" || floor === "you_wait" ? source : ""
      : phase === "speaking" ? hearing : speaking;

  return (
    <main className={`app ${live ? "is-live" : ""}`}>
      <div className="turnbar" data-state={barState} data-lang={barLang || ""} aria-hidden="true" />
      <header className="top">
        <h1>{t("title")}</h1>
        <span className={`status ${conn}`} role="status" aria-live="polite">
          <i aria-hidden="true" />
          {t(conn)}
        </span>
      </header>

      <div className="popups" aria-live="assertive">
        {roomState?.partner && peerLink === "bad" && <p className="warn pop" role="status">{t("peerLinkBad")}</p>}
        {leftNote && !roomState?.partner && <p className="warn pop">The other person disconnected. They may be reconnecting; the call continues by itself when they are back. Otherwise share the link again.</p>}
        {roomState?.problem === "same" && (
          <p className="warn pop">You both speak {name(source)}. One of you needs to choose another language.</p>
        )}
      {notice && (
        <p className="warn-note" role="status">
          {notice}
          <button className="x" onClick={() => setNotice("")} aria-label="Dismiss">×</button>
        </p>
      )}
      {soundBlocked && live && (
        <p className="error" role="alert">
          {t("soundBlocked")}
          <button className="sound" onClick={playVoice}>{t("soundOn")}</button>
        </p>
      )}
      {offline && <p className="error" role="alert">{t("offline")}</p>}
      {!live && !offline && server === "waking" && <p className="warn-note" role="status">{t("waking")}</p>}
      {!live && !offline && server === "down" && <p className="error" role="alert">{t("serverDown")}</p>}
      {retrying > 0 && conn !== "connected" && <p className="warn-note" role="status">{t("reconnecting", { n: retrying, max: MAX_RETRIES })}</p>}
      {error && (
        <p className="error" role="alert">
          {error}
          <button onClick={() => setError(null)} aria-label="Dismiss">×</button>
        </p>
      )}
      </div>

      {!live && (
        <p className="hero" aria-hidden="true">
          <span lang="hi" data-lang="hi">नमस्ते</span>
          <span lang="en" data-lang="en">Hello</span>
          <span lang="te" data-lang="te">నమస్కారం</span>
        </p>
      )}

      {!live && (
      <>
      <div className="modes" role="group" aria-label="How you use it">
        {[["solo", t("solo")], ["room", t("room")]].map(([m, label]) => (
          <button key={m} className={mode === m ? "on" : ""} aria-pressed={mode === m} onClick={() => pickMode(m)} disabled={live || busy}>
            {label}
          </button>
        ))}
      </div>
      <p className="mode-note">{inRoom ? t("roomNote") : directOn ? t("directSoloNote") : live && log.length === 0 ? t("tapFirst") : t("soloNote")}</p>

      <div className="engine" role="radiogroup" aria-label={t("engineLabel")}>
        <span>{t("engineLabel")}</span>
        {[["standard", t("engineStandard")], ["direct", t("engineDirect")]].map(([value, label]) => (
          <button key={value} role="radio" aria-checked={engine === value} className={engine === value ? "on" : ""} onClick={() => chooseEngine(value)} disabled={live || busy || engineLocked}>
            {label}
          </button>
        ))}
      </div>
      {engineLocked && (
        <p className="engine-lock" role="status">{t("engineLocked", { engine: engine === "direct" ? t("engineDirect") : t("engineStandard") })}</p>
      )}
      {!live && inRoom && !engineLocked && <p className="engine-lock" role="status">{t("engineCreator")}</p>}
      {!live && (
        <details className="engine-note">
          <summary>{t("engineHow")}</summary>
          {engine === "direct" ? t("engineDirectNote") : t("engineStandardNote")}
        </details>
      )}
      </>
      )}
      {live && saved && <p className="note kept" role="status" aria-live="polite">{saved === "full" ? t("keptFull", { s: savedMax }) : t(inRoom ? "keptSavingRoom" : "keptSavingSolo", { s: savedMax })}</p>}
      {live && (
        <p className="engine-live" data-engine={directOn ? "direct" : "standard"}>
          <strong>{t("engineRunning")}: {directOn ? t("engineDirect") : t("engineStandard")}</strong>
          <span>{directOn ? t("pipeDirect") : t("pipeStandard")}</span>
        </p>
      )}

      {inRoom && live && roomState?.partner && (
        <div className={`speakbar ${floor}`} role="status" aria-live="assertive" data-state={floor}>
          <span className="eq" aria-hidden="true"><i /><i /><i /><i /><i /></span>
          <div>
            <strong>{t({ you: "sbYou", you_wait: "sbYouWait", them: "sbThem", them_wait: "sbThemWait" }[floor] || "sbFree")}</strong>
            <small>{t({ you: "floorYou", you_wait: "floorYouWait", them: "floorThem", them_wait: "floorThemWait" }[floor] || "floorFree")}</small>
            {floor === "them" && caption && <em className="caption-line">{t("theySaying", { text: caption })}</em>}
          </div>
        </div>
      )}
      {inRoom && live && (
        <section className="roombox" aria-label="Conversation code">
          <div>
            <span>{t("code")}</span> <b className="code">{room}</b>
          </div>
          <button onClick={() => copy("link", inviteLink(room, source))}>{copied === "link" ? t("copied") : t("copyLink")}</button>
          <button onClick={share}>{t("share")}</button>
          <p aria-live="polite">{partnerLine}</p>
          {roomState?.partner && roomState.partner_engine && (
            <p className="engine-pair">
              {t("engineRunning")}: <b>{roomState.engine === "direct" ? t("engineDirect") : t("engineStandard")}</b> ({t("enginesYou")}) · <b>{roomState.partner_engine === "direct" ? t("engineDirect") : t("engineStandard")}</b> ({t("enginesThem")})
            </p>
          )}
        </section>
      )}
      <section className={`sides ${inRoom ? "room" : "solo"}`} aria-label="Languages">
        {!inRoom && (
          <button type="button" className="swap" onClick={() => apply(target, source)} aria-label={t("swapLangs")} title={t("swapLangs")}>⇄</button>
        )}
        <div className={`side ${!inRoom && !directOn && live && side === 0 ? "active" : ""}`} data-lang={source} style={colorOf(source)}>
          <LangSelect
            label={t("iSpeak")}
            value={source}
            onPick={pickSource}
            allow={inRoom && live && !directOn ? (l) => l.live === startedLive.current : null}
          />
          {!inRoom && !directOn && (
            <button className="talk" aria-pressed={live && side === 0} disabled={busy} onClick={() => chooseSide(0)}>
              {MIC}
              <span>{live && side === 0 ? turnLabel : t("tapToSpeak")}</span>
            </button>
          )}
          {inRoom && !live && (
            <button className="talk" disabled={busy} onClick={startFromRoom}>{MIC}<span>{t("tapToSpeak")}</span></button>
          )}
          {!inRoom && directOn && (live
            ? <p className="hears" data-on="true">{MIC}<span>{phase === "speaking" ? t("directSpeaking") : t("directListening")}</span></p>
            : <button className="talk" disabled={busy} onClick={() => connect()}>{MIC}<span>{t("tapToSpeak")}</span></button>)}
        </div>
        {inRoom ? (
          <div className="side" data-lang={peerLang || ""} style={colorOf(peerLang)}>
            <div className="pick fixed" aria-live="polite">
              <span className="picker-label">{t("theySpeak")}</span>
              <span className="select">
                <span className="chosen" lang={peerLang || undefined}>
                  {peerLang ? nativeOf(peerLang) : t("waiting")}
                  {peerLang && nativeOf(peerLang) !== nameOf(peerLang) && <small lang="en">{nameOf(peerLang)}</small>}
                </span>
              </span>
            </div>
          </div>
        ) : (
          <div className={`side ${!directOn && live && side === 1 ? "active" : ""}`} data-lang={target} style={colorOf(target)}>
            <LangSelect label={t("theySpeak")} value={target} onPick={pickTarget} />
            {directOn ? (
              <p className="hears" data-on={live}>{MIC}<span>{live ? (phase === "speaking" ? t("directSpeaking") : t("directListening")) : t("directIdle")}</span></p>
            ) : (
              <button className="talk" aria-pressed={live && side === 1} disabled={busy} onClick={() => chooseSide(1)}>
                {MIC}
                <span>{live && side === 1 ? turnLabel : t("tapToSpeak")}</span>
              </button>
            )}
          </div>
        )}
      </section>

      {live ? (
        <details className="more patience-more">
          <summary>{t("patienceLabel")}</summary>
      <div className="patience" role="radiogroup" aria-label={t("patienceLabel")}>
        <span>{t("patienceLabel")}</span>
        {(directOn ? [0, 1, 2] : [0, 1, 2, 3]).map((level) => (
          <button key={level} role="radio" aria-checked={patience === level} className={patience === level ? "on" : ""} onClick={() => choosePatience(level)}>
            {t(`patience${level}`)}
          </button>
        ))}
      </div>

        </details>
      ) : (
      <div className="patience" role="radiogroup" aria-label={t("patienceLabel")}>
        <span>{t("patienceLabel")}</span>
        {(directOn ? [0, 1, 2] : [0, 1, 2, 3]).map((level) => (
          <button key={level} role="radio" aria-checked={patience === level} className={patience === level ? "on" : ""} onClick={() => choosePatience(level)}>
            {t(`patience${level}`)}
          </button>
        ))}
      </div>

      )}

      {live && patience === 3 && !directOn && (
        <button type="button" className="done-btn" onClick={() => clientRef.current?.sendClientMessage("end-turn", {})}>
          {t("doneSpeaking")}
        </button>
      )}

      {inRoom && (
        <div className="options">
          <details className="more">
            <summary>{t("moreOptions")}</summary>
            <label>
              <input type="checkbox" checked={sameRoom} onChange={(e) => toggleSameRoom(e.target.checked)} />
              {t("sameRoom")}
            </label>
          </details>
        </div>
      )}




      <section className="stage" aria-label="Conversation">
        <ol className="phases" aria-live="polite">
          {PHASES.map((p) => (
            <li key={p} className={live && phase === p ? "on" : ""} aria-current={live && phase === p ? "step" : undefined}>
              {t(p)}
            </li>
          ))}
        </ol>

        <div className="transcript" ref={listRef} role="log" aria-live="polite" aria-label="Transcript">
          {log.length === 0 && !interim ? (
            <div className="empty">
              <p>
                <strong>{inRoom ? t("emptyRoom") : directOn ? t("directEmpty") : t("emptySolo")}</strong>
              </p>
              <ol>
                {inRoom ? (
                  <>
                    <li>{t("roomStep1")}</li>
                    <li>{t("roomStep2")}</li>
                    <li>{t("roomStep3")}</li>
                  </>
                ) : (
                  <>
                    <li>{t(directOn ? "directStep1" : "soloStep1")}</li>
                    <li>{t(directOn ? "directStep2" : "soloStep2")}</li>
                    <li>{t(directOn ? "directStep3" : "soloStep3")}</li>
                  </>
                )}
              </ol>
            </div>
          ) : (
            log.map((x) => (
              <article
                className={`turn ${x.who}`}
                key={x.id}
                data-lang={x.from || ""}
                data-side={(inRoom ? x.who === "me" : x.from === source || !x.from) ? "a" : "b"}
                style={colorOf(x.from)}
              >
                {inRoom && <p className="who">{x.who === "me" ? t("you") : t("other")}</p>}
                <p className="orig" lang={x.from || undefined}><small lang="en">{name(x.from)}</small>{x.original}</p>
                <p className="trans" lang={x.to || undefined}><small lang="en">{name(x.to) || "…"}</small>{x.translated || "…"}</p>
                <p className="delay">
                  <b>{x.engine === "direct" ? t("engineDirect") : t("engineStandard")}</b>
                  {x.delay != null && <> · {t(x.basis === "start" ? "delayFromStart" : "delayFromStop", { s: x.delay.toFixed(1) })}</>}
                </p>
                {x.parts && (
                  <p className="delay parts">
                    {t("delayParts", { r: x.parts.recognise.toFixed(1), w: x.parts.wait.toFixed(1), t: x.parts.translate.toFixed(1), v: x.parts.voice.toFixed(1) })}
                  </p>
                )}
              </article>
            ))
          )}
          {dropped.map((d) => (
            <p key={d.id} className="dropped" role="status">
              {t(d.kind === "lost" ? "resumeLost" : d.kind === "repeat" ? "resumeRepeat" : d.kind === "peercut" ? "peerCut" : "droppedEcho", { text: d.text })}
              <button type="button" onClick={() => setDropped((list) => list.filter((x) => x.id !== d.id))} aria-label={t("dismiss")}>×</button>
            </p>
          ))}
          {interim && <p className="interim">{interim}</p>}
        </div>
      </section>

      {log.length > 0 && (
        <button className="savechat" onClick={() => copy("chat", chatText())}>
          {copied === "chat" ? t("copied") : t("copyChat")}
        </button>
      )}

      {!live && <p className="privacy">{t(engine === "direct" ? "privacyDirect" : "privacy")}</p>}
      <p className="build-stamp">Page version: 21 Dec 2026, update W (the page now really sends the engine and languages to the server)</p>
      {!live && inRoom && (
        <div className="join">
                <input
                  value={codeInput}
                  onChange={(e) => setCodeInput(cleanCode(e.target.value))}
                  placeholder="Or enter a code"
                  aria-label="Conversation code"
                  autoCapitalize="characters"
                  maxLength={8}
                />
                <button onClick={joinWithCode} disabled={busy}>Join</button>
              </div>
      )}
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
              ? "Delay is measured on the server: from the moment you started speaking to the first translated sound. Speech-to-speech translates while you talk, so there is no single end of the sentence. Network time is not included."
              : "Delay is measured on the server: from the moment you stopped speaking (including the short wait to be sure you finished) to the moment the translated voice leaves it. Network time is not included."}
          </p>
        )}
      </div>
      <footer className="controls">
        <div className="actions">
        {!live ? (
          inRoom ? (
            <>
              {invite?.state === "waiting" && (
                <p className="invite" aria-live="polite">
                  {t("waitingFor", { them: name(invite.partner_lang), me: name(source) })}
                </p>
              )}
              {invite?.state === "open" && urlRoom() && (
                <p className="warn" role="alert">This link has expired: that conversation has ended. Ask for a new link, or start your own below.</p>
              )}
              {invite?.state === "full" && (
                <p className="warn" role="alert">This conversation already has two people. Start a new one below.</p>
              )}
              {invite?.state === "invalid" && urlRoom() && (
                <p className="warn" role="alert">This link is not valid. Check it or start a new conversation.</p>
              )}
              <button
                className="start"
                onClick={startFromRoom}
                disabled={busy}
              >
                {busy
                  ? t("connectingLong")
                  : invite?.state === "waiting" || (linkCode.current && !invite)
                    ? t("join")
                    : ["full", "open", "invalid"].includes(invite?.state) && urlRoom()
                      ? t("startNew")
                      : t("startRoom")}
                {!busy && <span className="start-engine">{engine === "direct" ? t("engineDirect") : t("engineStandard")}</span>}
              </button>
            </>
          ) : (
            <button className="start" onClick={connect} disabled={busy}>
              {busy ? t("connectingLong") : t("startSolo")}
              {!busy && <span className="start-engine">{engine === "direct" ? t("engineDirect") : t("engineStandard")}</span>}
            </button>
          )
        ) : (
          <>
            <button className={`mic ${micOn ? "" : "off"}`} onClick={toggleMic} aria-pressed={!micOn}>
              {micOn ? MIC : MIC_OFF}
              <span>{micOn ? t("micOn") : t("micOff")}</span>
            </button>
            <button className="end" onClick={disconnect}>{t("end")}</button>
          </>
        )}
        </div>
      </footer>

      <audio ref={audioRef} autoPlay onPause={onVoicePaused} />
    </main>
  );
}
