# UI and UX notes

## Current design (23 Dec 2026), read this first
One night-sky design on every screen, the same on phone, tablet and desktop. The numbered notes further down are the original design thinking; where they differ (for example "Listening / Processing / Speaking" indicators), this section is the truth.

- **Before the call:** start page with a glass One device / Two devices switch, Engine (Cascading or Speech-to-speech), Wait time, and the two language cards. A name window (white card) is asked first for Two devices. Language is asked once, on the very first screen.
- **In a two-person call:** the whole screen is the conversation. A thin bar on top shows you (left), the other person (right) and one status pill in the middle (Your turn, You're speaking, They're speaking, Translating, Playing, Mic is off). Whoever is talking has a ring and glow around their circle.
- **Icon bar at the bottom:** Mute, Language (change your language any time, with a warning if you and the other person would speak the same one), Wait time (Short, Normal, Long: how long the app waits after you pause), Share, More (copy conversation, we are in the same room, technical details), Leave.
- **Alerts** float and never push the chat: joined / left / lost connection, "not heard, wait" (they were speaking, or a translation is playing), mic stopped, weak connection, "you are speaking but muted" with an Unmute button, same language.
- **After the call:** a full "Call ended" page with Back to main page.
- Page language (English, Hindi, Telugu) is the small globe in the top corner.

---

One screen, one column, designed phone first.

1. **Choose how you use it.** *One device* (default) or *Two devices*, with one line saying what each means. The choice is locked during a call.
2. **Languages first.** Two cards: "I speak" and "They speak" (English and Hindi by default). On one device each card has a tap-to-speak button, which sets the direction. Names are written in their own script (हिन्दी, తెలుగు).
   With two devices the right card is read-only and shows the other person's language, or "Waiting…".
   The two languages can never be the same: choosing one that is already in use swaps the other. If two people pick the same
   language, a warning explains it to both.
3. **Two devices: a code, not a sign-up.** Start creates a six-character code (no look-alike characters such as 0/O or 1/I) with a *Copy invite link* button.
   The other person opens the link, or types the code, and presses Start. A status line says "Waiting for the other person…"
   and then "Connected. The other person speaks …". A third person is told the conversation is full.
4. **Status always visible.** A pill shows the connection (not connected, connecting, connected, disconnected). Three indicators
   show what is happening: Listening, Processing, Speaking.
5. **No headphones box.** The microphone is always closed while a translation plays (no echo loops), and anything said meanwhile is kept and translated afterwards. The older direction mode (`?classic=1`) still has the box.
6. **One main action.** A large *Start* button. While connected it becomes *Mute
   microphone* and *End*.
7. **Transcript.** Each entry shows (with two devices) who spoke, "You" or "Other person", then what was said, with the language that was heard (grey, with its language) and the translation (larger), plus the delay for that sentence.
   Words still being recognised appear in italics.
8. **The empty state teaches.** Before the first sentence the transcript area lists the steps, including how turns work (two devices) (two devices) or that both people just talk (one device).
9. **Errors say what to do.** Microphone blocked, no microphone, server busy, free limit reached, server unreachable (with a note that
   the free server can take a minute to wake up), full or invalid room, connection lost.
10. **Measured delay.** The page shows the median delay and a Copy button for the performance report.

Accessibility: every control is a real button, select or input with a visible focus ring; status text uses `aria-live`; errors use
`role="alert"`; the transcript is a live log, so a screen reader announces new sentences; each piece of text is tagged with its language (`lang`), so Hindi and Telugu are read and drawn with the right voice and font; the mute button's name changes instead of being marked "pressed"; the page says so when JavaScript is off. Colours keep strong contrast and nothing depends on colour alone.

If the browser refuses to play the translated voice on its own, a banner with a *Turn on sound* button appears. If no translated voice arrives within 9 seconds of the speaker stopping, the indicator returns to Listening instead of staying on Processing.

`docs/screenshots/` holds only the two idle pages (no conversation). Screenshots of a real conversation, with real delays, must be taken on the live URL: pictures made without a server would show invented numbers.

