# Real-world scenarios and limits

Status: **built** (works as designed, still to be shown on the live site), **partly**, or **not covered**.

| Situation | Status | How it is handled |
|---|---|---|
| Listening to someone, a meeting, a lecture, a shop counter | Built | One device, other language on "Detect": whatever is not your language is translated into yours |
| Face to face, one phone between two people | Built | One device with detection: each sentence is translated into the other language. No buttons |
| Don't know the other person's language | Partly | Leave it on "Detect": it is learned from their first sentence. Only English, Hindi and Telugu can be spoken back; any other language is translated into yours but cannot be answered |
| Someone picked the wrong language, or mixes two (Hinglish) | Built | Recognition tags what was actually spoken, and every request names its target language, so a wrong pick does not break it. Accuracy is not yet measured |
| No headphones | Built | The microphone is closed while the translation plays, so the app does not hear and translate itself. People take turns; interrupting needs headphones |
| Two people on a call, each on their own device | Built | Two devices, one code. Each hears the other in their own language |
| Two phones side by side | Not covered | Each microphone can hear the other phone. Use headphones or sit apart |
| People who cannot read | Not covered | Translations are spoken, but starting needs reading. There are no spoken instructions |
| Hearing-impaired | Partly | The transcript shows both sides in both languages. There are no visual alerts |
| Slow or hesitant speakers | Partly | A fixed pause of 0.7 s ends a turn (`PAUSE_SECS`). Words said after a short pause are joined to the previous words |
| Network drop, phone locks its screen | Not covered | The call ends with a message; press Start again. A room has to be rejoined |
| Noisy place, several people on one phone | Not covered | One microphone, no speaker separation |
| More than two people | Not covered | A third person is refused |
| Free quota used up | Partly | Groq allows about 100 sentences a day; the page shows an error. Cartesia's voice falls back to Edge by itself |

Not built, in order of value: automatic reconnect, spoken instructions, a screen that stays awake, more languages, more than two people.
