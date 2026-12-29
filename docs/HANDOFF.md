# Technical handoff: Live Voice Translator

Prepared 29 Dec 2026, updated for "update JM" (quiet graphite look with one blue accent; earlier text says JK where it describes the base) (the safe, shipped version, `final.zip`). A partial Astryx UI trial exists as update JL (see 7). Nothing here is to be rebuilt: continue from the current code.

## 1. Architecture

A browser page talks to a Python Pipecat server over WebRTC (SmallWebRTC). One server process runs one pipeline per call; rooms pair two devices by a six-character code (in memory, only while the room is open).

**Cascading pipeline (default, "Cascading" in the UI):**
`transport.input -> EchoCancel -> SoftVoiceBoost -> HalfDuplex -> STT -> [DetectedLanguage] -> Narrator("original") -> user_aggregator -> DropAudio -> Dispatcher -> ... -> LLM translate -> ... -> Narrator("translation") -> Handoff -> transport.output`

- `Narrator("original")` is the guard stage: echo drop, `invented_text()` (drops bracketed sounds like "[Music]", "(coughs)", lone murmurs `FILLER_ONLY`), `terms_only()` (drops results made only of a listed name), and the confidence gate (`STT_MIN_CONFIDENCE`, default 0.55; single words use min(...,0.35); sends `{"type":"unclear"}` so the page says "Could not hear that clearly").
- `Dispatcher` queues a sentence spoken while a translation plays (`_wait_for_playback`, limit 30 s) and writes the `SPEECH LEDGER` diagnostic (speech heard but no words returned).
- Interruptions (barge-in) are disabled on purpose.

**Speech to speech ("Live" mode):** `direct.py` uses Google Gemini Live Translate (one model, voice in, voice out); `openai_direct.py` is an optional OpenAI variant (`ENABLE_OPENAI`). No text step and no noise gate here.

**Zones:** `ZONE` env (india or us) picks vendor hosts and defaults (`voices.DEFAULT_ZONE`). US: Deepgram first for every language it has (`US_SARVAM_LISTENS` empty by default).

Diagram and reasoning: `docs/ARCHITECTURE.md`.

## 2. Technologies
- Backend: Python, Pipecat 1.19.0 (`webrtc, runner, deepgram, soniox, cartesia, sarvam, piper`), google-genai 3.12.0, edge-tts, miniaudio, loguru, python-dotenv, httpx. Docker image `python:3.12-slim`, Piper backup voices (about 2 GB) downloaded at build (`PIPER_LANGS` to limit).
- Frontend: React 19, Vite 8, `@pipecat-ai/client-js`, `@pipecat-ai/small-webrtc-transport`. Plain CSS (`styles.css`, `theme.css`, `look.css`).
- Hosting: Vercel (page), Oracle Cloud VM in Hyderabad (server; podman + Caddy + DuckDNS). Security headers in `frontend/vercel.json`.

## 3. Folder structure
```
serve.py bot.py conversation.py direct.py openai_direct.py voices.py languages.py
aec.py gate.py turn.py clone.py redact.py landing.py edge_tts_service.py piper_voices.py
Dockerfile requirements.txt requirements-dev.txt pytest.ini latency_log.csv
frontend/        vercel.json vite.config.js index.html public/
  src/           App.jsx strings.js History*.jsx HistoryPanel.jsx DebugPanel.jsx VoicePicker.jsx CloneCard.jsx
                 look.css styles.css theme.css main.jsx history.js voice.js clone.js timing.js recovery.js alert.js wav.js languages.js
tests/           ~730 tests (pytest); some pin frontend source strings
scripts/         oracle_update.sh oracle_status.sh oracle_autostart.sh oracle_tunnel.sh us_setup.sh translator.us.env.example
                 analyze_latency.py benchmark_translation.py e2e_reconnect.py pause_model.py ... get_piper_voices.py
docs/            ARCHITECTURE PERFORMANCE SCENARIOS TEST_SCENARIOS UI_UX INTERRUPTIONS ORACLE US_DEPLOY SECURITY ROADMAP ... qa/FIX_LOG.md
qa/              flow_start.py headphones_detect.py ui_audit.py
BACKEND_NEEDS*.md FRONTEND_NEEDS*.md   earlier planning notes
```

