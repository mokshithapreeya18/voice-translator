// Side animation for the look (K Field).
// It shows what this app really does, in the same order as the call screen: listening, (the pause you chose), processing, speaking.
// It uses YOUR two languages (read from the I speak / They hear tiles) and YOUR pause (read from "Wait after I pause"), and the direction flips each round like a real two-way talk.
// The sentence is a sample, not a real translation of anything you said. It is drawn only beside the headline on a wide screen, takes no click, stops when the tab is hidden and shows one still picture when the person asks for less motion.
const FX = { k: { canvas: true, draw: drawField } };   // the one look: Violet and lime (K Field)
const SAMPLES = {
  en: "Hello, how are you?", hi: "नमस्ते, आप कैसे हैं?", te: "నమస్కారం, మీరు ఎలా ఉన్నారు?", es: "Hola, ¿cómo estás?", fr: "Bonjour, comment allez-vous ?",
  ja: "こんにちは、お元気ですか？", ar: "مرحبًا، كيف حالك؟", ru: "Привет, как дела?", ko: "안녕하세요, 잘 지내세요?", ta: "வணக்கம், நீங்கள் எப்படி இருக்கிறீர்கள்?",
  it: "Ciao, come stai?", de: "Hallo, wie geht es dir?", pt: "Olá, como você está?", th: "สวัสดี คุณสบายดีไหม", tr: "Merhaba, nasılsın?",
  sw: "Habari, hujambo?", vi: "Xin chào, bạn khỏe không?", bn: "নমস্কার, আপনি কেমন আছেন?",
  mr: "नमस्कार, तुम्ही कसे आहात?", gu: "નમસ્તે, તમે કેમ છો?", kn: "ನಮಸ್ಕಾರ, ನೀವು ಹೇಗಿದ್ದೀರಿ?", ml: "നമസ്കാരം, സുഖമാണോ?", pa: "ਸਤ ਸ੍ਰੀ ਅਕਾਲ, ਤੁਸੀਂ ਕਿਵੇਂ ਹੋ?", or: "ନମସ୍କାର, ଆପଣ କେମିତି ଅଛନ୍ତି?", ur: "السلام علیکم، آپ کیسے ہیں؟",
  nl: "Hallo, hoe gaat het met je?", zh: "你好，你好吗？", id: "Halo, apa kabar?", pl: "Cześć, jak się masz?", bg: "Здравей, как си?", ca: "Hola, com estàs?", hr: "Bok, kako si?", cs: "Ahoj, jak se máš?",
  da: "Hej, hvordan har du det?", et: "Tere, kuidas läheb?", fi: "Hei, mitä kuuluu?", el: "Γεια σου, τι κάνεις;", hu: "Szia, hogy vagy?", lv: "Sveiki, kā jums iet?", lt: "Labas, kaip sekasi?", ms: "Helo, apa khabar?",
  no: "Hei, hvordan har du det?", ro: "Bună, ce mai faci?", sk: "Ahoj, ako sa máš?", sl: "Živjo, kako si?", sv: "Hej, hur mår du?", tl: "Magandang araw, kumusta ka?", uk: "Привіт, як справи?",
};
const RTL = new Set(["ar", "he", "fa", "ur"]);
const root = document.documentElement;
const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const ICO = {
  mic: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>',
  swap: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h14l-3-3M20 16H6l3 3"/></svg>',
  spk: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10v4h4l5 4V6l-5 4zM16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/></svg>',
};
let plug = null, stampNow = "", layer = null, canvas = null, ctx = null, stage = null, raf = 0, kind = "", last = 0, clock = 0, cycle = 0, lastKey = "", info = null;
const pointer = { x: 0, y: 0, tx: 0, ty: 0, cx: -999, cy: -999 };
window.addEventListener("pointermove", (e) => { pointer.tx = e.clientX / innerWidth - 0.5; pointer.ty = e.clientY / innerHeight - 0.5; pointer.cx = e.clientX; pointer.cy = e.clientY; }, { passive: true });
window.addEventListener("resize", () => { resizeCanvas(); kick(); });
window.addEventListener("scroll", () => kick(), { passive: true });
window.addEventListener("orientationchange", () => kick());
function kick() { if (!raf) raf = requestAnimationFrame(tick); }   // redraw at once when the page moves (also for people who asked for less motion, where the picture is otherwise redrawn only now and then)
if (document.fonts && document.fonts.addEventListener) document.fonts.addEventListener("loadingdone", () => kick());
if (typeof ResizeObserver === "function") new ResizeObserver(() => kick()).observe(document.documentElement);
// The picture waits until the page fonts are in and the page has settled, so the first thing anyone sees is already in its place (before, the circles could sit under the buttons until a reload).
let settled = false;
const settle = () => { if (settled) return; settled = true; if (!raf) raf = requestAnimationFrame(tick); };
if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => setTimeout(settle, 120)); else setTimeout(settle, 400);
setTimeout(settle, 1500);

