# What was compared, and what is still unproven

Honest rule: **vendor claims are labelled as claims; only numbers we measured on our own server are called measured.** No winner is declared without a measurement or a native-speaker check.

## Measured by us (one real run, 23 Dec 2026, two devices, 9 sentences)
Deepgram first result ~0.43 s, Groq translation ~0.49 s, Cartesia first sound ~0.09 s. The slow part was our own waiting (3.00 s for the non-English speaker), not any vendor. See PERFORMANCE.md.

## Components

| Part | Used now | Compared against | Why used / open question |
|---|---|---|---|
| Speech to text (English, Hindi) | Deepgram Nova-3 streaming | Deepgram Flux (built-in end-of-turn, claim ~260 ms English, multilingual model claims Hindi, no Telugu); Sarvam Saaras (22 Indian languages, claims under 250 ms); Whisper on Groq | Nova-3 measured fast (0.43 s) but has no end-of-turn detection, so we wait ourselves. Flux and Sarvam are the next experiments |
| Speech to text (Telugu) | Whisper large v3 turbo on Groq | Sarvam Saaras (supports Telugu); Nova-3 does not support Telugu | Only choices that cover Telugu; Sarvam untested by us |
| End of sentence | Pause timers + punctuation + connector words | Pipecat Smart Turn v3.2 (audio model, 23 languages incl. Hindi, no Telugu, small CPU model already inside Pipecat); LiveKit turn detector (Hindi text model, no Telugu) | Smart Turn can be tried next; accuracy for Hindi is reported lower than English (third-party ~93%) |
| Translation | Groq gpt-oss-120b (low reasoning) | gpt-oss-20b, Llama 3.3 70B, Cerebras, Gemini Flash / Flash-Lite, Sarvam | Run `scripts/benchmark_translation.py` on the server for real numbers; vendor and aggregator speed figures conflict |
| Voice | Cartesia, then Sarvam, then Edge | Sarvam Bulbul v3 (Indian languages), ElevenLabs Flash | Cartesia measured 0.06-0.09 s to first sound; free credits nearly used, so fallback matters |
| Whole pipeline | Cascading (STT, translate, voice) | Speech-to-speech (Gemini live translate) | Both offered; room creator chooses; panel shows both |

## What I could NOT do from here
- Call any of these services (the workspace cannot reach them). Everything under "compared against" is from documentation, papers and vendor pages, not from our tests.
- Judge Hindi/Telugu translation quality. A native speaker must read the benchmark's sample answers.

## How to fill the gaps
1. Run `scripts/benchmark_translation.py` on the server, paste the table here.
2. Make 5 real sentences per language in each engine, press Copy report, paste it into PERFORMANCE.md.
3. Only then write "X is best because (measured number)".

## Internal parts (researched 23 Dec 2026; sources are web pages, nothing here was run by us unless it says so)

| Part | Used now | Found | Verdict |
|---|---|---|---|
| Voice activity detector (VAD) | Silero, stop_secs 0.2 | Pipecat docs: Silero handles 30 ms chunks in under 1 ms on one CPU thread; default stop_secs is 0.2 and Pipecat's own STT latency numbers assume 0.2. TEN VAD (Agora) claims Silero lags several hundred ms on speech-to-silence changes (vendor claim, their own test set). Silero's maintainers report better noise accuracy than TEN VAD and WebRTC VAD (maintainer-reported, not reproduced); WebRTC VAD scored 0 on noise-only clips. Sarvam's Pipecat guide says not to add Silero when using Sarvam's own streaming recogniser | Keep Silero at the default. TEN VAD is an untested option. Not measured by us |
| Connection (transport) | WebRTC (SmallWebRTC) | Pipecat docs: WebSocket is for server-to-server or telephony, not browser-to-server voice. One developer's A/B (PSTN path) found WebSocket ~1,920 ms vs WebRTC ~2,060 ms median: transport under 5% of total delay | Keep WebRTC. Switching would not fix our delays |
| Server location | Oracle (your ping: 43 ms, measured) | Several India-voice blogs say a US round trip costs 200-280 ms from India vs 30-60 ms to Mumbai; Singapore 90-150 ms (vendor blogs). Deepgram has a Mumbai deployment only through LiveKit Inference. Groq, Cartesia and Gemini are called from our server over the internet | Your phone-to-server hop is fine. The unknown is server-to-Groq/Deepgram/Cartesia time: measure it from the server (see below) |
| Audio format | Browser Opus, 16 kHz to the recogniser | Opus uses 20 ms frames (~26.5 ms codec delay); a speech-recognition vendor recommends 16 kHz for Opus | Already standard. About 0.03 s. Not worth changing |
| End of turn | see above | Pipecat's own docs say Smart Turn or speech-timeout are the supported ways | See turn-detection row above |

Still NOT researched or tested: Krisp VAD/noise filter (Pipecat lists it; may need a licence), echo cancellation differences between phones, Safari audio behaviour, and our own Dispatcher/Floor/Handoff logic against other turn-taking designs.

To measure server-to-vendor time (run on the server, nothing secret in it):
`for h in api.groq.com api.deepgram.com api.cartesia.ai api.sarvam.ai; do echo $h; curl -s -o /dev/null -w "%{time_connect}s connect\n" https://$h; done`