## Two-device join and turn-taking
The invite link carries the code and the host's language (`?room=CODE&from=en`). Before pressing anything, the joiner's
page asks the server about the code and shows "Someone is waiting for you. They speak English. You will speak Hindi." with
a "Join" button; a full or invalid code shows a message. The host can copy or share the link. A status line
shows "Anyone can speak", "You're speaking" or "Wait. The other person is speaking." and a notice appears when the other
person leaves. There is no headphones option in two-device mode; "We are sitting together" sits under "More options".
In two-device mode the listener sees "They are saying: …" with the other person's words as they arrive, and a person
who speaks out of turn sees that their words are kept and will be translated right after.

## Page language, offline notice, screenshots
- The page follows the language the person says they speak ("I speak"): English, Hindi or Telugu, so someone who cannot
  read English can still use it. Longer help texts and some notes are still English. The Hindi and Telugu wording was
  written by an AI assistant and should be checked by a native speaker.
- If the browser goes offline, a notice appears at once, instead of the person waiting for a timeout.
- Screenshots in `docs/screenshots` show the page before a conversation starts (one device, two devices, and a phone
  opened from an invite link). Screenshots of a live conversation still need to be taken from the deployed app.

## Visual design
- **One colour per language** (English ultramarine, Hindi persimmon, Telugu peacock) used everywhere that language appears:
  the big language tiles, the greeting in three scripts, the bar across the top of the page and the edge of each line in
  the transcript. The bar shows whose turn it is (two devices) or what the app is doing (one device).
- **Big tiles instead of drop-down lists**, each with the language's own letter (A, अ, అ), so a person can find their
  language without reading English.
- **No boxes inside boxes**: sections are separated by thin rules; the translation is the largest text on the page and the
  original sits above it in a quieter colour.
- Motion is small and only answers what is happening (the bar moves while processing, the dot beats on the active step);
  it is turned off for people who ask their device for reduced motion.
- Fonts: Bricolage Grotesque for headings and the translation, Figtree for the rest, Noto Sans Devanagari and Telugu for
  the Indian scripts. If the fonts cannot load, the page falls back to the system fonts.

## Waking the server and the session clock
The page contacts the server as soon as it opens, so the free server wakes up while the person chooses languages. A note
explains the wait, and a second note appears if the server never answers. During a conversation the page shows the time
left in the free ten-minute session and warns in the last minute.

## Language cards and the conversation view (design notes)

Modelled on what real translators do (Google Translate's manual conversation mode, Pocketalk, Timekettle's touch mode):
two languages chosen up front, then a conversation.

- **Two equal cards.** Each card holds a language dropdown and, on one device, a **Tap to speak** button. Both cards have
  the same height and structure, so nothing looks uneven. The card whose turn it is lights up in its language colour and
  says "Listening…".
- **The turn passes by itself.** After each translation has been played, the other card lights up. The card that has the turn says what is happening: "Listening…", "Translating…" or "Playing translation…" (the microphone is closed while the voice plays, so this tells people to wait). Before the first sentence the page says "Tap the card of whoever speaks first".
- **Screen stays awake** during a call (Screen Wake Lock), because a locked phone screen stops the microphone. Browsers without it work as before.
- **Tap, not detect.** Whoever speaks twice in a row taps their card. The app does not guess the language, because a wrong guess
  garbles the translation. (Automatic detection was tried and removed.) The buttons are disabled until Start is pressed.
- **Dropdowns.** A native `<select>` opens the phone's own picker, works with a keyboard and a screen reader, and shows each
  language in its own script and in English. Only English, Hindi and Telugu are offered for now.
- **Chat bubbles.** The left card's language on the left, the other on the right; translation large, original small.
  The colour of a language is the same on its card, its button and its bubbles.
- **Wait time (short / normal / long).** People speak at very different speeds. A slow speaker's pause in the middle of a sentence must not become a second translation, a fast speaker should not wait for nothing. Normal is the default, the choice is remembered on this device, and the app also learns during a call: if the person carries on right after a sentence was sent, it waits longer from then on. Works the same with one device and two.
- **Copy the conversation.** Real translators let you save the transcript.
- **No countdown.** A call ends only after 5 minutes of silence (or a 4-hour safety limit).
- **Left out on purpose.** A headphones box, an interrupt box, a swap arrow, a timer.
- **Not built yet.** Face-to-face split screen (half the screen upside down for the other person), tapping a bubble to
  hear it again, text size.

