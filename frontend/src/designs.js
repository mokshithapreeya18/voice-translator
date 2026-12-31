// The look (K, Violet and lime) is the only look. It is always on.
// Design A (the old look) stays available as a fallback: open the page with ?design=a (and ?design=k to come back). There is no picker.
function readDesign() {
  let d = "k";
  try {
    const q = (new URLSearchParams(window.location.search).get("design") || "").toLowerCase();
    if (q === "a" || q === "k") localStorage.setItem("design", q);
    d = localStorage.getItem("design") === "a" ? "a" : "k";
  } catch { /* private mode: the look */ }
  return d;
}
const chosenDesign = readDesign();
if (chosenDesign === "a") document.documentElement.removeAttribute("data-design"); else document.documentElement.setAttribute("data-design", "k");

// Light and dark mode (look K). Dark is the current look; light is cream. The choice is remembered; ?mode=light or ?mode=dark also sets it.
const SUN = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
const MOON = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/></svg>';
function readMode() {
  let m = "dark";
  try {
    // Dark is the default look: once, a light choice saved before this change is reset to dark (the sun/moon button and ?mode=light still work after that).
    if (localStorage.getItem("mode-default") !== "dark") { localStorage.setItem("mode", "dark"); localStorage.setItem("mode-default", "dark"); }
    const q = new URLSearchParams(window.location.search).get("mode");
    if (q === "light" || q === "dark") localStorage.setItem("mode", q);
    m = localStorage.getItem("mode") === "light" ? "light" : "dark";
  } catch { /* private mode: dark */ }
  return m;
}
function applyMode(m) {
  document.documentElement.setAttribute("data-mode", m);
  try { localStorage.setItem("mode", m); } catch { /* ignore */ }
  const b = document.getElementById("mode-toggle");
  if (b) {
    b.setAttribute("aria-pressed", String(m === "light"));
    const next = m === "light" ? "dark" : "light";
    b.title = b.ariaLabel = next === "light" ? "Light mode" : "Dark mode";
    b.innerHTML = m === "light" ? MOON : SUN;   // the icon shows what a tap switches to
  }
}
function mountToggle() {
  const on = document.documentElement.getAttribute("data-design") === "k";
  let b = document.getElementById("mode-toggle");
  if (!on) { if (b) b.remove(); return; }
  const head = document.querySelector("header.top");
  if (!head || (b && b.parentElement === head)) return;
  if (!b) {
    b = document.createElement("button");
    b.id = "mode-toggle"; b.type = "button"; b.className = "mode-toggle";
    b.addEventListener("click", () => applyMode(document.documentElement.getAttribute("data-mode") === "light" ? "dark" : "light"));
  }
  head.insertBefore(b, head.querySelector(".status") || head.querySelector(".tech-wrap"));
  applyMode(document.documentElement.getAttribute("data-mode") || "dark");
}
applyMode(readMode());
let queued = 0;
new MutationObserver(() => { if (!queued) queued = requestAnimationFrame(() => { queued = 0; mountToggle(); }); }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-design"] });

// Drop-down lists in the look: the browser's own list (white, blue highlight, full row wide) does not match the page, so on a computer with a mouse the three set-up lists
// (I speak, They hear, Wait after I pause) open a list in the page's own colours. It sets the same <select> and fires the same change, so nothing else in the app changes.
// Touch screens keep the phone's own picker. Keyboard: arrows, Enter, Escape and typing a letter all work.
const MENU_FOR = ".app:not(.is-live) :is(.wait-chip select, .sides .select select, .uilang select)";
let spacer = null;
let menu = null, menuFor = null, active = 0, typed = "", typedAt = 0;
const mouseLike = () => window.matchMedia("(hover: hover) and (pointer: fine)").matches;
function closeMenu(focusBack) {
  if (spacer) { spacer.remove(); spacer = null; }   // the extra room that let the list open downward goes away with it
  if (!menu) return;
  menu.remove(); const s = menuFor; menu = menuFor = null;
  document.removeEventListener("pointerdown", outside, true); window.removeEventListener("resize", closeMenu); window.removeEventListener("scroll", scrollClose, true);
  if (focusBack && s) s.focus({ preventScroll: true });
}
const outside = (e) => { if (menu && !menu.contains(e.target)) closeMenu(false); };
let openedAt = 0;
const scrollClose = (e) => { if (menu && !menu.contains(e.target) && Date.now() - openedAt > 400) closeMenu(false); };   // (the page scrolling itself to make room must not close the list)
function choose(i) {
  const s = menuFor; if (!s) return;
  const o = s.options[i]; if (!o || o.disabled) return;
  if (s.selectedIndex !== i) { s.selectedIndex = i; s.dispatchEvent(new Event("input", { bubbles: true })); s.dispatchEvent(new Event("change", { bubbles: true })); }
  closeMenu(true);
}
function setActive(i, scroll = true) {
  if (!menu) return;
  const items = [...menu.children]; active = Math.max(0, Math.min(items.length - 1, i));
  items.forEach((el, k) => el.classList.toggle("is-active", k === active));
  if (scroll) items[active].scrollIntoView({ block: "nearest" });
}
function openMenu(sel) {
  if (menu && menuFor === sel) { closeMenu(true); return; }
  closeMenu(false);
  const wait = !!sel.closest(".wait-chip, .uilang");   // these two open a list at their right edge
  const anchor = sel.closest(".wait-chip, .uilang") || sel.closest(".select") || sel;
  const r = anchor.getBoundingClientRect();
  menu = document.createElement("div"); menuFor = sel;
  menu.className = "k-menu"; menu.setAttribute("role", "listbox"); menu.setAttribute("aria-label", sel.getAttribute("aria-label") || "");
  menu.dataset.mode = document.documentElement.getAttribute("data-mode") || "dark";
  [...sel.options].forEach((o, i) => {
    const el = document.createElement("div");
    el.setAttribute("role", "option"); el.setAttribute("aria-selected", String(i === sel.selectedIndex)); el.className = "k-opt" + (i === sel.selectedIndex ? " on" : "");
    el.textContent = o.text; el.lang = o.lang || "";
    el.addEventListener("pointerdown", (e) => e.preventDefault());   // keep focus where it is
    el.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); choose(i); });   // choose on click, so the click never falls through to the page underneath
    el.addEventListener("pointermove", () => { if (active !== i) setActive(i, false); });
    menu.appendChild(el);
  });
  document.body.appendChild(menu);
  // make room below first: scroll the page a little so the list can open downward
  const need = Math.min(menu.scrollHeight, 300) + 24;   // list height + the Start bar
  let r2 = r;
  if (innerHeight - r.bottom < need) {   // the page is too short to scroll? give it temporary room at the end, so the list always opens downward
    const lack = need - (innerHeight - r.bottom);
    spacer = document.createElement("div"); spacer.setAttribute("aria-hidden", "true"); spacer.style.cssText = `height:${lack + 8}px;flex:none;pointer-events:none`;
    document.body.appendChild(spacer);
    const before = scrollY; window.scrollBy(0, lack); if (scrollY !== before) r2 = anchor.getBoundingClientRect();
  }
  const w = wait ? Math.max(Math.min(320, r2.width), sel.closest(".uilang") ? 260 : 0) : Math.max(r2.width, 252), below = innerHeight - r2.bottom - 12, above = r2.top - 12;
  const h = Math.min(menu.scrollHeight, 360), up = below < 120 && above > below;   // always downward when it can; up only if there is truly no room even after making some
  menu.style.width = w + "px"; menu.style.left = Math.max(8, Math.min(innerWidth - w - 8, wait ? r2.right - w : r2.left)) + "px";
  menu.style.maxHeight = Math.max(140, Math.min(360, up ? above : below)) + "px";
  menu.style[up ? "bottom" : "top"] = (up ? innerHeight - r2.top + 6 : r2.bottom + 6) + "px";
  openedAt = Date.now();
  document.addEventListener("pointerdown", outside, true); window.addEventListener("resize", closeMenu); window.addEventListener("scroll", scrollClose, true);
  setActive(sel.selectedIndex);
}
document.addEventListener("mousedown", (e) => {
  if (document.documentElement.getAttribute("data-design") !== "k" || !mouseLike() || e.button !== 0) return;
  const sel = e.target.closest && e.target.closest("select");
  if (!sel || !sel.matches(MENU_FOR) || sel.disabled) return;
  e.preventDefault(); sel.focus({ preventScroll: true }); openMenu(sel);
}, true);
document.addEventListener("keydown", (e) => {
  const t = e.target;
  if (menu) {
    if (e.key === "Escape") { e.preventDefault(); closeMenu(true); }
    else if (e.key === "ArrowDown") { e.preventDefault(); setActive(active + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive(active - 1); }
    else if (e.key === "Home") { e.preventDefault(); setActive(0); }
    else if (e.key === "End") { e.preventDefault(); setActive(menu.children.length - 1); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(active); }
    else if (e.key === "Tab") closeMenu(false);
    else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) {
      const now = Date.now(); typed = now - typedAt > 700 ? e.key.toLowerCase() : typed + e.key.toLowerCase(); typedAt = now;
      const i = [...menu.children].findIndex((el) => el.textContent.trim().toLowerCase().startsWith(typed)); if (i >= 0) setActive(i);
    }
    return;
  }
  if (document.documentElement.getAttribute("data-design") === "k" && mouseLike() && t && t.matches && t.matches(MENU_FOR) && (e.key === "Enter" || e.key === " " || e.key === "ArrowDown" || e.key === "ArrowUp")) { e.preventDefault(); openMenu(t); }
}, true);

/* Depth: the background light drifts a little with the pointer, and the home page rises in once on load. Both are skipped for people who asked for less motion. */
if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
  const root = document.documentElement;
  let pend = 0;
  addEventListener("pointermove", (e) => {
    if (pend || e.pointerType === "touch") return;
    pend = requestAnimationFrame(() => { pend = 0; root.style.setProperty("--mx", (e.clientX / innerWidth - 0.5).toFixed(3)); root.style.setProperty("--my", (e.clientY / innerHeight - 0.5).toFixed(3)); });
  }, { passive: true });
  root.classList.add("k-enter");
  setTimeout(() => root.classList.remove("k-enter"), 1600);
}

// Colour set: Chartreuse and carbon (lime) is the default. ?palette=navy (Navy and butter) or ?palette=violet (Violet and lime) switches and is remembered; ?palette=lime goes back.
try {
  const q = (new URLSearchParams(window.location.search).get("palette") || "").toLowerCase();
  if (q === "navy" || q === "lime" || q === "violet") localStorage.setItem("palette", q);
  const pal = localStorage.getItem("palette");
  document.documentElement.setAttribute("data-palette", pal === "navy" || pal === "violet" ? pal : "lime");
} catch { /* private mode: default colours */ }
