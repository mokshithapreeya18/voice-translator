# How long the interpreter waits, and why

> **Update DN (24 Dec 2026): read `docs/PAUSE_RESEARCH.md` first.** It explains what Fast, Normally and Slowly mean, the published pause research behind them (with percentages),
> the waits for every case, and two corrections to this page: (1) the **longest pause joined is 0.2 s shorter than the wait after you stop** (the voice detector needs 0.2 s of voice
> before it says "talking again"), so tables below that say "waits about 1.0 s" describe the delay you feel, and the pause that is still joined is about 0.8 s (Normally, English);
> (2) `INDIC_EXTRA_WAIT` is now 0.2 s in the code (it was 0.45 s in the code and 0.2 s on your server), and its reason is "a Hindi or Telugu recogniser may never write a full stop, so
> only the first wait protects the sentence", not "Hindi speakers pause longer".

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

> **Update DU (24 Dec 2026):** the default `INCOMPLETE_WAIT` is now **1.5 s** (was 1.2 s), a small, hand-picked increase after a tester reported a sentence splitting at a tiny pause in the middle of speaking. Only the extra wait for a sentence that looks unfinished changed (+0.3 s x scale); the wait after a finished-looking sentence is untouched. The tables below and in `PAUSE_RESEARCH.md` were calculated with 1.2 s, so each unfinished-sentence figure is 0.3 s x scale lower than the shipped value. It is a tuning choice, not a measured result.

Two devices and Cascading (automatic turn end). **Every wait below is counted from the moment the voice stopped** (update CK; before, the wait started again when the recogniser returned the words, so the person waited for the recogniser and then for the pause as well: Sarvam returns Telugu words about 0.8 s after the voice, so that cost almost a second for nothing). After the voice stops: voice detector 0.2 s + `AFTER_STOP_SECS` 0.2 s + `FINISHED_WAIT` 0.6 s times the speed setting.

| Setting | Scale | English sentence that ends with a full stop | Hindi / Telugu (+0.2 s x scale) | Sentence that looks unfinished (extra wait, `INCOMPLETE_WAIT` 1.2 s x scale) |
|---|---|---|---|---|
| Fast | 0.7 | about 0.96 s | about 1.1 s | + 0.8 s |
| Normal | 1.0 | about 1.2 s | about 1.4 s | + 1.2 s |
| Slow | 1.8 | about 1.9 s | about 2.2 s | + 2.2 s |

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

## Where each number comes from (24 Dec 2026, honest version)

**No wait in this app was derived from an experiment on Hindi or Telugu speakers. I searched again for such a study (pause length in Hindi or Telugu conversation) and found none; what exists is about text-to-speech pause prediction.** The research supports the *shape* (a floor near 200 ms, silence alone cannot tell a pause from an end, slower speakers need more); the numbers below are my engineering choices.

| Number | Value | Basis |
|---|---|---|
| Voice detector stop | 0.2 s | Pipecat's default and its documented recommendation. |
| `AFTER_STOP_SECS` | 0.2 s | My choice, set at the human gap of about 200 ms (Stivers et al. 2009; Heldner and Edlund 2010). |
| `FINISHED_WAIT` | 0.8 s x setting (0.6 until update DO) | My choice, raised after a real test cut a hesitant speaker; see `docs/PAUSE_RESEARCH.md`. Inside the 0.3 to 1.3 s range that voice products use (vendor defaults, not experiments). |
| `INDIC_EXTRA_WAIT` | 0.45 s in the code, 0.2 s on the live server (23 Dec report) | My choice, from "Sarvam answers about 0.8 s late and punctuates less". Since update CK the lateness is already credited (the wait counts the time the recogniser took), so this extra is now only a safety margin with no study behind it. |
| `INCOMPLETE_WAIT` | 1.2 s x setting | My choice. |
| Settings Fast / Normal / Slow | 0.7 / 1.0 / 1.8 | My choice. Slow minimum 1.7 s from the simulation (update DA), whose pause lengths are assumptions. |

