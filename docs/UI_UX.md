# UI and UX notes

One screen, one column, designed phone first.

1. **Choose how you use it.** *One device* (default) or *Two devices*, with one line saying what each means. The choice is locked during a call.
2. **Languages first.** On one device the two selectors are "My language" and "Other person's language" (English and Hindi by default); a swap button changes direction. (A "detect who is speaking" option was removed from the page: it only works with the Whisper setting, not with the live Deepgram one.) Details: "I speak" and "They hear". Names are written in their own script (हिन्दी, తెలుగు). On one device both are
   selectors with a swap button. With two devices "They hear" is read-only and shows the other person's language, or "Waiting…".
   The two languages can never be the same: choosing one that is already in use swaps the other. If two people pick the same
   language, a warning explains it to both.
3. **Two devices: a code, not a sign-up.** Start creates a six-character code (no look-alike characters such as 0/O or 1/I) with a *Copy invite link* button.
   The other person opens the link, or types the code, and presses Start. A status line says "Waiting for the other person…"
   and then "Connected. The other person speaks …". A third person is told the conversation is full.
4. **Status always visible.** A pill shows the connection (not connected, connecting, connected, disconnected). Three indicators
   show what is happening: Listening, Processing, Speaking.
5. **No headphones box.** The microphone is always closed while a translation plays (no echo loops), and anything said meanwhile is kept and translated afterwards. The older direction mode (`?classic=1`) still has the box.
6. **One main action.** A large *Start interpreting* (or *Start a conversation*) button. While connected it becomes *Mute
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

`docs/screenshots/` should hold screenshots from a real session on the live URL.

## Two-device join and turn-taking
The invite link carries the code and the host's language (`?room=CODE&from=en`). Before pressing anything, the joiner's
page asks the server about the code and shows "Someone is waiting for you. They speak English. You will speak Hindi." with
a "Join conversation" button; a full or invalid code shows a message. The host can copy or share the link. A status line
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

## Language pickers and the conversation view (design notes)

Modelled on what real translators do (Google Translate's conversation mode, Pocketalk, Timekettle): two languages
chosen up front, then a conversation, not a direction to set before every sentence.

- **Dropdowns, not tiles.** 25 languages do not fit on tiles. A native `<select>` opens the phone's own picker, works with
  a keyboard and a screen reader, and each option shows the language in its own script and in English.
- **No arrow.** On one device the two languages are equal; the app detects who spoke. The two speaker buttons under the
  conversation are an override (the real devices have the same: Google's manual mode, Pocketalk's talk button).
- **Chat bubbles.** Each side's sentences sit on their own side, translation large, original small, like a messaging app.
  The colour of a language follows it everywhere (dropdown, speaker button, bubble).
- **Copy the conversation.** Real translators let you save the transcript.
- **Left out on purpose.** A headphones box, an interrupt box, a direction swap. None of them is something a person in a
  conversation would think about.
- **Not built yet.** Face-to-face split screen (half the screen upside down for the other person), tapping a bubble to
  hear it again, text size.
