import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { PipecatClient } from "@pipecat-ai/client-js";
import { SmallWebRTCTransport, WavMediaManager } from "@pipecat-ai/small-webrtc-transport";
import { tr } from "./strings.js";
import { LANGUAGES, colorOf, isLive, nameOf, nativeOf } from "./languages.js";

// Development only (npm run dev, ?media=wav): skips a browser-library download that the sandbox cannot reach.
// Removed from the production build.
const TEST_WAV = import.meta.env.DEV && new URLSearchParams(window.location.search).get("media") === "wav";
const MAX_RETRIES = 3; // automatic reconnect attempts after a dropped call
const SESSION_SECS = 600; // the free server ends every session after this long (MAX_SESSION_SECS on the server)
const BOT_URL = (import.meta.env.VITE_BOT_URL || "http://localhost:7860").replace(/\/$/, "");

// One language list for every picker (see languages.js). A dropdown scales to any number of languages, and the
// phone's own list opens for it. Each language has its own colour, used again on the speaker buttons and the bubbles.
function LangSelect({ label, value, onPick, allow }) {
  const list = LANGUAGES.filter((l) => !allow || allow(l) || l.code === value);
  return (
    <label className="pick" data-lang={value} style={colorOf(value)}>
      <span className="picker-label">{label}</span>
      <span className="select">
        <b aria-hidden="true">{nativeOf(value).slice(0, 1)}</b>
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
      return [...state, { id: action.id, who: action.who, original: action.text, translated: "", from: action.lang, to: null, delay: null }];
    }
    case "translation": {
      const i = lastOf(action.who);
      if (i < 0) return state;
      const t = state[i];
      return patch(i, { translated: t.translated ? `${t.translated} ${action.text}` : action.text, to: action.lang });
    }
    case "latency": {
      for (let i = state.length - 1; i >= 0; i--) {
        if (state[i].who === action.who && state[i].delay == null) return patch(i, { delay: action.secs });
      }
      return state;
    }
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

// The older one-direction mode (choose a direction, press a swap button) stays reachable at ?classic=1, as a fallback
// when the server cannot tell from speech which language was spoken.
const CLASSIC = typeof location !== "undefined" && new URLSearchParams(location.search).has("classic");

export default function App() {
  const [mode, setMode] = useState(() => (urlRoom() || urlWantsRoom() ? "room" : "solo"));
  const [source, setSource] = useState("en");
  const [target, setTarget] = useState("hi"); // one device: the other person's language ("auto" = detect it); with two devices too
  const [auto, setAuto] = useState(!CLASSIC); // one device: two languages, the server works out from each sentence who is speaking
  const [headphones, setHeadphones] = useState(false);
  const [sameRoom, setSameRoom] = useState(false); // two devices in one room
  const [conn, setConn] = useState("idle");
  const [phase, setPhase] = useState("listening");
  const [micOn, setMicOn] = useState(true);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState(null);
  const [copied, setCopied] = useState(null);
  const [room, setRoom] = useState("");
  const [roomState, setRoomState] = useState(null);
  const [codeInput, setCodeInput] = useState(""); // only what the person types; a code from a link is kept apart (linkCode)
  const [log, dispatch] = useReducer(turns, []);
  const [soundBlocked, setSoundBlocked] = useState(false);
  const [floor, setFloor] = useState("free"); // two devices: free | you | them
  const [invite, setInvite] = useState(null); // what the server says about the code in the link: {state, partner_lang}
  const [leftNote, setLeftNote] = useState(false);
  const [saved, setSaved] = useState(""); // two devices: "saving" | "full" while what I say out of turn is being kept
  const [caption, setCaption] = useState(""); // two devices: the words the other person is saying right now
  const [forced, setForced] = useState(""); // one device: the language the person tapped for the next sentence
  const startedLive = useRef(true); // was the language at the start one the streaming recogniser handles?
  const captionTimer = useRef(null);
  const hadPartner = useRef(false);
  const presetFor = useRef("");
  const createRef = useRef(false); // true only for the person who starts a conversation; joining never creates a room
  const linkCode = useRef(urlRoom()); // the code this page was opened with (an invite); a host starts without one

  const clientRef = useRef(null);
  const audioRef = useRef(null);
  const listRef = useRef(null);
  const langsRef = useRef({});
  const modeRef = useRef(mode);
  const roomRef = useRef("");
  const endedByUser = useRef(false);
  const connectedAt = useRef(0);   // when the current call started, to tell a dropped call from the 10-minute limit
  const retries = useRef(0);       // automatic reconnect attempts since the last good start
  const connectRef = useRef(null);
  const retryTimer = useRef(null);
  const [retrying, setRetrying] = useState(0); // 0 = not reconnecting, otherwise the attempt number
  const waitTimer = useRef(null);
  const idRef = useRef(0);

  const inRoom = mode === "room";
  uiLang = source;
  const [server, setServer] = useState("waking"); // the free server sleeps when idle: wake it as soon as the page opens
  const [secsLeft, setSecsLeft] = useState(SESSION_SECS);
  const t = (key, vars) => tr(source, key, vars);
  const [offline, setOffline] = useState(() => typeof navigator !== "undefined" && navigator.onLine === false);
  useEffect(() => {
    const down = () => setOffline(true);
    const up = () => setOffline(false);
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
  useEffect(() => {
    if (conn !== "connected") { setSecsLeft(SESSION_SECS); return undefined; }
    const end = Date.now() + SESSION_SECS * 1000;
    const timer = setInterval(() => setSecsLeft(Math.max(0, Math.round((end - Date.now()) / 1000))), 1000);
    return () => clearInterval(timer);
  }, [conn]);
  useEffect(() => { document.documentElement.lang = source; document.title = tr(source, "title"); }, [source]);
  const peerLang = roomState?.partner_lang || null;
  langsRef.current = { source, target, auto, headphones, sameRoom };
  modeRef.current = mode;

  const busy = conn === "connecting";
  const live = conn === "connected";

  // What the server needs to know about the languages (and, once, the room).
  const settings = (withRoom) => {
    const l = langsRef.current;
    return modeRef.current === "room"
      ? { source: l.source, headphones: l.headphones, same_room: l.sameRoom, ...(withRoom ? { room: roomRef.current, create: createRef.current } : {}) }
      : { source: l.source, target: l.target, auto: l.auto, headphones: l.headphones };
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

  const cleanup = useCallback(() => {
    clientRef.current = null;
    clearTimeout(waitTimer.current);
    setPhase("listening");
    setInterim("");
    setRoomState(null);
    setFloor("free");
    setSaved("");
    setCaption("");
    setSoundBlocked(false);
    if (audioRef.current) audioRef.current.srcObject = null;
  }, []);

  const connect = useCallback(async (isRetry = false) => {
    if (isRetry !== true) { retries.current = 0; setRetrying(0); }
    setError(null);
    setConn("connecting");
    endedByUser.current = false;

    // Ask for the microphone first, so a blocked microphone is reported as exactly that.
    try {
      const probe = await navigator.mediaDevices.getUserMedia({ audio: true });
      probe.getTracks().forEach((t) => t.stop());
    } catch (e) {
      setError(explain(e));
      setConn("disconnected");
      return;
    }

    startedLive.current = isLive(langsRef.current.source);
    const client = new PipecatClient({
      transport: new SmallWebRTCTransport(TEST_WAV ? { mediaManager: new WavMediaManager() } : undefined),
      enableMic: true,
      enableCam: false,
      callbacks: {
        onConnected: () => { connectedAt.current = Date.now(); setConn("connected"); },
        onDisconnected: () => {
          const lived = connectedAt.current ? (Date.now() - connectedAt.current) / 1000 : 0;
          connectedAt.current = 0;
          setConn("disconnected");
          cleanup();
          if (endedByUser.current) return;
          // The free server ends every call after 10 minutes. That is not a drop: do not start another one by itself.
          if (lived >= SESSION_SECS - 8) {
            setError(tr(uiLang, "sessionEnded"));
            return;
          }
          if (retries.current < MAX_RETRIES) {
            retries.current += 1;
            setRetrying(retries.current);
            clearTimeout(retryTimer.current);
            retryTimer.current = setTimeout(() => connectRef.current?.(true), 2000 * retries.current);
            return;
          }
          setRetrying(0);
          setError(tr(uiLang, "connectionLost"));
        },
        onBotReady: () => {
          setPhase("listening");
          // First message: languages, and the room when there is one. A refused room (full, bad code) ends the call.
          client.sendClientRequest("set-languages", settings(true), 10000).then((res) => {
            retries.current = 0;
            setRetrying(0);
            const st = res?.data ?? res;
            if (st && st.auto_available === false && modeRef.current === "solo") {
              // This server cannot tell from speech which language was spoken: fall back to a fixed direction.
              const wanted = langsRef.current.auto || langsRef.current.target === "auto";
              setAuto(false);
              if (langsRef.current.target === "auto") setTarget(langsRef.current.source === "hi" ? "en" : "hi");
              if (wanted) setError("Automatic detection is not available on this server. Use the swap button to change direction.");
            }
          }).catch((e) => {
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
          if (m.type === "room") setRoomState(m);
          else if (m.type === "saved") setSaved(m.state === "saving" || m.state === "full" ? m.state : "");
          else if (m.type === "caption") {
            setCaption(m.text);
            clearTimeout(captionTimer.current);
            captionTimer.current = setTimeout(() => setCaption(""), 4000);
          } else if (m.type === "floor") setFloor(m.state === "you" || m.state === "them" ? m.state : "free");
          else if (m.type === "interim") setInterim(m.text);
          else if (m.type === "original") {
            setForced("");
            if (m.who === "me") setInterim("");
            else setCaption("");
            dispatch({ type: "original", who: m.who, id: ++idRef.current, text: m.text, lang: m.lang });
          } else if (m.type === "translation") {
            dispatch({ type: "translation", who: m.who, text: m.text, lang: m.lang });
            // With two devices my own translation is played to the other person, so nothing is heard here.
            if (m.who === "me" && modeRef.current === "room") setPhase((p) => (p === "processing" ? "listening" : p));
          } else if (m.type === "latency") dispatch({ type: "latency", who: m.who, secs: m.secs });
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
          source: langsRef.current.source,
          mode: modeRef.current === "room" ? "room" : langsRef.current.auto ? "pair" : "solo",
          target: modeRef.current === "room" ? roomTarget(langsRef.current.source) : langsRef.current.target,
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

  // One device: "the next sentence is in this language". For when the app picked the wrong language.
  const force = (code) => {
    if (!live) return;
    setForced(code);
    try { clientRef.current?.sendClientMessage("force-language", { lang: code }); } catch (e) { console.warn(e); }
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
  const swap = () => apply(target, source);
  const toggleAuto = (on) => {
    langsRef.current = { ...langsRef.current, auto: on, target: !on && langsRef.current.target === "auto" ? (source === "hi" ? "en" : "hi") : langsRef.current.target };
    setAuto(on);
    setTarget(langsRef.current.target);
    send();
  };
  const toggleSameRoom = (on) => {
    langsRef.current = { ...langsRef.current, sameRoom: on };
    setSameRoom(on);
    send();
  };
  const toggleHeadphones = (on) => {
    langsRef.current = { ...langsRef.current, headphones: on };
    setHeadphones(on);
    send();
  };

  const pickMode = (m) => {
    if (live || busy || m === mode) return;
    setMode(m);
    setError(null);
    dispatch({ type: "clear" });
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
      setError(text);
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

  const delays = log.filter((t) => t.delay != null).map((t) => t.delay);
  const med = median(delays);
  const delayText = () => {
    const sorted = [...delays].sort((a, b) => a - b);
    return (
      `${delays.length} sentences, median ${med.toFixed(2)} s, fastest ${sorted[0].toFixed(2)} s, ` +
      `slowest ${sorted[sorted.length - 1].toFixed(2)} s. Each: ${delays.map((d) => d.toFixed(2)).join(", ")} s`
    );
  };

  const name = nameOf;
  const learned = roomState?.hears || null; // one device: the other language, once it has been heard
  const partnerLine = !live
    ? null
    : !roomState?.partner
      ? t("waitingPartner")
      : t("connectedPartner", { lang: name(peerLang) });

  // The bar across the top of the page: whose turn it is (two devices) or what the app is doing (one device).
  const barState = !live ? "off" : inRoom ? floor : phase;
  const barLang = !live
    ? ""
    : inRoom
      ? floor === "them" ? peerLang : floor === "you" ? source : ""
      : phase === "speaking" ? target : source;

  return (
    <main className="app">
      <div className="turnbar" data-state={barState} data-lang={barLang || ""} aria-hidden="true" />
      <header className="top">
        <h1>{t("title")}</h1>
        <span className={`status ${conn}`} role="status" aria-live="polite">
          <i aria-hidden="true" />
          {t(conn)}
        </span>
      </header>

      {!live && (
        <p className="hero" aria-hidden="true">
          <span lang="hi" data-lang="hi">नमस्ते</span>
          <span lang="en" data-lang="en">Hello</span>
          <span lang="te" data-lang="te">నమస్కారం</span>
        </p>
      )}

      <div className="modes" role="group" aria-label="How you use it">
        {[["solo", t("solo")], ["room", t("room")]].map(([m, label]) => (
          <button key={m} className={mode === m ? "on" : ""} aria-pressed={mode === m} onClick={() => pickMode(m)} disabled={live || busy}>
            {label}
          </button>
        ))}
      </div>
      <p className="mode-note">
        {inRoom ? t("roomNote") : auto ? t("pairNote") : t("soloNote")}
      </p>

      <section className="langs" aria-label="Languages">
        <LangSelect
          label={t("iSpeak")}
          value={source}
          onPick={pickSource}
          allow={inRoom && live ? (l) => l.live === startedLive.current : null}
        />
        {inRoom ? (
          <div className="pick fixed" aria-live="polite" data-lang={peerLang || ""} style={colorOf(peerLang)}>
            <span className="picker-label">{t("theySpeak")}</span>
            <span className="select">
              <span className="chosen" lang={peerLang || undefined}>
                {peerLang ? nativeOf(peerLang) : t("waiting")}
                {peerLang && <small lang="en">{nameOf(peerLang)}</small>}
              </span>
            </span>
          </div>
        ) : (
          <>
            {auto ? null : (
              <button className="swap" onClick={swap} aria-label={t("swap")} title={t("swap")}>⇅</button>
            )}
            <LangSelect label={t("theySpeak")} value={target} onPick={pickTarget} />
          </>
        )}
      </section>

      <div className="options">
        {inRoom ? (
          <details className="more">
            <summary>{t("moreOptions")}</summary>
            <label>
              <input type="checkbox" checked={sameRoom} onChange={(e) => toggleSameRoom(e.target.checked)} />
              {t("sameRoom")}
            </label>
          </details>
        ) : auto ? null : (
          <label>
            <input type="checkbox" checked={headphones} onChange={(e) => toggleHeadphones(e.target.checked)} />
            {t("interrupt")}
          </label>
        )}
      </div>
      {!inRoom && live && roomState?.problem === "unknown" && (
        <p className="warn-note">The other person's language is not known yet. Ask them to speak first, or choose their language.</p>
      )}

      {inRoom && live && (
        <section className="roombox" aria-label="Conversation code">
          <div>
            <span>{t("code")}</span> <b className="code">{room}</b>
          </div>
          <button onClick={() => copy("link", inviteLink(room, source))}>{copied === "link" ? t("copied") : t("copyLink")}</button>
          <button onClick={share}>{t("share")}</button>
          <p aria-live="polite">{partnerLine}</p>
          {roomState?.partner && (
            <p className={`floor ${floor}`} aria-live="polite">
              {floor === "you" ? t("floorYou") : floor === "them" ? t("floorThem") : t("floorFree")}
            </p>
          )}
          {roomState?.partner && floor === "them" && caption && <p className="caption">{t("theySaying", { text: caption })}</p>}
          {saved === "saving" && <p className="note">It's their turn, so your microphone is paused. What you said is kept and will be translated right after.</p>}
          {saved === "full" && <p className="note">You spoke for a long time. Only the first 12 seconds are kept.</p>}
          {leftNote && !roomState?.partner && <p className="warn">The other person left. Share the link to invite them again.</p>}
          {roomState?.problem === "same" && (
            <p className="warn">You both speak {name(source)}. One of you needs to choose another language.</p>
          )}
        </section>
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
                <strong>
                  {inRoom
                    ? t("emptyRoom")
                    : auto
                      ? t("emptyPair")
                      : t("emptySolo", { a: name(source), b: name(target) })}
                </strong>
              </p>
              <ol>
                {inRoom ? (
                  <>
                    <li>{t("roomStep1")}</li>
                    <li>{t("roomStep2")}</li>
                  </>
                ) : auto ? (
                  <>
                    <li>{t("pairStep1")}</li>
                    <li>{t("pairStep2")}</li>
                    <li>{t("pairStep3")}</li>
                  </>
                ) : (
                  <>
                    <li>{t("soloStep1")}</li>
                    <li>{t("soloStep2")}</li>
                  </>
                )}
                {inRoom ? (
                  <li>{t("roomStep3")}</li>
                ) : auto ? null : (
                  <li>{t("soloStep3")}</li>
                )}
              </ol>
            </div>
          ) : (
            log.map((t) => (
              <article
                className={`turn ${t.who}`}
                key={t.id}
                data-lang={t.from || ""}
                data-side={(inRoom ? t.who === "me" : t.from === source || !t.from) ? "a" : "b"}
                style={colorOf(t.from)}
              >
                {inRoom && <p className="who">{t.who === "me" ? tr(source, "you") : tr(source, "other")}</p>}
                <p className="orig" lang={t.from || undefined}><small lang="en">{name(t.from)}</small>{t.original}</p>
                <p className="trans" lang={t.to || undefined}><small lang="en">{name(t.to) || "…"}</small>{t.translated || "…"}</p>
                {t.delay != null && <p className="delay">Translated voice ready {t.delay.toFixed(1)} s after the sentence ended</p>}
              </article>
            ))
          )}
          {interim && <p className="interim">{interim}</p>}
        </div>
      </section>

      {live && !inRoom && auto && (
        <section className="talkbar" aria-label={t("whoSpeaks")}>
          <p>{forced ? t("nextIs", { lang: name(forced) }) : t("justTalk")}</p>
          <div>
            {[source, target].map((code) => (
              <button key={code} className={forced === code ? "on" : ""} style={colorOf(code)} onClick={() => force(code)}>
                {MIC}
                <span lang={code}>{nativeOf(code)}</span>
              </button>
            ))}
          </div>
        </section>
      )}
      {log.length > 0 && (
        <button className="savechat" onClick={() => copy("chat", chatText())}>
          {copied === "chat" ? t("copied") : t("copyChat")}
        </button>
      )}

      {!live && <p className="privacy">{t("privacy")}</p>}
      <footer className="controls">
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
                onClick={() => (["full", "open", "invalid"].includes(invite?.state) && urlRoom() ? startRoom("") : startRoom(linkCode.current || ""))}
                disabled={busy}
              >
                {busy
                  ? t("connectingLong")
                  : invite?.state === "waiting" || (linkCode.current && !invite)
                    ? t("join")
                    : ["full", "open", "invalid"].includes(invite?.state) && urlRoom()
                      ? t("startNew")
                      : t("startRoom")}
              </button>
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
            </>
          ) : (
            <button className="start" onClick={connect} disabled={busy}>
              {busy ? t("connectingLong") : t("startSolo")}
            </button>
          )
        ) : (
          <>
            <button className={`mic ${micOn ? "" : "off"}`} onClick={toggleMic}>
              {micOn ? t("mute") : t("unmute")}
            </button>
            <button className="end" onClick={disconnect}>{t("end")}</button>
          </>
        )}
        {live && (
          <p className={`timer ${secsLeft <= 60 ? "low" : ""}`} role="timer" aria-live="off">
            {secsLeft <= 60 ? t("timeLow") : t("timeLeft", { m: Math.floor(secsLeft / 60), s: String(secsLeft % 60).padStart(2, "0") })}
          </p>
        )}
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
        <p className="note">
          Delay is measured on the server: from the end of a sentence to the moment the translated voice leaves it. Network time is not included.
        </p>
      </footer>

      <audio ref={audioRef} autoPlay />
    </main>
  );
}
