# Architecture

## The idea: two seats

Every browser that connects gets one **seat** and one full pipeline. A seat's pipeline turns that person's speech into
translated speech and hands it to the **other** seat's speaker. Two browsers in the same room are the two people of a
conversation. A seat that is not in a room is a one-device conversation: the voice comes back to the same speaker.
Audio never leaves the server between the two pipelines; it moves from one to the other inside the same process.

```mermaid
flowchart LR
  subgraph A["Person A (browser)"]
    AM[Microphone] --> AC[Pipecat client]
    AC --> AS[Speaker]
  end
  subgraph B["Person B (browser)"]
    BM[Microphone] --> BC[Pipecat client]
    BC --> BS[Speaker]
  end
  subgraph Server["Server: one pipeline per seat"]
    direction LR
    AC -- audio --> A1[STT] --> A2[Translate to B's language] --> A3[Voice] --> AH{{Handoff}}
    AH -- "translated voice" --> BI[B's injector] --> BC
    BC -- audio --> B1[STT] --> B2[Translate to A's language] --> B3[Voice] --> BH{{Handoff}}
    BH -- "translated voice" --> AI[A's injector] --> AC
  end
```

## One pipeline (per seat)

`transport.input → HalfDuplex → STT (Deepgram Nova-3 for English and Hindi; Sarvam Saaras for Telugu and for one device when its key is set; Whisper on Groq or Soniox by setting) → Narrator(original) → user aggregator (Silero VAD, 0.5 s pause ends the turn) → DropAudio → Dispatcher → Gate → LatestOnly → translation LLM (Sarvam, or Groq without a Sarvam key) → Narrator(translation) → voice → Handoff → injector → transport.output`

**Two recognisers behind one switch (two-device calls).** Telugu is heard by Sarvam Saaras, English and Hindi by Deepgram Nova-3. When both keys are set, both services are built and placed in a Pipecat `ServiceSwitcher` (manual strategy). Both connect at start; only the active one receives microphone audio (so only it is used), and a settings update reaches only the active one. A language change between the two groups sends the words heard so far, queues a `ManuallySwitchServiceFrame` for the other service, and the language update follows to it: no reconnect. If a service is unusable or a key is missing, the page is told `restart_language` and reconnects by itself (the previous behaviour). `SEAMLESS_STT=0` forces that. Verified: a unit test with stand-in services shows the audio moves after a switch; not verified with the real services (an idle Sarvam connection may be closed by the server).

`Trace` processors (log only, they change nothing) sit between these steps and write one `TRACE` line per event, so a sentence can be followed through the log.