const css = (n, f) => getComputedStyle(root).getPropertyValue(n).trim() || f;
function wanted() {
  const d = root.getAttribute("data-design");
  if (!FX[d] || !root.classList.contains("app-wide")) return "";
  const app = document.querySelector("main.app");
  if (!app || app.classList.contains("is-live")) return "";
  return d;
}
let areaTop = null, areaW = 0, off = 0, heals = 0, skipped = 0, lx = 0, ly = 0, fz = 1;
function area() {
  const sub = document.querySelector(".showcase .show-sub"), box = document.querySelector(".showcase");
  const b = box ? box.getBoundingClientRect() : { left: 140, width: 560 };
  // The picture stays where it sits on the screen when the page is scrolled: measure the headline as if the page were at the top (it used to slide down with the page)
  // update KL: the whole left side (headline, line under it, picture) stays still while the page scrolls, so the picture never slides away from its headline. The headline block is pinned (CSS: position sticky)
  // at the spot it has when the page is at the top; that spot is worked out from the first item of the setup column (which scrolls away) and not from the headline itself (which is pinned and no longer moves).
  const app = document.querySelector("main.app"), head = app && app.querySelector(":scope > .modes");   // the first item of the setup column: it starts the same row as the headline block
  let top = 330;
  if (sub && box && head) {
    const docTop = head.getBoundingClientRect().top + (window.scrollY || 0) + (parseFloat(getComputedStyle(box).marginTop) || 0);
    box.style.setProperty("--sc-top", Math.round(docTop) + "px");
    const bar = app.querySelector(":scope > .top");   // update KN: the top bar is pinned at its own spot the same way (its place when the page is at the top)
    if (bar) app.style.setProperty("--bar-top", Math.max(0, Math.round(head.getBoundingClientRect().top + (window.scrollY || 0) - bar.offsetHeight - (parseFloat(getComputedStyle(bar).marginBottom) || 0) - (parseFloat(getComputedStyle(app).rowGap) || 0))) + "px");
    top = docTop + (sub.getBoundingClientRect().bottom - box.getBoundingClientRect().top) + 26;
  } else if (sub) top = sub.getBoundingClientRect().bottom + (window.scrollY || 0) + 26;
  // update KB: headline bottom + scroll position is the same number at any scroll, so it is measured every time (a spot kept from an early, half-loaded measurement stayed wrong until a refresh). The layer is position: fixed, so the picture never moves when the page scrolls.
  areaTop = top; areaW = innerWidth;
  return { left: b.left, width: Math.min(Math.max(b.width, 420), 580), top: Math.max(top, 150) };
}
// Two devices, before the other person has joined: their language is not known yet, so the picture waits for them instead of inventing one.
const twoWay = () => !!document.querySelector(".name-field, .join");
function isWaiting() {
  const sides = [...document.querySelectorAll(".sides .side")];
  return !!document.querySelector(".name-field") && sides.length > 1 && !sides[1].dataset.lang;
}
const waitText = () => {
  const side = document.querySelector(".sides .side:nth-child(3), .sides .side:last-child"), lab = side?.querySelector(".picker-label")?.textContent || "";
  return (side?.textContent || "").replace(lab, "").replace(/[▾▼]/g, "").trim() || "…";
};
function readPair() {
  const sides = [...document.querySelectorAll(".sides .side")];
  const a = sides[0]?.dataset.lang || "en";
  let b = sides[1]?.dataset.lang || "";
  if (!b || b === a) b = a === "hi" ? "en" : "hi";
  return [a, b];
}
function readPause() {
  const sel = document.querySelector(".wait-chip select");
  if (sel) {
    const m = /([\d.]+)\s*s\b/.exec(sel.options[sel.selectedIndex]?.text || "");
    if (m) return Math.min(2, Math.max(0.1, parseFloat(m[1])));
    const ms = document.querySelector(".timer-ms input");
    if (ms && +ms.value > 0) return Math.min(2, Math.max(0.1, +ms.value / 1000));
  }
  return 0.2;
}
const nativeName = (c) => { try { return new Intl.DisplayNames([c], { type: "language" }).of(c) || c; } catch { return c; } };
function words(text, lang) {
  try {
    const out = [];
    for (const s of new Intl.Segmenter(lang, { granularity: "word" }).segment(text)) {
      if (s.isWordLike || !out.length) out.push(s.segment); else out[out.length - 1] += s.segment;
    }
    return out;
  } catch { return text.split(/(?<=\s)/); }
}
const GUESS = ["hi", "es", "ja", "fr", "te", "ar", "ko", "ru", "ta"];   // shown one after another while the other person has not joined: we do not know their language yet
const sampleOf = (c) => SAMPLES[c] || SAMPLES.en;

