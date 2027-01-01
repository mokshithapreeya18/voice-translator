# Interview guide: why every part is the way it is

Use this to explain any decision. Each entry says **what it does, why, what I rejected, what is not proven, and how I would check**. Every claim is labelled:

* **[Source]** a document or study I read (listed on the page named in brackets)
* **[Measured]** a number from my own Developer reports on the live server (not a controlled test; a few sentences each)
* **[Simulation]** the app's own logic run against scripted speakers or fake services (not real people or real services)
* **[Choice]** an engineering judgement with no experiment behind it
* **[Unknown]** something I have not been able to test

If an interviewer asks something not here, the honest pattern is: *what I did, the reason, what I did not verify, how I would find out.*

---

## 0. The 90-second story

I built a live voice interpreter on **Pipecat** (Python): two people speak different languages (English, Hindi, Telugu) and each hears the other in their own language.
Every browser that connects gets a **seat** with its own pipeline (microphone → speech recognition → "has the sentence ended?" → translation → voice); the voice of one seat is played on the other seat's speaker.
It runs in two ways: **Standard** (recognise, translate, speak: three services, readable text in between) and **Live voice** (one Google model that hears and speaks the translation).
The hard part of an interpreter is not the AI services; it is **deciding when a person has finished** without cutting sentences or making the listener wait, so I researched pause behaviour,
built two-level waits, let the person choose how they speak, made the app learn inside the call, and added a counter for cut sentences so real calls can correct my numbers.
Everything is free-tier by design, keys never reach the browser, and the whole thing is tested (398 automated tests), with the honest gaps written down.

---

## 1. Requirements and what I decided to prioritise

The brief: working end to end (30 %), Pipecat architecture (20 %), translation and voice quality (15 %), UI/UX (15 %), deployment (10 %), code and docs (10 %); "prioritise a working, low-latency end-to-end experience over adding too many features".

* **I put reliability and correctness before the last 200 ms.** A translation that arrives half a second sooner but cuts the sentence in two is worse for an interpreter. So: waits are explicit, explained and adjustable, not minimal. [Choice]
* **Free everything.** The project has to be reproducible by someone with no money; every paid path is optional and off by default. [Choice]
* **Honesty in documentation.** `docs/PERFORMANCE.md` contains no invented numbers: it is a template plus numbers copied from real reports.

---

## 2. Architecture

**Two seats, one pipeline each** (`docs/ARCHITECTURE.md`). Why: a conversation between two browsers is symmetric; giving each person a complete pipeline means the same code handles one device (the voice comes back to the same speaker) and two devices (the voice goes to the other seat) with `Handoff`/`Injector` as the only difference.
Audio moves between pipelines inside one process, so there is no extra network hop.

The pipeline, in order: `transport.input → HalfDuplex → speech recognition → Narrator → turn aggregator (Silero VAD) → Dispatcher → Gate → LatestOnly → translation → CleanTranslation → voice → Handoff → injector → transport.output`.

| Piece | Why it exists |
|---|---|
| `HalfDuplex` | Closes the microphone while a translation plays, so the app never translates its own voice. |
| `Dispatcher` | My own "has the sentence ended?" logic (section 6). Pipecat's own aggregator throws away recognised words if the voice detector says "speaking" after the words arrived, which a slow server makes common. |
| `Narrator` | Sends the same transcript to both pages. |
| `Gate` | Picks the target language per sentence and sets the voice language; skips a translation nobody could hear (saves quota). |
| `LatestOnly` | Each translation request carries only the newest words, so there is no growing chat history (faster, and no old context leaking in). Cost: if a sentence is cut, the second half is translated without the first. |
| `CleanTranslation` | The translation model sometimes writes labels, tags or a copy of the speech around the answer (found from a real screenshot: `<speech>…</speech>` followed by the translation). This removes them before they reach the screen or the voice. |
| `Handoff` | Delivers the voice to the right speaker and measures the delay. |

**Why Pipecat:** required by the assignment; it also gives streaming audio, voice-activity detection, service switching (the voice fallback chain) and a WebRTC transport.

---

## 3. Two engines: Standard and Live voice

* **Standard (Cascading)**: recognise → translate → speak. Readable text at every step, each part replaceable, per-stage timing for the dashboard. Slower (three services in a row plus our waits).
* **Live voice (speech to speech)**: Google Gemini live translate hears and speaks in one model, translating while the person talks. Potentially much faster, but less controllable (no stage timings except our own, the model decides where sentences end, voice copies the speaker). [Source: `docs/ARCHITECTURE.md`]

