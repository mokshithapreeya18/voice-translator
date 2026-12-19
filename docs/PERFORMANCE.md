# Performance report

> **Status: measurements still to be collected.** This file describes exactly how each number is produced. Fill the tables
> from real runs. Do not estimate.

## How latency is measured

The bot records, for every utterance, the time from the moment the user stops speaking (as detected by VAD) to the moment the
translated voice starts. It is logged as `LATENCY ...` and appended to `latency_log.csv` (columns: time, latency_secs, source, target).

```
python scripts/analyze_latency.py latency_log.csv
```
prints count, median, mean, p90, min and max, overall and per direction.

**Procedure:** quiet room, headphones, wired or stable Wi-Fi, one run on localhost and one against the public deployment.
At least 5 utterances per direction, normal speaking pace, 5 to 15 words each.

## End-to-end latency

| Setup | Direction | Utterances | Median | p90 | Min | Max |
|---|---|---|---|---|---|---|
| localhost | en to hi | | | | | |
| localhost | hi to en | | | | | |
| localhost | en to te | | | | | |
| public URL | en to hi | | | | | |
| public URL | hi to en | | | | | |

The log also prints a per-stage breakdown (speech recognition, translation, voice) which should be quoted when explaining the median.

## Speech recognition accuracy

Method: read 10 prepared sentences per language (include 2 with numbers and 2 with proper nouns), copy the `HEARD:` lines, and count
word errors by hand. Report word error rate = (substitutions + deletions + insertions) / words spoken.

| Language | Sentences | Words | Errors | Word error rate | Notes |
|---|---|---|---|---|---|
| English | | | | | |
| Hindi | | | | | |
| Telugu | | | | | |

## Translation quality

Method: for 10 sentences per direction, a fluent speaker rates meaning (1 to 5) and naturalness (1 to 5), and notes errors with numbers and names.

| Direction | Meaning (avg) | Naturalness (avg) | Number/name errors | Notes |
|---|---|---|---|---|
| en to hi | | | | |
| hi to en | | | | |
| en to te | | | | |
| te to en | | | | |
| hi to te | | | | |
| te to hi | | | | |

## Voice quality

Subjective listening notes for each voice (clarity, naturalness, pronunciation of names and numbers).

| Language | Voice | Notes |
|---|---|---|
| English | en-US-AvaNeural | |
| Hindi | hi-IN-SwaraNeural | |
| Telugu | te-IN-ShrutiNeural | |

## Assignment test scenarios

| Scenario | Result | Notes |
|---|---|---|
| Hindi to English | | |
| English to Hindi | | |
| Switch direction mid-call without restart | | |
| Longer sentence with numbers and proper nouns | Worked in a local test (English input with a date, time and flight number) | Re-run on the public URL and record the sentence |
| Interrupt while the voice is playing | Worked in a local test: voice stopped and the new sentence was translated | Re-run on the public URL |
| Microphone permission denied | | |
| Network failure | A 10-second drop during translation recovered by itself in a local test | Longer outages and the public URL not yet tested |

## Behaviour under network fluctuation

Record here: what was tested (for example Wi-Fi off for 10 s, 30 s, switching to mobile data), what the page showed, and whether the
session recovered or needed Start again.

## Supported languages

English, Hindi (Devanagari), Telugu (Telugu script), in any direction between two different languages.

## Known limitations

See [ARCHITECTURE.md](ARCHITECTURE.md#known-limitations). Add anything new found during measurement.
