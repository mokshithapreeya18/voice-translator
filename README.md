# Voice Interpreter

A real-time voice interpreter between two people, built with [Pipecat](https://github.com/pipecat-ai/pipecat).
Each person speaks their own language and hears the other person's words translated, spoken aloud. Supports **English,
Hindi and Telugu** in any direction. Two ways to use it:

- **Two devices:** each person opens the page on their own phone or computer and joins the same code.
- **One device, face to face:** put the phone between two people. Choose the two languages; the swap button changes direction. (Automatic detection of who is speaking exists in the code only for the Whisper option and is not shown in the page, because the live Deepgram setup listens to one language at a time.)

- **Live demo:** https://voice-translator-tau.vercel.app (the first load can take up to a minute while the free server wakes up)
- [Real-world scenarios and limits](docs/SCENARIOS.md) · [Architecture and technology choices](docs/ARCHITECTURE.md) · [UI/UX notes](docs/UI_UX.md) · [Performance report](docs/PERFORMANCE.md)

## How the assignment is covered

| Requirement | How |
|---|---|
| Live interpreter between two people | Two browsers join one room code. Each person has a seat with its own pipeline; the translated voice of one seat plays on the other seat's speaker (`conversation.py`) |
| Voice input from the browser, streamed in real time | WebRTC: `@pipecat-ai/client-js` in the page, Pipecat `SmallWebRTCTransport` on the server |
| Continuous conversation, handles pauses | Silero VAD; a turn ends after `PAUSE_SECS` (0.7 s) of silence. Words cut off by a continuing speaker are translated with the next words |
| Streaming speech recognition, 3+ languages | Deepgram Nova-3, streamed while the person speaks (English, Hindi, Telugu; one language at a time, switched with the direction). Optional: `STT_PROVIDER=groq` (Whisper, free, detects the language, but not streaming) or `soniox` |
| Natural translation | Groq `gpt-oss-120b` with an interpreter prompt (keeps meaning, tone, names, numbers) |
| Voice output, streamed | Cartesia Sonic (streaming). Edge TTS takes over automatically if Cartesia fails or its free credits run out |
| Source and target language selectors, both directions, switch without restart | One device: "My language" and "Other person's language" selectors; direction follows who speaks (or turn detection off for "I speak" / "They hear" with a swap button). Two devices: you choose yours, the other person's is shown. Changes apply from the next sentence |
| Barge-in | With the headphones option on, speaking while a translation plays stops it. Without headphones the microphone is closed while the voice plays, so the app does not translate its own voice |
| UI | Selectors, microphone mute, connection status, live transcript (original and translated), listening / processing / speaking indicators |
| Failure handling | Microphone blocked or missing, server busy or unreachable, full or invalid room, speech service limit, dropped connection: each shows a plain message |
| Secrets | API keys only in environment variables |
| Latency measurement | The server measures every sentence (`LATENCY` log lines, `latency_log.csv`); the page shows the median |

## Run it on your computer

You need Python 3.12 or 3.13, Node.js 20+ and **headphones** (otherwise the microphone hears the translation).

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
   Open the address it prints and press **Start interpreting**.

## Tests

```
pip install -r requirements-dev.txt
python -m pytest -q
```
Offline tests: the landing page, health check and "server busy" answer, language validation, prompt, direction detection and learning the other language, closing the microphone while the voice plays, joining cut-off words, the voice fallback (Cartesia
unreachable, so the backup voice speaks), rooms (two seats, a third person refused), and hand-over of the translated voice
to the other seat only.

## Deploying

- **Backend:** a free Render *Web Service* from this repo, runtime Docker. Environment: `PORT=7860`, `DEEPGRAM_API_KEY`,
  `GROQ_API_KEY`, `HF_TOKEN`, and optionally `CARTESIA_API_KEY` and `CARTESIA_VOICE_ID`. Add `DEEPGRAM_API_KEY` for streaming speech recognition (default when present); without it the app uses free Whisper on Groq. `STT_PROVIDER` forces one.
- **Frontend:** a Vercel project from this repo, Root Directory `frontend`, preset Vite, environment `VITE_BOT_URL=https://<your-service>.onrender.com`.
  Never put API keys on the frontend host.

## Limits of the free setup

- Groq's free plan lists 100 requests a day for the translation model (10 a minute), so about 100 translated sentences a day. Testing uses the same allowance as the demo.
- Cartesia's free plan gives 20,000 characters a month; after that the app falls back to the Edge voice.
- The free server sleeps when idle and has a small share of one CPU. Each person uses one session, so a public server holds 3 people (one conversation of two plus one more), each for at most 10 minutes.
- Text sent to a free LLM or speech provider may be used by that provider. Do not translate private information.

## Layout

```
bot.py              the Pipecat pipeline and language switching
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
