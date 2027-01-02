# Performance report

> **Status:** the method, the stack, the limits and one earlier real measured run are written here. The tables for the **current**
> stack are filled from real runs on the live URL with the commands below, never estimated. A row with fewer than five
> sentences says so in its Notes column.

## What is deployed (the stack these numbers belong to)

| Part | Choice |
|---|---|
| Orchestration | Pipecat 1.19.0, Python 3.12, `SmallWebRTCTransport` (WebRTC) |
| Speech to text | Deepgram Nova-3 (English, Hindi, two devices); Sarvam Saaras (Telugu, and all three languages on one device) |
| Translation | Sarvam `sarvam-105b` (reasoning off); Groq `gpt-oss-120b` as backup when a key is set |
| Voice | Sarvam Bulbul v3, then Piper (open source, on the server) |
| Second engine | Live voice: Google Gemini Live Translate (speech to speech) |
| Server | Oracle Cloud VM in Hyderabad (1 OCPU, 4 GB), Podman, Caddy with HTTPS |
| Page | React + Vite on Vercel |
| Languages | English, Hindi, Telugu, in every direction are the tested core (45 languages are selectable by default in `languages.py`; the others are much less tested) |

## How to repeat these measurements

1. Make a real call on the live URL. Speak at least 5 sentences of 5 to 15 words in each direction.
2. On the server, print the table rows from what the server measured: `podman exec translator python scripts/analyze_latency.py latency_log.csv --markdown`
3. The page's Developer panel (History drawer, then the Latency tab, then "Copy latency") gives the same numbers with the breakdown (recognition, waiting, translation, voice).

## How latency is measured

Latency is the time from the moment the voice detector heard the speaker stop to the moment the first translated sound leaves the server. It includes the short wait the app needs to be sure the sentence is finished.
The app decides after a pause (silence `PAUSE_SECS`, 0.5 s by default, then `AFTER_STOP_SECS` 0.2 s and `FINISHED_WAIT` 0.8 s (0.6 s before update DO), longer for a sentence that looks unfinished; Hindi and Telugu wait a little longer, `INDIC_EXTRA_WAIT`; all of it is explained with its research in `docs/WAIT_TIMES.md`), so the
delay a listener actually feels is longer than the number shown. Say this whenever the numbers are quoted.

- **On the server:** every sentence is logged as `LATENCY` and appended to `latency_log.csv`; the end of a call logs `SESSION LATENCY`
  (count, median, min, max). `python scripts/analyze_latency.py latency_log.csv` prints the count, median, p90, min and max per direction.
- **On the page:** the same numbers arrive on the page, which shows the median and a *Copy results* button.
- **Default wait (1 Jan 2027):** a new visitor starts on Fast, now labelled 0.4 s (the setting the figures in this report were measured at). The list shows the real start after you stop: Very fast 0.3 s, Fast 0.4 s, Normal 0.5 s, Slow 1 s, Very slow 2 s (`docs/TEST_MATRIX.md`). The first two are 0.1 s and 0.2 s of quiet plus about 0.2 s the recogniser needs (measured from a home PC; the server may be quicker).
- **Not included:** network time between the server and the listener. State this when quoting the numbers. (Versions before 21 December 2026 did not include the wait to be sure the sentence was finished, so older measurements are lower.)

**Procedure:** quiet room, headphones, one run per direction, at least 5 utterances of 5 to 15 words each, normal pace.

| Date | Direction | Sentences | Median (s) | Fastest (s) | Slowest (s) | Notes |
|---|---|---|---|---|---|---|
| 31 Dec 2026 | Hindi to English | 5 | 0.73 | 0.64 | 0.87 | Server on my PC with real services (own keys), computer-made voice through a fake microphone, measured by the app itself (`LATENCY (stop)`). Not measured from Oracle in India or with a human voice |
| 31 Dec 2026 | English to Hindi | 5 | 0.77 | 0.73 | 1.09 | Server on my PC with real services (own keys), computer-made voice through a fake microphone, measured by the app itself (`LATENCY (stop)`). Not measured from Oracle in India or with a human voice (the 1.09 s was the first sentence of the call) |
| | English to Telugu | | | | | |

### Speech-to-speech (speech to speech)

Since update DG this is measured the same way as the Standard engine: from the real end of the speaker's speech (the voice
detector's own short wait is counted) to the first translated sound. How long the person talked is not a delay and is not
in this number. The model translates while the person talks, so its first text can appear before the speaker stops; the
sound is held until the speaker pauses (see ARCHITECTURE.md). Rows written before update DG (`measured_from` = `start`)
were counted from the start of the speech and include the talking time: do not mix them in. A sentence whose end was
never seen (a long speech played in parts) is still counted from the start and says so. `python scripts/analyze_latency.py latency_log.csv` groups by engine and basis.