/* ---------- the story: one sentence travels listening -> pause -> processing -> speaking, then the other person answers ---------- */
function plan() {
  let [a, b] = readPair();
  const pause = readPause();
  const waiting = false;                        // the picture always plays the full story; in two devices before anyone joins, their language is a changing guess
  if (isWaiting()) { const pool = GUESS.filter((c) => c !== a); b = pool[Math.floor(cycle / 2) % pool.length]; }
  const flip = twoWay() && cycle % 2 === 1;   // one device: you speak, it is translated, nothing comes back. Two devices: the other person answers, so the direction flips every round
  const from = flip ? b : a, to = flip ? a : b;
  const wf = words(sampleOf(from), from), wt = waiting ? [] : words(sampleOf(to), to);
  const dL = 0.5 + wf.length * 0.34, dP = pause, dT = 0.9, dS = 0.6 + wt.length * 0.3, dH = 1.5;
  return { a, b, from, to, flip, pause, waiting, wf, wt, dL, dP, dT, dS, dH, total: dL + dP + dT + dS + dH, key: [a, b, pause, flip, waiting].join("|") };
}
function phaseAt(P, e) {
  if (still()) return { ph: "speak", p: 1 };
  if (e < P.dL) return { ph: "listen", p: e / P.dL };
  e -= P.dL; if (e < P.dP) return { ph: "pause", p: e / P.dP };
  e -= P.dP; if (e < P.dT) return { ph: "process", p: e / P.dT };
  e -= P.dT; if (e < P.dS) return { ph: "speak", p: e / P.dS };
  return { ph: "hold", p: (e - P.dS) / P.dH };
}

