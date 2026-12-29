# CLAUDE.md: Live Voice Translator

Real-time voice interpreter (take-home assignment, **Pipecat mandatory**). Two people, each speaks their own language, hears the other translated. Full detail: `docs/HANDOFF.md`. Owner: Mokshitha (beginner, wants this job; messages are often voice-dictated and garbled).

## Golden rules
- **Preserve what works.** Do not rebuild, rename or remove working features. Make small, targeted edits.
- **Never invent numbers.** `docs/PERFORMANCE.md` may contain only real measured timings (owner supplies them). Never fabricate test results.
- **Never print or commit secret values.** Keys live in env vars only (`~/translator.env` on the server, Vercel env for the page).
- No real audio, API keys, SSH or GitHub push in the sandbox: say what was NOT tested live.
- Barge-in is deliberately OFF (`VADUserTurnStartStrategy(enable_interruptions=False)`); it is documented in `docs/INTERRUPTIONS.md`.
- Owner preferences: short, honest, realistic wording; for code help give short logic + code only; keep her versions; for setup/install steps give one tiny step at a time with exact clicks; show a visual preview for UI changes; keep on-screen text minimal (icons + short labels); UI colours must be our own (not Claude's clay/cream) and not navy+teal; cover real-life corner cases and say why each feature exists.

## Stack
- Backend: Python 3.12 (Docker) / 3.13 (sandbox), **Pipecat 1.19.0** (SmallWebRTC), loguru. Entry: `serve.py` -> `bot.py`.
- STT: Deepgram (primary), Sarvam, Soniox, Whisper (Groq). LLM translate: Groq / Gemini / Sarvam. TTS: Cartesia, Sarvam, Speechify, Edge, Piper (offline backup). Speech-to-speech: Google Gemini Live (`direct.py`), optional OpenAI (`openai_direct.py`).
- Frontend: React 19 + Vite 8 in `frontend/`, `@pipecat-ai/client-js` + small-webrtc transport. No database.
- Deploy: page on Vercel (Root Directory `frontend`, env `VITE_BOT_URL`); server on Oracle VM Hyderabad (podman container `translator`, Caddy, DuckDNS `https://voice-interpreter.duckdns.org`). A US server variant is documented in `docs/US_DEPLOY.md`.

## Commands
```
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q                      # ~730 tests, ~2.5 min, no keys needed
python serve.py                          # http://localhost:7860
cd frontend && npm ci && VITE_BOT_URL=http://localhost:7860 npx vite --port 5199
cd frontend && npx vite build
# server update (on Oracle VM): cd ~/voice-translator && git pull && bash scripts/oracle_update.sh && curl -s https://voice-interpreter.duckdns.org/health
```

## Where things are
- `bot.py` pipeline + rooms + `BACKEND_VERSION`; `conversation.py` Narrator/Dispatcher/filters; `direct.py` Live mode; `voices.py` voice catalogue/zones; `languages.py`; `aec.py` echo cancel; `clone.py` voice cloning; `landing.py` HTTP routes (`/health`, `/client`, `/room/<code>`).
- `frontend/src/App.jsx` (whole UI, ~3,200 lines), `strings.js` (en/hi/te), `look.css` (newest palette, loaded last), `styles.css`, `theme.css`.
- `docs/qa/FIX_LOG.md` is the changelog; **append an entry for every change** and bump the version stamp (`App.jsx` footer x2 + `PAGE_STAMP`, and `BACKEND_VERSION` in `bot.py`; no double quotes inside that string).

## Conventions
- Tests pin source strings/markup in places (e.g. `tests/test_frontend_*.py`); when you change markup, update the matching test, then run the full suite.
- UI text lives in `strings.js` for all three languages (en/hi/te). Hindi/Telugu wording still needs a native check.
- Package for delivery as ONE complete zip (exclude `node_modules`, `__pycache__`, `.pytest_cache`).
- Current shipped version: **update JM** (quiet graphite look, one blue accent). An Astryx component-library trial (updates JL/JN) exists only in `final-astryx.zip`, not in this repo.

## Workflow with two tools
- This repo's `main` branch is the demo-safe version. UI redesign work happens on a branch (e.g. `ui-redesign`) in Claude Code on the web; backend bugs, tests and docs are handled in the claude.ai chat.
- On a UI branch: change only look and markup (`frontend/src/*.css`, `App.jsx` markup, `strings.js` text). Do not change behaviour or backend files. Keep the call logic untouched.
- UI goal from the owner: beautiful, lively, very simple to look at and to navigate (chat-app feel), our own colours (not Claude's clay/cream, not navy+teal), few buttons, icons with short labels, mic and Languages live in the bottom bar and nothing sits in the middle of the call screen.
- After UI changes: update tests that pin old class names, run `python -m pytest -q` and `cd frontend && npx vite build`, show screenshots at 390 px and desktop, add an entry to `docs/qa/FIX_LOG.md`, bump the version stamps.
