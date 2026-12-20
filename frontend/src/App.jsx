import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { PipecatClient } from "@pipecat-ai/client-js";
import { SmallWebRTCTransport, WavMediaManager } from "@pipecat-ai/small-webrtc-transport";
import { UI_LANGS, detectUiLang, makeT, saveUiLang, speakLocal } from "./i18n.js";

const BOT_URL = (import.meta.env.VITE_BOT_URL || "http://localhost:7860").replace(/\/$/, "");

const LANGUAGES = [
  { code: "en", label: "English", native: "English" },
  { code: "hi", label: "Hindi", native: "हिन्दी" },
  { code: "te", label: "Telugu", native: "తెలుగు" },
];

// ---- Conversation turns: one card per thing said --------------------------
// side "me" = what I said (original = what the speech recognizer heard, translation = what the bot says back).
// side "peer" = what the other person said in a two-person room (original and its translation for me).
function lastIndexOfSide(turns, side) {
  for (let i = turns.length - 1; i >= 0; i--) if ((turns[i].side === "peer") === (side === "peer")) return i;
  return -1;
}
const newTurn = (side, from, to, original = "", translation = "") => ({
  id: crypto.randomUUID(), side, original, translation, segments: [], delayMs: null, from, to,
});
function replaceAt(turns, i, turn) {
  return [...turns.slice(0, i), turn, ...turns.slice(i + 1)];
}

function turnsReducer(turns, action) {
  switch (action.type) {
    case "user_final": {
      // Several final transcripts before the bot answers belong to the same turn.
      const i = lastIndexOfSide(turns, "me");
      if (i === turns.length - 1 && i >= 0 && !turns[i].translation) {
        return replaceAt(turns, i, { ...turns[i], original: `${turns[i].original} ${action.text}`.trim() });
      }
      return [...turns, newTurn("me", action.from, action.to, action.text)];
    }
    case "bot_sentence": {
      const i = lastIndexOf_me(turns);
      const base = i >= 0 ? turns[i] : newTurn("me", action.from, action.to);
      const segments = [...base.segments];
      const idx = action.segmentId != null ? segments.findIndex((s) => s.id === action.segmentId) : -1;
      if (idx >= 0) segments[idx] = { ...segments[idx], text: action.text };
      else if (segments.length === 0 || segments[segments.length - 1].text !== action.text) {
        segments.push({ id: action.segmentId, text: action.text });
      }
      const updated = { ...base, segments, translation: segments.map((s) => s.text).join(" ") };
      return i >= 0 ? replaceAt(turns, i, updated) : [...turns, updated];
    }
    case "delay": {
      const i = lastIndexOfSide(turns, "me");
      if (i < 0 || turns[i].delayMs != null) return turns;
      return replaceAt(turns, i, { ...turns[i], delayMs: action.ms });
    }
    case "peer_original": {
      const i = lastIndexOfSide(turns, "peer");
      if (i === turns.length - 1 && i >= 0 && !turns[i].translation) {
        return replaceAt(turns, i, { ...turns[i], original: `${turns[i].original} ${action.text}`.trim() });
      }
      return [...turns, newTurn("peer", action.from, action.to, action.text)];
    }
    case "peer_translation": {
      const i = lastIndexOfSide(turns, "peer");
      if (i < 0) return [...turns, newTurn("peer", action.from, action.to, "", action.text)];
      const t = turns[i];
      return replaceAt(turns, i, { ...t, translation: t.translation ? `${t.translation} ${action.text}` : action.text });
    }
    case "peer_delay": {
      const i = lastIndexOfSide(turns, "peer");
      if (i < 0 || turns[i].delayMs != null) return turns;
      return replaceAt(turns, i, { ...turns[i], delayMs: action.ms });
    }
    case "clear":
      return [];
    default:
      return turns;
  }
}
const lastIndexOf_me = (turns) => lastIndexOfSide(turns, "me");

// ---- Friendly error messages (t gives the text in the page language) ----
function explainServerError(m, t) {
  let raw = m?.data?.error ?? m?.data?.message ?? m?.message ?? m;
  if (typeof raw === "object") {
    try { raw = JSON.stringify(raw); } catch { raw = t("err.unknown"); }
  }
  const text = String(raw);
  if (/429|rate.?limit|quota|too many requests/i.test(text)) return t("err.limit");
  if (/deepgram|speech recognition|stt/i.test(text)) return t("err.stt");
  if (/tts|edge/i.test(text)) return t("err.tts");
  return t("err.server", { text });
}

