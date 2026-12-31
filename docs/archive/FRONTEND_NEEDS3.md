# What the page needs for update FI (one device, automatic direction)

Written by the backend fork. Everything here is already on the server; the page only has to use it.

## Starting and controlling the call
- Start the call with body `mode: "pair"` (and `source` / `target` = the two chosen languages, `engine`: "standard" or "direct"). Standard needs `DEEPGRAM_API_KEY` on the server for this mode
  (without it, or with `AUTO_STT=sarvam`, the server falls back as described in docs/SCENARIOS.md "Update FI"). The page does NOT need to send `auto: true`: the server turns automatic direction on for this mode by itself.
- No card taps and no per-direction microphone are needed. Messages the page may still send: `set-languages` (swap, or a new pair, live; `target` is a language code, never `"auto"`),
  `mic-state` `{on: bool}` (mute), `resend`, `bye`, and optionally `force-language` `{lang: "en"|"hi"|...}` (one of the two chosen languages: the NEXT sentence is taken as that language, once).
- A new pair (not just a swap) makes Deepgram reconnect once. The server sends the existing `{"type":"switching","lang":...}` first and `{"type":"lang_ready"}` when the microphone is open again:
  show the same short "switching" state as before. A swap of the same two languages sends neither.

## Messages from the server (existing ones, unchanged shape)
- `room` state: `auto: true`, `auto_available: true`, `heard: "<code of the language of the latest sentence>"`, `hears: "<the other language>"`, `problem: null | "same" | "unknown" | "other_language"`.
  (`other_language` is only a state field; the visible notice is the `dropped` message below.)
- `speaker` `{lang}`: the language that was just heard (the old "card lights up" message; with one microphone it can simply show which language was heard).
- `original` `{lang, text}` and `translation` `{lang, text}`: `lang` is already the language of THAT bubble. Use `original.lang` and `translation.lang` exactly as sent.
- `pipeline` (Developer report): new field `auto_direction: true` for a Standard one-device call in this mode; the listening component is named "Deepgram Nova-3 multilingual (streaming, hears both languages)".

## NEW notice: speech in a language that is not one of the two chosen
```
{ "type": "dropped", "reason": "no_translation", "why": "other_language",
  "lang": "ta",              // the language the server thinks it was (may be "")
  "pair": ["en", "hi"],      // the two languages that are chosen right now
  "text": "<the words that were heard, up to 300 characters>" }
```
- Nothing was translated and no `original` bubble exists for these words. At most one such message every 20 s; short noises send nothing.
- Today the page already shows ANY `dropped` + `no_translation` as the "not translated" chip (kind `notranslation`), so an old page still shows something. To show the right words, branch on `why === "other_language"`:
  - en: "That language isn't one of your two. Not translated."
  - hi: "यह भाषा आपकी दोनों भाषाओं में नहीं है। अनुवाद नहीं हुआ।"
  - te: "ఈ భాష మీ రెండు భాషల్లో లేదు. అనువదించలేదు."
  (Hindi and Telugu need a native-speaker check, like all the other Hindi/Telugu strings.)
  Show the heard `text` under it so nothing is lost; the page may also mention `pair` ("English and Hindi").
- It is a "true case" notice: the page should not beep for it.

## Live voice (engine "direct")
Nothing changes: it was already automatic (both languages are heard at once). `mic-state` mute works as before.