## 4. Implemented features
- Two modes: **One device** (face to face, two language cards) and **Two devices** (room code or invite link, names shown, per-person engine).
- 45 languages offered in the page (English, Hindi, Telugu are the tested core); screen language en/hi/te; "Any language" card (understand any spoken language into your own).
- Streaming STT, per-sentence translation, spoken output; both directions with no restart; change language during a call (reconnects once).
- Call screen: **nothing in the middle**; bottom bar holds mic (mute/unmute with state), **Languages** popup (I speak / They hear / swap), Any language ("Auto"), My speed, Settings, Stop. Top: signal pill, screen language, listening/processing/speaking phases; live transcript with original + translation; copy chat.
- Settings: Noise filter (browser `noiseSuppression` only, default on in a room, off on one device), headphones auto-detect, speed ("Wait after I pause" levels + custom), voice picker with previews, voice cloning (`clone.py`, `VOICE_CLONING`), engine choice **Cascading** / **Speech to speech** (named plainly on purpose), Live model choice.
- History drawer: This call, Earlier calls (localStorage), Speed details (latency per sentence, vendors, link quality).
- Protections: echo cancel, confidence gate, invented-text filters, listed-name logic fixed (own name no longer auto-added as a recogniser keyterm), reconnect, per-address limits (`MAX_STARTS_PER_HOUR`, `MAX_SESSIONS`), call length cap (`MAX_CALL_SECS`), idle end.
- Look (update JJ): charcoal-violet palette with violet-to-pink gradient, colourful animated hero bubbles on the home page.

## 5. Database and API integrations
- **No database.** State: in-memory rooms and sessions on the server; browser localStorage (history, preferences, language, name, saved reports); voice clones as files under `CLONE_DIR`; optional `latency_log.csv`; voice previews cached under `VOICE_PREVIEW_DIR`.
- HTTP surface (`landing.py` plus the Pipecat runner): `/health`, `/client` page redirect, `/room/<code>` room info, WebRTC offer/ICE endpoints of the Pipecat runner. Allowed origins: `PIPECAT_ALLOWED_ORIGINS` (defaults to localhost only in `serve.py`; production sets the Vercel address).
- Vendors: Deepgram, Sarvam, Soniox, Groq (Whisper and LLM), Google Gemini (translate, Live, TTS voices), Cartesia, Speechify, OpenAI (optional), Microsoft Edge TTS (last resort), Piper (offline), Hugging Face token for a TURN relay (`HF_TOKEN`).

