# Prompt: redesign the whole Live Voice Translator website

Paste everything below the line into a new Claude Code session opened in `C:\Users\SRbab\Downloads\final`.

---

I want you to redesign my entire website, not recolour it. Make it look like the sites that professional designers ship and that win design awards: a confident idea, strong typography, deliberate layout, motion with meaning. Right now it looks like a generic dark dashboard. Previous attempts only changed colours and fonts. That is not what I am asking for. Change the structure, the composition, the hierarchy and the personality of every screen.

## The product

Live Voice Translator: two people speak different languages and hear each other translated, live, in a voice. 45 languages. Backend is Python/Pipecat (`serve.py`, port 7860). Frontend is React 19 + Vite 8 in `frontend/` (`App.jsx`, `HistoryPanel.jsx`, CSS in `src/`). Build with `node node_modules\vite\bin\vite.js build` from `frontend/` (the normal `npm run build` often fails on this machine because virtual memory runs out; retry when `FreeVirtualMemory` is above 300000 KB). Serve `frontend/dist` on port 5173.

## Hard rule: every feature stays, visible, separate and unchanged in behaviour

You may move, resize, restyle and re-compose anything. You may NOT remove, hide, merge, rename or change what any of these does:

1. Header: product name, live status dot and status text, screen-language selector (45+ UI languages), Settings button.
2. Settings pop-up: Headphones (Auto/on/off), Noise filter, Microphone picker, Speaker picker, Voice volume slider, Text size A−/A/A+, Save conversations switch, Reset settings, the note "Delay is measured after the first translated sentence".
3. History: the edge handle that opens the History drawer; saved conversations with per-sentence latency tabs ("Sentence 1…n / Average") and the reasons list.
4. Mode switch: One device / Two devices.
5. Two devices only: join-by-code field and Join button, your name field, "I speak" / "They speak" (shows "Waiting…"), "We are in the same room" checkbox.
6. Language pickers "I speak" and "They hear", and the Swap languages button.
7. "Understand any language" switch with its note.
8. Voice picker (shows current voice), Engine picker (Cascade or speech-to-speech), "Wait after I pause" select (Very fast 0.1 s, Fast 0.2 s, Normal 0.5 s, Slow 1 s, Very slow 2 s, Custom).
9. "How it works" and the privacy line, the page-version stamp, the Start button.
10. The call screen (after Start): live transcript with both languages, mic tap to pause/resume listening, the alerts (switching, say again, link problem, same-device warning, sound blocked, offline, server waking up, server down, retrying), invite/share sheet, name dialog, End.
11. Behaviour at every size: phone, tablet, desktop. Keyboard and screen-reader access must be at least as good as now.

Before you change anything, list every interactive element and every state you find in the code (grep `App.jsx` and `HistoryPanel.jsx`), and re-check that list at the end. If something cannot be kept, stop and ask me.

## How to work (use all four plugins for real, not as reading material)

1. **Unslop** (`/unslop:unslop`): audit the current screens, write the five-line direction (product, character, world, moments, signature), show it to me, then do the nine passes in order.
2. **Hallmark** (`/hallmark redesign ./frontend/src`): run `theme.mjs deal`, pick a theme, run `sloplint.mjs --render` on the result and fix every FAIL and REFLEX. Do not just re-use a theme's colours: take its composition, its signature and its shape.
3. **UI UX Pro Max**: run `search.py ... --design-system` and the `--domain ux`, `typography` and `style` searches for this product. Say which results you used and which you rejected and why.
4. **Astryx**: read `astryx component <Name>` / `astryx docs` for layout, spacing and token conventions and apply them. Ask me before installing anything. If I say no, say so plainly in your report and do not claim you used it.

## What "redesigned" has to mean

- A different layout on every screen, not the same boxes in new colours. The home screen needs one memorable idea (for example the language exchange as a large typographic moment that reacts when you change languages), and the controls arranged around it, not stacked in cards.
- A real type system: one expressive display face for the big moments, one body face, a clear scale, real contrast between sizes. Check that Devanagari, Telugu and other scripts still render well in the pickers and bubbles.
- A signature interaction for the call screen: the live transcript is the hero. Show who is speaking, translation arriving, the mic state, with motion that carries meaning. Reduced-motion fallback required.
- Considered empty, loading, error and offline states, not default text.
- Spacing on a 4 px scale, one radius system, one icon set at one stroke.
- No gradients-as-decoration, glows, glass, purple-to-blue, emoji icons or tracked-caps labels.
- Phone first. At 390 px the Start button and the language choice must be reachable without scrolling.

## Rules for the work itself

- Only change look and layout: CSS and JSX structure for layout. Do not touch `bot.py`, `direct.py`, `serve.py` or the translation logic.
- Keep a backup of the old CSS and JSX before you start (a folder inside the project).
- Do not push, publish or install anything without asking me.
- The built-in browser pane cannot use the microphone, so you cannot run a live call. Seed `localStorage` or use mock states to look at the call screen, and tell me plainly what you could not see.
- Stop only processes you started (the `http.server` on 5173, `serve.py` on 7860).
- Check desktop (1440), tablet (1024) and phone (390). Take screenshots of: home (one device), home (two devices), Settings, History, call screen with sample text, each alert.

## Finish

1. Rebuild `frontend/dist`, restart the servers, check `http://localhost:5173` and `http://localhost:7860/health` return 200.
2. Report in plain words: the direction, what changed screen by screen, the feature checklist with a tick for each, which plugins you really ran and what they said, and what you could not test.
3. Refresh the export folder `C:\Users\SRbab\Downloads\final-github` (exclude `.venv`, `node_modules`, `dist`, `__pycache__`, `.env`, logs, `latency_log.csv`, zip files, the backup folder).
