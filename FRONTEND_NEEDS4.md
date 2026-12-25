# What the page needs for update FJ (voice choice and preview)

Everything below is on the server. The page only has to call it. All routes answer GET and HEAD, JSON errors look like `{"error": "<code>"}`, CORS is the same as for the other routes. No key is ever in an answer.

## 1. The lists: `GET {BOT_URL}/voices`  (cache for 5 minutes)
```json
{
  "standard": {
    "en": [ {"id": "aparna_en_companion", "name": "Aparna", "style": "companion", "gender": "female", "default": true, "sample": "Hello! ..."}, ... ],
    "hi": [ ... ],
    "te": [ ... ]
  },
  "live": [ {"id": "copy", "name": "Same as the speaker", "style": "copies each speaker's own voice", "default": true},
            {"id": "Kore", "name": "Kore", "style": "Firm", "default": false}, ... ],
  "preview": {"standard": true, "live": true},
  "note": "..."
}
```
- `gender` is `"female"`, `"male"` or `""` (not stated by the vendor: show nothing, do not guess).
- Exactly one `default: true` per list. The default for `live` can be a preset name when the server owner set one.
- `preview.<engine>` false = hide the play buttons for that engine (the server has no key or previews are off).
- Standard: one voice per language that is LISTENED to (the voice speaks the target language). Offer the pair's two languages only.
- `style` may be a longer phrase (`narration (reads like a story)`): show it as given.

## 2. A sample: `GET {BOT_URL}/voice-preview?engine=standard|live&lang=en|hi|te&voice=<id>`
- 200: audio. `content-type` is `audio/mpeg` (Standard) or `audio/wav` (Live). Play it with `new Audio(url)`; the browser also caches it for a day (`cache-control: public, max-age=86400`).
- `lang` is the language of the sample sentence (for Live voice use the language the person translates into).
- Errors (JSON, `cache-control: no-store`):
  | status | `error` | meaning | what to show |
  |---|---|---|---|
  | 400 | `unknown_voice` / `bad_request` | not on the list (or `copy`, which has no sample) | nothing / refresh the list |
  | 429 | `slow_down` | more than 10 previews a minute from this address | "Wait a moment" |
  | 429 | `daily_limit` | the server's daily allowance for NEW samples is used (already-heard voices still play) | "Samples are used up for today" |
  | 502 | `voice_refused` | the service refused this voice; the server has removed it from `/voices` | drop that row, reload the list |
  | 502 | `preview_failed` | the service did not answer | "Could not play, try again" |
  | 503 | `preview_off` / `preview_unavailable` | previews are switched off or the account refused | hide the play buttons |
- The first play of a voice takes 1 to 3 seconds (it is being made); show a small spinner on that button. Later plays are instant.
- Do not call it in a loop or on page load: only when the person presses a play button. One play at a time (stop the previous sample).

## 3. Choosing before the call: extra fields in the connect body (next to `source`, `target`, `mode`, `engine`, ...)
- Standard: `"voices": {"en": "aparna_en_companion", "hi": "aarti_hi_customer", "te": "kavitha_te_conversation"}`. Send only the languages the person chose; anything not on the list is ignored by the server (the default speaks). Never send a made-up name.
- Live voice: `"live_voice": "Puck"` or `"live_voice": "copy"` (or leave it out for the server default).
- Keep the choice in the browser (e.g. localStorage `voiceChoice`) and send it every time.

## 4. Choosing during the call: client message `set-voice`
```json
{ "type": "set-voice", "data": {"engine": "standard", "lang": "hi", "voice": "aarti_hi_customer"} }
{ "type": "set-voice", "data": {"engine": "live", "voice": "Puck"} }
```
- Answer (RTVI server response): `{"ok": true, "applies": "next_sentence", "lang": "hi", "voice": "..."}` for Standard; `{"ok": true, "applies": "next_connection", "voice": "..."}` for Live voice.
  Wording for the page: Standard "from the next sentence"; Live voice "from the next sentence after a short pause" (Google cannot change a voice inside a running connection).
- Error response (`send_error_response`) texts: `wrong_engine` (the call is the other engine), `unknown_voice` (not on the list for that language).
- Not needed to send `set-voice` when the person changes the voice before the call starts: use the connect body.

## 5. Developer report
`pipeline.voices`: Standard `{"standard": {"en": id, "hi": id, "te": id}, "chosen": ["hi"]}`; Live `{"live": "Puck" | "copy" | "<server default>", "chosen": true|false}`. `chosen` lists what the person picked; the rest are defaults. Print it in the Developer report under the voice line.

## 6. Other
- A voice the vendor refuses is replaced by the default silently on the server (and removed from `/voices`); the page does not get an event for it. If the page wants to show it, it can reload `/voices` after a call and see the row missing.
- Hindi and Telugu sample sentences need a native speaker's check.
