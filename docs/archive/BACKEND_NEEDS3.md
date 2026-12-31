# What the new one-device screen needs from the server (update FI)

The page no longer taps, flips or "passes" turns on one device. What it now does, so the server can match:

1. **Start body:** `mode: "pair"` for one device, with both engines (Standard and Live voice). `source` = the first language, `target` = the second, as chosen. (Two devices still send `mode: "room"`. The page never sends `"solo"` any more.)
2. **`set-languages`** (sent at the start and on every change of language, speed or names) always carries `source`, `target` exactly as chosen, `patience` 0 to 2 (never 3: "I tap Stop myself" is gone), and **`auto: true`**. The page never swaps source and target by itself, so the server must pick the direction per sentence from the language it hears. If the server reads `auto` (bot.py: `auto = seat.can_detect and bool(data.get("auto", False))`), `seat.can_detect` must be true for one device in both engines.
3. **`end-turn`** is only sent when the person mutes in the middle of a sentence (so that sentence is still translated). It is no longer sent for "I am done".
4. **`mic-state`** `{on: true|false}` is sent whenever the microphone is muted or opened (as before). A muted page sends no audio.
5. **New message to send:** `{"type": "dropped", "reason": "not_in_pair", "text": "<what was heard, optional>"}` when a sentence is in neither chosen language. The page shows "Didn't catch that. Please speak {A} or {B}." and does not wait for a translation. (If this is not sent, nothing breaks; the sentence just gets no note.)
6. **Existing `speaker` message** `{"type": "speaker", "lang": "<code>"}`: the page now only uses it to light up the picker of the language that was just heard. Send it per sentence (it may name either of the two languages). It no longer changes anything about the direction on the page.
7. **Existing `voice` messages** `{"type": "voice", "state": "started"|"stopped"}` drive the "Hearing you" state for Live voice. Standard uses the RTVI user-started/stopped events as before.
8. **No page-side idle limit shorter than the server's:** the page mutes itself after 4 minutes with nobody speaking (server idle limit is 5 minutes). A muted page still counts as a connected page; if the server ends the call for idle while muted, the existing `call_end` path shows the usual message.

Nothing else is needed. No new alert key had to be added on the server side other than `not_in_pair` above.
