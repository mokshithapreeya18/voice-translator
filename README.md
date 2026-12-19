# Voice Interpreter

A real-time voice translation agent built on [Pipecat](https://github.com/pipecat-ai/pipecat).
Speak in one language in your browser and hear the translation spoken back. Supports **English, Hindi and Telugu**
in any direction, and you can switch direction in the middle of a call.

- **Live demo:** _add your public URL here_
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
| Two-way, switch without restart | Language dropdowns send an RTVI `set-languages` message; STT, prompt and voice update live |
| Interruption (barge-in) | Pipecat interruptions: speaking while the bot talks stops playback and starts a new turn |
| UI | Language selectors, swap button, mic/mute, connection status, listening / translating / speaking indicators, live transcript with original and translation |
| Failure handling | Mic permission denied or missing, server unreachable, dropped connection, free-tier rate limits: each shows a plain-language message |
| Secrets | API keys only in environment variables (`.env` locally, Space secrets when deployed) |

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
The tests run offline. They cover language validation, prompt building, voice selection, stateless translation and TURN credential handling.

## Deploying

- **Backend:** a free Hugging Face Space using the included `Dockerfile` (SDK: Docker, port 7860). Add `DEEPGRAM_API_KEY`, `GROQ_API_KEY` and `HF_TOKEN` as Space secrets.
- **Frontend:** build with `VITE_BOT_URL=https://<your-space>.hf.space npm run build`, then publish the `frontend/dist` folder on any static host (Netlify, Vercel, GitHub Pages).

## Limits you should know about

These come from the free services, not the design:

- Groq's free plan allows about 100 requests per day, so roughly 100 translated sentences a day. When it runs out the page says so.
- The TURN relay gives 1 GB per month, which is many hours of voice.
- Edge voices are free but unofficial, so Microsoft could change them.
- Free Hugging Face Spaces go to sleep after inactivity. The first load after a sleep is slow.
- A public server allows 3 simultaneous sessions of at most 10 minutes (`MAX_SESSIONS`, `MAX_SESSION_SECS`) to protect those quotas.
- Free-tier text sent to an LLM provider may be used by that provider to improve its products. Do not translate private information.

See [docs/PERFORMANCE.md](docs/PERFORMANCE.md) for measured behaviour and the full list of known limitations.

## Project layout

```
bot.py                  Pipecat pipeline and language switching
edge_tts_service.py     Free text-to-speech service for Pipecat
turn.py, serve.py       TURN relay credentials and server start
frontend/               React + Vite web page
tests/                  Offline unit tests
scripts/analyze_latency.py   Summarises latency_log.csv
Dockerfile              Image used by the Hugging Face Space
```

## License

MIT
