# Architecture

## Overview

```mermaid
flowchart LR
  subgraph Browser["Browser (React + Vite)"]
    MIC[Microphone] --> PC[PipecatClient + SmallWebRTC]
    PC --> SPK[Speaker]
    UI[Language selectors, status, transcript]
  end

  subgraph Server["Pipecat bot (Python, Render free Docker service)"]
    IN[transport.input] --> STT[Deepgram Nova-3 STT]
    STT --> VAD[User aggregator: Silero VAD + adaptive end-of-turn]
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

## Two people in one conversation (room mode)

The assignment is an interpreter between two people, so the main mode is a room. Both people open the page; the
first presses *Start a conversation*, which makes a 6-character code and a link, and the second opens the link or
types the code. Each person has their **own browser connection and their own pipeline** on the same server:

```mermaid
flowchart LR
  subgraph A["Person A (speaks Hindi)"]
    AM[Mic] --> AIN[transport.input] --> ASTT[STT hi] --> ALLM["LLM hi to en"] --> ATTS["TTS en"] --> ALINK[RoomLink]
    AOUT[transport.output] --> ASPK[Speaker]
  end
  subgraph B["Person B (speaks English)"]
    BM[Mic] --> BIN[transport.input] --> BSTT[STT en] --> BLLM["LLM en to hi"] --> BTTS["TTS hi"] --> BLINK[RoomLink]
    BOUT[transport.output] --> BSPK[Speaker]
  end
  ALINK -- "translated voice" --> BINJ[B injector] --> BOUT
  BLINK -- "translated voice" --> AINJ[A injector] --> AOUT