| Date | Direction | Sentences | Median (s) | Fastest (s) | Slowest (s) | Notes |
|---|---|---|---|---|---|---|
| | English to Hindi (Direct) | | | | | |
| | Hindi to English (Direct) | | | | | |
| | English to Telugu (Direct) | | | | | |

## Speech recognition accuracy (qualitative)

Read 5 prepared sentences per language, including numbers and proper nouns. Compare with the `HEARD:` lines in the log.

| Language | What went well | Errors seen |
|---|---|---|
| English | | |
| Hindi | | |
| Telugu | | |

## Translation quality

Note meaning, naturalness, and errors with numbers and names. Ask a fluent speaker where possible.

| Direction | Notes |
|---|---|
| English to Hindi | |
| Hindi to English | |
| English to Telugu | |

## Voice quality

| Language | Voice | Notes |
|---|---|---|
| English | | |
| Hindi | | |
| Telugu | | |

## Behaviour under interruptions and network changes

| Test | What happened |
|---|---|
| Speaking while the translation plays (barge-in) | By design, the translation is not cut off (see "Interruptions" in ARCHITECTURE.md). What is said meanwhile is not stored; the speaker is told it was not heard and says it again. Not yet measured with real speech. |
| Two devices: listener talks over the translation | |
| Wi-Fi switched off for 10 seconds, then on | |
| Microphone permission denied | |
| Speechify unavailable (voice falls back to Piper) | |

## Assignment test scenarios

Checked on the live site (31 Dec 2026 and 1 Jan 2027, English and Hindi, real calls with computer-played speech; the owner also tested Hindi and Telugu with native speakers):

| Scenario | Result |
|---|---|
| Hindi to English | Passed live in Cascading (5 of 5 sentences) |
| English to Hindi | Passed live in Cascading and in Speech-to-speech (5 of 5 each) |
| Switching direction without restarting | Controls work with no errors; the next sentence goes the new way (automated tests). Not spoken after a live switch in my last run |
| Longer sentences with numbers and proper nouns | "6:45", "Hyderabad", "7 o'clock", "2 people" kept in Cascading. Speech-to-speech misheard "leaves" as "lease" once (the speech model, not the app) |
| Interrupting during playback | By design a translation is never cut off (barge-in is off; see `docs/ARCHITECTURE.md`); out-of-turn speech is not translated and the person is told |
| Microphone permission denied | Plain message with the next step (automated tests; not re-checked live in my last run) |
| Network problems | The page reconnects by itself and says what was lost (automated tests; not re-checked live in my last run) |

## Known limitations

- Delay is at least the 0.7 s pause plus recognition, translation and voice time. Hindi and Telugu add a further wait after a pause (0.65 s by default), because their speech recognition reports words later and speakers often continue after a short pause. About 1 s is not reachable on a free setup.

### Where the delay goes (cascading engine)
Every sentence is split into four measured parts, logged as `LATENCY BREAKDOWN`, saved in `latency_log.csv` (`recognise_secs`, `wait_secs`, `translate_secs`, `voice_secs`) and shown under each sentence on the page:

| Part | What it is | Median (fill in from a real run) |
|---|---|---|
| Speech recognition | End of speech until the recogniser's words arrive | 0.35 (31 Dec 2026, 10 sentences, same run as above) |
| Waiting on purpose | The wait that stops one sentence being cut in two (depends on "Wait time") | 0.01 (31 Dec 2026, 10 sentences, same run as above) |
| Translation | Words sent to the translator until the first translated words | 0.18 (31 Dec 2026, 10 sentences, same run as above) |
| Voice | First translated words until the first sound leaves the server | 0.18 (31 Dec 2026, 10 sentences, same run as above) |

`python scripts/analyze_latency.py latency_log.csv` prints these medians and names the largest. Nothing is filled in here until it has been measured: the part that dominates is a measurement, not a guess.
- The free Render server has a small share of one processor. The server log line `LOAD:` showed the app using about 13 to 15 % of one processor while a call was running, and the server's clock running up to about 90 ms late during speech (once 216 ms). That is consistent with the voice sometimes breaking up on that server; it is not a controlled benchmark.
- Free tiers cap usage. Groq's rate-limits page (checked 2026-12-20) lists `openai/gpt-oss-120b` at 10 requests a minute and 100 a day on the free plan, so every translated sentence counts and testing uses the same daily allowance as the demo. Cartesia's free plan is 20,000 credits a month, about 1 credit per character.
- Speech recognition listens in one language at a time: with two devices each person's own, on one device the card that was tapped. Someone who speaks the other language is transcribed poorly.
- No server-side echo cancellation: use headphones, or take turns (the microphone is closed while the voice plays).
- The free server sleeps when idle; the first connection can take up to a minute.