- **Engine (Cascading / Speech-to-speech).** Chosen before Start and locked during a call. Cascading is the default. Speech-to-speech shows a one-sentence explanation including the free-tier privacy note, and with one device it removes the "Tap to speak" buttons (both languages are heard, nothing to tap) and says so. If Speech-to-speech cannot run, a banner says why in the person's language and the call carries on with Cascading. Each bubble says what its delay was measured from, so the two engines' numbers are never confused.

## Turn-taking states in a two-device room
Each person always knows what is happening and what they may do. States, with the bar colour and the sentence under the room code:

| State | Bar | Sentence | Meaning |
|---|---|---|---|
| Free | grey | Anyone can speak. | Nobody holds the turn. |
| You | your language colour | You're speaking. Keep going. | You hold the turn and are talking. |
| You, waiting | striped | Your sentence is being translated for them. Please wait until it has finished playing. | Your sentence is being translated and played on their speaker. |
| Them | their colour | Wait. The other person is speaking. (their live words appear) | They hold the turn and are talking. |
| Them, waiting | striped | Their translation is coming or playing for you. Wait until it ends. If you speak now, it is kept and translated right after. | A sentence of theirs is being translated or played to you. |

If someone speaks out of turn, a note says their microphone is paused and that what they say is kept (the same note appears with one device while a translation plays). Hindi and Telugu wording of these lines was written by the developer's assistant and needs checking by a native speaker.

## When I speak during a translation (Built)
One behaviour only, on purpose: the translation always plays to the end, and what is said meanwhile is kept (up to 60 s) and translated right after. A "pause while I speak" option was built and tested in the real app, behaved the same as this, so it was removed. If the browser or system pauses the voice by itself, the page starts it again.

## Screenshots

Taken from the page's own preview mode (`?demo=1`), so the sentences on them are samples, not a recorded call. Real call screenshots belong beside them.
The screen language and the language you speak are separate (see the "Screen" button, top right, and "I speak" at the bottom).

| | English | Hindi | Telugu |
|---|---|---|---|
| Start screen | ![](screenshots/preview-en-start.png) | ![](screenshots/preview-hi-start.png) | ![](screenshots/preview-te-start.png) |
| One device, live | ![](screenshots/preview-en-one-device-live.png) | ![](screenshots/preview-hi-one-device-live.png) | ![](screenshots/preview-te-one-device-live.png) |
| Two devices, live | ![](screenshots/preview-en-two-devices-live.png) | ![](screenshots/preview-hi-two-devices-live.png) | ![](screenshots/preview-te-two-devices-live.png) |

Desktop: ![](screenshots/preview-en-desktop-two-devices.png)

## Conversation history and the developer drawer

**History (built, unit-tested, checked in the browser with the demo page).** Every call is saved in this browser as it happens (key `convHistory`, in `localStorage`): date and time, engine, languages, and every sentence with who said it, the original and the translation. It is written about a second after each sentence and again when the page closes. It never blocks a call (all writes are in try/catch), keeps the newest 60 conversations (400 sentences each, about 1.5 MB in all) and drops the oldest first. The clock icon in the header opens the list (also in the More menu of a two-device call). One conversation can be read, copied, downloaded as a text file or JSON, or deleted; "Delete all" asks once. It survives a reload. It is separate from the developer reports, which keep only numbers.

**Developer drawer (built).** A small tab with the pulse icon is always on the right edge. Wide screens (1100 px and up): the panel opens on the right and pushes the page aside, so the call carries on beside it. Phones and tablets: a bottom sheet with a drag handle (drag down, tap the cross or press Escape to close) that stops above the call controls, so Stop and the microphones are never covered. Open or closed is remembered. The old pop-up and the header pulse button are gone, so there is one way in (the "Latency inspector" button in the technical settings opens the same drawer).

**Developer panel recheck.** Live voice no longer shows the Standard waits (silence, after stop, finished sentence), it shows its own (voice hold, lead); the "our own waiting" note is not shown for Live voice or in "I tap Done"; the first number is labelled "after your tap" when the delay is counted from the tap; a custom speed is shown as a multiplier; the Dispatcher row and the voice detector's setting follow what the server sends. Needs from the server are in `docs/archive/BACKEND_NEEDS.md`. Hindi and Telugu texts of the new buttons still need a native speaker's check.

