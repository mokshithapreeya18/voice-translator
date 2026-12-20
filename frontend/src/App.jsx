import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { PipecatClient } from "@pipecat-ai/client-js";
import { SmallWebRTCTransport } from "@pipecat-ai/small-webrtc-transport";

const BOT_URL = (import.meta.env.VITE_BOT_URL || "http://localhost:7860").replace(/\/$/, "");

const LANGUAGES = [
  { code: "en", label: "English", native: "English" },
  { code: "hi", label: "Hindi", native: "हिन्दी" },
  { code: "te", label: "Telugu", native: "తెలుగు" },
];
const langLabel = (code) => LANGUAGES.find((l) => l.code === code)?.label ?? code;

// ---- Conversation turns: one card per thing you said --------------------
// original = what the speech recognizer heard, translation = what the bot says back.
function turnsReducer(turns, action) {
  const last = turns[turns.length - 1];
  switch (action.type) {
    case "user_final": {
      // Several final transcripts before the bot answers belong to the same turn.
      if (last && !last.translation) {
        return [...turns.slice(0, -1), { ...last, original: `${last.original} ${action.text}`.trim() }];
      }
      return [
        ...turns,
        { id: crypto.randomUUID(), original: action.text, translation: "", segments: [], delayMs: null, from: action.from, to: action.to },
      ];
    }
    case "bot_sentence": {
      const base = last ?? { id: crypto.randomUUID(), original: "", translation: "", segments: [], delayMs: null, from: action.from, to: action.to };
      const segments = [...base.segments];
      const idx = action.segmentId != null ? segments.findIndex((s) => s.id === action.segmentId) : -1;
      if (idx >= 0) segments[idx] = { ...segments[idx], text: action.text };
      else if (segments.length === 0 || segments[segments.length - 1].text !== action.text) {
        segments.push({ id: action.segmentId, text: action.text });
      }
      const updated = { ...base, segments, translation: segments.map((s) => s.text).join(" ") };
      return last ? [...turns.slice(0, -1), updated] : [...turns, updated];
    }
    case "delay": {
      if (!last || last.delayMs != null) return turns;
      return [...turns.slice(0, -1), { ...last, delayMs: action.ms }];
    }
    case "clear":
      return [];
    default:
      return turns;
  }
}

// ---- Friendly error messages ---------------------------------------------
function explainServerError(m) {
  let raw = m?.data?.error ?? m?.data?.message ?? m?.message ?? m;
  if (typeof raw === "object") {
    try { raw = JSON.stringify(raw); } catch { raw = "unknown error"; }
  }
  const text = String(raw);
  if (/429|rate.?limit|quota|too many requests/i.test(text)) {
    return "The free translation service has hit its limit for now. Wait a minute (or until tomorrow if it was a daily limit) and try again.";
  }
  if (/deepgram|speech recognition|stt/i.test(text)) {
    return "Speech recognition had a brief problem. If it doesn't recover, press End session and start again.";
  }
  if (/tts|edge/i.test(text)) {
    return "The voice service had a brief problem. Say it again, or restart the session.";
  }
  return `Server problem: ${text}`;
}

function explainError(e) {
  const name = e?.name || "";
  let raw = e?.message ?? e?.data?.message ?? e?.data ?? e ?? "";
  if (typeof raw === "object") {
    try { raw = raw.message || JSON.stringify(raw); } catch { raw = "unknown error"; }
  }
  const msg = String(raw);
  if (name === "NotAllowedError" || /permission|denied|not allowed/i.test(msg)) {
    return "Microphone access is blocked. Click the lock icon in the address bar, allow the microphone, then press Start again.";
  }
  if (name === "NotFoundError" || /no (audio|microphone)|requested device not found/i.test(msg)) {
    return "No microphone was found. Plug one in (or pick it in your system settings) and try again.";
  }
  if (/failed to fetch|networkerror|load failed|timeout|timed out/i.test(msg)) {
    return "Couldn't reach the translation server. Check your internet connection and try again.";
  }
  return `Something went wrong: ${msg || "unknown error"}`;
}

const PHASES = {
  idle: { label: "Not connected", hint: "Tap Start to begin." },
  listening: { label: "Listening", hint: "Go ahead and speak." },
  hearing: { label: "Hearing you", hint: "Keep going, pause when you're done." },
  processing: { label: "Translating", hint: "Working on it..." },
  speaking: { label: "Speaking", hint: "Talk any time to interrupt." },
};

