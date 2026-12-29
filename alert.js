// One short beep that goes with an on-screen alert. No settings, no phrases, no vibration.
let ctx = null;
export function unlockAlert() {
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    if (!ctx) ctx = new AC();
    if (ctx.state === "suspended") ctx.resume();
  } catch { /* no sound available */ }
}
export function alertBeep() {
  try {
    unlockAlert();
    if (!ctx || ctx.state !== "running") return; // the browser has not allowed sound yet: the popup alone has to do
    const t = ctx.currentTime;
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.type = "sine"; o.frequency.value = 660;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.25, t + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.35);
    o.connect(g); g.connect(ctx.destination);
    o.start(t); o.stop(t + 0.4);
  } catch { /* ignore */ }
}