/* ---------- build / remove ---------- */
function build(P) {
  if (FX[kind].build) return FX[kind].build(P);
  buildStory(P);
}
function buildStory(P) {
  const dirTag = (c) => (RTL.has(c) ? ' dir="rtl"' : "");
  stage.innerHTML = `
    <div class="fx-meter"><span class="ph l">${ICO.mic}</span><span class="ph p">${ICO.swap}</span><span class="ph s">${ICO.spk}</span></div>
    <div class="fx-space"></div>
    <p class="fx-from" lang="${P.from}"${dirTag(P.from)}>${P.wf.map((w) => `<span>${w}</span>`).join("")}</p>
    <p class="fx-to" lang="${P.to}"${dirTag(P.to)}>${P.wt.map((w) => `<span>${w}</span>`).join("")}</p>
    <small class="fx-tag"><span lang="${P.from}">${nativeName(P.from)}</span> <i>→</i> ${P.waiting ? `<span class="fx-wait">${waitText()}</span>` : `<span lang="${P.to}">${nativeName(P.to)}</span>`}</small>`;
}
function ensure(d) {
  teardown();
  layer = document.createElement("div");
  layer.id = "fx-layer"; layer.dataset.fx = d; layer.setAttribute("aria-hidden", "true");
  document.body.prepend(layer);
  if (FX[d].canvas) { canvas = document.createElement("canvas"); layer.appendChild(canvas); ctx = canvas.getContext("2d"); }
  stage = document.createElement("div");
  stage.className = "fx-stage";
  layer.appendChild(stage);
  lx = ly = 0; fz = 1; plug = null; kind = d; lastKey = ""; clock = 0; cycle = 0; info = null; stampNow = "";
  resizeCanvas();
}
function teardown() {
  if (layer) layer.remove();
  layer = canvas = ctx = stage = info = null; kind = "";
}
function canvasIsStale() {
  if (!canvas) return false;
  const dpr = Math.min(devicePixelRatio || 1, 2);
  return canvas.width !== Math.round(innerWidth * dpr) || canvas.height !== Math.round(innerHeight * dpr);
}
function resizeCanvas() {
  if (!canvas) return;
  const dpr = Math.min(devicePixelRatio || 1, 2);
  canvas.width = Math.round(innerWidth * dpr); canvas.height = Math.round(innerHeight * dpr);
  canvas.style.width = innerWidth + "px"; canvas.style.height = innerHeight + "px";
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

function tick(now) {
  raf = 0;
  const d = wanted();
  if (!settled) { raf = requestAnimationFrame(tick); return; }
  if (!d) { if (layer) teardown(); raf = requestAnimationFrame(tick); return; }
  if (layer && !layer.isConnected) teardown();   // update KF: the layer was taken out of the page (nothing should, but if anything ever does, build it again, as a refresh would)
  const scrolled = (window.scrollY || 0) > 2;
  root.classList.toggle("pg-scrolled", scrolled);
  if (scrolled) root.style.setProperty("--page-solid", getComputedStyle(document.body).backgroundColor);   // update KN: the pinned top bar gets its glass back only while the page is scrolled (at rest the look is unchanged)
  if (d !== kind || !layer) ensure(d);
  // update KI: the layer must sit exactly on the screen (top left corner at 0, 0). If anything in a browser ever makes it drift (it then moves with the page when it is scrolled),
  // its real position is measured and cancelled out, so the buttons, the circles and the text always stay where they were put on the screen.
  { const lr = layer.getBoundingClientRect(); if (Math.abs(lr.left) > 0.5 || Math.abs(lr.top) > 0.5) { lx -= lr.left; ly -= lr.top; layer.style.translate = lx + "px " + ly + "px"; } }
  if (canvasIsStale()) resizeCanvas();   // the picture must always match the real screen size and pixel ratio (a stale canvas drew the circles on top of the buttons on first open)
  if (document.hidden) { raf = requestAnimationFrame(tick); return; }
  const dt = Math.min(0.05, (now - last) / 1000); last = now;
  pointer.x += (pointer.tx - pointer.x) * 0.06; pointer.y += (pointer.ty - pointer.y) * 0.06;
  const a = area();
  // never wider than the room beside the form: the picture must not run under the set-up column at any window size or zoom
  const formEl = document.querySelector(".sides, .modes");
  const room = formEl ? formEl.getBoundingClientRect().left - 24 - a.left : a.width;
  if (room > 0 && room < a.width) a.width = Math.max(300, room);
  // update KO: the picture is pinned, so in a short window its lower part (circles, the sentences under them) used to be cut off with no way to scroll to it. The WHOLE picture is now scaled down evenly (text, icons, circles, everything together, centred in its area) to the room that is left, so it looks like the original, only smaller. Never below half size.
  { const txt = [...stage.querySelectorAll(".fx-from, .fx-to, .fx-tag")]; if (txt.length) { const st = stage.getBoundingClientRect(), nat = (Math.max(...txt.map((e) => e.getBoundingClientRect().bottom)) - st.top) / fz; if (nat > 0) { const z = Math.round(Math.max(0.5, Math.min(1, (innerHeight - 14 - a.top) / nat)) * 100) / 100; if (Math.abs(z - fz) > 0.01) fz = z; } } }
  const ex = a.left + a.width * (1 - fz) / 2;   // where the left edge of the (possibly smaller) picture sits
  stage.style.transformOrigin = "0 0"; stage.style.transform = fz < 1 ? "scale(" + fz + ")" : "";
  stage.style.left = ex + "px"; stage.style.top = a.top + "px"; stage.style.width = a.width + "px";
  { const sb = stage.getBoundingClientRect(); off = Math.abs(sb.top - a.top) > 2 || Math.abs(sb.left - ex) > 2 ? off + 1 : 0; if (off > 6 && heals < 3) { heals++; off = 0; teardown(); raf = requestAnimationFrame(tick); return; } }
  const stamp = readPair().join() + "|" + readPause() + "|" + isWaiting() + "|" + twoWay();
  let P = info;
  if (!P || stamp !== stampNow) { stampNow = stamp; clock = 0; P = info = plan(); }
  else if (!still() && clock >= P.total) { cycle++; clock = 0; P = info = plan(); }
  if (P.key !== lastKey) { build(P); lastKey = P.key; }
  if (!still()) clock += dt;
  const S = phaseAt(P, clock);
  S.t = now / 1000; S.P = P; S.dir = P.flip ? 1 : 0;
  paint(S);
  if (ctx) {
    // update KJ: the canvas forgets its scaling when the browser drops and rebuilds its graphics (seen on a real screen at 125%: circles drawn at 0.8 of their place, off the buttons,
    // and stuck like that until a refresh). The scaling is put back at the start of EVERY frame, from the real size of the bitmap.
    ctx.setTransform(canvas.width / innerWidth, 0, 0, canvas.height / innerHeight, 0, 0);
    ctx.clearRect(0, 0, innerWidth, innerHeight);
    const sp = stage.querySelector(".fx-space"), mt = stage.querySelector(".fx-meter");
    const sr = sp && sp.getBoundingClientRect();
    // the mic sits over the first circle, the speaker over the second one, the swap in the middle: tell the row where the circle centres are
    if (sr && sr.height > 60) stage.style.setProperty("--fxo", (Math.min(60, sr.height * 0.3) + 6) + "px");
    const bl = stage.querySelector(".ph.l"), bs = stage.querySelector(".ph.s");
    if (bl && bs) { const a = bl.getBoundingClientRect(), b = bs.getBoundingClientRect(); S.ax = a.left + a.width / 2; S.bx = b.left + b.width / 2; }
    S.mb = mt ? mt.getBoundingClientRect().bottom : null;   // update KF: where the mic row ends; nothing is ever drawn above it
    if (sr && sr.height > 60 && (!mt || sr.top >= S.mb - 1)) { skipped = 0; FX[kind].draw(S, sr); }
    else if (++skipped > 90 && heals < 3) { heals++; skipped = 0; teardown(); raf = requestAnimationFrame(tick); return; }   // the picture could not be drawn for about 1.5 s: build it again   // never draw the circles while they would sit on the button row
  }
  if (!still()) raf = requestAnimationFrame(tick);
}
function paint(S) {
  const P = S.P;
  stage.dataset.ph = S.ph; stage.dataset.dir = S.dir; stage.dataset.waiting = P.waiting ? "1" : "0";
  stage.querySelector(".fx-meter").dataset.ph = S.ph; stage.querySelector(".fx-meter").dataset.dir = S.dir;
  if (FX[kind].paint) return FX[kind].paint(S);
  const f = stage.querySelector(".fx-from"), t = stage.querySelector(".fx-to");
  const nf = S.ph === "listen" ? Math.ceil(S.p * P.wf.length) : P.wf.length;
  const nt = S.ph === "speak" ? Math.ceil(S.p * P.wt.length) : (S.ph === "hold" ? P.wt.length : 0);
  f.querySelectorAll("span").forEach((s, i) => s.classList.toggle("on", i < nf));
  t.querySelectorAll("span").forEach((s, i) => s.classList.toggle("on", i < nt));
  f.classList.toggle("fade", S.ph === "hold" && S.p > 0.7);
  t.classList.toggle("fade", S.ph === "hold" && S.p > 0.7);
}
const col = (n, f) => css(n, f);

/* ---------- K Field: two voices and a bridge. The speaker's circle listens, a light travels over the bridge while it is translated, the other circle speaks. The direction flips every round ---------- */
const ease = (u) => (u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2);
function drawField(S, r) {
  const you = col("--accent-strong", col("--accent", "#b98aef")), youGlow = col("--accent-glow", you), them = col("--accent2", "#ceee96"), ink = col("--ink", "#f1ecdd"), line = col("--line-strong", "#ffffff44"), panel = col("--panel", "#12291f"), panel2 = col("--panel-2", "#1c3a2c"), muted = col("--muted", "#999");
  // Fit the circle AND its glow and ripples inside the picture, so on a short window they can never reach up onto the mic and speaker buttons (glow reaches R+34, the pointer moves it 5, the shadow sits 19 below).
  const R = Math.max(22, Math.min(60, r.height * 0.3, r.height * 0.6 - 44, r.height * 0.4 - 19)), cy = Math.max(r.top + r.height * 0.6, (S.mb != null ? S.mb + 2 : r.top) + Math.max(22, Math.min(60, r.height * 0.3, r.height * 0.6 - 44, r.height * 0.4 - 19)) + 30);   // update KF: the circle and its ripples can never reach up to the mic row
  const ax = S.ax != null ? S.ax : r.left + R + 6, bx = S.bx != null ? S.bx : r.left + r.width - R - 6;   // the circles sit exactly under the mic and speaker buttons: one measurement, so they can never drift apart
  canvas.dataset.ax = Math.round(ax); canvas.dataset.bx = Math.round(bx);   // update KI: where the circles were drawn, so a test (and the self-check) can compare them with the buttons
  const sender = S.dir ? 1 : 0;           // 0 = left circle speaks
  // One dotted half-circle above the circles. The glow runs along it only while the sentence is really being translated, from the speaker to the listener
  // (always left to right on one device; back and forth on two devices), and is gone the moment the other side starts to speak.
  // The dots are little particles: where the glow passes they rise into a wave crest, and the cursor gently pushes them aside.
  const dx = R * Math.cos(0.6), dy = R * Math.sin(0.6), N = 34, lift = Math.max(8, Math.min(52, cy - dy - r.top - 8));
  const run = S.ph === "process" && !S.P.waiting, dark = root.getAttribute("data-mode") !== "light";
  const mx = pointer.cx, my = pointer.cy;   // the cursor
  ctx.save(); ctx.beginPath(); ctx.rect(0, Math.max(r.top, S.mb != null ? S.mb + 2 : r.top), innerWidth, innerHeight); ctx.clip();   // last safety: nothing in the picture is ever drawn above its top edge, where the buttons are
  ctx.save();   // nothing in the picture drifts with the pointer any more: it stays exactly where the buttons are
  const sx = ax + dx, ex = bx - dx, glow = sender ? them : you;
  for (let i = 0; i <= N; i++) {
    const u = i / N, f = sender ? 1 - u : u, lit = run ? Math.max(0, 1 - Math.abs(f - S.p) * 5) : 0;
    let x = sx + (ex - sx) * u, y = cy - dy - Math.sin(u * Math.PI) * lift - lit * lit * 12;     // the crest of the glow lifts the dots
    const ddx = x - mx, ddy = y - my, d = Math.hypot(ddx, ddy), push = d < 70 ? (70 - d) / 70 : 0;   // the cursor stirs them
    if (push) { x += (ddx / (d || 1)) * push * 14; y += (ddy / (d || 1)) * push * 14; }
    const on = lit > 0.05;
    if (on && dark) ctx.globalCompositeOperation = "lighter";
    if (on) { ctx.fillStyle = glow; ctx.globalAlpha = lit * 0.18; ctx.beginPath(); ctx.arc(x, y, 9 + lit * 6, 0, 7); ctx.fill(); }   // a soft halo round the lit dots
    ctx.fillStyle = on ? glow : muted; ctx.globalAlpha = on ? 0.45 + lit * 0.55 : 0.5 + push * 0.4;
    ctx.beginPath(); ctx.arc(x, y, 2 + lit * 3 + push * 1.5, 0, 7); ctx.fill();
    ctx.globalCompositeOperation = "source-over";
  }
  ctx.restore();
  ctx.globalAlpha = 1;
  // the two circles
  ctx.save();
  const codes = [S.P.a.toUpperCase(), S.P.waiting ? "" : S.P.b.toUpperCase()];
  [[ax, 0, you], [bx, 1, them]].forEach(([x, side, c]) => {
    if (S.P.waiting && side === 1) {            // two devices, nobody there yet: a quiet dashed circle with a person in it that breathes, waiting for the other person
      const br = 1 + Math.sin(S.t * 2.2) * 0.03;
      ctx.fillStyle = panel; ctx.strokeStyle = muted; ctx.lineWidth = 1.4; ctx.globalAlpha = 0.7; ctx.setLineDash([4, 8]);
      ctx.beginPath(); ctx.arc(x, cy, R * br, 0, 7); ctx.fill(); ctx.stroke(); ctx.setLineDash([]);
      ctx.globalAlpha = 0.5 + 0.3 * Math.abs(Math.sin(S.t * 2.2)); ctx.fillStyle = muted; ctx.strokeStyle = muted; ctx.lineWidth = 3; ctx.lineCap = "round";
      ctx.beginPath(); ctx.arc(x, cy - R * 0.2, R * 0.21, 0, 7); ctx.fill();                       // head
      ctx.beginPath(); ctx.arc(x, cy + R * 0.66, R * 0.46, Math.PI, 0); ctx.closePath(); ctx.fill();   // shoulders: a solid half-disc, so it reads as a person and not a face
      ctx.globalAlpha = 1; return;
    }
    ctx.fillStyle = "#000";                       // a soft shadow under the circle (three stacked ovals), so it floats above the page
    for (let k = 0; k < 3; k++) { ctx.globalAlpha = 0.1; ctx.beginPath(); ctx.ellipse(x, cy + R + 12, R * (0.9 - k * 0.2), 7 - k * 2, 0, 0, 7); ctx.fill(); }
    ctx.globalAlpha = 1;
    const talking = (S.ph === "listen" && sender === side) || (S.ph === "speak" && sender !== side);
    const holding = S.ph === "pause" && sender === side;
    const done = S.ph === "hold" && sender !== side;
    // a soft glow behind the circle that has the voice right now
    if (talking || holding) {
      const gc = side === 0 ? youGlow : c, g = ctx.createRadialGradient(x, cy, R * 0.6, x, cy, R + 30);
      g.addColorStop(0, gc); g.addColorStop(1, "transparent");
      ctx.globalAlpha = 0.22 + (talking ? 0.1 * Math.sin(S.t * 6) : 0); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, cy, R + 30, 0, 7); ctx.fill(); ctx.globalAlpha = 1;
    }
    const fill = ctx.createRadialGradient(x - R * 0.3, cy - R * 0.4, R * 0.1, x, cy, R);
    fill.addColorStop(0, panel2); fill.addColorStop(1, panel);
    ctx.fillStyle = fill; ctx.strokeStyle = c; ctx.lineWidth = talking || holding ? 2.5 : 1.2;
    ctx.beginPath(); ctx.arc(x, cy, R, 0, 7); ctx.fill(); ctx.stroke();
    if (holding) {                                // the real pause: a ring fills round the speaker for exactly the pause you chose
      ctx.strokeStyle = c; ctx.lineWidth = 4; ctx.lineCap = "round";
      ctx.beginPath(); ctx.arc(x, cy, R + 7, -Math.PI / 2, -Math.PI / 2 + S.p * Math.PI * 2); ctx.stroke();
    }
    if (talking) {
      for (let k = 0; k < 3; k++) { const u = ((S.t * 0.9 + k / 3) % 1); ctx.strokeStyle = c; ctx.globalAlpha = (1 - u) * 0.55; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(x, cy, R + 4 + u * 30, 0, 7); ctx.stroke(); }
      ctx.globalAlpha = 1;
      ctx.fillStyle = c;                          // a small voice meter inside the circle
      for (let k = -4; k <= 4; k++) { const h = 6 + Math.abs(Math.sin(S.t * 8 + k * 1.3)) * 24 * (1 - Math.abs(k) / 5); ctx.fillRect(x + k * 8 - 2, cy - h / 2, 4, h); }
    } else {
      // resting: the language name inside the circle, so it is clear who is who
      ctx.globalAlpha = done ? 1 : 0.85; ctx.fillStyle = done ? c : muted;
      ctx.font = `700 ${Math.round(R * 0.42)}px system-ui, sans-serif`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(codes[side], x, cy + 1);
      ctx.globalAlpha = 1;
    }
  });
  ctx.restore();
  ctx.restore();   // ends the clip
  void ink;
}

/* ---------- loop ---------- */
function start() { if (!raf) { last = performance.now(); raf = requestAnimationFrame(tick); } }
document.addEventListener("visibilitychange", () => { if (!document.hidden) last = performance.now(); });
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
// a still picture for people who ask for less motion: draw once more whenever the page changes
new MutationObserver(() => { if (still() && !raf) { raf = requestAnimationFrame(tick); } }).observe(document.documentElement, { attributes: true, subtree: false });
setInterval(() => { if (still() && !raf) raf = requestAnimationFrame(tick); }, 250);   // safety: with less motion the picture re-checks where the page really is 4 times a second (was 1.4 times)
// ...and at once when anything on the page is added, removed or resized (a notice bar, a font, a language change), so the circles can never stay where the layout used to be
const relayout = () => { if (still() && !raf) raf = requestAnimationFrame(tick); };
const watchBody = () => { if (!document.body) return; new MutationObserver(relayout).observe(document.body, { childList: true, subtree: true, attributes: true }); if (typeof ResizeObserver === "function") new ResizeObserver(relayout).observe(document.body); };
if (document.body) watchBody(); else document.addEventListener("DOMContentLoaded", watchBody);

