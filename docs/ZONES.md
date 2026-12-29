# Zones and where each service runs (update GQ)

> **Update JA:** one code base serves both. The zone is a **server** setting (`ZONE=india` default, `ZONE=us`); a page cannot change it. The US deployment is described in `docs/US_DEPLOY.md`. The page-side region switch described below is not in the app any more.

**The rule.** India zone: Sarvam speaks and hears every language it has; Deepgram only what Sarvam has not. US zone: Deepgram speaks and hears every language it has; Sarvam only what Deepgram has not. English is the one language offered by both in either zone (English India = Sarvam, English US = Deepgram). Everything else (pipeline, turn handling, pause speeds, translation by Sarvam, one-way one device, history) is identical in both zones; only the hosts and the choice of voice service change.

**Deepgram's hosts.** India zone calls `api.in.deepgram.com` (Deepgram says storage and inference happen on Indian infrastructure in Hyderabad), US zone calls `api.us.deepgram.com`. Both endpoints serve speech-to-text, Aura-2 (`/v1/speak`) and Flux TTS (`/v2/speak`) (Deepgram's regional-endpoints reference, read 28 Dec 2026). The app never falls back to the global endpoint, because it makes no promise about where audio is processed.

**Start-up check.** On the first call after a server start, the server asks Deepgram, on the zone's own endpoint and with the key in `translator.env`, to say one short sentence in every language it should speak. A language Deepgram refuses (for example an Early Access language the key cannot use) is removed from the voice list and from the call, and Sarvam or the backup voice speaks instead. See the log lines starting with `DEEPGRAM CHECK`. Set `DEEPGRAM_CHECK=0` to turn it off.

**Switching zone.** The page has a region switch (India or US) on the main page; it applies from the next call and also decides which voices the Voice window lists. A server with no choice from the page uses `ZONE` in `~/translator.env` (`india` by default). The zone is kept per call, so one server can serve both. A server in the US is a separate matter: it only makes the audio trip shorter for people in the US.


The server reads `ZONE` from `~/translator.env` (`india` is the default, `us` is the other one). It is a server setting: one server is one zone.
To run both, run two servers (a second small server in the United States) and give each its own `ZONE` and its own page address.

| Part | India zone (default) | US zone |
|---|---|---|
| This app (Pipecat server) | Oracle Cloud, Hyderabad (your free VM) | needs a host in the United States (your Oracle free VM cannot move) |
| Listening (speech to text) | Sarvam Saaras for its 11 languages; Deepgram Nova-3 (India endpoint `api.in.deepgram.com`) for the others | Deepgram Nova-3 (US endpoint `api.us.deepgram.com`) for every language it can stream, Indian ones too; Sarvam only for Punjabi and Odia |
| Translating | Sarvam (India) | Sarvam (India) |
| Speaking (text to speech) | Sarvam for its 11 languages; Deepgram Aura-2 for English US, Spanish, Dutch, French, German, Italian, Japanese and Deepgram Flux for the other languages; English India = Sarvam, English US = Deepgram | Deepgram (Aura-2 or Flux) wherever it has the language, Indian languages included; Sarvam for Malayalam, Punjabi, Odia and as the backup |
| Live voice | Google Gemini (Google has no India region for it: it is global) | same |

Facts and limits, as checked on 28 Dec 2026:
* Deepgram's regional endpoints exist for India, US and EU; the global one `api.deepgram.com` makes no promise about where audio is processed. The app tries the zone's endpoint first and the global one second.
* Deepgram's Flux TTS (`/v2/speak`) is in Pipecat 1.19.0 (`DeepgramFluxTTSService`). The app uses it for every Deepgram language that Aura-2 does not speak (42 languages in all, including Hindi, Tamil, Telugu, Kannada, Marathi, Gujarati, Bengali and Urdu). Deepgram marks most of them Early Access: the voice list may change and your key may need access. If Deepgram refuses, the next voice in the chain (Sarvam for the Indian languages, the backup voices otherwise) speaks.
* Deepgram does not offer voice copying, so "My voice" is shown only for the 11 Sarvam languages.
* The Aura-2 endpoints in the India zone are assumed to work like the listening ones; if the India endpoint refuses, the global endpoint speaks instead.