function explainError(e, t) {
  const name = e?.name || "";
  let raw = e?.message ?? e?.data?.message ?? e?.data ?? e ?? "";
  if (typeof raw === "object") {
    try { raw = raw.message || JSON.stringify(raw); } catch { raw = t("err.unknown"); }
  }
  const msg = String(raw);
  if (name === "NotAllowedError" || /permission|denied|not allowed/i.test(msg)) return t("err.micBlocked");
  if (name === "NotFoundError" || /no (audio|microphone)|requested device not found/i.test(msg)) return t("err.noMic");
  if (/room_full/i.test(msg)) return t("err.roomFull");
  if (/room code is not valid/i.test(msg)) return t("room.invalid");
  if (/server_busy|\b503\b|service unavailable/i.test(msg)) return t("err.busy");
  if (/failed to fetch|networkerror|load failed|timeout|timed out/i.test(msg)) return t("err.network");
  return t("err.generic", { msg: msg || t("err.unknown") });
}

const PHASES = ["idle", "listening", "hearing", "processing", "speaking"];

// The three stages a sentence goes through, shown as lamps with an icon each (so they can be read without words).
const LAMPS = [
  ["listening", "ear"],
  ["processing", "gear"],
  ["speaking", "wave"],
];

// Something to try, in each language: it has a name, a phone number and a time, the hard cases for a translator.
const EXAMPLES = {
  en: "Hi, my name is Ananya Rao. I'd like to book a table for four people at 7:30 tonight.",
  hi: "नमस्ते, मेरा नाम अनन्या राव है। मुझे आज रात साढ़े सात बजे चार लोगों के लिए टेबल चाहिए।",
  te: "నమస్కారం, నా పేరు అనన్య రావు. ఈ రాత్రి ఏడున్నరకు నలుగురికి టేబుల్ కావాలి.",
};

// Room codes avoid look-alike characters (0/O, 1/I/L) so they can be read out loud or typed from a screen.
const CODE_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
function newRoomCode() {
  const bytes = new Uint8Array(6);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => CODE_CHARS[b % CODE_CHARS.length]).join("");
}
const cleanCode = (raw) => String(raw || "").replace(/\s+/g, "").toUpperCase();
const validCode = (code) => /^[A-Z0-9]{4,8}$/.test(code);
const roomLink = (code) => `${window.location.origin}${window.location.pathname}?room=${code}`;
function readUrlParams() {
  try {
    const q = new URLSearchParams(window.location.search);
    const room = cleanCode(q.get("room"));
    return { room: validCode(room) ? room : "", solo: q.get("mode") === "solo" };
  } catch {
    return { room: "", solo: false };
  }
}

const PACE_VALUES = ["normal", "fast", "patient", "support"];
const TALK_VALUES = ["stop", "queue"];
const VOICE_VALUES = ["unspecified", "female", "male"];

const Icon = ({ name }) => {
  const paths = {
    mic: "M12 14a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v5a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0M12 16v4M9 20h6",
    micoff: "M4 4l16 16M9 9v2a3 3 0 0 0 4.5 2.6M15 10.5V6a3 3 0 0 0-5.7-1.3M17 11a5 5 0 0 1-.6 2.4M12 16v4M9 20h6M7 11a5 5 0 0 0 .8 2.7",
    swap: "M7 7h12m0 0-3-3m3 3-3 3M17 17H5m0 0 3-3m-3 3 3 3",
    sliders: "M4 7h9M17 7h3M4 17h3M11 17h9M13 5v4M7 15v4",
    chevron: "m6 9 6 6 6-6",
    down: "M12 4v12m0 0-4-4m4 4 4-4M5 20h14",
    close: "M6 6l12 12M18 6 6 18",
    globe: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM3 12h18M12 3c2.5 2.5 3.5 5.5 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-5.5-3.5-9s1-6.5 3.5-9Z",
    ear: "M7 9a5 5 0 0 1 10 0c0 3-3 3.5-3 6.5a2.5 2.5 0 0 1-5 0M10 9a2 2 0 0 1 4 0",
    gear: "M12 8v.01M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1",
    wave: "M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4",
  };
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d={paths[name]} />
    </svg>
  );
};

// Local preview only (npm run dev, ?preview=live): fills the page with sample data so it can be photographed.
const PREVIEW_WAV = import.meta.env.DEV && new URLSearchParams(window.location.search).get("media") === "wav";
const PREVIEW = import.meta.env.DEV ? new URLSearchParams(window.location.search).get("preview") : null;
const PREVIEW_TURNS = PREVIEW === "room"
  ? [
      { id: "r1", side: "me", original: "Hi, my name is Ananya Rao. I'd like to book a table for four people at 7:30 tonight.", translation: "नमस्ते, मेरा नाम अनन्या राव है। मैं आज रात 7:30 बजे चार लोगों के लिए एक टेबल बुक करना चाहूँगी।", segments: [], delayMs: null, from: "en", to: "hi" },
      { id: "r2", side: "peer", original: "जी ज़रूर, खिड़की के पास एक शांत कोना खाली है।", translation: "Of course, a quiet corner by the window is free.", segments: [], delayMs: 2300, from: "hi", to: "en" },
    ]
  : PREVIEW
  ? [...(PREVIEW === "many"
      ? Array.from({ length: 6 }, (_, i) => ({ id: `m${i}`, original: `Earlier sentence number ${i + 1} that I said to the interpreter.`, translation: `पहले का वाक्य संख्या ${i + 1}, जो मैंने दुभाषिए से कहा।`, segments: [], delayMs: 2300, from: "en", to: "hi" }))
      : []),
    
      { id: "a", original: "Hi, my name is Ananya Rao. I'd like to book a table for four people at 7:30 tonight.", translation: "नमस्ते, मेरा नाम अनन्या राव है। मैं आज रात 7:30 बजे चार लोगों के लिए एक टेबल बुक करना चाहूँगी।", segments: [], delayMs: 2400, from: "en", to: "hi" },
      { id: "b", original: "Do you have a quiet corner near the window?", translation: "क्या आपके पास खिड़की के पास कोई शांत कोना है?", segments: [], delayMs: 2100, from: "en", to: "hi" },
    ]
  : [];



