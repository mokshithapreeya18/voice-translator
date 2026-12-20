# UI/UX notes

## Goals

1. Make the two decisions obvious: which language I speak and which language they hear.
2. Always show what the system is doing: listening, translating, speaking.
3. Never leave the user guessing after a failure.
4. Work for people who speak slowly, quickly or with pauses.

## Layout

- **Desktop (900 px and wider):** two columns. The left panel is the control console (language pickers, swap, status lamps, mic). The right side is the transcript, which is the main thing to read.
- **Phone:** one column. The console is fixed at the bottom within thumb reach; the transcript scrolls above it and its last line is never hidden behind the console.

## Design decisions

- **Language pair first.** Two pickers with a swap button; names are shown in their own script (English, हिन्दी, తెలుగు).
- **Three status lamps** (Listening, Translating, Speaking) with text labels and a hint line, so state never depends on colour alone. A level meter shows the microphone is picking you up.
- **Start interpreting** becomes the mic key (mute) once connected. **Translate now** ends a turn by hand. **End** closes the session.
- **Transcript:** each turn shows the original (grey) and the translation (larger, with a coloured rule) and the time from end of speech to the start of the voice. An empty state explains the steps and offers an example sentence per language that contains a name, a number and a time. **Save** downloads the transcript as a text file; **Clear** empties it.
- **Settings sheet** (a native `<dialog>`, closes with Esc, the backdrop or Done): waiting style (Automatic, Quick, Patient, Speech support), what happens when you talk over the voice (Stop and listen, Let it finish), the speaker's voice for gendered grammar, and a **Server health** readout that says whether the server is keeping up.
- **Free-server wake-up:** if connecting takes more than 7 seconds the page says the free server is waking up.

## Failure states

| Problem | Message |
|---|---|
| Microphone blocked | Click the lock icon in the address bar, allow the microphone, press Start again |
| No microphone | Plug one in and try again |
| Server unreachable | Check the internet connection and try again |
| Server full | The free server is busy, wait a minute |
| Connection lost | The connection was lost, press Start |
| 10-minute limit | The session reached the free server's limit; the transcript stays |
| Free-tier limit reached | Explains the limit |

The error banner has **Try again** and **Dismiss**.

## Accessibility and responsiveness

- Visible keyboard focus; logical tab order; Esc closes the settings sheet.
- Status text sits in `aria-live` regions; the active lamp has `aria-current`.
- Text contrast is at least 4.5:1 for every colour pair measured in a browser check.
- Touch targets are 44 px on touch screens; animations stop under "reduce motion".
- Checked in a headless browser at phone, tablet, desktop and short landscape sizes: no horizontal scroll, no script errors.

## Screenshots

`docs/screenshots/` should hold screenshots from a **real** live session. Screenshots made with the page's preview mode contain sample text and must be labelled as such.