| Piece | Job |
|---|---|
| HalfDuplex | Replaces the microphone audio with silence while a translated voice plays on this person's speaker (and for 0.35 s after), unless they use headphones. Without it the microphone hears the translation and translates it again. In pair mode (below) what is said meanwhile is kept and replayed afterwards |
| DropAudio | Stops the microphone audio after the turn detector, the last step that needs it. On a very small server this pass-through was a measurable share of the work |
| Dispatcher | Decides when a sentence goes to translation, from the recognised text. The words are kept by `Narrator`; the Pipecat aggregator's own request is dropped, because the aggregator discards recognised words when the voice detector reports "speaking" after they arrived, which a slow server makes common. A sentence is sent shortly after the pause if it ends like a sentence (. ? ! or the Hindi stop), and later if it stops mid-way (`INCOMPLETE_WAIT`, 2 s by default). That wait adapts to the speaker: the page's "Wait after I pause" choice (short 0.7x, normal, long 1.8x) scales it; a sentence that ends on a word it cannot end on ("and", "when", "और"...) waits one more second even if the recogniser put a full stop; and if the person carries on within 4 s after an unfinished sentence was sent, the wait grows by 0.8 s for the rest of the call (at most 3 s, `learned`). The total is capped at 6 s. Hindi and Telugu wait longer after a pause (`INDIC_EXTRA_WAIT`) because their recognition runs behind. While the voice detector still says the person is speaking, nothing is sent (for at most 8 s without new words). If the person carries on, the words are joined |
| Narrator | Tells both pages what was said and what it was translated into. The pages show only what the server sends, so both people see the same transcript |
| Gate | Decides which language each sentence is translated into (one device with detection: the other one than was spoken; two devices: the other person's), sets the voice to that language, and skips a translation nobody could hear to save the free quota |
| LatestOnly | A translation needs no chat history. Each request starts with "Translate into <language>:" and carries only the newest words, plus earlier words whose translation never started playing. Because the language is stated in every request, nothing has to be reconfigured when the direction changes |
| Handoff | Sends the translated voice to the other seat's injector (or back to the speaker on one device), and measures the delay |
| Injector | Sits before a seat's speaker and lets the other seat's pipeline put audio in front of it |

## Which direction?

On one device with detection, speech recognition tags each sentence with the language that was spoken. Language 1 spoken →
translate into language 2; language 2 or any other language spoken → translate into language 1. If language 2 is "Detect", it is
learned from the first sentence in a different supported language. With two devices the direction is fixed by who is speaking.
With Deepgram detection is switched off and the direction is chosen by hand. The language of a sentence comes from the speech service when it reports one (Soniox), and otherwise from the letters of the text: Devanagari is Hindi, Telugu script is Telugu, Latin is English.

## Switching languages without a restart

The page sends the RTVI client request `set-languages`: `{source, target}` on one device, `{source, room}` with two devices.
The server queues three settings updates (speech recognition language, translation prompt, voice language, also for the backup
voice). Nothing reconnects. When one person changes language, the other seat's pipeline is re-pointed too, because its target is
the first person's language.

## Interruptions

- **Nothing interrupts a translation, on either engine.** Cascading: interruptions are switched off in the turn strategies, and `LatestOnly(merge=False)` translates every sentence once. Speech-to-speech: there is no user aggregator or turn strategy in that pipeline, so nothing ever emits an `InterruptionFrame` (checked in Pipecat's source and by a test), and the voice is not cleared mid-sentence.
- **While a translation plays, the microphone is closed** (`HalfDuplex`, one device: `playing_until` plus a short tail; two devices: the floor). What is said meanwhile is **not kept**: the person is told once ("Not heard... wait, then say it again") and the microphone opens again by itself. Switch `KEEP_SPEECH=1` on to bring back keep-and-translate-later (it is off by default).
- **Before the voice starts** (the translation is still being made) the microphone stays open on one device: a speaker who pauses and carries on is not cut off, and what they add becomes the next sentence in the same direction.
- A page alert is raised for: not heard, muted while speaking, microphone stopped, weak or lost connection, offline, the other person leaving or returning, same language on both sides, and each start error. They exist in English, Hindi and Telugu (Hindi and Telugu need a native check).
- (The older `?classic=1` mode still has the headphones option that lets a person cut a translation off.)

## Voice fallback

The voices (Sarvam Bulbul, then Piper; Speechify, Cartesia and Edge are optional) sit in a Pipecat `ServiceSwitcher` with the failover strategy. When one spoken sentence produces no audio
(no key, wrong key, free allowance used up, network problem), the next voice takes over for the rest of the session. Piper runs on the server itself, so it cannot run out. That sentence is lost.
Covered by an offline test.

## Delay measurement

`Handoff` records the real end of the speech (the voice detector's stop event minus the 0.2 s it needs to be sure; on one device with "I tap when done", the tap) and the moment the first translated sound leaves the server, and sends the difference to the page and to the log. It **includes** our own waiting (that is most of it) and **excludes** the trip to the listener's ear; the Developer panel adds an estimate for that (one round trip). It is measured on the server because the listener's browser cannot know when the speaker stopped. It is speed only: since update DM the panel also counts **possible cut sentences**, because a sentence cut in two shows a good delay for its first half.

## Protecting the free quotas

`MAX_SESSIONS` (3), `IDLE_END_SECS` (300: a call ends when nobody has spoken for 5 minutes), `MAX_CALL_SECS` (4 hours, a safety net) and a 60-second connect timeout stop a visitor from using up the free quotas.
`gate.py` answers a visitor beyond the limit at once with "server busy"; a third person in a room is refused with a clear message.
`landing.py` answers `/` and `/client` with a short page that links to the app (otherwise Pipecat's generic test page would show), and `/health` for uptime monitors; both answer GET and HEAD.

## Technology choices and why

| Part | Choice | Why |
|---|---|---|
| Backend framework | Pipecat (Python) | Required by the assignment. Gives streaming audio, voice activity detection, interruption handling and service switching |
| Audio transport | WebRTC (Pipecat SmallWebRTC) | Low-delay audio both ways, echo cancellation in the browser. A TURN relay (free, from Hugging Face) lets audio cross different networks |
| Speech to text | Deepgram Nova-3 for English and Hindi; Sarvam Saaras for Telugu, and for all three languages on one device, when `SARVAM_API_KEY` is set; Whisper on Groq or Soniox by setting | Deepgram streams words while the person is still speaking and has a free credit with no card; in Pipecat's own published table its time-to-final-transcript is among the lowest of the services compared (see COMPARISON.md). Deepgram listens in one language at a time, so the direction comes from the selectors. Sarvam is made for Indian languages and can be told the spoken language live, which one device needs. Whisper on Groq is the fallback without a Sarvam key (sends each sentence after a pause, slower). Soniox was dropped because it asks for a card. The Sarvam paths are built and tested with simulated audio only |
| Translation | Sarvam `sarvam-105b` with reasoning off (Groq `gpt-oss-120b` when there is no Sarvam key) | Sarvam is trained for Indian languages, which is where Telugu and Hindi quality matters most; the choice among models is compared in COMPARISON.md and scripts/benchmark_translation.py. Not yet measured against Groq on real calls. Sarvam's free credit is shared with Telugu listening |
| Voice | Sarvam Bulbul v4 Flash first (one voice per language), then Piper (open source, runs on the server) | Sarvam's voice runs in India, so the trip is shortest; Piper needs no key and has no limit, so the app can always speak, though it sounds plainer. Cartesia's free allowance (20,000 characters a month) ran out in 2-3 days of testing; Speechify's streaming runs in US East, far from India, so it is off unless added to `TTS_ORDER`. Edge TTS is used only if nothing else is set up. Voice quality in Telugu has not been judged by a native speaker |
| Backend hosting | Oracle Cloud VM (E3.Flex, 1 OCPU, 4 GB, on the free-trial credit) running the Docker image with Podman, at a fixed free DuckDNS name with HTTPS from Caddy; Render free Web Service kept as a fallback | The free Render machine (0.1 CPU) was the measured bottleneck for two-person calls (see PERFORMANCE.md). Oracle's Always Free machines were out of capacity in the chosen region. The trial credit ends on a set date, and if the VM ever gets a new IP the DuckDNS entry must be updated: see docs/ORACLE.md |
| Frontend hosting | Vercel (Vite and React) | Free, builds from GitHub. Netlify was dropped after its free credits ran out. The page holds no secrets, only the backend address |

A separate frontend and backend is allowed by the assignment and is the simplest hosting that is free. Serving the page from the
backend would give a single URL, at the cost of a longer, riskier build, so it was not done.

## Known limitations

- Delay is the wait you chose after you stop (0.1 to 2 s; Fast, 0.2 s, is the default; the page shows exactly this wait) plus translation and voice time. The Developer panel's median over a call was 0.7 s in the Cascading runs I checked (see `docs/PERFORMANCE.md`).
- Echo is handled by closing the microphone while the voice plays, so people take turns instead of talking over the translation.
- Free tiers: Sarvam credit (watch it; translation, Telugu listening and the voice all draw on it), Deepgram free credit, the Gemini free allowance (Live voice), a free-trial server.
- A conversation has exactly two people. A third person is refused.
- Two phones side by side: each microphone can hear the other phone's speaker. Use headphones or sit apart.
- The page and its messages are in English; language names are shown in their own script.

## Two devices: who may speak (the floor)

In a two-device conversation the first person to speak holds the floor. While they speak, while their sentence is
recognised and translated, and until the translated voice has finished playing on the other device (plus a short echo
tail), the other person's microphone is closed on the server: their audio is dropped (one silent frame every 0.3 s keeps
the connection alive), and any words recognised for them are discarded. Each page is told `free`, `you` or `them` and
shows it. If both start at the same moment, the first loud frames decide; the other side may leak a few tens of
milliseconds before being closed. Loud noise that the voice detector does not call speech cannot hold the floor for more
than about 4 s. One-device mode is not affected. Not covered: two devices in the same room (the microphones hear each
other's speakers). Checked by offline tests (`tests/test_floor.py`), not yet by a timed live run.

### What is said out of turn (changed in update Y: it is NOT kept any more)
> Since update Y nothing said out of turn is stored. Late answers lost their context, so the speaker is told once ("that was not heard, say it again") and the speech is dropped. The text below describes the old keep-and-replay mechanism, which is still in the code behind `KEEP_SPEECH=1` and is still covered by tests.

While a person's microphone is closed because the other person has the floor, the server keeps what they say (up to 12
seconds, only when the loudness check hears speech, plus a short pre-roll so the first word is not lost). When the floor
is free the saved audio is played into the same pipeline a little faster than real time (two saved chunks for every live
one), so it is recognised and translated like anything else, and the person holds the floor while that happens.
This works with or without headphones, because the browser removes the speaker's sound from the microphone (echo cancellation). Two devices in one room cannot work this way (each microphone also hears the other person talking), so the page has a "same room" tick box that turns keeping off.
The listener also gets the speaker's words as live captions (at most two updates a second), since they cannot hear the
speaker, only the translation afterwards.

### When the translation request is sent
A request is sent after the voice detector reports the end of speech plus a wait that depends on the text and on the person's "How I speak" setting
(Fast 0.7, Normally 1.0, Slowly 1.8): a sentence that looks finished waits the **first wait**, one that looks unfinished waits the first plus the **second** wait,
and what the call has learned about this speaker (`learned`) lengthens both. The exact numbers, the published research behind them, the cut-in risk for every
kind of speaker and setting, and the simulations are in `docs/PAUSE_RESEARCH.md` (older detail in `docs/WAIT_TIMES.md`). Two numbers matter and are not the same:
the *wait after you stop* (what you feel: 0.8 / 1.0 / 1.9 s in English) and the *longest pause that is still joined* (0.6 / 0.8 / 1.7 s, 0.2 s less because the voice
detector needs 0.2 s of voice to say "talking again"). A longer pause is translated as two parts, (in the live app the pause you chose is the whole wait and the call does not lengthen it by itself; the learning described in `docs/PAUSE_RESEARCH.md` is off).

### Room codes
A code is 6 random characters (browser secure random, 32 symbols, about a billion combinations). Only the person who
starts a conversation can create a room; a visitor with an old or guessed code is refused ("room_gone"), and a room
disappears when its last person leaves, so an old link stops working. A room holds exactly two people. The host's code is
not kept in the address bar, so reloading the page makes a new code. There are no accounts or passwords: anyone who has a
live link can join if they arrive before the invited person.

### Echo guard (two devices)
Words recognised on a device that repeat (60 % or more of three or more words) the translation just played on that same
device within 40 s are ignored and logged, so a microphone that hears its own speaker cannot send the translation back to
the person who said it. The same check runs on one device in pair mode, where the recogniser detects the language
and so the echo is transcribed in the same language as the translation that was just played.

### Real-life matrix (two devices)
| Situation | What the app does |
|---|---|
| Separate places, headphones | Nothing is filtered: microphones stay open, what is said out of turn is kept |
| Separate places, speakers | The browser's echo cancellation plus the echo guard (text check) keep the translation from being sent back; out-of-turn speech is kept |
| Same room ("same room" ticked) | Microphones close while the other device's speaker plays, and nothing is kept out of turn, because each microphone also hears the other person |

## Safety nets for the free tier

- **Backup model.** `LatestOnly` remembers the request being translated. If Groq answers with a rate-limit or quota error, it sends an `LLMUpdateSettingsFrame` that changes the model to `GROQ_BACKUP_MODEL`, then sends the same request again. New calls start on the backup for 6 hours afterwards. Tested with simulated errors; a real limit has not been hit.
- **Reconnect.** The page retries up to 3 times (after 2, 4 and 6 seconds) when a call drops. It does not retry after the server ended the call because nobody spoke (the page is told with a `call_end` message), so a forgotten tab cannot keep using the free allowances. A guest whose host has gone gets "conversation ended" instead of a retry loop.
- **Per-address limit.** `SessionGate` counts new calls per address (the one the host's proxy added) and answers 429 `too_many_sessions` above `MAX_STARTS_PER_HOUR` (60; it was 20, but every reconnect and every mid-call switch such as "Other languages too" starts a call again, and two phones on one Wi-Fi share one address).

## One device: manual, tap your card to speak and tap it again when done ("solo" mode, update CD)

Real interpreters do not guess: Google Translate's conversation mode and Pocketalk have one button per language. The page shows one conversation (one colour per language) and, under it, two mics, one per language, each with its own language box. **Tap a mic, speak, tap the same mic when done.** Both mics are idle until tapped; nothing is assumed about who speaks first. The translation plays; then the other person taps their
card. There is no language detection, no automatic turn passing and no end-of-sentence guessing: a pause in the middle of a sentence
never sends half of it (the server runs the seat in `manual` mode, `patience: 3`). The microphone is open only while a card is
recording. After Stop the page sends `end-turn` 0.45 s later (so the last sound already on its way reaches the server; the server then waits for any words still being recognised) and closes the microphone 0.4 s after that. (Two devices stay automatic, with the floor rules below.)

- **Direction.** Tapping a card sends `set-languages` with that language as `source`. It applies from the next sentence.
- **Recogniser (Cascading).** One device uses Sarvam Saaras for all three languages when `SARVAM_API_KEY` is set (`PAIR_PROVIDER`;
  Whisper on Groq otherwise). It is told the language of the selected card while the call runs, with a live `config.update`
  and no reconnect. (Two devices use Deepgram for English and Hindi and Sarvam for Telugu, see below.)
- **Speech-to-speech.** Audio goes only to the connection translating into the other language, and that connection is told the
  spoken language as a transcription hint (if the service refuses the hint, it is retried without and remembered).
  The translated voice is held back until the person taps Stop. Playback starts once about 0.6 s of it has arrived, so a slow
  trickle does not play as short pieces. After Stop the stream to the model goes on as real-time silence until the model has been quiet
  for 1.2 s (at most 12 s): the model is a few seconds behind the speaker and has been reported to stop speaking in the middle of the
  translation when its input stops (Google forum reports on the same model family; a model-side truncation of the last words is also
  reported there and cannot be fixed from here). The 0.5 s of sound before the speech starts is sent as a short burst only. In manual mode the voice detector is not used for start or stop: the first real sound after a tap is the start, everything is sent, and Stop is the end (the last sound after Stop does not start a new stretch).
  By default the model copies each speaker's own voice (as when speech to speech first worked). `GEMINI_VOICE=Kore` gives one steady preset voice instead; a refused preset is dropped and the call goes on. The model is `gemini-3.5-live-translate-preview` by default; `GEMINI_MODEL=gemini-4-live-translate` tries the newer one.
- **A translation is never cut off, and the app never translates its own voice.** While the voice plays on this speaker (and for
  a short tail) the microphone is closed (`HalfDuplex`, `playing_until`, unless headphones are on). What is said meanwhile is not
  kept: the person is told once and says it again. Before the voice starts the microphone stays open.
- **Old modes.** The server can still do automatic detection (`mode: "pair"`) and turn passing (`alternate`); the page does not
  offer them, and they stay in the code with their tests.

## One device, automatic direction (update FI)

On one device the page starts the call in mode `pair` and sends nothing about who speaks. The listening step is ONE Deepgram Nova-3 multilingual connection
(`language=multi`, the two chosen languages as `language_hint`s; `AUTO_STT=sarvam` is the switch to Sarvam's own detection). The direction of each sentence comes from the letters it
is written in (`pair_language`), the recogniser's label only breaks ties, and it is decided and pinned when the Dispatcher sends the sentence. Speech in neither language is not
translated (one notice). See docs/SCENARIOS.md, update FI, for what is proven and what still needs a real call.

## Languages (3 on, 22 ready)

Only English, Hindi and Telugu are offered for now (`LANGUAGES_ENABLED`, default `en,hi,te`, and `ENABLED` in
`frontend/src/languages.js`). The rest of this section describes the full table that is already in the code.

All languages live in `languages.py`: code, names, the script the translation must be written in, the free Edge voice
and one flag, `live`. The page has the same list (`frontend/src/languages.js`); a test fails if the two drift apart.

- **Speech recognition per call.** One device uses Sarvam (all three languages, told which one is spoken; Whisper on Groq without a Sarvam key). Two devices use Deepgram when `live` is true for the speaker's language, and Whisper with the
  language fixed otherwise. `live` is true only where Deepgram's change log mentions live support (I could not confirm
  per-language streaming support from its documentation); `DEEPGRAM_LANGS` overrides it.
- **One recogniser per call.** It is chosen when the call starts. During a two-device call the page therefore offers only
  languages handled by the same recogniser, and the server refuses a switch that would need the other one
  (`restart_needed`).
- **Who spoke (detection, not used by the page).** Whisper's language name is mapped to a code. If it names a language that is neither of the
  two (it sometimes says Nepali for Hindi), the letters of the text decide when only one of the two languages uses that
  script (`settle_language`). Two languages in the same script (for example Spanish and French) rely on Whisper alone.
- **Correcting a wrong guess (detection only).** The page has one button per language; tapping one sends `force-language`, and the next
  sentence is transcribed as that language only.
- **Voice.** Cartesia Sonic (its list covers all 25) with the Edge voice of the language as a backup. The Edge voice
  names are from memory of Microsoft's list, not tested; a wrong name only affects the backup voice of that language.
- **Not measured.** Accuracy and delay per language. Whisper is expected to be weaker on the smaller languages.


## Speech-to-speech: a second engine (speech to speech)

The Cascading engine is a cascade: recognise, translate, speak. **Speech-to-speech** replaces the three steps with one
speech-to-speech model, Google's live translate model (`gemini-3.5-live-translate-preview` by default), reached from `direct.py`. The page offers both as "Engine";
the choice is made at the start of a call (a call never switches engine halfway, except the automatic fall back below).

```
Cascading:  mic -> HalfDuplex -> recogniser -> aggregator -> Dispatcher -> Gate -> LLM -> TTS -> Handoff -> speaker
Direct:    mic -> HalfDuplex -> VADProcessor -> DirectInterpreter -> Narrator x2 -> Handoff -> speaker
```

Everything after the engine is shared: the narrators that tell the page what was said and translated, the hand-over of
the voice to the other seat, the floor (two devices), the echo protections, idle ending. `DirectInterpreter` makes the same
frames the cascading engine makes (recognised words, translated words, the voice), so none of that was rewritten.

**Why a custom connector.** Pipecat has a Gemini Live service, but it is built for conversation agents and has no setting
for the translation model (`translation_config`). `GeminiLink` uses Google's SDK directly and speaks the same protocol.

**What is different, and why**

| Topic | What the code does | Why |
|---|---|---|
| Turns | The model translates continuously and has no turns. A bubble in the transcript is closed by `Segmenter` after 1.6 s of quiet (scaled by "Wait after I pause"), or 0.6 s after the answering connection says its turn is over, and never while the person is talking | Bubbles are only a display grouping here; the voice is not cut at those points |
| Live line and silence | The translation so far is shown under the speaker's live words (and to the other person on two devices) while the speaker is still talking; it gives way to the finished bubble. If Google hears but returns no translation, or returns nothing at all, the page gets a "say it again" notice (update DP); three silent sentences in a row offer the Standard engine | A page that says "translating" and then goes quiet looks broken; the person is told instead |
| One device, two languages | Two connections, one per language, and the microphone goes to both. A connection does not translate speech that is already in its own target language (`echo_target_language` is off), so exactly one answers. The first to answer owns the bubble and a second voice is dropped | No language detection, no tapping, either person can speak at any time |
| Two devices | One connection per seat, into the other person's language | The other person's language is known |
| What is sent | Only speech (Silero VAD), with 1 s before and 1.5 s after, in 100 ms chunks. The closed microphone's silent frames are dropped | Saves the free allowance; lets a connection sit unused (the model closes it after 120 s) |
| Connections | Opened when the call starts (so a refused key shows at once), closed after 90 s unused, reopened on the next speech with the speech so far held in a buffer; replaced when the model announces it will hang up (60 min limit) | Real calls have long pauses |
| Echo | The microphone is closed while the voice plays (as in Cascading) and what is said meanwhile is kept and sent afterwards. A sentence that repeats the translation just played is dropped | Two connections hearing each other's voice would otherwise translate in a loop |
| Delay | Measured from the real end of the speech to the first translated sound (update DG), the same as the Cascading engine, so the two can be compared. Your own talking time is not counted. If no end of speech was seen (a long speech played in parts) the sentence is counted from the start and marked `start` in `latency_log.csv` (`engine` and `measured_from` columns) | The delay that matters to the listener is the wait after the speaker stops |
| Failure | Key refused, free allowance used up, model or region not available, or no first connection: the server tells the page (`engine_failed`), which restarts the call on Cascading and says why, keeping the transcript. Without `GEMINI_API_KEY` the server uses Cascading from the start and the page says so | A person in a conversation must never be left with a dead screen |

**Privacy.** On Google's free tier the audio may be used to improve its products. The page says this under the engine
choice. Without a preset voice (`GEMINI_VOICE`), the model copies each speaker's own voice for the translation.

**Not verified against the real service from the build environment** (it cannot reach Google): that the free key has
access to this model from the server's region, the real size of the free allowance, whether Hindi and Telugu input
transcripts carry a language code (the code copes if they do not, by using the answering connection), and the delay.
Tests use a fake connection that follows the documented message shapes.


## Interruptions (barge-in): a deliberate choice
The assignment says "ideally, allow interruptions while the agent is speaking (barge-in)". This app deliberately does not cut a translation off when someone speaks over it. Reason: in an interpreter, the listener is waiting for the meaning of what was just said, and a translation that stops half way is worse than one that finishes. A voice assistant is different: there the person is the one in charge of the conversation, so cutting the agent off makes sense.
What happens instead:
- The translation always finishes.
- Whoever starts speaking first holds the floor; the other person's microphone is closed meanwhile.
- If someone speaks out of turn, it is not stored or translated later (late translations lose their context). They get a short notice and a tone, and say it again when the translation has finished.
- One device: tapping the other card hands over the turn at once, and the turn also passes by itself after each translation.
Pipecat supports barge-in (interruption strategies on the pipeline); it is switched off here on purpose. Turning it on would be a configuration change, but the floor and turn logic above would then need to decide what to do with the half-finished translation. If the interviewer would rather see barge-in, say so: it is a known trade-off, not something that was missed.


### Waits and the speech-to-speech safety net
Every wait in the app, with the research behind it, is in `docs/WAIT_TIMES.md`. The speech-to-speech engine logs, per sentence, what Google received and returned; a connection that writes down the words but returns no translation is replaced, and twice in a row switches the room to Cascading (`direct.py`, `_mute_check`).


**One device (update EZ).** English and Hindi are heard by Deepgram, Telugu by Sarvam: three recognisers sit behind one `ServiceSwitcher` and the tapped card picks the active one. Set `SOLO_DEEPGRAM=0` to let Sarvam hear all three again.

### Voice choice (update FJ)
The person can pick the voice of the translation and hear a sample first. `voices.py` holds the lists (Sarvam Bulbul v4 Flash personas for en/hi/te, 30 Gemini preset voices plus "copy the speaker"), a whitelist (a name from the page is never sent to a vendor unless it is on the list), the preview maker (one short sample per voice, kept on disk so each costs once, rate limited, capped per day) and two routes: `GET /voices` and `GET /voice-preview`. The choice arrives in the connect body (`voices`, `live_voice`) or as the `set-voice` message and is applied at the start of the next sentence (Standard) or the next Gemini connection (Live voice). A voice a service refuses is dropped for the default; the sentence still goes through the existing voice failover.

## Voice copy, enrol once (update FK)

`clone.py` (middleware routes `/voice-clone/create`, `/voice-clone/<id>`, `/voice-clone/preview`) sends a checked 8 to 20 second WAV to Sarvam's Instant Voice Cloning and keeps only
the returned `svc-<uuid>` and a hash of the delete token. In a call, a sentence is read out by `MultiVoiceSarvamTTSService._speak_clone` (Sarvam `/voices/clone/stream`, raw 16-bit audio
at the service's own rate, target language set) when the SPEAKER's language has a copy; any failure before audio speaks with the normal Sarvam voice (then Piper, as before), never
silence and never a retry loop. Copies are deleted after `CLONE_TTL_HOURS`. Standard engine only: Live voice has its own "same as the speaker" voice copying.


## Backups: what takes over, and why it is the second best

| Step | Main | Backup (in order) | Why it is second best / region |
|---|---|---|---|
| Listening | Deepgram Nova-3, India endpoint (or Sarvam Saaras for Telugu) | the other of the two, if it hears the language; then Whisper on Groq | Both are streaming and the Deepgram endpoint and Sarvam run in India; Whisper answers after each pause and Groq has no India data centre, so it is last |
| Translation | Sarvam 105B (India) | Gemini 3.5 Flash-Lite (free tier), then Groq gpt-oss | A backup must be another company: the usual reason is that the Sarvam credit is gone, and Sarvam's own models share it. Gemini is strong in Hindi and Telugu; its free tier has no region choice. Groq is last: fast but outside India |
| Voice | Sarvam Bulbul v4 Flash (en/hi/te) | Piper (on the server), then Edge | Piper runs next to the app, no network trip, plain voice; Edge covers every language, Microsoft cloud, unofficial service |
| Live voice | chosen model (Gemini or OpenAI) | the other one, then Standard | same job, different company |
| Hosting | Oracle VM, Hyderabad | none (free tier has one home region); UptimeRobot only alerts | a second free India server is not available |