Why both: the assignment asks for a working low-latency experience and a Pipecat architecture; offering both shows the trade-off instead of hiding it. Live voice that fails (key refused, allowance used, model unavailable) switches the call to Standard and says why. [Simulation: fake Google session]

---

## 4. The services I chose (and what I did not verify)

| Part | Choice | Why | Not verified |
|---|---|---|---|
| Transport | WebRTC (Pipecat SmallWebRTC) | Low delay both ways; the browser removes echo; Pipecat's documentation recommends WebSocket only for server-to-server or telephony. One developer's comparison found transport under 5 % of total delay [Source: `docs/COMPARISON.md`], so changing it would not fix our delay. | TURN relay behaviour on every mobile network. |
| Speech to text, two devices English/Hindi | Deepgram Nova-3 streaming | Streams words while the person is still speaking; free credit with no card; very fast in my report: English recognition 0.14 to 0.26 s [Measured]. | Hindi accuracy on real speakers. |
| Speech to text, Telugu and one device | Sarvam Saaras | Built for Indian languages and can be told the spoken language live, which one device needs. Final words arrive about 0.7 to 0.9 s after the voice stops [Measured]. | Accuracy on real Telugu speakers. |
| Translation | Sarvam `sarvam-105b`, reasoning off | Trained for Indian languages, where Telugu and Hindi quality matters most. Reasoning off because thinking time is delay: translation takes about 0.2 s [Measured]. | **Not compared with Groq on real sentences yet**; `scripts/compare_translation.py` and `scripts/benchmark_translation.py` exist for that. A native speaker must judge Hindi and Telugu quality. |
| Voice | Sarvam Bulbul v4 Flash (one voice per language), then Piper | Sarvam runs in India (shortest trip); Piper is open source on my own server: free, no key, cannot run out. Cartesia was dropped when its free allowance ended in 2 to 3 days; Speechify streams from US East. If the first voice fails, the next takes over by itself (Pipecat `ServiceSwitcher`). | Voice quality judged by a native speaker. |
| Voice detector | Silero, stop 0.2 s | Pipecat's default and documented recommendation; runs in under 1 ms per chunk [Source: `docs/COMPARISON.md`]. | Noise robustness on real phones. |
| Backend host | Oracle Cloud VM in Hyderabad, Podman, Caddy (HTTPS), DuckDNS name | The free Render machine (0.1 CPU) was the measured bottleneck for two-person calls (`docs/PERFORMANCE.md`). My phone-to-server ping is 43 ms [Measured]. | Trial credit ends 19 Jan 2027. |
| Frontend host | Vercel (Vite + React) | Free, builds from GitHub, holds no secrets, only the backend's address. | |

Rejected, with the reason: Soniox (asks for a card), Cartesia as the main voice (allowance), Whisper on Groq as the main recogniser (sends a sentence only after a pause, slower), Murf (no Pipecat service in 1.19). [Source: `docs/COMPARISON.md`]

---

## 5. Languages

English, Hindi and Telugu are the tested core; the server enables all 45 languages of the code table by default (`LANGUAGES_ENABLED` narrows it). Why three are the core: **quality I can stand behind**. I cannot judge Hindi or Telugu output myself, so each added language is an unchecked promise. English and Hindi on Deepgram, Telugu on Sarvam. A test fails if the page's language list and the server's list drift apart.

---

## 6. Deciding when a person has finished (the core design)

Full detail with numbers and references: **`docs/PAUSE_RESEARCH.md`**. The story:

1. **Silence alone cannot decide.** In conversation, pauses inside one person's speech and gaps between speakers overlap in length; 56 to 60 % of a speaker's own pauses in task dialogue are longer than 500 ms, so a 500 ms silence threshold would wrongly end the turn at them (while catching only about half of the real gaps between speakers). [Source: Heldner and Edlund 2010]
2. **So I read the text too.** A full stop (. ? ! or the Hindi stop) means "looks finished": short wait. No full stop, or a last word a sentence cannot end on ("and", "because", "और"): longer wait. LiveKit's production defaults have the same shape (minimum 0.5 s, maximum 3.0 s). [Source: LiveKit docs]
3. **Two waits, counted from the voice detector's stop, never from the later turn-timer end.** A bug I found in my own report: waits had been stacking (turn timer 0.5 s, then the Dispatcher's own wait), making real waits about 0.5 s longer than designed (update DL). [Measured, then fixed, then Simulation]
> **Current app (read this first):** the speed setting (Very fast 0.3 s, Fast 0.4 s by default, Normal 0.5 s, Slow 1 s, Very slow 2 s, or custom) is the real start: the page shows when the sentence goes to translation after you stop (Very fast and Fast are 0.1 s and 0.2 s of quiet plus about 0.2 s the speech recogniser needs; the tooltip says so). The call no longer lengthens it by itself (point 5 is off; it stays in the code and tests), and only a sentence that stops on a word like "and" or "can you tell me" waits 0.8 s more. Why: an extra hidden wait made the pause on the page untrue. Points 4 and 6 below describe the earlier Fast / Normally / Slowly design.

4. **The person chooses how they speak**: Fast / Normally / Slowly, because pausing is personal (speaker-specific, persists across languages) and slow speakers have a wider range of pauses (Demol et al. 2007). Slowly also suits second-language speakers, who pause more. [Source]
5. **The call learns.** After a cut (the speaker carries on right after a sentence that looked unfinished) the wait grows by 0.8 s (up to 3 s) and fades by 0.3 s per clean sentence. After the second cut the page offers once to switch to a longer setting. [Choice, behaviour covered by tests]
6. **Measure the cuts.** The Developer panel's "Possible cuts" counts them ("likely": looked unfinished; "maybe": looked finished, often just the next sentence). Because speed numbers alone looked best exactly when a sentence had been cut.

**The numbers (English, seconds):**

| Setting | Wait after you stop (what you feel) | Longest pause still joined, text looks finished | …text looks unfinished |
|---|---|---|---|
| Fast | 0.8 | 0.6 | 1.4 |
| Normally | 1.0 | 0.8 | 2.0 |
| Slowly | 1.9 | 1.7 | 3.8 |

Hindi and Telugu: +0.2 s times the setting on the first wait, because their recogniser may never write a full stop, so no text clue exists and only the first wait protects the sentence. This is **not** a claim that Hindi speakers pause longer; I found no such study. [Choice, reasoned in `docs/PAUSE_RESEARCH.md`]

**Why these values, in one sentence each (see the coverage table in `docs/PAUSE_RESEARCH.md`):** the first wait is a tax on every sentence, so it covers about 96 % (Fast) and 99 % (Normally) of *fluent speakers' mid-sentence pauses*, and about 98 % of between-phrase pauses for Slowly; the second wait brings it to 97 to 100 %; I checked my log-normal fits against percentages the authors published and they agreed within about one point for the two task-dialogue populations. [Fit]

**Honest history to tell if asked:** after a real test showed cuts in Normally, update DO raised `FINISHED_WAIT` from 0.6 to 0.8 (Normally joins a pause up to 1.0 s; every sentence waits 0.2 s more); it is a modelled choice, not yet measured on real calls. Earlier: the multipliers 0.7 / 1.0 / 1.8 were my judgement first; the research was done afterwards to check them and to state the rule they satisfy. I also found two of my own mistakes while doing it: waits counted from the wrong moment (update DL), and a 0.2 s lag in noticing "talking again" that I had missed (update DN), so the pause actually joined is 0.2 s shorter than the delay you feel.

**What I could not do:** no Hindi or Telugu pause study exists that I could find; real recognisers' punctuation habits at mid-sentence pauses are unknown for our setup. **How to settle it:** `docs/PAUSE_RESEARCH.md` ends with a 5-minute protocol using the Possible-cuts counter.

**Other options I considered and why not now:** Pipecat Smart Turn v3.2 (a small audio model, 23 languages including Hindi, not Telugu, about 12 ms on a modern CPU, about 60 ms on a small instance) would replace fixed waits for English and Hindi; deferred because I could not test it on real audio from here and Telugu is unsupported. Sarvam's own end-of-speech setting could be tried (`SARVAM_SILENCE_MS`), off by default. [Source: `docs/COMPARISON.md`]

### One device: "I tap when I'm done"

On one device the app asks the person to tap when finished. Nothing is guessed, so a pause can never cut a sentence. This is how Google Translate's conversation mode and Pocketalk work (one button per language) [Source: `docs/ARCHITECTURE.md`]. The delay is counted from the tap, and the time taken before tapping is shown separately because it is the person's choice. The automatic mode is still available.