## Is Deepgram working? Open this page (update GS)

`https://voice-interpreter.duckdns.org/deepgram-check?zone=india` (or `zone=us`). It listens to one second of silence with Nova-3 and asks Deepgram for one sentence in every language, with this server's own key, and prints a verdict (never the key). 200 = good, 401/403 = key refused, 402 = no credit, 429 = too many at once. The answer is kept 10 minutes.

Why a call may not use Deepgram even though it works: in the India zone Sarvam hears and speaks every language it has (English, Hindi, Telugu and the other Indian ones); Deepgram is used for the rest (French, Korean, ...) and for English when a US voice is chosen. Switch the page to US and Deepgram is used wherever it has the language. Live voice (Gemini) never uses Deepgram.

## Voices and backup (update GU)

- **India zone:** Sarvam hears and speaks every language it has; Deepgram (India endpoint) hears and speaks the rest.
- **US zone:** Deepgram (US endpoint, Nova-3 for listening, Aura-2 and Flux for speaking) takes every language it has; Sarvam only the Indian languages Deepgram does not cover (speaking: Malayalam, Punjabi, Odia; listening: Punjabi, Odia).
- **Backup for speaking:** exactly one, Edge TTS, which has a voice for every language of the app (checked against Microsoft's voice list on 28 Dec 2026; it is an unofficial free endpoint, so it is a backup, not the first choice). Piper is no longer used (it has three languages only).

## Standard for every language (update GW)

Before, only the 11 Sarvam languages could use the Standard engine; any other language forced Live voice (Gemini), so Deepgram was never reached for French, Korean and so on. Now Standard takes all 45 languages, and the zone rule above decides who listens and speaks.

**Translation.** Sarvam's own pages list 11 languages for its chat model (10 Indian + English; "11-language set: Bulbul v4 Flash, Mayura, Sarvam-105B") and 23 for Sarvam Translate (English + 22 Indian). So a pair where both languages are in the 11 is translated by Sarvam; any other pair is translated by Gemini 3.8 Flash (free tier, no card, 100+ languages), then Groq, with Sarvam only as the last try. This is the same in both zones. Gemini has no India region (global), so those sentences leave India.


## Backup voice: Piper where it has a human voice, Edge for the rest (update HB)

The first voice is the zone's own (Sarvam or Deepgram). The backup is **Piper**, which runs on the server itself (free, no key, no limit), for the 35
languages that have a clear human Piper voice. **Edge TTS** is the last voice for everything and the only backup for **pa or hr ms tl** (Piper has no voice at all) and for **ja** (Piper's Japanese voice needs an extra program that this server does not have; found by the live voice test)
and **ta bn mr gu kn** (Piper only has "google" voices there, one model blended from 9 to 45 volunteer speakers).

"Human" here means: one real speaker, medium quality or better. Left out: x_low and low voices, and multi-speaker sets (libritts, vctk, mls). The list is in
`piper_voices.py`, checked against Piper's official voice list (December 2026). The voices were chosen from the list and its quality tags; **nobody has listened to them
yet**. Piper's own sample page lets you hear any voice before you keep it; to change one, put `PIPER_VOICE_<LANG>=<voice name>` (for example `PIPER_VOICE_ES=es_MX-claude-high`)
in the server's env file and restart.

* A call uses Piper as backup only if it has a voice for **both** languages of the call; otherwise Edge is the backup for that call.
* Only the first language is loaded when the call starts; another one is loaded when first needed; at most 4 stay in memory (`PIPER_MAX_LOADED`).
* `PIPER_BACKUP=0` in the env file turns Piper off (Edge only again).
* Disk: about 2.2 GB for the voices. They are downloaded in their own build layer, so a normal update does not download them again. `PIPER_LANGS=te,hi,en` at build time keeps only those.
