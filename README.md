# Live Voice Translator

A real-time voice interpreter between two people, built with [Pipecat](https://github.com/pipecat-ai/pipecat).
Each person speaks their own language and hears the other person's words translated, spoken aloud. Supports **English, Hindi and Telugu**
in any direction. The page offers 45 languages in all (`languages.py`); English, Hindi and Telugu are the ones this project was built and tested on, the rest are available but much less tested (set `LANGUAGES_ENABLED` to narrow the list). Two ways to use it:

- **Two devices:** each person opens the page on their own phone or computer and joins the same code.
- **One device, face to face:** put the phone between two people. Pick the two languages from the dropdowns. Each language has a **Tap to speak** button; whoever speaks next taps theirs, as on Google Translate's manual mode and Pocketalk.

- **Live demo:** https://voice-translator-tau.vercel.app (runs on a free-trial server; if it does not answer, see docs/ORACLE.md)
- [Real-world scenarios and limits](docs/SCENARIOS.md) · [Architecture and technology choices](docs/ARCHITECTURE.md) · [UI/UX notes](docs/UI_UX.md) · [Performance report](docs/PERFORMANCE.md) · [Roadmap](docs/ROADMAP.md)

## For a reviewer: where to look (two minutes)

| You want to | Open |
|---|---|
| Try it | the Live demo link just below; two phones or one phone with two cards |
| See the six assignment test scenarios, how to try them and what is tested | [docs/TEST_SCENARIOS.md](docs/TEST_SCENARIOS.md) |
| See what happens with noise, soft voices, several voices, headphones, pauses and network drops (about 50 real calls) | [docs/TEST_MATRIX.md](docs/TEST_MATRIX.md) |
| See the architecture diagram and the reasons for each technology | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| See latency method, stack and limits | [docs/PERFORMANCE.md](docs/PERFORMANCE.md) |
| See the design decisions and screenshots | [docs/UI_UX.md](docs/UI_UX.md) |
| Run the automated tests | `pip install -r requirements.txt -r requirements-dev.txt` then `python -m pytest -q` (no keys needed) |

## Try it in two minutes

1. Open the live demo. Allow the microphone when asked. Choose **Standard** (cascading) or **Live voice** (speech-to-speech) at the top (see "How is this different?" on the page).
2. **One device:** choose the two languages (for example English and Hindi), put the phone between you and tap the microphone on the card of whoever speaks first (that also starts the call; **Start** does the same), speak, then pause: the translation is spoken and written. A translation is never cut off: what is said while the voice plays is kept and translated right after. After each translation the turn passes to the other card by itself; if the same person speaks again they tap their card. The app does not guess which language was spoken, and the screen stays awake during the call.
3. **Two devices:** choose **Two devices**, press **Start**, send the invite link to the other device and press **Join** there. The first to speak has the turn; the other microphone is paused until the translation has played, and what they say meanwhile is kept and translated next.
4. The **screen language** (the "Screen" button, top right) is separate from the language you **speak** (the "I speak" button, and the language cards). The first time, choosing a language sets both; after that they can differ, for example Telugu speaker reading English. The whole page (including the in-call screen and the page title) is translated into all 45 languages; the first visit follows the browser language (for example a French browser opens in French, `pt-BR` opens Portuguese, anything unknown opens English). Only the small developer-only timing panels stay in English. The 42 languages beyond English, Hindi and Telugu were translated by the AI assistant and have not been checked by native speakers.

Headphones are not needed. While a translation plays on a speaker, the microphone is closed so the app never translates its own voice.

## How the assignment is covered

| Requirement | How |
|---|---|
| Live interpreter between two people | Two browsers join one room code. Each person has a seat with its own pipeline; the translated voice of one seat plays on the other seat's speaker (`conversation.py`) |
| Voice input from the browser, streamed in real time | WebRTC: `@pipecat-ai/client-js` in the page, Pipecat `SmallWebRTCTransport` on the server |
| Continuous conversation, handles pauses | Silero VAD, then one wait: the person's speed setting (Very fast 0.3 s, Fast 0.4 s (default), Normal 0.5 s, Slow 1 s, Very slow 2 s, or a custom time) is when the sentence goes to translation, counted from the end of your speech: the page shows the real start. The first two are 0.1 s and 0.2 s of quiet plus about 0.2 s the speech recogniser needs to finish the last words; from Normal up the number is the quiet itself (measured in `docs/TEST_MATRIX.md`). Only a sentence that plainly stops mid-thought (it ends on "and", "but" or "can you tell me") waits 0.8 s more. An older design with two waits that learned from cut sentences is kept for tests and described in `docs/PAUSE_RESEARCH.md`, but it is off in the live app |
| Streaming speech recognition, 3+ languages | English, Hindi and Telugu are the tested core; 45 languages are selectable by default (`languages.py`, narrow with `LANGUAGES_ENABLED`) and the others are much less tested. Two devices: Deepgram Nova-3 (English, Hindi), streamed while the person speaks; Telugu goes to Sarvam Saaras (streaming) when `SARVAM_API_KEY` is set, otherwise to Deepgram. One device: Sarvam Saaras with automatic language detection when `SARVAM_API_KEY` is set (a newer path, tested mostly with simulated audio), otherwise Whisper on Groq. `STT_PAIR_PROVIDER=groq` goes back to Whisper for one device. `soniox` is an optional replacement |
| Natural translation | Sarvam `sarvam-105b` (reasoning off) with an interpreter prompt (keeps meaning, tone, names, numbers) when `SARVAM_API_KEY` is set; otherwise Groq `gpt-oss-120b`. Both are replaceable by setting `TRANSLATE_PROVIDER`. If the Sarvam credit or rate limit runs out and `GROQ_API_KEY` is set, Groq takes over by itself (a second Sarvam model would not help: the credit is shared) |
| Two ways to translate | **Cascading** (default): speech recognition, then a translation model, then a voice model: three separate AI steps in a row, with readable text between them. **Speech-to-speech**: one model (Google Gemini Live Translate) turns speech straight into translated speech, with no text step in between. Both run in the same Pipecat pipeline, so rooms, turn-taking and the transcript work the same way for each, with one device and with two |
| Speech-to-speech option | **Speech-to-speech** engine (direct): Google's live translate model (`gemini-3.5-live-translate-preview`) hears and speaks the translation in one model, while the person talks. Chosen on the page; the text transcript (original and translation) is shown in both engines. Falls back to Cascading by itself when it is not set up or its free allowance is used up (`direct.py`) |
| Voice output | The server picks by zone: on the India server Sarvam Bulbul speaks the languages it knows (paid per character from the shared Sarvam credit) and Deepgram Aura the rest; the US server does the reverse. If that voice fails or its credit runs out, Piper (open source, runs on the server: free, no key, plainer sound) takes over for the 35 languages that have a Piper voice, then Edge TTS, which covers every language, so the app is never silent. `TTS_ORDER` overrides all of this; Speechify and Cartesia are available but off by default |
| Source and target language selectors, both directions, switch without restart | One device: two dropdowns (45 languages; English, Hindi and Telugu are the tested core) with a tap-to-speak button on each card; tapping a card sets the direction Two devices: you choose yours, the other person's is shown. Changes apply from the next sentence |
| Interruptions | Nobody is cut off. The microphone is closed while a translation plays, and anything said out of turn is not kept: the person is told it was not heard and says it again (set `KEEP_SPEECH=1` on the server to bring back the old keep-and-translate-later behaviour). A strict text check (4+ words matching the translation in order) sets aside only a true echo, and the page shows exactly what was set aside |
| UI | Selectors, microphone mute, connection status, live transcript (original and translated), listening / processing / speaking indicators |
| Failure handling | Microphone blocked or missing, browser offline, server busy or unreachable, full, expired or invalid room, speech service limit, dropped connection: each shows a plain message |
| Secrets | API keys only in environment variables |
| Latency measurement | The server measures every sentence (`LATENCY` log lines, `latency_log.csv`); the page shows the median |

## Run it on your computer

You need Python 3.12 or 3.13 and Node.js 20+.

1. Copy `.env.example` to `.env` and fill in the keys (see the file; they have free plans).
2. Backend:
   ```
   python -m venv .venv
   .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   python serve.py
   ```
3. Frontend, in a second terminal:
   ```
   cd frontend
   npm install
   npm run build
   npm run preview
   ```
   Open the address it prints and press **Start**.

## Tests

```
pip install -r requirements-dev.txt
python -m pytest -q
```
A real-browser test of the reconnect screens (kills the backend mid-call, checks the page retries and recovers) is in `scripts/e2e_reconnect.py`; its header says how to run it.

Translation models can be compared on the same sentences with `scripts/compare_translation.py` (its header says how to run it on the server); `TRANSLATE_FIRST=gemini` in the environment switches the first translator, off by default.
Offline tests (no keys or network needed): the landing page, health check, room status and "server busy" answer; language
validation and prompt; closing the microphone while the voice plays; joining cut-off words and the wait before a
translation is sent; the voice fallback (the main voice unreachable, so the backup voice speaks); rooms (two seats, a third
person refused, only a host can create a room, old links expire); hand-over of the translated voice to the other seat only;
and two-device turn-taking (who has the turn, simultaneous starts, noise, what is said out of turn not being kept: the speaker is told and says it again).

## Deploying

- **Backend (current):** one Oracle Cloud VM running the Docker image with Podman, reached at a fixed free DuckDNS name (`voice-interpreter.duckdns.org`) with HTTPS from Caddy. The exact commands, the update script and the weak points are in [docs/ORACLE.md](docs/ORACLE.md). Keys live in an env file on the server, never in this repo. Outage alerts: [docs/UPTIME.md](docs/UPTIME.md).
- **Backend (fallback):** a free Render *Web Service* from this repo, runtime Docker (slower under two-person load, see docs/PERFORMANCE.md). Environment for either host: `PORT=7860`, `DEEPGRAM_API_KEY`,
  `DEEPGRAM_API_KEY`, `SARVAM_API_KEY` (Telugu listening, translation and one-device listening; with it no Groq key is needed), `HF_TOKEN`, optionally `SPEECHIFY_API_KEY` with `SPEECHIFY_VOICE` (or `_TE`, `_HI`, `_EN`) and `TTS_ORDER=sarvam,speechify,piper` (off by default), and optionally `GROQ_API_KEY` (only used if no Sarvam key), `CARTESIA_API_KEY`, `CARTESIA_VOICE_ID` and `GEMINI_API_KEY` (for the Speech-to-speech engine). Add `DEEPGRAM_API_KEY` for streaming speech recognition (default when present); without it the app uses free Whisper on Groq. `STT_PROVIDER` forces one. `MAX_SESSIONS` (default 3; a two-person conversation uses two) can be raised on a bigger machine.
- **Health check:** open `<backend address>/health`. `"relay": true` means calls from other networks can connect; `false` means the free relay key was not fetched yet (the server retries every 30 s, or restart it).
- **Frontend:** a Vercel project from this repo, Root Directory `frontend`, preset Vite, environment `VITE_BOT_URL=<the backend address, no slash at the end>`.
  Never put API keys on the frontend host.

## Limits of the free setup

- (Only if Groq is used, that is, no Sarvam key.) Groq's free plan lists 100 requests a day for the translation model (10 a minute), so about 100 translated sentences a day. Testing uses the same allowance as the demo. If it runs out, the app switches by itself to `GROQ_BACKUP_MODEL` (default `openai/gpt-oss-20b`, which has its own allowance) and tries the sentence again; set it to `off` to disable. That switch is tested with simulated errors only, not against a real limit.
- The page reconnects by itself up to 3 times if a call drops (not after the call was ended on purpose because nobody spoke for 5 minutes). One network address can start at most 60 conversations an hour (`MAX_STARTS_PER_HOUR`).
- Speechify's free plan shows 333,000 characters a month for Simba 3.5 and pauses when used up; the app then uses Piper, which runs on the server and has no limit. Sarvam's free credit is shared by Telugu listening and translation; its size is unconfirmed (Rs 100 or Rs 1,000, the sources disagree).
- **Speech-to-speech** (optional): Google's free tier for the live translation model has no published numeric limits we could confirm, it may change (the model is new), and Google may use free-tier audio to improve its products. If the key is refused, the allowance runs out, or the region is not supported, the page tells the person and carries on with the Cascading engine by itself. It needs `GEMINI_API_KEY` on the server; without it the Cascading engine is used.
- The free server sleeps when idle and has a small share of one CPU. Each person uses one session, so a public server holds 3 people (one conversation of two plus one more), each for as long as they keep talking (a call ends after 5 minutes of silence).
- **People who pause to think:** the speed setting is the whole wait before a sentence is translated. Fast (0.4 s) is the default and Very fast (0.3 s) is quicker still; a slower speaker should choose Normal (0.5 s), Slow (1 s) or Very slow (2 s) so a thinking pause does not cut a sentence in two. A sentence that stops on a word like "and" or "can you tell me" already waits 0.8 s more.
- **Misheard words:** speech recognition sometimes hears a sound-alike word. Standard (Cascading) tells the translator to repair a word that does not fit; Live voice (Speech-to-speech) has a shorter version of the same instruction and depends more on Google's model.
- **Several voices or loud background talkers:** the app translates whichever voice it hears. Steady noise, a soft voice and a very soft voice were translated correctly in my tests, and noise with no speech is not translated. But a second person talking in the background can leak into the translation, and two people talking at the same time cannot be separated. It works best with one speaker in a quiet place.
- **Live voice can sound broken or robotic now and then** (a slow connection or a busy Google model). The server counts voice breaks and gathers a little more sound before playing after one. If it keeps happening, switch to Standard at the top of the page.
- Text sent to a free LLM or speech provider may be used by that provider. The page says so in one line. Do not translate private information.

## How this was built

Built with AI coding help (Claude Code). The file `CLAUDE.md` holds the notes that tool works from, and it is left in on purpose. I chose what to build, tested it myself, and can explain every part.

## The pipeline at a glance

```
mic -> echo cancel -> voice boost -> half-duplex gate -> speech to text
    -> narrator -> dispatcher (the pause you chose) -> gate
    -> translator (main model, then spare models if it fails) -> text to speech -> speaker
```

Speech-to-speech mode skips the middle and talks to one live model (`direct.py`). `conversation.py` holds the seats, the gates and the dispatcher; `bot.py` builds the pipeline and the failover.

## Layout

```
bot.py              the Pipecat pipeline and language switching
direct.py           the optional "Speech-to-speech" engine (Gemini Live Translate connector)
conversation.py     seats and rooms: who hears whose translation, transcript messages, delay measurement
edge_tts_service.py backup voice (free, no key)
serve.py            starts the server (and the free TURN relay)
turn.py             TURN credentials so audio works across networks
gate.py             "server busy" answer when all places are taken
landing.py          the server's own address: a short page linking to the app, and /health
frontend/           the page (React, Vite)
tests/              offline tests (pipeline pieces, rooms, the web layer)
scripts/            latency summary
docs/               architecture, UI/UX, performance
```

## Screenshots
See `docs/screenshots` (the page before a conversation starts) and `docs/UI_UX.md` for the design decisions.

## Security notes

Full review, controls, honest limits and the scans that were run: [docs/SECURITY.md](docs/SECURITY.md).

- Keys live only in the server's environment variables. The page holds no key (`VITE_BOT_URL` is just an address). `.env` is in `.gitignore`.
- A conversation code is 6 random characters from a 32-symbol alphabet (about a billion codes). Only a host can create a room, a room closes when empty, and old links stop working. One network address may start 20 conversations an hour and check 60 codes a minute.
- Spoken text is kept out of the server logs by default (`LOG_TRANSCRIPTS=0`). Nothing is stored; a conversation exists only in memory while it runs.
- Set `PIPECAT_ALLOWED_ORIGINS` on the server to your page's address, so other websites cannot use your server from a visitor's browser. This stops browsers only; someone calling the server directly is held back by the limits above.
- Known gaps: anyone who has a code can join an open room (the code is the only secret, so share the link privately), and a determined attacker with many addresses could still use up the free allowances.
