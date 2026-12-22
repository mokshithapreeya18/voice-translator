// Sound cues: a person cannot hear the other person in a two-device call (only the translation is played), so the page
// says who is speaking with signals that do not depend on sight or on reading.
//
// Two layers, because a voice is not always available:
//   1. Short tones (Web Audio). They work on every phone and computer and need no language.
//   2. Spoken phrases (the browser's own speech voices), only when the device really has a voice for the language.
//      A browser can list a language whose voice pack is not installed, so a missing voice just means "tone only".
//
// Levels: "off" (nothing), "beeps" (tones; and the spoken phrase only for someone leaving or the connection dropping,
// when nothing is being translated), "voice" (tones and spoken phrases for every cue).

let ctx = null;

function audio() {
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    if (!ctx) ctx = new AC();
    if (ctx.state === "suspended") ctx.resume().catch(() => {});
    return ctx;
  } catch {
    return null;
  }
}

// Call from a tap (Start): phones only allow sound after a touch.
export function unlockSound() {
  audio();
}

// Each cue is a few notes [frequency in Hz, length in seconds]. They differ in shape, not only in pitch:
// rising = "go ahead", one low note = "wait", falling = "someone went away", three low pulses = "problem".
const TONES = {
  yourTurn: [[660, 0.11], [880, 0.16]],
  theySpeak: [[392, 0.2]],
  joined: [[523, 0.1], [659, 0.1], [784, 0.16]],
  back: [[523, 0.1], [784, 0.16]],
  left: [[784, 0.12], [523, 0.12], [392, 0.2]],
  lost: [[330, 0.12], [0, 0.07], [330, 0.12], [0, 0.07], [330, 0.12]],
  ended: [[523, 0.12], [392, 0.22]],
  missed: [[392, 0.14], [294, 0.24]],
};

export function tone(kind) {
  const c = audio();
  const notes = TONES[kind];
  if (!c || !notes) return;
  try {
    let t = c.currentTime + 0.02;
    for (const [hz, len] of notes) {
      if (hz > 0) {
        const osc = c.createOscillator();
        const gain = c.createGain();
        osc.type = "sine";
        osc.frequency.value = hz;
        gain.gain.setValueAtTime(0.0001, t);
        gain.gain.exponentialRampToValueAtTime(0.18, t + 0.015);
        gain.gain.exponentialRampToValueAtTime(0.0001, t + len);
        osc.connect(gain).connect(c.destination);
        osc.start(t);
        osc.stop(t + len + 0.02);
      }
      t += len + 0.03;
    }
  } catch { /* a cue is a help, never a reason to fail */ }
}

const LOCALE = { en: "en", hi: "hi", te: "te" };

// A voice for this language, or null. Voices load late in some browsers, so ask each time.
export function voiceFor(lang) {
  try {
    if (!("speechSynthesis" in window)) return null;
    const want = LOCALE[lang] || lang;
    const voices = window.speechSynthesis.getVoices() || [];
    return voices.find((v) => String(v.lang).toLowerCase().startsWith(want)) || null;
  } catch {
    return null;
  }
}

// While a phrase is spoken, the microphone is switched off (and back on a moment after), so the phrase can never be heard,
// translated and sent to the other person. This works with or without headphones. The page registers the switch.
let micGuard = null;
export function setMicGuard(fn) { micGuard = fn; }
function guard(on) { try { micGuard?.(on); } catch { /* the guard is a help */ } }

export function speak(text, lang) {
  try {
    const v = voiceFor(lang);
    if (!v || !text) return false;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.voice = v;
    u.lang = v.lang;
    u.volume = 1;
    let done = false;
    const release = () => { if (!done) { done = true; setTimeout(() => guard(false), 350); } };
    u.onstart = () => guard(true);
    u.onend = release;
    u.onerror = release;
    setTimeout(release, 6000); // never leave the microphone off if the browser forgets to say the phrase has finished
    window.speechSynthesis.speak(u);
    return true;
  } catch {
    guard(false);
    return false;
  }
}

export function buzz(pattern) {
  try {
    if (navigator.vibrate) navigator.vibrate(pattern);
  } catch { /* not supported */ }
}

// The one entry point. `say` is the phrase in the person's screen language. `eventOnly` cues (someone left, the
// connection dropped) are also spoken at the "beeps" level, because nothing is being translated then, so the
// microphone cannot pick the phrase up and send it on.
export function cue(level, kind, say, lang, eventOnly = false, toneOnly = false) {
  if (level === "off") return;
  tone(kind);
  buzz(kind === "left" || kind === "lost" ? [120, 80, 120] : 60);
  // `toneOnly` is kept for old callers; the microphone guard in speak() makes a spoken phrase safe in every case.
  if (level === "voice" || (level === "beeps" && eventOnly)) {
    // A short pause, so the tone is not cut by the voice.
    setTimeout(() => speak(say, lang), 450);
  }
}
