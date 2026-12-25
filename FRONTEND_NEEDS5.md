# Update FK: what the backend gives the page (voice copy, enrol once)

Same server address as `/voices` (CORS is the runner's: any origin, any method, any header).

## GET /voices  (now also `cloning`; `?all=1` adds `discovered`)
```
cloning: { enabled: bool, reason: "" | "switched_off" | "no_key" | "error",
           min_secs: 8, max_secs: 20,
           passage: { en, hi, te }          // the text the person reads aloud (about 12 s)
           consent: { en, hi, te }          // the agreement sentence, already filled with the hours
           ttl_hours: 24,
           price_note: string }              // English only; show if useful
```
`enabled:false` -> hide or grey the section and show a plain one-line reason (`no_key`/`switched_off`: "not available on this server"). `/voices` is now cached 60 s (was 300).

## POST /voice-clone/create?language=<en|hi|te>&consent=yes
Body: the recording as a **WAV file, mono, 16-bit PCM, 8000 to 48000 Hz, 8 to 20 seconds** (record in the browser, encode WAV yourself; 16 kHz is plenty and keeps it ~320 KB; max 3 MB). `Content-Type: audio/wav`. No multipart.
200: `{ voice_id: "svc-<uuid>", delete_token: "<secret>", language, expires_in_hours: 24 }`
Keep voice_id + delete_token + language + made-at in localStorage (the token is the only way to delete early; the copy is deleted by the server after `expires_in_hours` anyway: drop it from the page after that, and when a call refuses it).
Errors `{error: code}`: 400 `no_consent` (consent!=yes) | `bad_request` (unknown language) | `bad_audio` (not a mono 16-bit WAV) | `too_short` | `too_long` (both with `secs`) | `silent` | `too_big`; 429 `slow_down` (3 per hour) | `daily_limit`; 502 `vendor_failed` (`vendor_status` may say 400/401/402/403/422/429); 503 `off` | `no_key`.

## DELETE /voice-clone/<voice_id>   header `X-Delete-Token: <token>`
200 `{ok:true}` | 403 `bad_token` | 404 `unknown_voice` (already gone: forget it locally) | 502 `vendor_failed` (try again later).

## POST /voice-clone/preview   JSON `{voice_id, lang?}`
`lang` en|hi|te = the language the sample is spoken in (default: the language it was recorded in; use the OTHER language to show what the listener will hear). 200 `audio/mpeg`; made once, then free. Errors: 404 `unknown_voice`, 429 `slow_down` | `daily_limit` (shares the voice-preview daily cap), 502 `preview_failed`, 503 `off`/`no_key`.

## In a call (Standard engine only; Live voice has its own "same as the speaker")
* Start body: `clones: { "en": "svc-...", "hi": "svc-..." }` (language -> id). Unknown or off -> silently ignored, logged. One device: send a copy for each of the two languages that has one. Two devices: send this page's own copy.
* During the call: `set-voice` with `{engine:"standard", clone:{lang:"hi", voice_id:"svc-..."}}` (on) or `voice_id:null` (off). Answer `{ok, applies:"next_sentence", lang, clone}` or error `unknown_voice` | `cloning_off` | `wrong_engine`.
* Which copy speaks: the one of the language that was SPOKEN, reading the TARGET language. After 2 failures in a row, or 3000 characters, the normal voice speaks for the rest of the call.
* Developer report `pipeline` info has `cloning: {enabled, reason, languages, used, fallbacks, characters}`. Log lines: `VOICE: clone used` / `VOICE: clone fallback`.

## Wording the page must show (plain, one line each)
Before recording: the consent sentence. After: "Deleted after 24 hours. Delete now" (button -> DELETE). Never promise it sounds the same; Hindi and Telugu in a copy of an English speaker's voice is not proven.
