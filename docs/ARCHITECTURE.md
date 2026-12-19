# Architecture

## Overview

```mermaid
flowchart LR
  subgraph Browser["Browser (React + Vite)"]
    MIC[Microphone] --> PC[PipecatClient + SmallWebRTC]
    PC --> SPK[Speaker]
    UI[Language selectors, status, transcript]
  end

  subgraph Server["Pipecat bot (Python, Hugging Face Space)"]
    IN[transport.input] --> STT[Deepgram Nova-3 STT]
    STT --> VAD[User aggregator: Silero VAD + 0.8 s end-of-turn]
    VAD --> TRIM[Keep only latest sentence]
    TRIM --> LLM[Groq gpt-oss-120b translation]
    LLM --> TTS[Edge neural voice]
    TTS --> OUT[transport.output]
  end

  PC <-- "WebRTC audio (via free TURN relay if needed)" --> IN
  OUT --> PC
  PC <-- "RTVI messages: set-languages, transcripts, bot output" --> Server
```

One WebRTC connection carries audio both ways. The same connection carries small RTVI messages: the page sends
`set-languages` and receives transcript and speaking-state events.

## Request flow for one sentence

1. The browser streams microphone audio to the server.
2. Silero VAD marks when you start and stop speaking. After 0.8 s of silence the turn ends.
3. Deepgram has been transcribing in parallel, so the final text is usually ready when the turn ends.
4. Only that sentence is sent to the LLM with a short interpreter prompt. No earlier conversation is included.
5. The translated text is split into sentences and each is turned into speech by Edge TTS, decoded to 24 kHz PCM, and streamed back.
6. The page shows the original text, the translation, and the time from end of speech to start of voice.

## Switching languages without a restart

The page sends `set-languages {source, target, gender}`. The server validates it and queues three settings updates into the live pipeline:
Deepgram language, the LLM system prompt, and the TTS language (which selects the voice). The connection is never torn down.
Invalid requests (same language twice, unknown code) get an error response that the page shows.

## Interruptions (barge-in)

The pipeline runs with interruptions enabled. If the user starts speaking while the bot is talking, Pipecat cancels the
in-flight LLM and TTS output and the new speech becomes the next turn. Tested manually: the voice stops mid-sentence and the
new sentence is translated.

## Technology choices and trade-offs

| Decision | Chosen | Alternatives considered | Why, and what it costs |
|---|---|---|---|
| Orchestration | Pipecat 1.19 | Hand-built asyncio, LiveKit Agents | Required by the brief. Gives interruption, turn detection, RTVI and service swapping. |
| Speech recognition | Deepgram Nova-3, one language chosen by the user | Deepgram `multi` auto-detect | `multi` does not include Telugu and mis-heard short English words as Telugu script. Using the selector is more accurate but means the user must pick the language. |
| Translation | Groq `gpt-oss-120b`, no history | Gemini Flash-Lite | Faster in testing. Gemini's free tier ran out quickly. Groq's free tier is 100 requests/day, which limits how many sentences can be translated. `LLM_PROVIDER=gemini` switches back. |
| Context | Only the latest sentence is sent | Full conversation | Translation does not need history. Keeps requests small and fast, and protects the 8k tokens/minute free limit. Cost: pronouns that depend on an earlier sentence can be translated less well. |
| Voice | Edge neural voices via `edge-tts` | Gemini TTS, OpenAI TTS | Gemini TTS hit its free quota (HTTP 429) during testing. Edge voices cover all three languages with no key. Cost: unofficial service, and each sentence is synthesised fully before playback, adding delay. |
| Turn ending | VAD + 0.8 s silence | Pipecat Smart Turn model | The smart-turn model is heavier and the development PC is low on memory. Cost: long pauses mid-sentence can split a sentence in two. |
| Transport | SmallWebRTC + free TURN relay | Daily, LiveKit Cloud, WebSocket | Daily's API requires a payment method. A WebSocket would not meet the WebRTC requirement. Cost: Pipecat documents SmallWebRTC as less proven across networks than Daily. |
| Hosting | Hugging Face Space (Docker) + static frontend | Render, Railway, Oracle VM | No card needed, enough memory. Cost: sleeps when idle. |

## Failure handling

| Situation | What the user sees |
|---|---|
| Microphone permission denied | Message explaining how to allow it, then press Start again |
| No microphone | Message to plug one in |
| Server unreachable | "Couldn't reach the translation server" |
| Connection dropped mid-call | "The connection was lost" with a prompt to start again. Short drops (about 10 s) recovered by themselves in testing |
| Free-tier rate limit | Message that the free service hit its limit |
| Speech-recognition or voice hiccup | Short message; the session keeps running |

## Security and privacy

- API keys exist only in environment variables. `.env` is git-ignored; the TURN token is used on the server only.
- A public server limits simultaneous sessions (`MAX_SESSIONS`, default 3) and session length (`MAX_SESSION_SECS`, default 600).
- The Docker image sets `LOG_TRANSCRIPTS=0`, so spoken text is not written to server logs.
- Free-tier LLM providers may use submitted text to improve their products, so the app should not be used for private content.

## Known limitations

- Translation quality is that of a general LLM: idioms, rare names and code-mixed speech can be wrong.
- Short words and numbers are sometimes mis-recognised by speech recognition.
- Hindi and Telugu mark the speaker's gender in verbs. Without the "My voice is" option the model guesses.
- Headphones are needed; there is no acoustic echo handling beyond the browser's own.
- Only three languages. Adding one means adding it to `LANGUAGES` in `bot.py` and a voice in `edge_tts_service.py`.
- Public capacity is small by design (free tiers).