What the pause research does say (for English and Swedish conversation, not Hindi or Telugu):
- Heldner and Edlund 2010: in two map-task corpora a 500 ms silence threshold fell inside 56.0 to 59.6 % of a speaker's own pauses (and after only 47.5 to 51.1 % of between-speaker gaps). A short threshold therefore cuts people off often.
- A 2026 study of 176 conversations (arXiv 2610.12802): median pause inside a turn 0.55 s.
- Campione and Veronis 2002 (five languages, about 6000 pauses): pauses over 1000 ms occur only in spontaneous speech.
- Mean pause inside a sentence: 411 ms (English), 444 ms (Korean) (arXiv 2112.08126).
- Human interpreters lag 2 to 5 s behind the speaker (ear-voice span; Seeber 2011, in arXiv 2508.07964); that review also says extremely low latency lowers interpreting quality, and that interpreters should start speaking only when a unit of meaning is complete.

What this means: about 1 s of silence after the voice stops protects most pauses inside a sentence; 0.5 s would cut about half of them in task-style talk. The extra for Hindi and Telugu has no research behind it. To lower it, test it: send Developer reports from 10 or more normal Hindi and Telugu sentences, look at "Dispatcher wait" and "why", and lower `INDIC_EXTRA_WAIT` only if none were split.

## Every other time value, and what backs it (24 Dec 2026, update DC)

Labels: **Source** = a document or study I read (listed under it); **Own data** = taken from this app's own code or tests; **My choice** = an engineering decision with no experiment behind it. Nothing here was measured on real Hindi or Telugu callers.

### Changed in update DC (the evidence contradicted the old value)
| Value | Before | Now | Why |
|---|---|---|---|
| Page reconnect after a dropped call (`MAX_RETRIES`, `retryDelayMs`) | 6 tries, 2/4/6/6/6/6 s = about 30 s in total | 10 tries, 1/2/4/8/16/30/30/30/30/30 s = 181 s | **Source:** the usual advice is to start at 0.5 to 1 s, double after each failure and stop doubling at 30 s (websocket.org reconnection guide; AWS backoff article). **Own data:** the server keeps a person's seat for `REJOIN_SECS` = 180 s, so giving up after 30 s threw away 150 s in which coming back was still possible. No random jitter on purpose (only helps with thousands of clients; this server takes at most 3 calls). |
| Reading time of the page's alerts (`readMs`) | at most 9 s | at most 12 s | **Own data:** the longest Hindi alert (15 words) needs 9.8 s by the same formula and was being cut at 9 s. Guidance for messages that disappear by themselves: at least 4 to 6 s, more for long text, and WCAG 2.2.1 asks that a time limit can be extended; people who read slowly need longer (accessibility articles; not a lab study). |

