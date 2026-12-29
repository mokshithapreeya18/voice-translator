// What the page does when something interrupts a call: the internet goes, the connection stalls, a translation never comes.
// These are plain functions (no page, no browser), so they can be tested one by one (tests/test_recovery.py runs them with node).

// The server sends a small sign of life every 3 s (HEARTBEAT_SECS in bot.py). Four missed ones (12 s) is not a slow moment, it is a connection
// that carries nothing, even when the browser still calls it "connected": the internet went and came back, or the phone changed network.
export const BEAT_EVERY_MS = 3000;
export const BEAT_STALE_MS = 12000;
// How long a sentence whose translation was lost with the connection is still translated again by itself. After that the person is asked to
// say it again: a voice that starts by itself a minute later, in a conversation that has moved on, would be worse than asking.
export const RESEND_MAX_MS = 60000;
// A connection attempt that has not finished after this long is given up and counted as a failed attempt (otherwise it could hang for ever).
export const CONNECT_MAX_MS = 30000;
// Closing a dead connection must not be waited for longer than this: a connection with no network never answers the goodbye.
export const CLOSE_MAX_MS = 2500;
// A translation that takes longer than this gets a soft "slow" note; a failure note comes later (the page shows it after 30 s).
export const SLOW_AFTER_MS = 8000;

/** "ok" or "stalled". Never accuses a connection it has no evidence about: an older server sends no signs of life, a hidden tab is throttled by
 *  the browser, and nothing is judged before the first beat has arrived. */
export function linkState({ now, lastBeat, beatsSeen, hidden }) {
  if (!beatsSeen || hidden || !lastBeat) return "ok";
  return now - lastBeat > BEAT_STALE_MS ? "stalled" : "ok";
}

/** What to do about the sentence that was in flight when the connection dropped.
 *  kind "none":   nothing was being said or translated.
 *  kind "resend": the words were fully recognised, the translation never arrived: translate them again by themselves.
 *  kind "repeat": the person was still speaking (only part of it is known), or there are no words to send (Live voice): ask them to say it again.
 *  `text` is what to show; `id` the entry on the page to keep (resend) or remove (repeat). */
export function planDrop({ entry, interim, phase, wordsPending, voiceAgeMs, engine }) {
  const spoken = (interim || "").trim();
  if (entry && !entry.translated) {
    const whole = `${entry.original || ""} ${spoken}`.trim();
    if (spoken || engine === "direct" || entry.engine === "direct") return { kind: "repeat", text: whole, id: entry.id };
    return { kind: "resend", text: (entry.original || "").trim(), id: entry.id };
  }
  if (spoken) return { kind: "repeat", text: spoken, id: null };
  if (phase === "processing" || (wordsPending && voiceAgeMs < 30000)) return { kind: "repeat", text: "", id: null };
  return { kind: "none", text: "", id: null };
}

/** When the connection is back: the plan made at the drop, checked against what the page shows now. A catch-up (two devices) may have delivered the
 *  translation meanwhile, and a long outage turns "translate again" into "say it again". */
export function planBack(plan, { entryNow, droppedFor }) {
  if (!plan || plan.kind === "none") return { kind: "none", text: "", id: null };
  if (plan.kind === "resend") {
    if (!entryNow || entryNow.translated) return { kind: "none", text: "", id: null }; // already translated (or gone): nothing to do
    if (droppedFor > RESEND_MAX_MS || !plan.text) return { kind: "repeat", text: plan.text, id: plan.id };
  }
  return plan;
}

/** One device: which card's microphone to open again after reconnecting. Only a microphone that was open when the connection dropped. */
export function micAfterBack({ recWas, inRoom }) {
  if (inRoom) return null; // two devices: the page's own microphone state is restored by the page
  return recWas === 0 || recWas === 1 ? recWas : null;
}

/** The soft note under a translation that is taking long: "slow" at SLOW_AFTER_MS while the translation is the thing being waited for. */
export function slowNote({ phase, waitedMs, offline }) {
  if (offline) return "";
  return phase === "processing" && waitedMs >= SLOW_AFTER_MS ? "slow" : "";
}
