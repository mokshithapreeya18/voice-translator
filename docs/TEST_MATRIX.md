# Real-world test matrix (1 Jan 2027)

The six assignment scenarios are in `docs/TEST_SCENARIOS.md`. This page covers what goes wrong in real rooms: noise, soft voices,
several voices, headphones, pauses, network drops. Each case was run as a real call in a browser against a local copy of the
current code, with a recorded voice played into the fake microphone. English and Hindi are the main pair.

**How to read it.** "Pass" means every sentence came out translated with the numbers and names intact. Each case is one call, so
a single run is evidence, not a guarantee. Results marked "repeat" were run again because the first run lost a word.

**What this page does NOT prove:** real people in a real room, real headphone hardware (a fake microphone cannot make echo), phones,
Safari or Firefox, Bluetooth microphones, slow-network throttling, or languages other than English and Hindi in this round.

## Most likely situations first

| # | Situation | Standard (Cascading) | Speech to speech (Live voice) |
|---|---|---|---|
| 1 | Normal quiet speech, English to Hindi | Pass | Pass |
| 2 | Normal quiet speech, Hindi to English | Pass | Pass |
| 3 | Numbers and names ("AI 302", "Hyderabad", "6:45", "12,500 rupees") | Pass, all four right | Pass, all four right |
| 4 | Sentences said right after each other (1 s gap) | Pass, headphones on and off | Pass, headphones on and off |
| 5 | Very short answers ("Yes." "No, thank you." "Okay.") | Lost the first "Yes." in 2 of 4 runs; 2 repeats passed | Pass |
| 6 | Fast speaker | Pass | not run |
| 7 | Thinking pause inside a sentence (1.3 s) | Pass, joined into one sentence at the default speed | not run |
| 8 | Long story, four sentences | Pass | not run |
| 9 | Hindi with English words mixed in ("meeting", "taxi", "budget") | Lost the first words in 2 batch runs; 2 repeats passed | not run |
| 10 | Soft voice (one fifth of normal level) | Pass | Pass |
| 11 | Loud, clipped voice (7 times normal) | Pass | not run |
| 12 | Noise as loud as the voice, filter on, headphones on | Pass (one earlier run heard "cup of tea" as "cappuccino") | Pass |
| 13 | Hindi with noise, filter on, headphones on | Pass | not run |
| 14 | Music under the voice | Pass | not run |
| 15 | Cafe: three quiet voices and noise behind the speaker | Main speaker translated, but the **background talkers' words were translated too** | Same |
| 16 | Background talker at about the speaker's level | Main speaker translated, background words also came out | Same |
| 17 | Two equal voices at the same time | **Only 1 of 3 of the main speaker's sentences; the other voice was translated too** | not run |
| 18 | Coughs, claps, door slams only | Nothing translated | Nothing translated |
| 19 | Silence for 25 s | Nothing translated, no errors | not run |
| 20 | Noise only, no speech | Nothing translated; the page says the voice is very soft or far away | not run |

## Changing things during the call

| Situation | Result |
|---|---|
| Swap language direction in the middle of a call | Pass, 3 of 3 sentences |
| Mute for 5 s while speaking | The muted part is not translated (expected); the next sentences were |
| Internet off for 5 s, then back | Page says "No internet. It will reconnect.", then "Back online. Please say again the part that was cut off." Translation worked again after. The sentence said during the outage is lost, and the page says so. |
| Same outage in Speech to speech | Same messages; the sentence during the outage was lost |
| Reload the page in the middle of a call, start again | Start button comes back, new call listens, no page errors |
| Headphones on/off, noise filter on/off (all four combinations, real calls) | All translated; the server log showed the headphones setting arriving (earlier round) |

## Two people in one room (two devices)

| Situation | Result |
|---|---|
| English speaker asks, Hindi speaker answers (headphones off) | Pass both ways; both pages show the same sentences |
| Same with headphones on | Pass both ways |
| Same in Speech to speech | Pass both ways |
| Both people talk non-stop at the same time, Standard and Speech to speech | The room keeps **one voice at a time**. Sentences that could not be kept show "That part was not heard. Say it again." Nothing mixed into one garbled sentence. One "Not translated" notice asked the speaker to check the language. |

## When things break

| Situation | What the page says |
|---|---|
| Microphone blocked | "Microphone is blocked. Tap the lock icon near the address, allow Microphone, then reload." |
| No microphone plugged in | "No microphone found. Plug one in, then press Start." |
| Server not reachable | "No connection to the server. Check internet, then press Start." |
| Server says it is busy | "Server is busy. Try again in a minute." |
| Four people press Start together | **Not verified.** My computer could not open four browsers at once. The busy message above is the path used. |

## Connecting time

On the live site a call is connected about 3 s after pressing Start. On my local copy it took 7 to 9 s (the local server is slower
to answer). Words said before the page shows "Listening" are not heard; the page tells people so while it connects.

## What this means

- **Good:** soft voices, loud voices, music, steady noise, coughs, silence, fast talkers, numbers and names, direction changes,
  network drops, blocked microphone and busy server all behave well, in both modes.
- **Known limit, cannot be fixed with the free tools:** the app cannot tell the main speaker from other voices. Background talkers
  at a cafe, or two people talking over each other, get translated too. Use a close microphone or headphones with a mic, and speak
  one at a time. The room mode helps: it keeps one voice at a time and tells people to say a lost part again.
- **Watch:** the first word or a one-word answer can be lost if someone speaks before "Listening" shows, or straight after it.
  Two repeats passed, so it looks random, but it happened in 2 of 4 batch runs for those two cases.

## How to repeat

The recordings were made with a free text-to-speech voice (Edge voices) and mixed with computer-made noise. The scripts are kept
outside this repository (they drive a test browser with a fake microphone). `docs/PERFORMANCE.md` explains how to repeat the
timing measurements, and `python -m pytest -q` runs the automated tests.
