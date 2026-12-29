# Interruptions: what happens, what the person sees, what is kept

Written for update DR (24 Dec 2026). Every case below was either reproduced in a real browser against the real local server (with the real
speech services unreachable, as they are from the build machine) or is covered by a unit test. **Not tested:** a real phone losing a real
mobile network, and the real Sarvam, Groq, Deepgram and Google services failing in the real world. Hindi and Telugu texts need a native-speaker check.

> The messages were shortened in update ES. The exact current wording, in English, Hindi and Telugu, is in `frontend/src/strings.js`; the quoted text below is the older, longer wording and the behaviour is unchanged.

## One rule

Nothing the person said is silently lost. After an interruption, one of three things happens, and the page says which:

1. **Translated again by itself:** the words had been recognised (they are on the screen) but the translation never arrived. When the connection is back they are sent again (`resend`) and translated as if just said. Only if the outage was shorter than 60 s; after that a voice starting by itself would be worse than asking.
2. **Say it again, with the words shown:** the person was still speaking (only part of it is known), or it is Live voice (sound, not words, was sent: there is nothing to send again). The page shows what it had, so the person knows where to start.
3. **Nothing to do:** the sentence had already been translated.

## The cases

| What happens | What the person sees | What is kept or done |
|---|---|---|
| Internet goes (browser says offline) | "No internet. Your chat stays on the screen and I will reconnect by myself…" (red, beep) | Chat stays. Nothing is tried until the network is back. |
| Internet comes back | Reconnecting note, then "Back online…" with the next step | Old connection closed (never waits more than 2.5 s for it), new one opened at once, the sentence handled by the rule above |
| One device: the microphone was open | "Back online. The microphone is open again: keep talking." | The same card's microphone is opened again |
| One device: a sentence was being translated | "Back online. The sentence you had said is being translated again." | The sentence is translated again and its voice plays; the microphone follows after the voice |
| Two devices: person was muted | Stays muted | The microphone is never opened behind their back |
| Two devices: the other person's connection drops | "{name}'s connection dropped…" and, on their pending line, "This will be translated when they are back" | The seat is kept 180 s (REJOIN_SECS). When they return, their sentence is translated again for you. |
| Two devices: I was away | "Back online. {n} lines were added from while you were away (text only: the voice was not replayed)." | The text is caught up from the server's journal (last 200 lines). The voice of what was missed is not replayed: that is a limit, not a bug. |
| Router lost internet but the phone still says wifi (the browser sees nothing) | After at most 12 s: "The connection stopped answering, so I am reconnecting…" | The server sends a sign of life every 3 s; four missed means the connection carries nothing. Then the same recovery as above. |
| Tab asleep or phone locked, then woken | Normal, or the stall note above | A woken tab gets a fresh 12 s before it is judged |
| Reconnect attempt hangs | After 30 s the attempt is given up and counted as failed; it retries (1, 2, 4, 8, 16, then 30 s, ten tries, about 3 minutes, as long as the server keeps the seat) | Closing a dead connection never blocks the retry |
| All attempts fail | "The connection was lost and could not be restored" | The last unfinished words are shown so they can be said again after Start |
| First connection is slow | After 12 s "Still connecting… gives up after 30 seconds and tries again"; server asleep: after 15 s "Still waking the server up… up to a minute" | |
| A translation takes longer than 8 s | Under the line: "Still translating… slower than usual. Please wait." After 30 s: "No translation came through. Please say it again." | |
| The translator returns no words | After 2 s: "Heard, but not translated: “…”. Please say it again" | "Translating" is cleared, the floor released |
| The translator is down, slow or refuses the key | "The translation service had a problem, so I switched to the backup one." | With a Groq key set, the sentence goes to the backup at once (free). A real limit is remembered for the next calls; a blip is not. |
| The voice service fails | "The voice service had a problem. You may see the translation without hearing it." | |
| The speech recogniser stops for good (Pipecat gives up after 3 reopenings) | "The speech recognition stopped working. I am reconnecting…" | The session is ended by the server and the page reconnects with a fresh recogniser. After 4 restarts in a row without one sentence working: "not working right now, wait a few minutes and press Start" (no endless loop). |
| A non-fatal service error | No more "Something went wrong. Press Start" while the call works. A recogniser error shows a soft "had a moment of trouble". | |
| Live voice: Google returns nothing / returns no translation | "Heard, but not translated…" (update DP) | Connections replaced; after 3 in a row the page offers Standard |
| Microphone taken away (headset unplugged, another app) | Existing mic-lost note | |
| Browser blocks the translated voice | Existing "Enable sound" button | |
| Server full (3 calls) | "The free server is busy… try again in a minute" | |

## Limits that remain

- The voice of a sentence the listener missed while offline is not replayed (text only).
- A very short real-world outage that the browser never notices at all (no offline event, connection stays alive) is covered only by the 12 s sign-of-life check; audio spoken during the gap is lost and is not reported as a sentence.
- Live voice cannot translate again from words: it asks.
- The server and the page are deployed separately. A new page with an old server sends `resend` and gets no answer: after 8 s it falls back to "say it again". A new server with an old page is harmless (the page ignores the sign-of-life messages).