function Choice({ name, value, onChange, options }) {
  return (
    <div className="choices" role="radiogroup">
      {options.map((o) => (
        <label key={o.value} className={`choice ${value === o.value ? "on" : ""}`}>
          <input type="radio" name={name} value={o.value} checked={value === o.value} onChange={() => onChange(o.value)} />
          <span className="choice-title">{o.title}</span>
          {o.desc && <span className="choice-desc">{o.desc}</span>}
        </label>
      ))}
    </div>
  );
}

export default function App() {
  // The language I speak is the language of the whole page. A person who cannot read it can override
  // just the page text from the dropdown at the top; that override ends as soon as "I speak" changes.
  const [source, setSource] = useState(() => detectUiLang());
  const [target, setTarget] = useState(() => (detectUiLang() === "en" ? "hi" : "en"));
  const [override, setOverride] = useState(null);
  // Two people in a room (the default), or one person trying it alone.
  const [mode, setMode] = useState(() => (readUrlParams().solo ? "solo" : "room"));
  const [roomCode, setRoomCode] = useState(() => (PREVIEW === "room" ? "K7M2QX" : readUrlParams().room));
  const [codeInput, setCodeInput] = useState("");
  const [roomState, setRoomState] = useState(PREVIEW === "room" ? { peer: true, peer_lang: "hi", problem: null } : null); // { peer, peer_lang, problem } from the server
  const [copied, setCopied] = useState(false);
  const modeRef = useRef(mode);
  modeRef.current = mode;
  const roomCodeRef = useRef(roomCode);
  roomCodeRef.current = roomCode;
  const joinedRef = useRef(false);
  const hadPeerRef = useRef(false);
  const [peerLeft, setPeerLeft] = useState(false);
  const waitTimer = useRef(null);
  const uiLang = override ?? source;
  const t = useCallback((key, vars) => makeT(uiLang)(key, vars), [uiLang]);
  const tRef = useRef(t);
  tRef.current = t;
  const [gender, setGender] = useState("unspecified");
  const [talkover, setTalkover] = useState("stop"); // what happens when I talk during the translation
  const [pace, setPace] = useState("normal"); // how long the app waits before it translates
  const [conn, setConn] = useState(PREVIEW === "connecting" ? "connecting" : PREVIEW ? "connected" : "disconnected"); // disconnected | connecting | connected
  const [ready, setReady] = useState(Boolean(PREVIEW) && PREVIEW !== "connecting");
  const [phase, setPhase] = useState(PREVIEW ? (PHASES.includes(PREVIEW) ? PREVIEW : "listening") : "idle");
  const [micOn, setMicOn] = useState(true);
  const [interim, setInterim] = useState(PREVIEW === "hearing" ? "Do you have a quiet corner near the" : "");
  const [error, setError] = useState(null);
  const connectedAt = useRef(null);
  const [health, setHealth] = useState(
    PREVIEW === "settings" ? { cpu: 94, worst_delay_ms: 310, throttled_ms: 2100, window_ms: 5000, verdict: "struggling" } : null,
  );
  const [langStatus, setLangStatus] = useState("idle"); // idle | applying | ok | error
  const [slowConnect, setSlowConnect] = useState(PREVIEW === "connecting");
  const [turns, dispatch] = useReducer(turnsReducer, PREVIEW_TURNS);

  const clientRef = useRef(null);
  const audioRef = useRef(null);
  const meterRef = useRef(null);
  const endRef = useRef(null);
  const sheetRef = useRef(null);
  const consoleRef = useRef(null);
  const userDisconnected = useRef(false);
  const stoppedAt = useRef(null);
  // Latest language choice, readable from event callbacks without stale values.
  // In a room, what I say is translated into the other person's language.
  const effectiveTarget = mode === "room" && roomState?.peer_lang ? roomState.peer_lang : target;
  const langsRef = useRef({ source, target });
  langsRef.current = { source, target: effectiveTarget };

  // The console is docked at the bottom on phones. Tell the page how tall it is, so nothing hides behind it.
  useEffect(() => {
    const el = consoleRef.current;
    if (!el) return undefined;
    const set = () => document.documentElement.style.setProperty("--dock", `${el.offsetHeight}px`);
    set();
    const ro = new ResizeObserver(set);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // The page language is announced to screen readers; the spoken language is remembered for the next visit.
  useEffect(() => {
    document.documentElement.lang = uiLang;
    document.title = t("brand");
  }, [uiLang, t]);
  useEffect(() => {
    setOverride(null);
    saveUiLang(source);
  }, [source]);
  // Read the first instruction aloud in the chosen language, if this device has a voice for it.
  const announce = (code) => {
    if (conn === "disconnected") speakLocal(makeT(code)("hint.idle"), code);
  };
  const pickUiLang = (code) => {
    setOverride(code === source ? null : code);
    announce(code);
  };
  // Read errors aloud too, for people who do not read the page language easily.
  useEffect(() => {
    if (error) speakLocal(error, uiLang);
  }, [error]); // eslint-disable-line react-hooks/exhaustive-deps

  // Keep the newest turn in view.
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns, interim]);

  const cleanupClient = useCallback(() => {
    clientRef.current = null;
    setReady(false);
    setPhase("idle");
    setInterim("");
    setLangStatus("idle");
    setHealth(null);
    setRoomState(null);
    setPeerLeft(false);
    joinedRef.current = false;
    hadPeerRef.current = false;
    clearTimeout(waitTimer.current);
    if (audioRef.current) audioRef.current.srcObject = null;
    meterRef.current?.style.setProperty("--level", "0");
  }, []);

  const connect = useCallback(async () => {
    setError(null);
    setConn("connecting");
    userDisconnected.current = false;

    // Ask for the microphone first, so a blocked or missing microphone is reported as exactly that
    // (and not as a server problem).
    try {
      const probe = await navigator.mediaDevices.getUserMedia({ audio: true });
      probe.getTracks().forEach((track) => track.stop());
    } catch (e) {
      setError(explainError(e, tRef.current));
      setConn("disconnected");
      return;
    }

    const client = new PipecatClient({
      // Local testing only (npm run dev, ?media=wav): skip the Daily CDN download that the default microphone handling needs.
      transport: new SmallWebRTCTransport(PREVIEW_WAV ? { mediaManager: new WavMediaManager() } : undefined),
      enableMic: true,
      enableCam: false,
      callbacks: {
        onConnected: () => {
          connectedAt.current = performance.now();
          setConn("connected");
        },
        onDisconnected: () => {
          setConn("disconnected");
          cleanupClient();
          if (!userDisconnected.current) {
            // The free server ends every session after 10 minutes; say so instead of blaming the network.
            const secs = connectedAt.current ? (performance.now() - connectedAt.current) / 1000 : 0;
            setError(secs >= 570 ? tRef.current("err.timeLimit") : tRef.current("err.lost"));
          }
          connectedAt.current = null;
        },
        onBotReady: () => {
          setReady(true);
          setPhase("listening");
        },
        onError: (m) => {
          console.error("Pipecat error:", m);
          setError(explainServerError(m, tRef.current));
        },
        onDeviceError: (e) => setError(explainError(e)),
        onServerMessage: (m) => {
          if (!m || typeof m !== "object") return;
          if (m.type === "server-health") setHealth(m);
          else if (m.type === "room-state") {
            if (hadPeerRef.current && !m.peer) setPeerLeft(true);
            if (m.peer) setPeerLeft(false);
            hadPeerRef.current = hadPeerRef.current || m.peer;
            setRoomState(m);
          } else if (m.type === "peer-original") {
            dispatch({ type: "peer_original", text: m.text, from: m.lang, to: langsRef.current.source });
          } else if (m.type === "peer-translation") {
            dispatch({ type: "peer_translation", text: m.text, from: langsRef.current.target, to: m.lang });
          } else if (m.type === "peer-latency") {
            dispatch({ type: "peer_delay", ms: m.secs * 1000 });
          }
        },
        onTrackStarted: (track, participant) => {
          // Play the bot's voice.
          if (track.kind === "audio" && !participant?.local && audioRef.current) {
            audioRef.current.srcObject = new MediaStream([track]);
            audioRef.current.play().catch(() => {});
          }
        },
        onClientUserAudioLevel: (level) => meterRef.current?.style.setProperty("--level", String(Math.min(1, level * 1.8))),
        onUserStartedSpeaking: () => setPhase("hearing"),
        onUserStoppedSpeaking: () => {
          stoppedAt.current = performance.now();
          setPhase("processing");
          if (modeRef.current === "room") {
            // In a room the translation is played to the other person, so nothing will be heard here.
            // Go back to "listening" once the translated text arrives, or after a while if it never does.
            clearTimeout(waitTimer.current);
            waitTimer.current = setTimeout(() => setPhase((p) => (p === "processing" ? "listening" : p)), 9000);
          }
        },
        onBotStartedSpeaking: () => {
          setPhase("speaking");
          if (stoppedAt.current != null) {
            dispatch({ type: "delay", ms: performance.now() - stoppedAt.current });
            stoppedAt.current = null;
          }
        },
        onBotStoppedSpeaking: () => setPhase("listening"),
        onUserInput: (d) => {
          if (d.input_type && d.input_type !== "transcription") return;
          if (!d.final) return setInterim(d.text);
          setInterim("");
          if (d.text?.trim()) {
            dispatch({ type: "user_final", text: d.text.trim(), from: langsRef.current.source, to: langsRef.current.target });
          }
        },
        onBotOutput: (d) => {
          const kind = d.output_type ?? d.aggregated_by ?? "sentence";
          if (kind !== "sentence" || !d.text?.trim()) return;
          if (modeRef.current === "room") setPhase((p) => (p === "processing" ? "listening" : p));
          dispatch({
            type: "bot_sentence",
            text: d.text.trim(),
            segmentId: d.segment_id,
            from: langsRef.current.source,
            to: langsRef.current.target,
          });
        },
      },
    });
    clientRef.current = client;

    try {
      await client.initDevices(); // asks for microphone permission up front
    } catch (e) {
      setError(explainError(e, tRef.current));
      setConn("disconnected");
      cleanupClient();
      return;
    }

    try {
      await client.startBotAndConnect({
        endpoint: `${BOT_URL}/start`,
        requestData: { createDailyRoom: false, enableDefaultIceServers: true, transport: "webrtc" },
      });
      setMicOn(true);
    } catch (e) {
      console.error("Connect failed:", e);
      userDisconnected.current = true; // so the generic "connection lost" banner doesn't hide the real reason
      try {
        await client.disconnect();
      } catch {
        /* already closed */
      }
      setConn("disconnected");
      cleanupClient();
      setError(explainError(e, tRef.current));
    }
  }, [cleanupClient]);

  const disconnect = useCallback(async () => {
    userDisconnected.current = true;
    try {
      await clientRef.current?.disconnect();
    } catch {
      /* ignore */
    }
    setConn("disconnected");
    cleanupClient();
  }, [cleanupClient]);

  const rememberRoomInAddress = (code) => {
    try {
      window.history.replaceState(null, "", code ? `?room=${code}` : window.location.pathname);
    } catch { /* ignore */ }
  };
  const startRoom = () => {
    const code = roomCodeRef.current || newRoomCode();
    roomCodeRef.current = code;
    setRoomCode(code);
    rememberRoomInAddress(code);
    connect();
  };
  const joinRoom = () => {
    const code = cleanCode(codeInput);
    if (!validCode(code)) {
      setError(tRef.current("room.invalid"));
      return;
    }
    roomCodeRef.current = code;
    setRoomCode(code);
    rememberRoomInAddress(code);
    connect();
  };
  const newConversation = () => {
    roomCodeRef.current = "";
    setRoomCode("");
    rememberRoomInAddress("");
  };
  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(roomLink(roomCode));
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError(roomLink(roomCode)); // clipboard blocked: show the link so it can be copied by hand
    }
  };
  const pickMode = (m) => {
    setMode(m);
    if (m === "solo") rememberRoomInAddress("");
  };

  const toggleMic = useCallback(() => {
    const next = !micOn;
    clientRef.current?.enableMic(next);
    setMicOn(next);
    if (!next) meterRef.current?.style.setProperty("--level", "0");
  }, [micOn]);

  // Tell the bot which languages and listening style to use: once it is ready, and whenever they change.
  // In a room the bot is also told which conversation to join, and works out the other language by itself.
  useEffect(() => {
    const client = clientRef.current;
    if (!ready || !client) return;
    let cancelled = false;
    setLangStatus("applying");
    let request;
    let first = false;
    if (modeRef.current === "room") {
      const settings = { source, gender, pace };
      first = !joinedRef.current;
      joinedRef.current = true;
      request = client.sendClientRequest(first ? "join-room" : "set-languages", first ? { room: roomCodeRef.current, ...settings } : settings, 10000);
    } else {
      request = client.sendClientRequest("set-languages", { source, target, gender, pace, talkover }, 10000);
    }
    request
      .then(() => !cancelled && setLangStatus("ok"))
      .catch((e) => {
        if (cancelled && !first) return; // a refused join must always be reported
        setLangStatus("error");
        let text = e?.message ?? e?.data ?? e ?? "";
        if (typeof text === "object") {
          try { text = JSON.stringify(text); } catch { text = ""; }
        }
        text = String(text);
        setError(/room_full|room code is not valid/i.test(text) ? explainError({ message: text }, tRef.current) : tRef.current("err.switch", { msg: text }));
        if (/room_full|room code is not valid/i.test(text)) {
          userDisconnected.current = true;
          clientRef.current?.disconnect().catch(() => {});
        }
      });
    return () => {
      cancelled = true;
    };
  }, [ready, source, target, gender, pace, talkover]);

  // The free server sleeps when idle. Say so, instead of leaving people staring at "Connecting".
  const connecting = conn === "connecting";
  useEffect(() => {
    if (!connecting) {
      setSlowConnect(false);
      return undefined;
    }
    const timer = setTimeout(() => setSlowConnect(true), 7000);
    return () => clearTimeout(timer);
  }, [connecting]);

  // Local preview only: open the settings sheet for a screenshot.
  useEffect(() => {
    if (PREVIEW === "settings") sheetRef.current?.showModal();
  }, []);

  // Leaving the page ends the call.
  useEffect(() => {
    const onLeave = () => clientRef.current?.disconnect();
    window.addEventListener("pagehide", onLeave);
    return () => window.removeEventListener("pagehide", onLeave);
  }, []);

  const pickSource = (code) => {
    announce(code);
    setSource(code);
    if (code === target) setTarget(source); // never allow the same language on both sides
  };
  const pickTarget = (code) => {
    setTarget(code);
    if (code === source) setSource(target);
  };
  const swap = () => {
    announce(target);
    setSource(target);
    setTarget(source);
  };

  const connected = conn === "connected";
  const live = connected && ready;
  // Ends my turn now, so a slow speaker never has to race the pause detector.
  const translateNow = () => {
    try {
      clientRef.current?.sendClientMessage("translate-now", {});
    } catch (e) {
      console.warn("translate-now failed", e);
    }
  };
  const saveTranscript = () => {
    const text = turns
      .map(
        (turn) =>
          `${lname(turn.from)}: ${turn.original}\n${lname(turn.to)}: ${turn.translation || t("notTranslated")}`
      )
      .join("\n\n");
    const url = URL.createObjectURL(new Blob([text + "\n"], { type: "text/plain;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "interpreter-transcript.txt";
    a.click();
    URL.revokeObjectURL(url);
  };
  const lname = (code) => t(`lname.${code}`);
  const native = (code) => LANGUAGES.find((l) => l.code === code)?.native ?? code;
  const activeLamp = !live || !micOn ? null : phase === "hearing" ? "listening" : phase;
  const statusText = connecting
    ? t("state.connecting")
    : !connected
    ? t("state.offline")
    : !ready
    ? t("state.starting")
    : !micOn
    ? t("state.muted")
    : t(`phase.${phase}`);
  const hint = connecting
    ? slowConnect
      ? t("hint.waking")
      : t("hint.settingUp")
    : !connected
    ? t(mode === "room" ? "hint.roomIdle" : "hint.start")
    : !ready
    ? t("hint.almost")
    : !micOn
    ? t("hint.unmute")
    : mode === "room" && roomState && roomState.problem === "same"
    ? t("room.same", { lang: lname(source) })
    : mode === "room" && roomState && !roomState.peer
    ? t("room.waiting")
    : mode === "solo" && phase === "speaking" && talkover === "queue"
    ? t("hint.queue")
    : t(`hint.${phase}`);
  const roomStatusText = !roomState
    ? ""
    : roomState.problem === "same"
    ? t("room.same", { lang: lname(source) })
    : roomState.peer
    ? t("room.connected", { lang: lname(roomState.peer_lang) })
    : peerLeft
    ? t("room.peerLeft")
    : t("room.waiting");
  const customSettings = pace !== "normal" || (mode !== "room" && talkover !== "stop") || gender !== "unspecified";
  const paceChoices = PACE_VALUES.map((v) => ({ value: v, title: t(`pace.${v}`), desc: t(`pace.${v}.d`) }));
  const talkChoices = TALK_VALUES.map((v) => ({ value: v, title: t(`talk.${v}`), desc: t(`talk.${v}.d`) }));
  const voiceChoices = VOICE_VALUES.map((v) => ({ value: v, title: t(`voice.${v}`), desc: "" }));
  const paceName = paceChoices.find((c) => c.value === pace)?.title;

  const LangPick = ({ value, onChange, caption }) => (
    <label className="pick">
      <span className="caption">{caption}</span>
      <span className="pick-body">
        <span className="word" lang={value}>{native(value)}</span>
        <Icon name="chevron" />
      </span>
      <select value={value} onChange={(e) => onChange(e.target.value)} aria-label={caption}>
        {LANGUAGES.map((l) => (
          <option key={l.code} value={l.code}>
            {l.code === "en" ? l.label : `${l.label} (${l.native})`}
          </option>
        ))}
      </select>
    </label>
  );

  // A small dropdown, each language in its own script, for people who cannot read the language they speak.
  const PageLang = () => (
    <label className="uilang">
      <Icon name="globe" />
      <span className="uilang-word" lang={uiLang}>{UI_LANGS.find((l) => l.code === uiLang)?.name}</span>
      <Icon name="chevron" />
      <select value={uiLang} onChange={(e) => pickUiLang(e.target.value)} aria-label={t("pageLang")}>
        {UI_LANGS.map((l) => (
          <option key={l.code} value={l.code} lang={l.code}>{l.name}</option>
        ))}
      </select>
    </label>
  );

  const statusWord = connecting ? t("st.connecting") : connected ? (ready ? t("st.live") : t("st.starting")) : t("st.offline");

  return (
    <div className="app">
      <header className="top">
        <h1 className="brand">{t("brand")}</h1>
        <PageLang />
        <span className={`status status-${conn}`} role="status">
          <i className="dot" />
          {statusWord}
        </span>
      </header>

      {error && (
        <div className="banner" role="alert">
          <span>{error}</span>
          <span className="banner-actions">
            {!connected && !connecting && <button className="btn small" onClick={mode === "room" && roomCode ? startRoom : connect}>{t("tryAgain")}</button>}
            <button className="link" onClick={() => setError(null)}>{t("dismiss")}</button>
          </span>
        </div>
      )}

      <main className="shell">
        <section className="panel" aria-label={t("aria.controls")}>
          {!connected && !connecting && (
            <div className="modes" role="group" aria-label={t("mode.aria")}>
              {["room", "solo"].map((m) => (
                <button
                  key={m}
                  type="button"
                  className={`mode-btn ${mode === m ? "on" : ""}`}
                  aria-pressed={mode === m}
                  onClick={() => pickMode(m)}
                >
                  {t(`mode.${m}`)}
                </button>
              ))}
            </div>
          )}
          {mode === "solo" && !connected && !connecting && <p className="mode-note">{t("mode.solo.d")}</p>}
          {mode === "room" ? (
            <div className="pair one" role="group" aria-label={t("aria.languages")}>
              <LangPick value={source} onChange={pickSource} caption={t("iSpeak")} />
            </div>
          ) : (
            <div className="pair" role="group" aria-label={t("aria.languages")}>
              <LangPick value={source} onChange={pickSource} caption={t("iSpeak")} />
              <button className="swap" onClick={swap} aria-label={t("aria.swap")} title={t("swap")}>
                <Icon name="swap" />
              </button>
              <LangPick value={target} onChange={pickTarget} caption={t("theyHear")} />
            </div>
          )}
          <p className="langnote" aria-live="polite">
            {langStatus === "applying" && t("switching")}
            {langStatus === "error" && t("switchFailed")}
          </p>

          {mode === "room" && !connected && !connecting && (
            <div className="roombox">
              <label className="caption" htmlFor="room-code">{t("room.joinTitle")}</label>
              <div className="join-row">
                <input
                  id="room-code"
                  className="code-input"
                  value={codeInput}
                  maxLength={8}
                  placeholder="ABC123"
                  autoCapitalize="characters"
                  autoComplete="off"
                  spellCheck={false}
                  aria-label={t("room.codeLabel")}
                  onChange={(e) => setCodeInput(cleanCode(e.target.value))}
                  onKeyDown={(e) => e.key === "Enter" && joinRoom()}
                />
                <button className="btn" onClick={joinRoom}>{t("room.join")}</button>
              </div>
              {roomCode && (
                <button className="link" onClick={newConversation}>{t("room.new")}</button>
              )}
            </div>
          )}
          {mode === "room" && (connected || connecting) && roomCode && (
            <div className="roombox live">
              <p className="room-share">{t("room.share")}</p>
              <div className="code-row">
                <strong className="code" lang="en">{roomCode}</strong>
                <button className="btn small" onClick={copyLink}>{copied ? t("room.copied") : t("room.copy")}</button>
              </div>
              <p className="room-status" aria-live="polite">{roomStatusText}</p>
            </div>
          )}

          <div className="console" ref={consoleRef}>
            <ol className="lamps" aria-label={t("aria.progress")}>
              {LAMPS.map(([id, icon]) => (
                <li key={id} className={`lamp lamp-${id} ${activeLamp === id ? "on" : ""}`} aria-current={activeLamp === id ? "step" : undefined}>
                  <Icon name={icon} />
                  {t(`lamp.${id}`)}
                </li>
              ))}
            </ol>

            {!connected ? (
              <button className="btn primary start" onClick={mode === "room" ? startRoom : connect} disabled={connecting}>
                <Icon name="mic" />
                {connecting
                  ? t("connecting")
                  : mode === "room"
                  ? roomCode
                    ? t("room.joinNamed", { code: roomCode })
                    : t("room.start")
                  : t("start")}
              </button>
            ) : (
              <div className="mic-row">
                <button
                  className={`mic ${micOn ? "on" : "off"}`}
                  onClick={toggleMic}
                  disabled={!ready}
                  aria-pressed={micOn}
                  aria-label={micOn ? t("aria.mute") : t("aria.unmute")}
                >
                  <Icon name={micOn ? "mic" : "micoff"} />
                </button>
                <div className="mic-info">
                  <strong className="state">{statusText}</strong>
                  <div className="vu" ref={meterRef} aria-hidden="true"><i /></div>
                </div>
              </div>
            )}

            <p className={`hint ${slowConnect ? "warn" : ""}`} aria-live="polite">{hint}</p>

            <div className="actions">
              {live && micOn && (
                <button className="btn" onClick={translateNow} title={t("translateNowTitle")}>
                  {t("translateNow")}
                </button>
              )}
              <button className="btn quiet" onClick={() => sheetRef.current?.showModal()}>
                <Icon name="sliders" />
                {t("settings")}
                {customSettings && <i className="badge" aria-label={t("aria.changed")} />}
              </button>
              {(connected || connecting) && (
                <button className="btn quiet danger" onClick={disconnect}>
                  {connecting ? t("cancel") : t("end")}
                </button>
              )}
            </div>
            {pace === "support" && <p className="chip">{t("speechSupportOn")}</p>}
          </div>
        </section>

        <section className="transcript" aria-label={t("conversation")}>
          <div className="t-head">
            <h2>{t("conversation")}</h2>
            {turns.length > 0 && (
              <span className="t-actions">
                <button className="link" onClick={saveTranscript}><Icon name="down" />{t("save")}</button>
                <button className="link" onClick={() => dispatch({ type: "clear" })}>{t("clear")}</button>
              </span>
            )}
          </div>
          <div className="list" aria-live="polite">
            {turns.length === 0 && !interim && (
              <div className="empty">
                <p className="empty-title">{mode === "room" ? t("room.emptyTitle") : t(`to.${target}`)}</p>
                <ol className="steps">
                  {mode === "room" ? (
                    <>
                      <li>{t("room.step.1")}</li>
                      <li>{t("room.step.2")}</li>
                      <li>{t("room.step.3")}</li>
                    </>
                  ) : (
                    <>
                      <li>{t("step.1")}</li>
                      <li>{t("step.2")}</li>
                      <li>{t("step.3")}</li>
                    </>
                  )}
                </ol>
                <p className="try">{t("trySaying")}</p>
                <p className="try-line" lang={source}>{EXAMPLES[source]}</p>
              </div>
            )}
            {turns.map((turn) => (
              <article className={`turn ${turn.side === "peer" ? "peer" : ""}`} key={turn.id}>
                {mode === "room" && <p className="who">{turn.side === "peer" ? t("room.other") : t("room.you")}</p>}
                <p className="said" lang={turn.from}>{turn.original || "…"}</p>
                <p className="rendered" lang={turn.to}>
                  {turn.translation || <span className="pending">{t("translating")}</span>}
                </p>
                <span className="meta">
                  {t("turnMeta", { from: lname(turn.from), to: lname(turn.to) })}
                  {turn.delayMs != null && ` · ${t(turn.side === "peer" ? "room.arrivedIn" : "repliedIn", { s: (turn.delayMs / 1000).toFixed(1) })}`}
                </span>
              </article>
            ))}
            {interim && (
              <article className="turn live">
                <p className="said" lang={source}>{interim}</p>
              </article>
            )}
            <div ref={endRef} className="end" />
          </div>
        </section>
      </main>

      <dialog
        className="sheet"
        ref={sheetRef}
        onClick={(e) => {
          if (e.target === sheetRef.current) sheetRef.current.close();
        }}
      >
        <div className="sheet-body">
        <div className="sheet-head">
          <h2>{t("settings.title")}</h2>
          <button className="link" onClick={() => sheetRef.current?.close()} aria-label={t("aria.closeSettings")}>
            <Icon name="close" />
          </button>
        </div>
        <fieldset>
          <legend>{t("pace.legend")}</legend>
          <Choice name="pace" value={pace} onChange={setPace} options={paceChoices} />
        </fieldset>
        {mode !== "room" && (
          <fieldset>
            <legend>{t("talk.legend")}</legend>
            <Choice name="talkover" value={talkover} onChange={setTalkover} options={talkChoices} />
          </fieldset>
        )}
        <fieldset>
          <legend>{t("voice.legend")}</legend>
          <Choice name="voice" value={gender} onChange={setGender} options={voiceChoices} />
        </fieldset>
        <div className="health" aria-live="polite">
          <h3>{t("health.title")}</h3>
          {health ? (
            <>
              <p className={`health-verdict ${health.verdict}`}>{t(`health.${health.verdict}`)}</p>
              <p className="health-numbers">
                {t("health.numbers", {
                  cpu: health.cpu,
                  delay: health.worst_delay_ms,
                  thr: (health.throttled_ms / 1000).toFixed(1),
                  win: Math.round(health.window_ms / 1000),
                })}
              </p>
            </>
          ) : (
            <p className="health-numbers">{t("health.empty")}</p>
          )}
        </div>
        <p className="sheet-note">
          {paceName ? t("settings.noteStyle", { style: paceName }) : t("settings.note")}
        </p>
        <button className="btn primary" onClick={() => sheetRef.current?.close()}>{t("done")}</button>
        </div>
      </dialog>

      <audio ref={audioRef} autoPlay />
    </div>
  );
}