```

- After connecting, the page sends the RTVI message `join-room` (code, my language). The server keeps a small
  registry (`rooms.py`): two people per code, a third is refused with a clear message.
- A person only chooses **their own** language. The language their speech is translated into is the other person's
  language, and it is updated automatically whenever either of them changes it (`ROOMS.sync`).
- `RoomLink` sits after the voice. In a room it hands the translated audio to the other person's `PeerInjector`
  (a pass-through just before that person's output) and never to the speaker. Alone, it passes audio through, which
  is the "Just me" mode.
- Transcripts: each person sees their own words and the translation, and the other person's words (original and
  translation for them), sent as RTVI server messages (`peer-original`, `peer-translation`).
- Interruption: when B talks while A's translation is playing to B, B's own pipeline interrupts, which clears B's
  output queue. A's pipeline is not cut.
- Nothing is translated while the room has one person, or when both chose the same language (the page says so);
  this also saves the free translation quota.
- Latency is logged on the server as `ROOM LATENCY`: time from the end of A's turn to the first translated sound
  being handed to B's connection. It excludes network travel to B and B's playback buffer.
- Cost of this design: one conversation means two sessions, so the free server (about 0.1 CPU) carries two
  speech-recognition streams, two voice-activity detectors and two audio encoders.

## Request flow for one sentence

1. The browser streams microphone audio to the server.
2. Silero VAD marks when you start and stop speaking. How long the server waits afterwards is adaptive (see below); with the default it is about 0.5 to 1.5 s.
3. Deepgram has been transcribing in parallel, so the final text is usually ready when the turn ends.
4. Only that sentence is sent to the LLM with a short interpreter prompt. No earlier conversation is included.
5. The translated text is split into sentences and each is turned into speech by Edge TTS, decoded to 24 kHz PCM, and streamed back.
6. The page shows the original text, the translation, and the time from end of speech to start of voice.

## Switching languages without a restart

The page sends `set-languages {source, target, gender}`. The server validates it and queues three settings updates into the live pipeline:
Deepgram language, the LLM system prompt, and the TTS language (which selects the voice). The connection is never torn down.
Invalid requests (same language twice, unknown code) get an error response that the page shows.

## Deciding when a sentence is finished (turn-taking)

A fixed silence timeout is wrong for someone who pauses to think and also for a fast talker. `sentence_turn.py` replaces it:

- The wait after silence scales with the speaker's measured pace (letters per second, averaged over earlier turns), clamped between a floor and a cap per setting.
- If the transcript ends a sentence (`.`, `?`, `!`, Hindi `।`) the wait shrinks. If it ends with a comma, or a joining word (and, but, और, लेकिन, మరియు ...), the turn is held open longer.
- The user can choose Quick, Patient or **Speech support** (long waits and a prompt that ignores repeated syllables and fillers), or press **Translate now**.
- When a new turn continues an unfinished sentence, the previous words are sent to the LLM as context only, so the translation is coherent but not repeated.

Not used, and why: a trained end-of-turn model (Pipecat Smart Turn, Deepgram Flux) does not cover Telugu and is heavy for a 0.1 CPU server; an LLM "is the sentence complete?" call would double the use of the 100-requests-per-day Groq quota.

## Interruptions (barge-in)

Two modes, chosen in Settings:

- **Stop and listen** (default): if the user speaks while the voice is talking, Pipecat cancels the in-flight LLM and TTS output and the new speech becomes the next turn. Unanswered earlier words are merged into it so nothing is lost.
- **Let it finish**: the voice is not cut. What the user says meanwhile is kept and translated afterwards, like a human interpreter who does not stop mid-sentence.

Both were tested at unit level and manually; see PERFORMANCE.md for what has been measured.

## Technology choices and trade-offs

| Decision | Chosen | Alternatives considered | Why, and what it costs |
|---|---|---|---|
| Orchestration | Pipecat 1.19 | Hand-built asyncio, LiveKit Agents | Required by the brief. Gives interruption, turn detection, RTVI and service swapping. |
| Speech recognition | Deepgram Nova-3, one language chosen by the user | Deepgram `multi` auto-detect | `multi` does not include Telugu and mis-heard short English words as Telugu script. Using the selector is more accurate but means the user must pick the language. |
| Translation | Groq `gpt-oss-120b`, no history | Gemini Flash-Lite | Faster in testing. Gemini's free tier ran out quickly. Groq's free tier is 100 requests/day, which limits how many sentences can be translated. `LLM_PROVIDER=gemini` switches back. |
| Context | Only the latest sentence is sent | Full conversation | Translation does not need history. Keeps requests small and fast, and protects the 8k tokens/minute free limit. Cost: pronouns that depend on an earlier sentence can be translated less well. |
| Voice | Edge neural voices via `edge-tts` | Gemini TTS, OpenAI TTS | Gemini TTS hit its free quota (HTTP 429) during testing. Edge voices cover all three languages with no key. Cost: unofficial service. Audio is decoded as it streams in, so playback starts early. |
| Turn ending | VAD + adaptive, sentence-aware wait | Fixed timeout, Pipecat Smart Turn, LLM completeness check | See the turn-taking section. Cost: the wait is a heuristic; a very long mid-sentence pause can still split a sentence (use Speech support or Translate now). |
| Transport | SmallWebRTC + free TURN relay | Daily, LiveKit Cloud, WebSocket | Daily's API requires a payment method. A WebSocket would not meet the WebRTC requirement. Cost: Pipecat documents SmallWebRTC as less proven across networks than Daily. |
| Hosting | Render free Docker service + Vercel static frontend | Hugging Face Space, Railway, Oracle VM, Cloudflare | Needs no card. Cost: sleeps when idle (an uptime monitor pings it), about 0.1 CPU and 512 MB, and UDP may be blocked so a TURN relay is used. |
| Relay credentials | Free relay from a Hugging Face service, refreshed every 5 minutes | Fixed credentials | Short-lived credentials made connections stall; refreshing fixed it. Cost: depends on that free service. |

## Finding out why the voice is slow

`perfmon.py` measures CPU use, how late the server's event loop runs, and how long the host's CPU limit held the process back. Every few seconds it writes a `PERF` log line and sends the same numbers to the page (an RTVI server message). The Settings sheet shows them as **Server health**: healthy, strained or struggling. If it says struggling, the host is too small for the audio work; if it says healthy while the voice is still slow, the cause is elsewhere (network, speech or voice services).

## Failure handling

| Situation | What the user sees |
|---|---|
| Microphone permission denied | Message explaining how to allow it, then press Start again |
| No microphone | Message to plug one in |
| Server unreachable | "Couldn't reach the translation server" |
| Connection dropped mid-call | "The connection was lost" with a prompt to start again. Short drops (about 10 s) recovered by themselves in testing |
| Free-tier rate limit | Message that the free service hit its limit |
| Server full (3 callers) | "The free server is busy" (HTTP 503 from `gate.py`). Not yet tested against the real Pipecat client message, so the page also matches on "503" |
| 10-minute limit reached | "This session reached the 10-minute limit"; the transcript stays on screen |
| Call never connects | The server frees its place after 60 s |
| Voice service refuses a sentence | One automatic retry, then a short message |
| Speech-recognition or voice hiccup | Short message; the session keeps running |

## Security and privacy

- API keys exist only in environment variables. `.env` is git-ignored; the TURN token is used on the server only.
- A public server limits simultaneous sessions (`MAX_SESSIONS`, default 3) and session length (`MAX_SESSION_SECS`, default 600).
- The Docker image sets `LOG_TRANSCRIPTS=0`, so spoken text is not written to server logs; only the word count and how a sentence ended are logged.
- The runner allows any web origin (CORS `*`) for the API. The server's protection is the session cap, not the origin.
- The browser bundle of the Pipecat client contains Daily's SDK code, and during a local test the page tried to contact c.daily.co and dailywebrtc domains while loading. Our call path (SmallWebRTC) does not use Daily; the audio only goes to our server and the relay.
- Free-tier LLM providers may use submitted text to improve their products, so the app should not be used for private content.

## Known limitations

- Translation quality is that of a general LLM: idioms, rare names and code-mixed speech can be wrong.
- Short words and numbers are sometimes mis-recognised by speech recognition.
- Hindi and Telugu mark the speaker's gender in verbs. Without the "My voice is" option the model guesses.
- In a room, if a speaker plays the translation out loud the microphone can hear it and translate it back; headphones are needed.
- Headphones are needed; there is no acoustic echo handling beyond the browser's own.
- Only three languages. Adding one means adding it to `LANGUAGES` in `bot.py` and a voice in `edge_tts_service.py`.
- Public capacity is small by design (free tiers).
- The free voice service returns each sentence as an MP3 stream. We decode it while it downloads, so playback starts after about 0.1 s of speech is ready rather than after the whole sentence (set `TTS_STREAMING=0` to go back to the whole-sentence path). The first chunk of a sentence still has to wait for the voice service to begin, and the decoder adds about 70 ms of near-silence at the start.
- If Groq's daily quota is exhausted translation stops until the next day. Switching to Gemini (`LLM_PROVIDER=gemini`) needs a redeploy; there is no automatic failover.