### Historical: why two people felt slower on the earlier free Render server (not the current Oracle server)
- **Known (documented):** Render's free web service has 0.1 CPU and 512 MB RAM (https://render.com/docs/compute-plans).
- **Measured in the build sandbox (not on Render):** the audio path of one live microphone (frame handling plus the voice detector, no network, no speech recognition, no voice) used about 10.7% of one sandbox core. A closed microphone costs almost nothing because its frames are dropped. The sandbox core is not a Render core, so this shows the order of magnitude, not the real figure.
- **Reasoned, not measured on Render:** with 0.1 CPU one live microphone already uses a large part of the share, and two sessions (two voice detectors, two web connections, one voice being generated and resampled) can push the server behind real time, so everything on the page arrives late. The server prints `LOAD: busiest delay ... ms, app used ...% of one processor` every 5 seconds; a busiest delay of several hundred milliseconds or more during a two-person test means the server is the bottleneck. This is what to check before changing anything else.
- **Not the cause:** the fixed waits are the same for one device and for two, and one device uses Whisper for every language while a room uses streaming recognition for English, so the recogniser choice does not explain a gap in that direction.

### Measured run, 23 Dec 2026 (two devices, cascading, Oracle server, copied from the developer panel report)
Conditions: two devices (me speaking English, the other person speaking another language), speed "Normally", Deepgram Nova-3, Groq `openai/gpt-oss-120b`, Cartesia, 9 sentences, ping page to server 43 ms. Waits at that time: silence 0.5 s, after stop 0.2 s, finished-sentence wait 0.6 s. Small sample, one run, not a benchmark.

| Measure | Result |
|---|---|
| Delay after the speaker stopped, median | 4.29 s (mean 3.31 s, fastest 1.85 s, slowest 4.66 s) |
| English speaker, 4 sentences | 1.85 to 2.00 s each |
| Other-language speaker, 5 sentences | 4.29 to 4.66 s each |
| Speech recognition (Deepgram) | about 0.43 s on average |
| Translation (Groq) | about 0.49 s on average |
| Voice (Cartesia) | about 0.09 s on average |
| Dispatcher wait (our code) | about 0.8 s for the English speaker, exactly 3.00 s for every sentence of the other speaker |
| Server | busiest delay 5 ms, app used 19% of one processor, 2 cores |

What it showed: the services are fast (recognition about 0.4 s, translation about 0.5 s, voice about 0.1 s). The large delay was our own Dispatcher waiting 3.0 s for every sentence of the other-language speaker: the recogniser returned those sentences without a full stop, so each looked unfinished and was held for the extra "unfinished sentence" wait (2.0 s then). Fix made afterwards (update BH): when a recogniser has not used sentence punctuation at all in a call, a missing full stop no longer counts as unfinished (the words are judged instead), and the unfinished wait default is 1.2 s. Not yet re-measured.