Screenshots: `docs/screenshots/history-*.png` and `drawer-*.png` (phone, tablet and desktop; English, Hindi, Telugu).

## Developer reports kept per conversation, and the two engines told apart

- **Why earlier reports seemed missing:** a report was saved under one id per page visit, so a second call in the same visit replaced the first. Now each conversation is its own saved report (up to 60, oldest dropped), saved about a second after each sentence and when the page closes. Reports are kept in this browser only (a different browser or device, or cleared site data, starts empty).
- **Two engines, never mixed:** Standard (cascading: a chain-of-steps icon, violet) and Live voice (speech to speech: one waveform icon, coral). The same badge shows in the drawer header, each saved report, History, and the first lines of the copied report (`ENGINE: ...`). The Saved tab has All / Standard / Live voice filters with counts. The Saved tab hides the live numbers so the list has room on a phone.
- Screenshots: `docs/screenshots/engines-*.png`.

## One device: one automatic microphone (update FI)

**What changed.** On one device there used to be two big mic cards: tap the one of whoever speaks, speak, tap again. That needed the people to take turns by hand and could not follow a sudden change of language. Now there is **one microphone that listens from the moment the call starts**. The server works out which of the two chosen languages was spoken, per sentence, and translates into the other one. Nobody taps who speaks.

| Before | Now |
| --- | --- |
| Two mic cards, tap to speak, tap when done | One mic, listening from the start |
| "I tap Stop myself" speed option | Removed (only Fast / Normal / Slowly remain, same as in a room) |
| Card tap flips the direction | The server decides from the language heard; the swap button only swaps which language is which |
| Ghost "translating" bubble and a "tap when done" hint | The mic itself shows the state |

