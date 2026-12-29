# US build audit (update JB, 29 Dec 2026)

Every part of a call, where it runs in the US build, and the version in use against what the vendor's own page listed that day. "Checked" means I read the vendor page or the package index; nothing here was run against a real US server.

## Location
| Part | Where it runs in the US build | Note |
|---|---|---|
| Pipecat (the call pipeline: audio in, turn logic, translation, audio out) | the US server | one process per call; set by `ZONE=us` on that server |
| Listening (speech to text) | Deepgram, US endpoint `api.us.deepgram.com` | every language Deepgram has, including Hindi, Telugu, Tamil, Malayalam, Punjabi, Odia (Nova-3 lists all of them) |
| Listening backup | Sarvam (India) | only when Deepgram is refused or lacks the language |
| "More languages" listening | Whisper on Groq | Groq is a US company; I cannot pin its region |
| Translating | Gemini first (Google), Sarvam (India) on any error | set by `TRANSLATE_FIRST=gemini` in the US env file |
| Speaking (text to speech) | Deepgram US endpoint: Aura-2 (English, Spanish, French, German, Dutch, Italian, Japanese), Flux TTS (Hindi, Telugu, Tamil, Kannada, Marathi, Gujarati, Bengali, Urdu and the rest) | Sarvam (India) speaks Malayalam, Punjabi, Odia, because Deepgram has no voice for them |
| Live voice | Google Gemini Live | Google does not let this key pick a region |
| Free audio relay (TURN) | Hugging Face token service on Cloudflare's network | nearest Cloudflare point to the caller |
| Page | Vercel | served from the nearest Vercel point |
| Backup voices | Piper on the US server itself; Edge voices from Microsoft | |

Not in the US, on purpose: Malayalam, Punjabi and Odia voices (Sarvam, India); the translation fallback (Sarvam, India).

## Versions (checked 29 Dec 2026)
| Part | In the app | Latest found | Verdict |
|---|---|---|---|
| Pipecat | 1.19.0 | 1.19.0 (PyPI) | latest |
| google-genai | 3.12.0 | 3.12.0 (PyPI) | latest |
| python-dotenv | 1.2.5 | 1.2.5 | updated from 1.2.4 |
| edge-tts | 7.4.3 | 7.4.3 | updated from 7.4.2 |
| miniaudio, google-api-core | 1.73, 2.46.2 | same | latest |
| loguru | 0.7.3 | 0.8.0 | **kept**: Pipecat 1.19.0 requires `loguru~=0.7.3`, so 0.8.0 would break the install |
| Deepgram listening | Nova-3 | Flux STT v1.5 is newer | **kept Nova-3**, see below |
| Deepgram speaking | Aura-2 + Flux TTS | Flux TTS ("recommended for new builds") | Flux TTS where Aura-2 has no voice; **English and the six other Aura languages stay on Aura-2**, see below |
| Sarvam | saaras:v4, bulbul:v4-flash, sarvam-105b | same, all listed "Current" | latest |
| Groq | whisper-large-v3, gpt-oss-120b | same, both listed production | latest |
| Gemini translation | gemini-3.8-flash | Gemini 4 family (Carbon, Neon, Helium) | **kept**, see below |
| Gemini live voice | gemini-4-live-translate | same | latest |

### Why three "newer" things were not switched
1. **Flux STT instead of Nova-3.** Deepgram's own page: Flux is the newest streaming model, built around its own end-of-turn detection; Nova-3 is "our highest-performing general-purpose ASR" for multilingual audio. Flux multilingual has Hindi, Telugu, Tamil, Kannada, Marathi, Gujarati, Bengali but **not** Malayalam, Punjabi or Odia, and this app decides turns itself. Changing the listener is a change to the turn logic I cannot test without real audio, so it stays an experiment for later.
2. **Flux TTS for English.** Deepgram recommends it for new builds, but its English voice list is not in the app's catalogue, and Aura-2 English (with its accents) is what has been tuned and listened to. Not switched blind.
3. **Gemini 4 text models.** Google's page lists them as the newest; only 3.8, 3.6 and 3 are verified as free of charge in this app's notes. A newer model could silently start costing money, so it stays on 3.8 until its pricing is checked.

## Things that changed under us (found while checking)
- **Groq's free limits are now small.** Its rate-limit page (read 29 Dec 2026) lists whisper-large-v3 at 10 requests per minute, 100 per day and 1,800 audio-seconds per hour, and gpt-oss-120b at 10 per minute and 100 per day. A few testers talking for ten minutes can use the day's 100 Whisper requests. This matters for "More languages" and for the Groq backup. Check your own numbers at console.groq.com/settings/limits. This is a limit of the plan, not a bug; paying is your decision.
- Deepgram changelog 2 Dec 2026: improved Nova-3 for Dutch, French, German (Switzerland), Hebrew, Italian, Polish, Russian, Turkish, Zulu. No code change needed (the model name stays `nova-3`).