## Long continuous speech (update KT, measured 2 Jan 2027)
One device, English to Hindi, headphones on, a 74 s recording of 7 sentences (numbers and names included) played into the page with no break longer than 0.7 s. The "First sound" column of the Latency tab, counted from when the speaker stopped, includes the time a sentence stood in line behind the voice still playing.
- **Before the fix:** 2 runs, 11 sentences: median 1.33 s, worst 2.60 s, 7 of 11 over 1 s. The cause was not the recogniser or the translator: each translated voice lasts longer than the English speech it answers, so in continuous speech the voice fell further behind, and the next sentence was only sent after the previous voice had finished (an extra gap of one translation delay).
- **The fix (update KT, widened in KU to every voice and language):** (1) the next sentence is sent one own delay (recent average, 0.25 to 1 s) before the playing voice ends, so the new voice starts when the old one ends (`EARLY_RELEASE`, nothing is cut off); (2) a sentence that stood in line, and a long sentence (over 20 words), has its voice sped up (up to 1.4 times, `CATCH_UP_*`, `LONG_*`) and it goes back to normal speed when there is no line. The speed-up is done on the audio itself (`tempo.py`, the pitch stays), so it works for every voice service and every language, not only the ones whose service has a speed setting.
- **After, English to Hindi (voice: Sarvam, own speed setting; 3 runs, 18 sentences, KT settings):** median 0.99 s, worst 1.85 s, 8 of 18 over 1 s.
- **After, English to Spanish (voice: Deepgram, speed-up in `tempo.py`; 3 runs, 18 sentences):** median 1.00 s, worst 1.64 s, 8 of 18 over 1 s. No "before" run was made for Spanish. The Hindi run with the KU speed-up gave a worse 11 sentences (median 1.34 s) on a day the services were slower (translation alone took 0.5 to 0.6 s), so run to run the spread is about 0.4 s and one run cannot prove a small gain.
- **Other languages, 2 Jan 2027, with the Sarvam credit used up (so recognition by Deepgram, translation by Groq, voice by Deepgram; not the live setup):** English to Spanish 7 sentences median 0.91 s, worst 1.32 s (no headphones: median 0.92 s, worst 1.27 s); English to French 6 sentences median 0.97 s, worst 1.96 s (second recording: median 0.89 s, worst 1.05 s); English to German (second recording) median 1.11 s, worst 1.14 s. Each is one run, so treat them as a rough picture.
- **Hindi and Telugu with the update KU speed-up and Sarvam (live setup, 2 Jan 2027, one run each unless noted):** English to Hindi, headphones: median 1.10 s, worst 1.71 s; a second run median 0.99 s, worst 0.99 s; no headphones: median 0.93 s, worst 2.26 s; second recording median 0.96 s, worst 1.03 s. English to Telugu: two runs median 1.04 s (worst 1.23 s) and 1.49 s (worst 2.09 s); second recording median 1.17 s. A sentence's own delay in those runs was about 0.9 s (recognition 0.4 to 0.5, translation 0.25 to 0.35, voice 0.12 to 0.2); what is above 1 s is the time the sentence stood in line behind the voice still playing (0.7 to 1.2 s) when the person never pauses.
- **What is left (honest):** a sentence that is not queued takes about 0.9 to 1.1 s (voice detector 0.2 + turn timer about 0.2 + recognition + translation 0.3 to 0.6 + voice 0.15 to 0.3). So "always under 1 s" is not guaranteed; the sentence right after a very long one can still take 1.2 to 1.9 s.

## A stalled translator (update KY, 2 Jan 2027)
Found with a one-device call set to English while the speaker spoke Hindi (recognised as Hindi written in Latin letters, translated into Spanish): two translations took 5.8 s and 13.9 s with nothing in the log between, and the sentences after them stood in line behind them (the "Dispatcher" row). The translation library retried silently (0.5 to 8 s per retry) and waited up to 15 s before the backup translator heard of it. Now there are no silent retries and 2.5 s of silence hands the sentence to the backup. After the change, the same test gave translations of 0.60 to 0.75 s (4 sentences). The stall did not happen again in this test, so this is a bound on the bad case, not a measured cure of its cause.

## Speaking a different language than the one chosen (update KZ, 2 Jan 2027)
Tested on one device with the real services: (1) the card says English, the translation is Telugu, and Hindi is spoken; (2) the card says Hindi, the translation is Telugu, and English is spoken. Both directions translate correctly (the page labels each line with the language really spoken). Problem found in (1): the recogniser writes the Hindi in English letters ("Ab humein doosre charan ke liye..."), and the translation model then translated the earlier sentences again (17 words in, 26 out, 7 s of voice); the next sentence stood in line behind it 7 s (felt 7.8 s). Now a sentence that looks like an Indian language in English letters is sent without the earlier sentences as context (`looks_romanized`). Same test after the change, 2 runs: 17 words in, 13 to 14 out; the wait behind the previous voice 0.3 to 1.0 s (felt 1.2 to 1.8 s, own delay 0.7 to 1.3 s).
Not solved: in (2), one sentence of 36 words (three recognised pieces) was spoken as a 26-word Telugu voice of about 14 s, and the next sentence, spoken right after it, stood in line for 8.6 s. That is the long continuous speech limit described above, not a fault of the language mix.

## English written in Telugu letters ("More languages", update KZ2)
The recogniser sometimes writes English speech in Telugu (or Hindi) letters ("ప్లీజ్ లీవ్ మహేష్ అలోన్"). The translation was still right, but the "what I said" line showed Telugu letters. Now, after the sentence has been sent on, a background check asks the model whether those letters are really English; if so the line on the page is changed to the English words (`original_fix`, at most 4 s, any failure leaves the line as heard). It runs after the send, so it adds no wait. Test on one device (English spoken, Telugu target, 2 runs of 4 to 7 sentences): first sound 0.75 to 1.16 s; real Telugu speech was left unchanged. The rare mishearing itself did not happen in those runs, so the correction is covered by tests (`test_update_kz2_...`) and not yet seen live.

## Which number to quote

Use the **median of at least five sentences per engine** from the Developer panel (Copy report). It is counted from the end of the speech to the first translated sound leaving the server; the panel also gives an estimate of when it is heard (adds the connection's round trip and playback buffer). Say which of the two you quote. In "I tap when done" mode the delay is counted from the tap.
