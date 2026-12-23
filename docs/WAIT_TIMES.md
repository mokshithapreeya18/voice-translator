# How long the interpreter waits, and why

The app has to guess one thing in a live conversation: **has the person finished, or are they only pausing?**
Cut in too early and a sentence is translated in halves. Wait too long and the other person sits in silence.
This page lists every wait in the app, what it is based on, and which numbers are research and which are engineering choices that need measuring.

## What the research says

| Finding | Source | What we take from it |
|---|---|---|
| In 10 very different languages, the most common gap between one speaker finishing and the next starting is about 200 ms (average gaps differ by language, but all aim to minimise silence and overlap). | Stivers et al. 2009, PNAS, [pubmed.ncbi.nlm.nih.gov/19553212](https://pubmed.ncbi.nlm.nih.gov/19553212/) | Humans are fast. A translator that waits seconds feels slow, so the floor for any wait is about 0.2 s. |
| Same result in three conversation corpora: the most common between-speaker interval is a gap of about 200 ms. Pauses inside one speaker's turn and gaps between speakers overlap in length. | Heldner & Edlund 2010, J. Phonetics 38, [PDF](https://staff.fnwi.uva.nl/r.fernandezrovira/teaching/cosp/cosp2016/docs/HeldnerEdlund2010.pdf) | **Silence length alone cannot tell "paused" from "finished".** The app therefore also looks at the words (full stop, a word a sentence cannot end on) and not only at the clock. |
| Second-language speakers pause more often and for longer inside a clause, but their pauses at clause boundaries are similar to native speakers. | Studies in Second Language Acquisition 2023 (mid-clause pausing), [Cambridge](https://www.cambridge.org/core/product/FFE4407BEAF2A0E55D4D797C9AFE80DD/core-reader); Bosker et al. 2012 use a 250 ms threshold for "a pause", [MPI](https://www.mpi.nl/publications/item_2055425) | Many users here speak English as a second language, or switch between Hindi and English. They need a longer "slow" setting. |
| Older speakers show longer and more frequent pauses and slower speech. | Review in [PMC8632482](https://pmc.ncbi.nlm.nih.gov/articles/PMC8632482); Korean corpus study, [KoreaScience](https://koreascience.or.kr/article/JAKO202211039251772.page) | Same: a "slow" setting must exist, and the app must learn from a speaker who keeps carrying on. |
| Voice-assistant products use silence timeouts of roughly 0.3 to 1.3 s. Deepgram's own example is 300 ms endpointing plus a 1000 ms utterance-end message; AssemblyAI's speaker-label defaults are 640/768 ms; Vapi's "balanced" maximum is 1280 ms; NVIDIA NeMo's Pipecat setup uses a 1.2 s stop time. | [Deepgram](https://developers.deepgram.com/docs/endpointing), [AssemblyAI](https://www.assemblyai.com/docs/universal-streaming/turn-detection), [Vapi](https://docs.vapi.ai/customization/voice-pipeline-configuration), [NVIDIA](https://docs.nvidia.com/nemo/labs-voice-agent/about/core-concepts/speech-pipeline/turn-taking-backchannels) | These are vendor defaults, not independent measurements. They show the usual range, not the right value for Hindi or Telugu speakers. |

**Not found:** a published study of pause lengths for Hindi or Telugu conversation. We did not invent one. The app keeps an extra wait for Hindi and Telugu (below) because recognisers for those languages answer later and punctuate less, which is an engineering observation from our own Developer reports (recognition about 0.8 s after the voice for Sarvam), not a linguistic finding.

## Every wait, with its number

Two devices and Cascading (automatic turn end). **Every wait below is counted from the moment the voice stopped** (update CK; before, the wait started again when the recogniser returned the words, so the person waited for the recogniser and then for the pause as well: Sarvam returns Telugu words about 0.8 s after the voice, so that cost almost a second for nothing). After the voice stops: voice detector 0.2 s + `AFTER_STOP_SECS` 0.2 s + `FINISHED_WAIT` 0.6 s times the speed setting.

| Setting | Scale | English sentence that ends with a full stop | Hindi / Telugu (+0.45 s x scale) | Sentence that looks unfinished (extra wait, `INCOMPLETE_WAIT` 1.2 s x scale) |
|---|---|---|---|---|
| Fast | 0.7 | about 0.8 s | about 1.1 s | + 0.8 s |
| Normal | 1.0 | about 1.0 s | about 1.45 s | + 1.2 s |
| Slow | 1.8 | about 1.5 s | about 2.3 s | + 2.2 s |

- A sentence that ends on a word it cannot end on ("and", "because", "is") waits a further 0.6 s x scale. Never more than 6 s in total.
- If the speaker carries on right after a translation, the app adds to the wait (`learned`, up to 3 s, half of it for a finished-looking sentence). So a slow speaker is not cut again and again. Since update CK it also fades by 0.3 s each time a sentence is NOT followed by more within 4 s, so a quick stretch of talk does not slow the rest of the call.
- Your server shows "extra for non-English 0.2 s" in the report: that is `INDIC_EXTRA_WAIT` in your server env (the code's own default is 0.45 s).
- Why this shape: about 0.2 s is the floor (humans), 0.5 to 1.3 s is where products land, and the longer values exist for the speakers the research says pause more. **The exact numbers are engineering choices inside that range, not results of a study.** The Developer report records the "why" of every wait, so they can be checked against real calls.

One device (manual: you tap Stop). Nobody has to guess, because you said you were finished.
- The page sends "end of turn" **0.45 s** after the tap (it was 0.7 s). The tap always comes after the last word, so this only has to cover sound already on its way to the server. If you ever see the last word cut, tell me: it is one constant (`END_TURN_PAGE_MS` in `App.jsx`, `END_TURN_PAGE_SECS` in `conversation.py`).
- The server then waits **only if words are still being recognised**: the voice was heard and no words arrived since, or words arrived in the last 0.3 s. It waits at most 3 s when no words have arrived at all, and 2 s when some have. When everything is already here it sends at once.
- A mic tapped by accident (nothing heard, off again within 1.5 s) does not wait at all.

Speech-to-speech (Gemini). The model translates while you talk. Its voice is held back until you have been quiet `DIRECT_HOLD_SECS` 1.0 s x scale (so the voice does not start in the middle of your sentence and close your microphone), and the written bubble closes after 1.6 s x scale of nothing, or 0.6 s after the model says it finished. These are engineering choices from tests with a fake model, not from measurements with Google, because no real speech-to-speech report has been captured yet.

## How to check these numbers with real calls
1. Technical details, Latency inspector, Saved: each sentence shows "Dispatcher wait" and the "why" line.
2. If many sentences are split in two, raise `FINISHED_WAIT` (server env) or pick "Slow". If people wait too long, lower it.
3. Only numbers from those reports go into `docs/PERFORMANCE.md`.

## A real report (23 Dec, two devices, Normal speed)
27 sentences, median 2.26 s, none within the 1.0 s goal. Per sentence: translation 0.1 s and voice 0.2 to 0.35 s, which are small. Recognition: 0.14 to 0.26 s for English (Deepgram), 0.65 to 1.12 s for Telugu (Sarvam Saaras). The wait was 1.0 to 1.5 s and was counted **after** the words arrived, on top of the recognition time. The rise from 1.0 to 1.5 s is the learned extra wait growing during the call.
After CK the same sentences should take about the wait itself (about 1.0 to 1.25 s from the voice stopping) plus 0.35 s for translation and voice, so roughly 1.4 to 1.6 s, instead of 2 to 3 s. **That is a calculation from the report, not a measurement.** To reach about 1.0 s you need the Fast setting (about 0.6 to 0.8 s of waiting): the price is that a person who pauses for 0.7 s in the middle of a sentence gets two translations. That trade-off is the one in the research above and is not removable by code.

## Checked for Fast, Normal and Slow (update DA, 24 Dec 2026)

`scripts/simulate_waits.py` drives the real Dispatcher with scripted speakers (fast: 0.25 to 0.35 s pauses inside a sentence, normal: 0.6 to 0.8 s, slow: 1.2 to 1.7 s) in English, Hindi and Telugu, for each of the three settings, with a recogniser that puts a full stop at every pause and one that puts it only at the end (and, for Hindi and Telugu, none at all). Recogniser delays: Deepgram 0.2 s and Sarvam 0.8 s after the words end (a second run: 0.5 s and 1.3 s). `scripts/simulate_waits_report.py` prints the table. **This is a simulation of the app's own logic with made-up speakers, not a measurement of real people or real recognisers.** The pause lengths are my assumptions (the research table above gives the shape, not these numbers).

Result, setting matched to the speaker (wait counted from the last word; a "split" is a sentence sent in two):

| Setting | English | Hindi / Telugu | Splits |
|---|---|---|---|
| Fast, fast speaker | 0.82 s | 1.14 s | none |
| Normal, normal speaker | 1.00 s | 1.45 s | none |
| Slow, slow speaker | 1.90 s (was 1.48 s) | 2.29 s | none (before the fix: English split a slow speaker who paused 1.7 s) |

- **Fix:** in Slow, English waited 1.28 s after the voice stopped but Hindi and Telugu waited 2.09 s. `SLOW_MIN_FINISHED` = 1.7 s now makes Slow equally patient in every language. Normal and Fast are unchanged (a test checks the exact numbers).
- A setting that does not match the speaker still splits (Fast with a slow speaker: about half of the English cases and all Hindi and Telugu cases in this simulation). That is the setting working as designed; the wait learned during a call (`learned`, up to 3 s) reduces it from the second sentence on, which this one-sentence simulation does not show.
- **Fast could go lower** (0.5 instead of 0.7 saved 0.1 to 0.2 s) but then even a normal speaker was split in 2 of 6 English cases, so 0.7 stays.
- **Not changed:** Sarvam's own 500 ms silence is fixed (it cannot be changed during a call), so for Hindi and Telugu it is the floor in every setting.
- One device is the same in all three settings: nothing is sent until the Stop tap.