export default function App() {
  const [source, setSource] = useState("en");
  const [target, setTarget] = useState("hi");
  const [gender, setGender] = useState("unspecified");
  const [talkover, setTalkover] = useState("stop"); // what happens when I talk during the translation
  const [pace, setPace] = useState("normal"); // how long the app waits before it translates
  const [conn, setConn] = useState("disconnected"); // disconnected | connecting | connected
  const [ready, setReady] = useState(false);
  const [phase, setPhase] = useState("idle");
  const [micOn, setMicOn] = useState(true);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState(null);
  const [langStatus, setLangStatus] = useState("idle"); // idle | applying | ok | error
  const [turns, dispatch] = useReducer(turnsReducer, []);

  const clientRef = useRef(null);
  const audioRef = useRef(null);
  const meterRef = useRef(null);
  const listRef = useRef(null);
  const userDisconnected = useRef(false);
  const stoppedAt = useRef(null);
  // Latest language choice, readable from event callbacks without stale values.
  const langsRef = useRef({ source, target });
  langsRef.current = { source, target };

  // Keep the newest turn in view.
  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [turns, interim]);

  const cleanupClient = useCallback(() => {
    clientRef.current = null;
    setReady(false);
    setPhase("idle");
    setInterim("");
    setLangStatus("idle");
    if (audioRef.current) audioRef.current.srcObject = null;
    meterRef.current?.style.setProperty("--level", "0");
  }, []);

  const connect = useCallback(async () => {
    setError(null);
    setConn("connecting");
    userDisconnected.current = false;

    const client = new PipecatClient({
      transport: new SmallWebRTCTransport(),
      enableMic: true,
      enableCam: false,
      callbacks: {
        onConnected: () => setConn("connected"),
        onDisconnected: () => {
          setConn("disconnected");
          cleanupClient();
          if (!userDisconnected.current) {
            setError("The connection was lost. Check your internet and press Start to rejoin.");
          }
        },
        onBotReady: () => {
          setReady(true);
          setPhase("listening");
        },
        onError: (m) => {
          console.error("Pipecat error:", m);
          setError(explainServerError(m));
        },
        onDeviceError: (e) => setError(explainError(e)),
        onTrackStarted: (track, participant) => {
          // Play the bot's voice.
          if (track.kind === "audio" && !participant?.local && audioRef.current) {
            audioRef.current.srcObject = new MediaStream([track]);
            audioRef.current.play().catch(() => {});
          }
        },
        onClientUserAudioLevel: (level) => meterRef.current?.style.setProperty("--level", String(level)),
        onUserStartedSpeaking: () => setPhase("hearing"),
        onUserStoppedSpeaking: () => {
          stoppedAt.current = performance.now();
          setPhase("processing");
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
      setError(explainError(e));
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
      setError(explainError(e));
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

  const toggleMic = useCallback(() => {
    const next = !micOn;
    clientRef.current?.enableMic(next);
    setMicOn(next);
    if (!next) meterRef.current?.style.setProperty("--level", "0");
  }, [micOn]);

  // Tell the bot which languages to use: once it is ready, and whenever they change.
  useEffect(() => {
    const client = clientRef.current;
    if (!ready || !client) return;
    let cancelled = false;
    setLangStatus("applying");
    client
      .sendClientRequest("set-languages", { source, target, gender, pace, talkover }, 10000)
      .then(() => !cancelled && setLangStatus("ok"))
      .catch((e) => {
        if (cancelled) return;
        setLangStatus("error");
        setError(`Couldn't switch languages: ${e?.message ?? e}`);
      });
    return () => {
      cancelled = true;
    };
  }, [ready, source, target, gender, pace, talkover]);

  // Leaving the page ends the call.
  useEffect(() => {
    const onLeave = () => clientRef.current?.disconnect();
    window.addEventListener("pagehide", onLeave);
    return () => window.removeEventListener("pagehide", onLeave);
  }, []);

  const pickSource = (code) => {
    setSource(code);
    if (code === target) setTarget(source); // never allow the same language on both sides
  };
  const pickTarget = (code) => {
    setTarget(code);
    if (code === source) setSource(target);
  };
  const swap = () => {
    setSource(target);
    setTarget(source);
  };

  const connected = conn === "connected";
  const connecting = conn === "connecting";
  const live = connected && ready;
  // Ends my turn now, so a slow speaker never has to race the pause detector.
  const translateNow = () => {
    try {
      clientRef.current?.sendClientMessage("translate-now", {});
    } catch (e) {
      console.warn("translate-now failed", e);
    }
  };
  const native = (code) => LANGUAGES.find((l) => l.code === code)?.native ?? code;
  const orbPhase = !live ? "idle" : phase === "hearing" ? "hearing" : phase;
  const orbLabel = connecting
    ? "Connecting…"
    : !connected
    ? "Start"
    : !ready
    ? "Starting…"
    : !micOn
    ? "Muted"
    : PHASES[phase].label;

  const onOrb = () => {
    if (!connected && !connecting) connect();
    else if (live) toggleMic();
  };

  const LangPick = ({ value, onChange, caption }) => (
    <label className="pick">
      <span className="caption">{caption}</span>
      <span className="word" lang={value}>{native(value)}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} aria-label={caption}>
        {LANGUAGES.map((l) => (
          <option key={l.code} value={l.code}>
            {l.label} ({l.native})
          </option>
        ))}
      </select>
    </label>
  );

  return (
    <div className="app">
      <header className="top">
        <span className="brand">Voice Interpreter</span>
        <span className={`status status-${conn}`} role="status">
          <i className="dot" />
          {connecting ? "Connecting" : connected ? (ready ? "Live" : "Starting") : "Offline"}
        </span>
      </header>

      {error && (
        <div className="banner" role="alert">
          <span>{error}</span>
          <button className="link" onClick={() => setError(null)}>Dismiss</button>
        </div>
      )}

      <section className="pair" aria-label="Languages">
        <LangPick value={source} onChange={pickSource} caption="You speak" />
        <button className="swap" onClick={swap} aria-label="Swap languages" title="Swap languages">⇄</button>
        <LangPick value={target} onChange={pickTarget} caption="They hear" />
      </section>

      <section className="stage" aria-label="Controls">
        <button
          className={`orb orb-${orbPhase} ${!micOn && live ? "is-muted" : ""}`}
          ref={meterRef}
          onClick={onOrb}
          disabled={connecting || (connected && !ready)}
          aria-label={!connected ? "Start interpreting" : micOn ? "Mute microphone" : "Unmute microphone"}
        >
          <span className="ring" />
          <span className="core">{orbLabel}</span>
        </button>
        <p className="hint" aria-live="polite">
          {!connected && !connecting && "Tap Start and allow the microphone. Use headphones."}
          {connecting && "Setting up your session…"}
          {live && micOn && PHASES[phase].hint}
          {live && !micOn && "Tap the circle to unmute."}
        </p>
        <div className="row">
          {live && micOn && (
            <button className="link" onClick={translateNow} title="Finished your thought? Translate it right away.">
              Translate now
            </button>
          )}
          {connected && (
            <button className="link" onClick={disconnect}>End session</button>
          )}
          {connecting && (
            <button className="link" onClick={disconnect}>Cancel</button>
          )}
          <details className="opts">
            <summary>Options</summary>
            <label>
              My voice is
              <select value={gender} onChange={(e) => setGender(e.target.value)}>
                <option value="unspecified">Not specified</option>
                <option value="female">Female</option>
                <option value="male">Male</option>
              </select>
            </label>
            <small>Helps with gendered grammar, for example in Hindi.</small>
            <label>
              Waiting time before it translates
              <select value={pace} onChange={(e) => setPace(e.target.value)}>
                <option value="fast">Fast: translates as soon as I pause</option>
                <option value="normal">Automatic (adapts to you)</option>
                <option value="patient">Patient: waits through longer pauses</option>
                <option value="support">Speech support: for stuttering or very slow speech</option>
              </select>
            </label>
            <small>Automatic learns how fast you talk and how you pause. Speech support waits much longer and ignores repeated sounds. You can always tap Translate now.</small>
            <label>
              When I talk during the translation
              <select value={talkover} onChange={(e) => setTalkover(e.target.value)}>
                <option value="stop">Stop it and listen to me</option>
                <option value="queue">Let it finish, then translate what I said (interpreter style)</option>
              </select>
            </label>
            <small>Interpreter style works best with headphones, so the translation is not picked up by the microphone.</small>
          </details>
        </div>
        <p className="langnote" aria-live="polite">
          {langStatus === "applying" && "Switching languages…"}
          {langStatus === "error" && "Language switch failed. Try again."}
        </p>
      </section>

      <section className="log" aria-label="Conversation">
        <div className="log-head">
          <h2>Conversation</h2>
          {turns.length > 0 && (
            <button className="link" onClick={() => dispatch({ type: "clear" })}>Clear</button>
          )}
        </div>
        <div className="list" ref={listRef} aria-live="polite">
          {turns.length === 0 && !interim && (
            <p className="empty">What you say and its translation will appear here.</p>
          )}
          {turns.map((t) => (
            <article className="turn" key={t.id}>
              <p className="said" lang={t.from}>{t.original || "…"}</p>
              <p className="rendered" lang={t.to}>
                {t.translation || <span className="pending">Translating…</span>}
              </p>
              <span className="meta">
                {langLabel(t.from)} to {langLabel(t.to)}
                {t.delayMs != null && ` · replied in ${(t.delayMs / 1000).toFixed(1)}s`}
              </span>
            </article>
          ))}
          {interim && (
            <article className="turn live">
              <p className="said" lang={source}>{interim}</p>
            </article>
          )}
        </div>
      </section>

      <audio ref={audioRef} autoPlay />
    </div>
  );
}