### Backed by a source
| Value | Number | Basis |
|---|---|---|
| Gemini connection (S2S) | closes by itself around 10 min; idle about 120 s | **Source:** Google Live API docs: a connection lasts about 10 minutes, a GoAway notice comes about 60 s before; audio-only session 15 min without compression. A developer report shows an idle close at about 120 s. The code reopens on the next speech (`_retire`), and `IDLE_CLOSE_SECS` 90 s closes it first. |
| "Finished? Tap here" nudge | 4 s of quiet | **Source:** phone-menu (VoiceXML) practice: no-input timeout 7 s by default, 3 to 7 s works (Nuance docs; ACIxD guideline). 4 s is inside that range. |
| `ECHO_TAIL_SECS` | 0.35 s | **Source:** a typical room echo tail is 100 to 300 ms (AEC articles; Q-SYS says 200 ms typical, 400 ms for very echoey rooms). 0.35 s covers normal rooms; a very echoey room or a slow Bluetooth speaker can exceed it, and then the text check `ECHO_MATCH` is the second defence. |
| Page notice stays 15 s | 15 s | **Source:** accessibility guidance asks for 10 s or more for text messages. |
| Silent keep-alive frame while a mic is closed | every 0.3 s | **Own data:** the recogniser closes a connection with no audio after about a minute (Sarvam docs), so 0.3 s is far inside it. Chosen small to keep the speech detector fed. |
| 8 to 10 s "nothing happened" limits (page `processing` falls back after 9 s; slow-link ping 3 s timeout, every 4 s) | 9 s, 3 s, 4 s | **Source (loose):** a person waiting for a computer loses attention at about 10 s (Nielsen's response-time limits, from memory of the classic article, not re-read today). Rest are My choice. |

### My choice (no experiment; kept because they are safe and tested, not because they are proven)
| Value | Number | Why it is what it is |
|---|---|---|
| `END_TURN_PAGE_MS` / `END_TURN_PAGE_SECS` | 0.45 s | Lets the last sound reach the server after the Stop tap. Measured in my local tests, not on real networks. |
| `END_TURN_WAIT_SECS`, `END_TURN_MORE_SECS`, `END_TURN_SETTLE_SECS` | 3.0 / 2.0 / 0.3 s | Upper limits for waiting for the recogniser after Stop. Sarvam's final text normally comes within about 0.8 s (third-party test), so these only matter on a bad day. |
| `MANUAL_FALLBACK_SECS` | 20 s | Send what was said if Stop is forgotten. |
| Forgotten-mic limits | 60 s of silence, 5 min total | Chosen after the forgotten-mic question; no source. Both can be changed with `?recidle=` and `?recmax=` in testing. |
| `IDLE_END_SECS` / `WAIT_ALONE_SECS` / `MAX_CALL_SECS` | 5 min / 30 min / 4 h | Protect the free servers from forgotten calls. |
| `REJOIN_SECS` | 180 s | Like a meeting app. The page reconnect now matches it. |
| `CUT_GAP_SECS`, `LINK_BAD_SECS`, `NOISY_AFTER`, `NOISY_PAUSE` | 2.5 / 4 / 4 / 15 s | Thresholds for a cut connection, a poor link and noise. |
| Floor, seal and hold timers (`FLOOR_*`, `SEAL_*`, `SPEECH_LINGER`, `PASS_DELAY_SECS`, `HOLD_MAX_*`, `SAVE_MAX_SECS`) | 0.5 to 60 s | Turn-keeping rules of this app. |
| Direct engine: `HANGOVER_SECS`, `TAIL_*`, `WAIT_MODEL_SECS`, `LEAD_*`, `HOLD_SECS`, `INTERIM_EVERY`, `MIC_GONE_SECS`, `UNANSWERED_SECS`, `PENDING_MAX_SECS`, `CONNECT_TIMEOUT` | 0.15 to 15 s | Tuned against the real browser and a scripted fake Google (update CZ), not against real Google. |
| Page: tip 6 s, caption 4 s, hint 20 s, accidental tap 1.5 s, finishing timers 7 / 45 / 300 s, voice-ended 1.8 s | | Screen behaviour. |
| Reading speed in `readMs` | 1.5 s + 2.5 words per second, x1.3 for Hindi and Telugu | 2.5 words per second is slower than common adult reading speed on purpose (a slow-reader margin); the x1.3 for Hindi and Telugu is a guess. |

**Not checked by any source:** the pause behaviour of Hindi and Telugu speakers (see above), and how long real Google S2S takes for a long speech.

**Update DD:** one device now uses these same waits (Fast 0.7 / Normal 1.0 / Slow 1.8 and the Hindi/Telugu extra) when it translates by itself after a pause; "I tap Stop myself" still waits for the tap (20 s safety wait). The 5 minute microphone limit restarts after every translation.


## Update DL note: where the clock starts
The waits in this document are counted from the voice detector's stop (real stop + 0.2 s). Until update DL the Dispatcher counted them from the end of
Pipecat's turn timer, 0.5 to 0.9 s later, so real waits were that much longer than the tables here. They now match. `DISPATCH_FROM=turn` restores the old clock.