## The Sarvam experiment (update BJ)
One setting file change moves the call to this setup, and one line moves it back:
- Translation: Sarvam chat model (`TRANSLATE_PROVIDER=sarvam`, default model sarvam-105b with reasoning off) instead of Groq gpt-oss-120b.
- Telugu listening: Sarvam Saaras realtime. English and Hindi: Deepgram (Pipecat's table: Deepgram 0.35 s worst case, Sarvam older streaming 1.17 s; both English, measured by Pipecat).
- Voice: Sarvam Bulbul, then the free Edge voice (`TTS_ORDER=sarvam,edge`). Cartesia was dropped because its free allowance ran out within a few days of testing.
- Costs (Sarvam list prices, estimates for a 10-minute call): translation about Rs 5, voice about Rs 5-7, Telugu listening up to Rs 5.
- NOT yet measured on our server: Sarvam translation speed and quality, Sarvam Telugu listening speed. Run `scripts/benchmark_translation.py` and press Copy report after real calls.
- Known limits: translation backup is automatic (Sarvam, then Groq, if a Groq key is on the server; `TRANSLATE_BACKUP_PROVIDER=off` turns it off), but there is no automatic backup for listening (speech recognition); a two-device speaker who switches between Telugu and another language mid-call is asked to start again (the listener differs).

## Voice (text to speech): what was compared for a free, fast Telugu/Hindi/English voice (Dec 2026)

All of this is from vendor pages and blogs read on the web. Nothing here was measured by us except what is stated in PERFORMANCE.md.

| Voice | Telugu | Free allowance (as the vendor says) | Card at signup | Speed (vendor claim) | Verdict |
|---|---|---|---|---|---|
| Speechify Simba 3.5 | Yes, in its 48-language list | 500K characters a month (one page says 50,000: conflicting) | "No card" on its pages | 106 ms median (its own blog) | Added as an option. Pipecat has a built-in service. |
| Sarvam Bulbul | Yes, Indian-made | Free credits (docs say Rs 100, pricing page says Rs 1,000) | "No card" on its developer page | Under 250 ms (vendor); one LinkedIn test 275-449 ms; one Reddit user said over 1 s | Kept as the main Indian-language voice. |
| Murf Falcon 2.1 | Yes (13 Telugu voices) | 100,000 characters, no time limit | Not confirmed | 130 ms (vendor) | Not added: Pipecat 1.19 has no Murf service, so it needs custom code. |
| Smallest AI Lightning v3.1 | Yes | $10 credit | Its billing page mentions a card on file | About 200 ms (vendor) | Skipped: card. |
| Edge TTS | Yes | Free, no key | None | Unknown | Last-resort fallback only: unofficial Microsoft endpoint, with several breakage reports in 2026. |
| Cartesia | Hindi yes, Telugu limited | Credits ran out for us in 2-3 days | Not needed | About 0.09 s (measured by us) | Fast but not free enough. |
| Kokoro, Chatterbox, IndicF5, Indic Parler | Mostly no Telugu, or too heavy for a 2-core server | Free | None | n/a | Rejected. |
| Fish Audio, Pika | Telugu not confirmed; Pika is not for live use | Free tiers | n/a | n/a | Rejected. |

How to choose on your own server: set `TTS_ORDER`, make the same Telugu sentence with each voice, listen, and read the "voice" time in the Latency inspector. Quality for Telugu needs a native ear. One benchmark blog (caller.digital) says Sarvam sounds the most natural for Telugu and that ElevenLabs and Google sound like a foreign speaker, but that is a single unverified source.


## Translation backup: what was researched (23 Dec 2026)
The question: if the main translation model stops (rate limit, or the free credit is used up), what takes over?

- **A second Sarvam model does not help with credit.** Sarvam says its credits are universal across all APIs and that when they run out requests fail with HTTP 402 (`insufficient_quota_error`), which is separate from a 429 rate limit. So every Sarvam model fails together. A second Sarvam model only helps against a rate limit: `sarvam-105b` is limited to 40 requests a minute on the starter plan, other chat models to 60. It is off by default (`SARVAM_BACKUP_MODEL`).
- **The backup is a different company.** With `GROQ_API_KEY` set, Groq (`gpt-oss-120b`) sits next to Sarvam in a Pipecat `ServiceSwitcher`. When Sarvam reports a limit or no credit, the failed sentence is sent again to Groq. For 6 hours after a switch, new calls start on Groq. Groq was already integrated and has a free plan without a card. Its limits are small (our earlier reading: 100 requests a day for this model), so it is a safety net, not a main model.
- **Other free options checked:** Cerebras ended its no-card free tier on 21 July 2026 (a $5 credit now needs a payment method), so it is out under the no-card rule. Google's Gemini API free tier needs no card and lists newer Flash models, but its free quotas were cut more than once and model names change (one source says the 2.5 models shut down on 16 Oct 2026), so it is a candidate to benchmark, not wired in.
- **Quality evidence:** no benchmark found that compares `sarvam-105b`, `gpt-oss-120b` and the Gemini models on English-Telugu and English-Hindi translation. Public Indic benchmarks found are for other tasks (text-to-SQL, safety, general translation of other models). Sarvam's own docs recommend `sarvam-105b`, or `sarvam-105b-conversations` for voice agents, for Indian languages (vendor guidance). So which is best for us is unmeasured: run `scripts/benchmark_translation.py` on the server (it now includes `sarvam-105b-conversations`) and have a native speaker read the sample answers.


## Where every component runs, seen from India (checked 23 Dec 2026)

The server is in Oracle India South (Hyderabad). Each sentence travels browser to server (India), then out to each service and back. A far service adds its round trip to every sentence. What the vendors' own documentation says (vendor statements, not measured by us):

| Component | Where it runs | Source of the statement |
|---|---|---|
| Our server (WebRTC, pipeline) | Oracle India South (Hyderabad) | our deployment |
| Web page | Vercel (static files, served from the nearest edge; not checked in detail) | not researched |
| Listening, English and Hindi: Deepgram Nova-3 | India endpoint api.in.deepgram.com exists (same keys and prices; Whisper not available there). The app uses it by default from update BP; the global endpoint runs in the United States | Deepgram docs, Regional endpoints |
| Listening, Telugu: Sarvam Saaras | Sarvam says its production runs on Azure Central India and its model inference on GPUs in India | Sarvam Trust Center |
| Translation: Sarvam sarvam-105b | same: India | Sarvam Trust Center |
| Translation backup: Groq | 13 data centres incl. an APAC region; an India location was not confirmed | press coverage, not Groq docs |
| Voice 2: Speechify | United States East for streaming (the way the app uses it); Europe for some non-streaming calls; no India or Asia region | Speechify docs, Regions |
| Voice 3: Piper | on our own server in Hyderabad, no network | our deployment |
| Voice 1 (default from update BQ): Sarvam Bulbul | India (same statement as above) | Sarvam Trust Center |

First measured on the real server (one device, 4 sentences): voice first sound 0.88 s average with Speechify, whose own documentation quotes 74 to 75 ms from US East. The difference is the likely cost of crossing from India to the US; not proven.
Test from the server: `for h in api.deepgram.com api.in.deepgram.com api.sarvam.ai api.speechify.ai api.groq.com; do printf "%s  " $h; curl -s -o /dev/null -m 10 -w "tcp %{time_connect}s  tls %{time_appconnect}s\n" https://$h/; done`


## Is Sarvam the best for translation? (researched 23 Dec 2026)

Honest answer: not known. No independent benchmark was found that compares sarvam-105b with other models on English, Hindi and Telugu translation. What exists is vendor material (Sarvam's own "Indic vibe check" for the older Sarvam-M, which ranked it first for Telugu) and social-media posts, neither of which is proof.
Facts that were found:
- Sarvam has a dedicated translation service, POST /translate (built with AI4Bharat). Models: mayura:v1 (11 languages plus English; formal, classic-colloquial, modern-colloquial and code-mixed styles; optional speaker gender; up to 1000 characters) and sarvam-translate:v1 (22 languages, formal only, up to 2000 characters). It is not a chat model and does not stream, so using it would need a different step in the pipeline than the language-model step used now.
- Measured on the real server (4 sentences, update BN): sarvam-105b first translated words after 0.19 s on average (max 0.27 s). Earlier, Groq gpt-oss-120b was 0.49 s on the same server (a different test, nine sentences).
- scripts/benchmark_translation.py now also times Mayura (spoken and formal) and Sarvam-Translate, so the speed is measured on the server instead of guessed. Quality still needs a Hindi / Telugu speaker to read the answers side by side.


## Voice backup decision (23 Dec 2026)
Speechify removed from the default chain (US East only). Chain is Sarvam voice, then Piper. Independent listening test (Josh Talks, 44,000+ blind votes, 11 languages) compared Bulbul v3 with ElevenLabs and Cartesia only; Speechify and Piper were not in it, so their quality here rests on listening in this app.

## Speech-to-speech options checked (23 Dec 2026)
| Option | Hindi / Telugu | Free? | Verdict |
|---|---|---|---|
| Google Gemini Live Translate (`gemini-3.5-live-translate-preview` used now; `gemini-4-live-translate` can be tried) | both listed in Google's language table (70+ languages) | Free tier: free of charge, but Google may use the audio to improve its products; paid tier about USD 0.0053 / min in plus 0.0315 / min out | Keep. Only free option found |
| OpenAI `gpt-realtime-translate` | OpenAI quotes a customer (BolnaAI) testing Hindi, Tamil and Telugu; the list of its 13 output languages was not found | No free tier found: USD 0.034 per minute | Not free, not used |
| Azure Speech translation / Live Interpreter | Hindi and Telugu not confirmed for speech output | Paid (about USD 1 per audio hour in plus output) | Not free, not used |
Server location of Google's model for users in India was not found; the first-sound time must be measured with the Developer report. Google documents 60-minute sessions with a GoAway notice and a 120 s inactivity close; `direct.py` already handles both (idle connections are closed and reopened, and a GoAway replaces the connection before the next audio).