**The microphone shows five states** (colour + icon + one short word, so it does not depend on colour alone): Listening (violet, two soft rings), Hearing you (coral, the rings swell with your voice, from a copy of the call's own audio track; the track is only measured here, nothing is sent), Translating (violet, dashed ring turning), Speaking (coral, ring breathing while the translation plays), Muted (calm grey, slashed mic, no rings). With "reduce motion" on, the rings stay still and the level meter is not started.

**Mute** is the one control. Tap the mic, press Space (when the focus is not in a field), or use the button. If someone is half-way through a sentence when it is muted, that sentence is still sent, then the microphone closes. A muted microphone stays muted after a reconnect. Speaking while muted shows the existing "Your mic is muted" note with an Unmute button. After 4 minutes of nobody speaking it mutes itself and says so (my own choice, to keep a forgotten phone from listening all night; `?recidle=` seconds changes it for testing).

**While the translation plays**, the server keeps the microphone input from being translated twice (the existing half-duplex gate). The page does not close the mic: it shows "Speaking" and the existing "kept for after" note if you talk over it.

**Which language was heard** is shown by the existing language label on each bubble (original and translation) and by a soft glow on the matching language picker for a few seconds, from the server's `speaker` message.

**Not one of the two languages** (the server sends `dropped` with reason `not_in_pair`): nothing is translated and a note says "Didn't catch that. Please speak English or Hindi." with the two names.

**Where each thing is:** language pickers and swap button sit above the mic (they stay editable during the call, same as before); History, the developer drawer, speed, settings, network and Stop are unchanged. Live voice uses the same screen.

Screenshots: `docs/screenshots/onedevice-auto-*.png` (phone: listening, hearing in Hindi, translating in Telugu, muted, "didn't catch that", Live voice; tablet: speaking; desktop: listening).

**Checked:** 8 states × 3 screen languages × 3 sizes (360 px phone, tablet, desktop): axe 0 violations, no sideways scroll, no console errors. A real call against the server with fake vendors: the call connects in "pair" mode, the mic is open from the start, a click mutes, Space unmutes, a sentence is translated by itself, mute and listening both survive a reconnect.
**Not proven:** a real microphone with real vendors, and the server side of the direction decision (the parallel backend change).


## Voice choice and preview (update FJ)

The person can choose the voice that speaks the translation, and hear it first.

- **Where:** one speaker icon with the word "Voice" in the header, next to History. It is there before the call and during it (on a phone the word hides and only the icon stays). It opens a window like History.
- **What is listed:** two tabs, Standard and Live voice (the running engine is marked). Standard: one group per language of the current pair, named in its own script ("Hindi", "हिन्दी"), because the voice speaks THAT language to the other person. Two devices: only the person's own language (that is what their phone speaks). Live voice: one list for every language. Each row: play button, name, short style, a gender icon only when the server states it, a "default" tag, and a radio.
- **Preview:** one tap = one request, no autoplay, one sample at a time, a spinner while it is made, tap again to stop. A voice already heard in this visit plays from memory (no second request). While a translation is being spoken or made the play buttons show a lock and a one-line reason, so a sample never talks over the conversation.
- **Messages** (plain, en/hi/te): "Wait a moment" (too many a minute), "Samples are used up for today", "Listening is limited", "Listening is off right now" (and the play buttons disappear), "That voice is not available" (the list is reloaded), "No internet", "Could not play it".
- **Saved in this browser** (`voicePrefs`): only voices the person picked; everything else stays default. A saved voice the server no longer lists is forgotten. During a call the choice is sent as `set-voice` and the window says "From the next sentence." (Live voice: "..., after a short pause.").
- **Reports:** the Developer report and each saved conversation start with a line `VOICES: standard en=... hi=... te=... | live ...`, so a bad-sounding call can be tied to the voice that was used.
- **If the list cannot be loaded:** the window says so in one line, and the default voices keep working.
- **Checks:** axe 0 violations and no sideways scroll on phone, tablet and desktop in English, Hindi and Telugu (with the lock state); the screenshots are `docs/screenshots/voice-picker-*.png`. Hindi and Telugu texts need a native speaker's check.

## My voice (hear the translation in your own voice): update FK

Lives in the Voice window, Standard tab, under the voice lists, as its own "My voice" section. One card per speaker language (one device: both languages of the pair; two devices: only the person's own language). Live voice needs nothing: its tab says in one line that each speaker's voice is copied automatically.

- **Four dots, one thing at a time:** 1 find a quiet place; 2 your OK (a tick box with the server's consent sentence in the screen language; Next stays off until it is ticked, and a line with a lock says the recording is not kept and the copy is deleted after the server's hours, or when the person deletes it); 3 read the shown text aloud (Record; level bar, a progress bar to the minimum length, Stop is enabled only after the minimum, it stops by itself at the maximum); 4 listen back, then Save (or Again).
- **The microphone is asked for only when Record is tapped.** Echo cancellation and noise suppression are off while recording (they smear the voice); only automatic gain stays on. The recording is turned into a 16 kHz mono WAV in the browser and sent once; it is not stored in the page.
- **Ready:** "Use my voice" (on/off, also during a call: the next sentence of that speaker), "Hear it" (one short sample from the server), "Delete" (deletes on the server and on this device; the voice also disappears by itself after the server's hours).
- **During a call** recording is disabled with a lock and one line ("Record before a call starts"); switching on/off and deleting still work.
- **Plain error lines** (en/hi/te): no microphone permission, nothing heard, too short, too long, unreadable, tick the box, slow down, today's limit, off, could not save, no internet. A failed upload keeps the recording so Save can be tried again; the normal voice always speaks if anything goes wrong.
- **Saved in this browser** (`voiceClones`: voice id, delete token, time, on/off). Expired voices are forgotten when the list loads. The start request carries `clones: {lang: voice_id}` for voices switched on; a call in progress gets `set-voice {engine:"standard", clone:{lang, voice_id|null}}`. Reports and history carry a `CLONES: en=on hi=off` line.
- **Checks:** axe 0 violations (apart from the existing alert pop-up's own Dismiss button) and no sideways scroll on phone, tablet and desktop in English, Hindi and Telugu, for: not set up, steps 1 to 4, recording, ready, error and the locked state. Screenshots: `docs/screenshots/clone-*.png`. The Hindi and Telugu texts (screen strings, and the sample passage and consent sentence sent by the server) need a native speaker's check.
