# Performance report

> **Status: measurements still to be collected.** This file says how each number is produced. Fill the tables from real
> runs on the live URL. Do not estimate.

## How latency is measured

Latency is the time from the moment the speaker stops speaking to the moment the first translated sound leaves the server.

- **On the server:** every sentence is logged as `LATENCY` and appended to `latency_log.csv`; the end of a call logs `SESSION LATENCY`
  (count, median, min, max). `python scripts/analyze_latency.py latency_log.csv` prints the count, median, p90, min and max per direction.
- **On the page:** the same numbers arrive on the page, which shows the median and a *Copy results* button.
- **Not included:** network time between the server and the listener. State this when quoting the numbers.

**Procedure:** quiet room, headphones, one run per direction, at least 5 utterances of 5 to 15 words each, normal pace.

| Date | Direction | Sentences | Median (s) | Fastest (s) | Slowest (s) | Notes |
|---|---|---|---|---|---|---|
| | Hindi to English | | | | | |
| | English to Hindi | | | | | |
| | English to Telugu | | | | | |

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
| Speaking while the translation plays (barge-in) | |
| Two devices: listener talks over the translation | |
| Wi-Fi switched off for 10 seconds, then on | |
| Microphone permission denied | |
| Cartesia unavailable (voice falls back to Edge) | |

## Assignment test scenarios

- [ ] Hindi to English
- [ ] English to Hindi
- [ ] Switching direction without restarting
- [ ] Longer sentences with numbers and proper nouns
- [ ] Interrupting during playback
- [ ] Microphone permission denied
- [ ] Network problems

## Known limitations

- Delay is at least the 0.7 s pause plus recognition, translation and voice time. About 1 s is not reachable on a free setup.
- Free tiers cap usage (Groq about 100 requests a day, Cartesia 20,000 characters a month).
- No server-side echo cancellation: use headphones.
- The free server sleeps when idle; the first connection can take up to a minute.