### Two devices: whose turn is it

The first person to speak holds the **floor**; the other's microphone is closed on the server until the translation has finished playing (plus a short echo tail, 0.35 s, which is inside the 0.1 to 0.4 s echo-tail range audio engineers quote [Source: `docs/WAIT_TIMES.md`]). Why: without it, each phone's microphone hears the other phone's speaker and the app translates its own translations. Two phones in the same room need the "same room" tick. [Simulation: `tests/test_floor.py`; not yet a timed live run]

---

## 7. Interruptions (barge-in): off, deliberately

The assignment says "ideally" allow barge-in. I switched it off for an interpreter: the listener is waiting for the meaning, and a translation that stops half way is worse than one that finishes. A voice *assistant* is different (the user is in charge of the conversation). What happens instead: the translation always finishes; whoever speaks first holds the floor; speech out of turn is not stored (a late translation loses its context), the person is told once and says it again. Pipecat supports barge-in; turning it on is configuration, but the floor logic would then have to decide what to do with a half-translated sentence. It is a known trade-off, not an oversight. [`docs/ARCHITECTURE.md`]

---

## 8. Reliability and failure handling

| Failure | What the app does | Evidence |
|---|---|---|
| Voice service fails or runs out | Next voice takes over; Piper cannot run out | [Simulation] offline test |
| Live voice cannot start or keeps failing | Call restarts on Standard and says why | [Simulation] |
| Connection drops mid-call | Page reconnects with 1, 2, 4, 8, 16, 30 s steps, 10 tries (about 3 minutes, matching the server's 180 s seat memory, `REJOIN_SECS`); the person is told to speak again; a sentence that was in flight is not half-translated | Backoff pattern: standard advice [Source]; behaviour [Simulation] |
| Microphone blocked, missing, stopped; offline; server busy; room full, expired, invalid | A plain message that says what to do, in English, Hindi and Telugu | `docs/UI_UX.md` (Hindi and Telugu wording needs a native check) |
| Free quota abuse | Max 3 sessions, a call ends after 5 minutes of silence, 4 h hard cap, 60 s connect timeout | `docs/ARCHITECTURE.md` |
| Translation provider limit | Falls back to the other provider if its key is set | [Simulation] |

No hard time limit on a call: only the idle end, so a real conversation is never cut by a clock.

---

## 9. The Developer dashboard: what it does and does not tell you

Measured per sentence: from the **real end of the speech** (the voice detector's stop minus its 0.2 s confirmation; the tap on one device in tap mode) to the **first translated sound leaving the server**, split into recognise / wait / translate / voice (Standard) or the model's own time and our deliberate hold (Live voice). Median, slowest and fastest across sentences.

* It **includes** our waiting (the largest part) and **excludes** the trip to the listener's ear; the panel adds an estimate for that (one round trip of the voice connection, read from the browser's WebRTC statistics). [Choice, labelled as estimate]
* It is **speed only**. It cannot tell whether the translation was right. Since update DM it also shows **Possible cuts**, because a sentence cut in two shows a good delay for its first half.
* A sentence is measured only if every stage was timed on the same clock; otherwise nothing is guessed. Live voice measures from the end of speech too, so the two engines can be compared.

---

## 10. Interface choices

* **Layman-simple, phone first, one design everywhere.** The main screen is the conversation; one status pill says whose turn it is; alerts float and never push the chat. [`docs/UI_UX.md`]
* **Language names in their own script** (हिन्दी, తెలుగు), page language selectable, every control a real button with visible focus, status text announced to screen readers, each text tagged with its language so Hindi and Telugu are drawn and read correctly.
* **"How I speak: Fast / Normally / Slowly"** is a person-level setting, not a technical one: people know whether they pause a lot.
* **Errors say what to do**, not what failed.
* Screenshots in `docs/screenshots` show only idle pages: a screenshot of a conversation made without a server would show invented numbers.

---

## 11. Security and secrets

API keys live only in server environment variables (a file with permission 600 on the server, and a local `.env` that is never committed or zipped). The page holds no keys, only the backend's address. Frontend host never holds backend keys. The Oracle SSH key and the DuckDNS token never leave my machine. Rooms use a random 6-character code from the browser's secure random (about a billion combinations), expire when the last person leaves, hold exactly two people. No accounts or passwords: a live link lets you join if you are first. [`docs/ARCHITECTURE.md`]

---

## 12. Testing: what exists and what does not

* **352 automated tests** (pytest) covering the Dispatcher's timing, floor rules, translation cleaning, delay measurement, fallbacks, languages, the dashboard's numbers. [Simulation]
* **Simulation scripts** drive the real Dispatcher with scripted speakers (`scripts/simulate_waits.py`, `scripts/tolerance_scan.py`) and compute research coverage (`scripts/pause_model.py`).
* A **real-browser harness** (not shipped) ran full calls against the real server with the Google service replaced by a fake.
* **Not tested with real audio from here:** real Hindi and Telugu speech, real recogniser punctuation, real phones and networks. Everything real-world comes from your Developer reports. This is stated, not hidden.

---

## 12b. Voice copy (update FK): the talking point

"The translation can be spoken in a copy of your own voice. You record 10 seconds once, before the call, and tick that it is your voice. I did not clone in the middle of the call, because
a few seconds of speech is too short and the first sentence would come out in a stranger's voice. Copies are deleted after 24 hours, a person can make 3 an hour, the server 20 a day,
and if the copy fails the normal voice speaks. It uses Sarvam's beta Instant Voice Cloning; I have only tested it with fakes, not with a real call." Say the last sentence out loud.

## 13. Honest limitations (say these first; they build trust)

1. Hindi and Telugu translation and voice quality have not been judged by a native speaker. Hindi and Telugu interface strings are mine and need checking.
2. The pause numbers come from English, Dutch and Swedish literature; no Hindi or Telugu pause study was found.
3. Sarvam vs Groq translation quality and speed have not been compared on real calls.
4. If a sentence is cut, the second half is translated without the first (by design for speed); a fix (send the first half as context after a detected cut) is on the list.
5. Delay in Normally is about 1.65 s by calculation (1.2 s wait after you stop plus about 0.45 s translation and voice from my reports); I have not yet measured it after updates DL and DO. About 1 s in total is only reachable on Fast.
6. Free-trial server ends 19 Jan 2027; Sarvam credit is shared by translation, Telugu listening and voice.
7. A conversation has exactly two people.

## 14. What I would do next (in order)

1. Run the 5-minute cut protocol with real Hindi and Telugu speakers; adjust the waits from the Possible-cuts count.
2. Native-speaker review of Hindi and Telugu strings and translations; run `scripts/compare_translation.py`.
3. Smart Turn v3.2 for English and Hindi behind a switch, A/B against the fixed waits.
4. Context-aware translation of the second half after a detected cut.
5. A paid or dedicated server and a second translation provider as an automatic backup.

---

## 15. Questions you may be asked

**Why did you choose these waits?** Section 6 and `docs/PAUSE_RESEARCH.md`: a trade-off between cutting sentences and making people wait; silence alone is unreliable, so text clues add a second wait; settings anchored to published pause distributions; the app learns; a counter measures what the papers cannot.

**How do you know they are right?** I do not claim they are optimal. They satisfy a stated rule checked against published data, and the Possible-cuts counter plus the Developer report let real calls correct them.

**Why not just use the lowest silence timeout the vendors allow?** In task dialogue 56 to 60 % of a speaker's own pauses are longer than 500 ms; it would cut sentences constantly.

**Why a text check instead of an AI turn-detection model?** I considered Pipecat Smart Turn: small, runs on CPU, but I could not validate it on real Hindi/Telugu audio from here and it does not list Telugu; I chose something I could test and explain, and kept it as the next experiment.

**What was the hardest bug?** Waits stacking: the report showed about 1.8 s of our own waiting for sentences that should have waited about 1 s. Cause: the wait was counted from the turn timer's end instead of the voice detector's stop. I found it by reading the per-stage breakdown in the Developer report, wrote a unit test that fails with the old clock and passes with the new, and kept a switch (`DISPATCH_FROM=turn`) to go back.

**What would you not trust in this project?** The Hindi and Telugu wording and voice quality until a native speaker checks them, and all delay numbers beyond the few real reports I have.

**Did you use AI to build this?** Say what is true: that you used AI assistance for design, code and research, what you reviewed and tested yourself, and that you can explain every part (this guide exists for that). Being specific and honest is stronger than being vague.

**Why are some settings in environment variables?** So a measurement can change a number without a code upload (for example `FINISHED_WAIT`, `INDIC_EXTRA_WAIT`, `DISPATCH_FROM`), and keys never enter the code.
