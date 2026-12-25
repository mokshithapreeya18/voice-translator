# What the frontend (update FK, "My voice") expects from the backend

- `GET /voices` gains `cloning: { enabled, min_secs, max_secs, ttl_hours, passage: {en,hi,te}, consent: {en,hi,te}, price_note?, reason? }`. No `cloning` key at all: the section is hidden. `enabled:false`: one line (`reason`, else "Voice copying is off.").
- `POST /voice-clone/create` `?language=<en|hi|te>&consent=yes`, raw WAV body (`Content-Type: audio/wav`, 16 kHz, mono, 16-bit) (as in the backend's FRONTEND_NEEDS5.md). 200: `{voice_id, delete_token, language, expires_in_hours}`. Errors (JSON `{error}`): 400 `bad_audio|too_short|too_long|silent|no_consent`, 429 `slow_down|daily_limit`, 502 vendor failed, 503 off or no key. Anything else is shown as "could not save".
- `DELETE /voice-clone/<voice_id>` with header `X-Delete-Token`. The page forgets its copy whatever the answer is.
- `POST /voice-clone/preview` JSON `{voice_id}`: short audio (`audio/wav` or anything a browser plays). Errors as above.
- Connect body: `clones: {"<speaker language>": "svc-..."}` only for voices switched on. Mid-call: RTVI `set-voice` with `{engine:"standard", clone:{lang, voice_id|null}}`; the answer may carry `applies` like the existing voice choice.
- CORS must allow `POST`, `DELETE` and the `X-Delete-Token` header from the Vercel origin; the CSP `connect-src` already allows https.
- The page sends `X-Delete-Token` only to this server. Voice ids are not secret; the delete token is kept in the browser's localStorage only.
- Native-speaker check needed for the Hindi/Telugu `passage` and `consent` texts.
