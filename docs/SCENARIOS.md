# Real-world scenarios and limits

Status: **built** (works as designed, still to be shown on the live site), **partly**, or **not covered**.

| Situation | Status | How it is handled |
|---|---|---|
| Face to face, one phone between two people | Built | One device, swap button changes direction. Optional detection (Whisper option) works out who is speaking |
| Don't know the other person's language | Partly | Needs the Whisper option and the "Detect" choice: it is learned from their first sentence. Only English, Hindi and Telugu can be spoken back; any other language is translated into yours but cannot be answered |
| Someone picked the wrong language, or mixes two (Hinglish) | Partly | With Whisper or Soniox, recognition tags what was actually spoken, so a wrong pick does not break it. With Deepgram (the default) it listens in the selected language only, so speech in another language is transcribed poorly until the swap button is pressed. Accuracy is not yet measured |
| No headphones | Built | The microphone is closed while the translation plays, so the app does not hear and translate itself. What is said meanwhile is kept and translated right after |
| Two people on a call, each on their own device | Built | Two devices, one code. Each hears the other in their own language |
| Two phones side by side | Not covered | Each microphone can hear the other phone. Use headphones or sit apart |
| People who cannot read | Not covered | Translations are spoken, but starting needs reading. There are no spoken instructions |
| Hearing-impaired | Partly | The transcript shows both sides in both languages. There are no visual alerts |
| Slow or hesitant speakers | Partly | A pause of 0.7 s ends a turn (`PAUSE_SECS`); Hindi and Telugu wait a little longer. A sentence that stops mid-way, or one the voice detector still hears as speech, is held back. Words said after a short pause are joined to the previous words. A pause longer than the wait still splits the sentence |
| Network drop, phone locks its screen | Not covered | The call ends with a message; press Start again. A room has to be rejoined |
| Noisy place, several people on one phone | Not covered | One microphone, no speaker separation |
| More than two people | Not covered | A third person is refused |
| Free quota used up | Partly | Groq's free plan lists 100 requests a day for this model; the page shows an error. Cartesia's voice falls back to Edge by itself |

Not built, in order of value: automatic reconnect, spoken instructions, a screen that stays awake, more languages, more than two people.

## Two devices (checked offline with simulated audio and words; not yet timed on two real devices)
- One person speaks, the other tries to talk over them: the other microphone is closed, the speaker is never cut off.
- Both start at the same moment: one gets the turn; the other may leak under 0.1 s before being closed.
- The second person speaks while waiting: up to 12 s is kept and translated after the first translation has played.
- Hindi speaker with a pause of 1 to 2 s in the middle of a sentence: one translation, not two.
- Not covered: two devices in one room without headphones (each microphone hears the other's speaker).
