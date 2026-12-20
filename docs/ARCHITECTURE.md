# Architecture

## The idea: two seats

Every browser that connects gets one **seat** and one full pipeline. A seat's pipeline turns that person's speech into
translated speech and hands it to the **other** seat's speaker. Two browsers in the same room are the two people of a
conversation. A seat that is not in a room is a one-device conversation: the voice comes back to the same speaker.
Audio never leaves the server between the two pipelines; it moves from one to the other inside the same process.

```mermaid
flowchart LR
  subgraph A["Person A (browser)"]
    AM[Microphone] --> AC[Pipecat client]
    AC --> AS[Speaker]
  end
  subgraph B["Person B (browser)"]
    BM[Microphone] --> BC[Pipecat client]
    BC --> BS[Speaker]
  end
  subgraph Server["Server: one pipeline per seat"]
    direction LR
    AC -- audio --> A1[STT] --> A2[Translate to B's language] --> A3[Voice] --> AH{{Handoff}}
    AH -- "translated voice" --> BI[B's injector] --> BC
    BC -- audio --> B1[STT] --> B2[Translate to A's language] --> B3[Voice] --> BH{{Handoff}}
    BH -- "translated voice" --> AI[A's injector] --> AC
  end
```

## One pipeline (per seat)

`transport.input → HalfDuplex → STT (Deepgram Nova-3 streaming by default; Whisper on Groq or Soniox by setting) → Narrator(original) → user aggregator (Silero VAD, 0.7 s pause ends the turn) → Gate → LatestOnly → Groq LLM → Narrator(translation) → voice → Handoff → injector → transport.output`

| Piece | Job |
|---|---|
| HalfDuplex | Replaces the microphone audio with silence while a translated voice plays on this person's speaker (and for 0.35 s after), unless they use headphones. Without it the microphone hears the translation and translates it again |
| Narrator | Tells both pages what was said and what it was translated into. The pages show only what the server sends, so both people see the same transcript |
| Gate | Decides which language each sentence is translated into (one device with detection: the other one than was spoken; two devices: the other person's), sets the voice to that language, and skips a translation nobody could hear to save the free quota |
| LatestOnly | A translation needs no chat history. Each request starts with "Translate into <language>:" and carries only the newest words, plus earlier words whose translation never started playing. Because the language is stated in every request, nothing has to be reconfigured when the direction changes |
| Handoff | Sends the translated voice to the other seat's injector (or back to the speaker on one device), and measures the delay |
| Injector | Sits before a seat's speaker and lets the other seat's pipeline put audio in front of it |

## Which direction?

On one device with detection, speech recognition tags each sentence with the language that was spoken. Language 1 spoken →
translate into language 2; language 2 or any other language spoken → translate into language 1. If language 2 is "Detect", it is
learned from the first sentence in a different supported language. With two devices the direction is fixed by who is speaking.
With Deepgram detection is switched off and the direction is chosen by hand. The language of a sentence comes from the speech service when it reports one (Soniox), and otherwise from the letters of the text: Devanagari is Hindi, Telugu script is Telugu, Latin is English.

## Switching languages without a restart

The page sends the RTVI client request `set-languages`: `{source, target}` on one device, `{source, room}` with two devices.
The server queues three settings updates (speech recognition language, translation prompt, voice language, also for the backup
voice). Nothing reconnects. When one person changes language, the other seat's pipeline is re-pointed too, because its target is
the first person's language.

## Interruptions

- With the headphones option, a person who starts speaking interrupts the translation they are *hearing*: the rest of that sentence is dropped, and the next sentence plays normally. Without it the microphone is closed while a translation plays on that person's speaker.
- A speaker who pauses and carries on cuts off their own translation if it is still playing. Its words were not heard, so `LatestOnly` translates them again together with the new words.

## Voice fallback

Cartesia and Edge TTS sit in a Pipecat `ServiceSwitcher` with the failover strategy. When one spoken sentence produces no audio
(no key, wrong key, credits used up, network problem), the backup takes over for the rest of the session. That sentence is lost.
Covered by an offline test.

## Delay measurement

`Handoff` records the moment the speaker stops talking and the moment the first translated sound leaves the server, and sends
the difference to both pages and to the log. It excludes network time to the listener. It is measured on the server because the
listener's browser cannot know when the speaker stopped.

## Protecting the free quotas

`MAX_SESSIONS` (3), `MAX_SESSION_SECS` (600) and a 60-second connect timeout stop a visitor from using up the free quotas.
`gate.py` answers a visitor beyond the limit at once with "server busy"; a third person in a room is refused with a clear message.

## Technology choices and why

| Part | Choice | Why |
|---|---|---|
| Backend framework | Pipecat (Python) | Required by the assignment. Gives streaming audio, voice activity detection, interruption handling and service switching |
| Audio transport | WebRTC (Pipecat SmallWebRTC) | Low-delay audio both ways, echo cancellation in the browser. A TURN relay (free, from Hugging Face) lets audio cross different networks |
| Speech to text | Deepgram Nova-3 (default), Whisper on Groq or Soniox by setting | The assignment asks for streaming recognition, and Deepgram streams words while the person is still speaking, which keeps the delay low; it has a free credit and no card is needed. Its weakness is that one language is listened to at a time, so the direction comes from the selectors. Whisper on Groq is free and detects the language itself, which allows "detect who is speaking", but it sends each sentence after a pause (not streaming) and is slower. Soniox streams and handles all languages at once, but runs on free credits and failed to connect with our key, so it is untested here |
| Translation | Groq, `gpt-oss-120b` | Fast; free without a card. Limit: about 100 requests a day |
| Voice | Cartesia Sonic, Edge TTS as backup | Cartesia is the voice the assignment suggests, streams audio and covers Hindi and Telugu; free plan without a card (20,000 characters a month). Edge TTS needs no key, so the app still speaks when Cartesia is unavailable |
| Backend hosting | Render free Web Service (Docker) | Needs no card. It sleeps after 15 minutes idle, so a free UptimeRobot monitor pings it every 5 minutes. Modal was dropped because without a card it gives only $1 of credit |
| Frontend hosting | Vercel (Vite and React) | Free, builds from GitHub. Netlify was dropped after its free credits ran out. The page holds no secrets, only the backend address |

A separate frontend and backend is allowed by the assignment and is the simplest hosting that is free. Serving the page from the
backend would give a single URL, at the cost of a longer, riskier build, so it was not done.

## Known limitations

- Delay is at least the 0.7 s pause plus recognition, translation and voice time. About 1 s is not reachable on a free setup.
- Echo is handled by closing the microphone while the voice plays, so people take turns instead of talking over the translation.
- Free tiers: Groq about 100 requests a day, Cartesia 20,000 characters a month, a small free server that sleeps when idle.
- A conversation has exactly two people. A third person is refused.
- Two phones side by side: each microphone can hear the other phone's speaker. Use headphones or sit apart.
- The page and its messages are in English; language names are shown in their own script.
