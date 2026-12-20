# Voice Interpreter

A real-time voice interpreter between two people, built on [Pipecat](https://github.com/pipecat-ai/pipecat).
Two people open the page, join the same conversation code, and each speaks their own language and hears the other
translated. Supports **English, Hindi and Telugu** in any direction. There is also a "Just me" mode that plays the
translation back to the same person, for trying it alone.

- **Live demo:** https://voice-translator-tau.vercel.app (the first load can take up to a minute while the free server wakes up)
- **Architecture and trade-offs:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Performance report:** [docs/PERFORMANCE.md](docs/PERFORMANCE.md)
- **UI/UX notes:** [docs/UI_UX.md](docs/UI_UX.md)

## What it does

| Requirement | How it is done |
|---|---|
| Browser mic to backend | WebRTC (Pipecat `SmallWebRTCTransport`, `@pipecat-ai/client-js` in the browser) |
| Streaming speech recognition | Deepgram Nova-3, streaming, English / Hindi / Telugu |
| Translation | LLM (Groq `gpt-oss-120b` by default, Gemini optional), one sentence at a time, no history |
| Spoken reply | Edge neural voices (free, no key), streamed to the browser as audio |
| Two people in one conversation | Each person joins a room code (`?room=CODE`). Each has a full pipeline on the server; the translated voice of A is played to B and the voice of B to A (see `rooms.py`) |
| Two-way, switch without restart | Language dropdowns send an RTVI `set-languages` message; STT, prompt and voice update live |
| Interruption (barge-in) | Setting "When I talk over the voice": *Stop and listen* (Pipecat interruption, default) or *Let it finish* (interpreter style: the voice is not cut and your new speech is queued) |
| Different speakers | "Waiting style": Automatic learns your pace as you speak; Quick, Patient and Speech support (for stutter and long pauses) are fixed; **Translate now** ends a turn by hand |
| UI | Language selectors, swap button, mic/mute, connection status, listening / translating / speaking indicators, live transcript with original and translation |
| Failure handling | Mic permission denied or missing, server unreachable, dropped connection, free-tier rate limits: each shows a plain-language message |
| Secrets | API keys only in environment variables (`.env` locally, Render environment settings when deployed) |

## Run it on your computer

You need Python 3.12 or 3.13, Node.js 20+, and **headphones** (otherwise the mic hears the translated voice).

1. Get three free keys (no card needed) and copy `.env.example` to `.env`:
   - `DEEPGRAM_API_KEY` from console.deepgram.com
   - `GROQ_API_KEY` from console.groq.com
   - `HF_TOKEN` (Read) from huggingface.co/settings/tokens. Only needed for public deployments.
2. Backend:
   ```
   python -m venv .venv
   .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   python serve.py
   ```
3. Frontend (second terminal):
   ```
   cd frontend
   npm install
   npm run build
   npm run preview
   ```
   Open the address it prints (usually http://localhost:4173) and press **Start**.

## Tests

```
pip install -r requirements-dev.txt
python -m pytest -q
```
The tests run offline. They cover language validation, prompt building, voice selection, turn-taking (pace, joining words, learned tempo, Translate now, queue mode), TURN credential handling, the server-busy gate and the voice retry.

## Deploying

- **Backend:** a free Render *Web Service* from this repo, runtime Docker (uses the `Dockerfile`). Environment: `PORT=7860`, `DEEPGRAM_API_KEY`, `GROQ_API_KEY`, `HF_TOKEN`. A free UptimeRobot monitor pinging the Render URL every 5 minutes keeps it from sleeping.
- **Frontend:** Vercel project from this repo, Root Directory `frontend`, preset Vite, environment `VITE_BOT_URL=https://<your-service>.onrender.com`. Only that one variable; never put API keys on the frontend host.
- Any other Docker host works too; the backend listens on port 7860.

## Limits you should know about

These come from the free services, not the design:

- Groq's free plan allows about 100 requests per day, so roughly 100 translated sentences a day. When it runs out the page says so.
- The TURN relay gives 1 GB per month, which is many hours of voice.
- Edge voices are free but unofficial, so Microsoft could change them.
- Free Render services sleep after 15 minutes without traffic (the monitor prevents this) and have a small share of one CPU, which limits audio quality under load. See the performance notes.
- A public server allows 3 simultaneous sessions of at most 10 minutes (`MAX_SESSIONS`, `MAX_SESSION_SECS`) to protect those quotas. A fourth caller gets a "server is busy" message, and a call that never connects frees its place after 60 seconds.
- Free-tier text sent to an LLM provider may be used by that provider to improve its products. Do not translate private information.

See [docs/PERFORMANCE.md](docs/PERFORMANCE.md) for measured behaviour and the full list of known limitations.

## Project layout

```
bot.py                  Pipecat pipeline and language switching
rooms.py                Two-person conversations: who hears whose translated voice
edge_tts_service.py     Free text-to-speech service for Pipecat
sentence_turn.py        Adaptive end-of-turn logic (pace, joining words, learned tempo)
gate.py                 Polite "server is busy" answer when all places are taken
perfmon.py              Logs CPU and event-loop delay to find overload
turn.py, serve.py       TURN relay credentials and server start
frontend/               React + Vite web page
tests/                  Offline unit tests
scripts/analyze_latency.py   Summarises latency_log.csv
Dockerfile              Image used by the backend host
```

## License

MIT
