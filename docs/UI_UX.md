# UI/UX notes

## Goals

1. Make the two decisions obvious: which language I speak and which language they hear.
2. Always show what the system is doing: idle, listening, translating, speaking.
3. Never leave the user guessing after a failure.

## Design decisions

- **The language pair is the headline.** Both languages are shown large, in their own script (English, हिन्दी, తెలుగు). Tapping a word opens the selector. The swap button reverses direction in one tap.
- **One round control.** The circle starts the session, then becomes the mute button. Its colour and ring show the state: teal while listening, amber while translating, purple while speaking. The ring grows with the microphone level, so the user can see the mic is picking them up.
- **Words as well as colour.** Each state has a text label ("Listening", "Translating", "Speaking") and a hint line, so the state does not depend on colour alone.
- **Transcript as a ruled list, not cards.** For each turn the original is shown in grey, the translation below it in larger type with a purple rule, and a small line with the language pair and the time from end of speech to the start of the voice.
- **Rarely used settings are tucked away.** "My voice is" (for gendered grammar) lives under Options.
- **Language changes mid-call** apply immediately and show a short confirmation line.

## Failure states

| Problem | Message |
|---|---|
| Microphone blocked | Says to click the lock icon in the address bar, allow the microphone, then press Start again |
| No microphone | Says to plug one in and try again |
| Server unreachable | Check the internet connection and try again |
| Connection lost | Says the connection was lost and to press Start to rejoin |
| Free-tier limit reached | Explains the limit and when to retry |

## Accessibility and responsiveness

- Keyboard focus is visible on every control; the circle, swap button and selectors are reachable with Tab.
- Status text is in `aria-live` regions so screen readers announce changes.
- Animations stop when the system's "reduce motion" setting is on.
- The layout is one column and works down to phone width.

## Screenshots

Add real screenshots here from a live session (idle, listening, translating, speaking, error banner, mobile width).