## 6. Environment variables and dependencies (names only)
- **Keys:** `DEEPGRAM_API_KEY`, `SARVAM_API_KEY`, `SONIOX_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `CARTESIA_API_KEY`, `SPEECHIFY_API_KEY`, `OPENAI_API_KEY`, `HF_TOKEN`.
- **Provider choice:** `STT_PROVIDER`, `STT_PAIR_PROVIDER`, `STT_TELUGU_PROVIDER`, `TRANSLATE_PROVIDER`, `TRANSLATE_BACKUP_PROVIDER`, `TTS_ORDER`, `GROQ_MODEL`, `GEMINI_MODEL`, `GEMINI_TRANSLATE_MODEL`, `SARVAM_MODEL`, `CARTESIA_VOICE_ID`, `SARVAM_VOICE`, `GEMINI_VOICE`, `SPEECHIFY_VOICE`, `ZONE`, `DEEPGRAM_HOST/BASE_URL/LANGS/ENGLISH`, `US_SARVAM_LISTENS`, `ENABLE_OPENAI`.
- **Behaviour/tuning:** `STT_MIN_CONFIDENCE` (0 disables the gate), `VAD_START_SECS`, `VAD_STOP_SECS`, `PAUSE_SECS`, `FINISHED_WAIT`, `INCOMPLETE_WAIT`, `INDIC_EXTRA_WAIT`, `PAIR_RECHECK_*`, `MULTI_*`, `WHISPER_*`, `SOFT_*`, `ECHO_*`, `AEC_*`, `SERVER_AEC`, `TRANSLATE_FIRST`, `TTS_STREAMING`, `PARALLEL_LISTEN*`, `LISTENER_CUTS_VOICE`, `VOICE_CLONING`, `VOICE_PREVIEW*`.
- **Limits/ops:** `MAX_SESSIONS`, `MAX_STARTS_PER_HOUR`, `MAX_ROOM_LOOKUPS_PER_MIN`, `MAX_CALL_SECS`, `IDLE_END_SECS`, `WAIT_ALONE_SECS`, `LOG_LEVEL`, `LOG_TRANSCRIPTS`, `PIPECAT_ALLOWED_ORIGINS`, `PIPECAT_ICE_SERVERS`, `TRUST_CLOUDFLARE_IP`, `CLONE_DIR`, `PIPER_DIR`, `FRONTEND_URL`.
- **Page (Vercel):** `VITE_BOT_URL`.
- Full list: grep `os.environ.get`/`os.getenv` in the `.py` files. Server env file: `~/translator.env` (never committed). Template: `scripts/translator.us.env.example`.
- Dependencies: `requirements.txt` (pinned), `requirements-dev.txt` (pytest 8.3.4), `frontend/package.json`.

## 7. Completed work and status
- Updates up to **JK** are shipped in `final.zip`; 732 tests pass; `npx vite build` passes. Changelog: `docs/qa/FIX_LOG.md` (IS through JK).
- Recent: Mokshita noise bug fixed (owner confirmed), confidence gate (JF), "Only my voice" gate added then removed (could not tell a TV from a soft voice; JI), call-bar redesign (JJ), engine names Cascading / Speech to speech (JK).
- **Update JL (Astryx trial, separate `final-astryx.zip`, not the shipped version):** installed `@astryxdesign/core`, `theme-neutral`, `@stylexjs/stylex`, `@astryxdesign/cli`; ran `astryx init` (adds `AGENTS.md`/`GEMINI.md` in `frontend/`, read it before touching Astryx code). Converted: welcome, ended, leave, partner-gone, invite and name dialogs; One/Two devices switch; Start/Join/Cancel buttons. Old global `button { color: inherit }` was scoped to non-Astryx buttons. `html { color-scheme: dark }` added. Not converted: language pickers, voice picker, history/developer panels, call bar, transcript. Start button is Astryx neutral white; a custom theme is needed to make it violet. `astryx doctor --built dist` passes. Owner asked for every screen; decision pending whether to continue or ship JK.
- Not verified live (no real audio in the sandbox): everything audio-related; Hindi/Telugu UI wording; popup visuals on a real phone.

## 8. Known bugs and unfinished
1. Speaking again while a translation plays can still mix long sentences in both modes. Need her log: `podman logs translator 2>&1 | grep -E "DISPATCHER|HEARD|waited|queued|DROPPED|Ignored|UNCLEAR" | tail -60` and which mode.
2. "I heard you, but no translation came back" (seen twice). Need `podman logs translator 2>&1 | tail -300` with tokens replaced by xxx.
3. Speech to speech mode picks up TV audio (no gate there).
4. Romanised Telugu ("Em matladali?") gets labelled English.
5. Far or soft voices can give half-right sentences (the confidence gate only catches unsure results).
6. Pause of about 1 s mid-sentence can cut a sentence.
7. Translating long speech in parallel while the person is still talking is not built (optional feature).
8. `docs/PERFORMANCE.md` needs at least 6 real timings from her (median over 5+ utterances). Do not invent.
9. Demo video (2-3 min) not recorded; she records it.
10. US server details missing (host, OS, RAM, disk, second DuckDNS name; never the token).
11. Hindi/Telugu strings need a native speaker.
12. Two-device top and Languages popup only previewed with injected markup/desktop, not a live two-device call.

## 9. Decisions and constraints
- Pipecat is mandatory; keys only via env; public URL required; one GitHub repo, two URLs (Vercel page + Oracle server) is fine.
- Barge-in off, documented. Cascading kept as the default because every step is readable and it covers every language.
- Keyterm biasing makes recognisers write listed words from noise, so only the user's typed "special words" are sent as terms.
- "Only my voice" removed: owner does not want to lose soft or distant real voices; browser Noise filter cannot remove a TV (the setting's help text says so).
- Free-tier hosting limits shape timings; the Oracle VM is the main server.
- Sandbox limits: no keys, no real audio, no SSH, no GitHub push.
- UI rules from the owner: simple to look at and simple to navigate; few buttons; icons + short labels; own colours (not clay/cream, not navy+teal); lively home hero.

## 10. Exact next steps
1. In Claude Code, open the project, read `CLAUDE.md`, run `python -m pytest -q` and `cd frontend && npx vite build` to confirm the baseline.
2. Owner uploads JK to GitHub, then updates the server: `ssh -o ServerAliveInterval=30 -i "$HOME\.ssh\oracle2.key" opc@129.203.30.215`, then `cd ~/voice-translator && git pull && bash ~/voice-translator/scripts/oracle_update.sh && curl -s https://voice-interpreter.duckdns.org/health`.
3. Test a real call on the phone: bottom-bar mic, Languages popup, two-device top, engine names. Fix what shows.
4. Collect the two logs in section 8 (items 1 and 2) and fix overlap-while-playing and "no translation".
5. Owner supplies 6+ real timings; fill `docs/PERFORMANCE.md`.
6. Decide on Astryx: ship JK, or continue JL (convert language pickers and settings first; recolour via a theme; update pinned tests).
7. Native check of Hindi/Telugu strings; record the demo video.
8. After every change: tests, build, FIX_LOG entry, stamps, one complete zip.
