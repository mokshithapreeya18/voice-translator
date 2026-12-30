# Noise and close languages (update JJ, 30 Dec 2026)

## What was wrong
1. **Words out of noise.** A speech recogniser writes words for anything: a hum, a TV, other people, a voice from across the room. The app trusted the words (plus the recogniser's confidence) and never asked whether a person had really spoken into the microphone. When the person at the microphone was not captured (a sister far from a laptop without a headset), the room was written down as a sentence and translated.
2. **Close languages.** The language of a sentence was the recogniser's single guess (Whisper), re-read only when its confidence was low. A confident wrong guess (Spanish for Portuguese, Indonesian for Malay, Hindi for Marathi, English for Hindi written in Latin letters) went straight to translation.

## What was changed
- `evidence.py` (new): the Silero voice detector that already listens scores every 32 ms; with the microphone's own level (before the soft-voice lift) it answers "was a voice heard, and was it close?" for the 12 s before words arrive.
  - no voice at all -> the words are dropped silently (`NOT HEARD (no_voice)` in the log);
  - a voice, but quiet (across the room, a TV) and the recogniser not sure (under 0.85 confidence or fewer than 3 words) -> not translated, the person sees the "say it again" note (once per 8 s);
  - a sure, long sentence from a quiet voice is still translated; a person who is usually loud and suddenly 14 dB quieter is treated as a farther voice.
  - Speech-to-speech engine: only "no voice at all" refuses words (the model has its own rules for soft voices).
  - Knobs: `EVIDENCE_NEAR_PEAK` (1200), `EVIDENCE_MIN_SECS` (0.25), `EVIDENCE_SURE` (0.85), `EVIDENCE_WINDOW` (12), `EVIDENCE_USUAL_FRACTION` (0.2). Hooks: `EvidenceSilero` in bot.py, the raw level in `SoftVoiceBoost`, the verdict in `Narrator`.
- `langid.py` (new): word and letter lists for close languages (es/pt/it/ca, id/ms, cs/sk, no/da/sv, ru/uk/bg, hr/sl, hi/mr) and for Hindi/Telugu/Tamil in Latin letters. A word two neighbours share counts for neither. `bot.py::_settle_similar`: the whole sentence is judged; a sentence that settles it is read again in that language; one that does not is listened to again once per candidate and the better reading wins (ties go to the language the person used just before); one or two words follow the last language and cost no extra call. `conversation.pair_language` uses the same lists for English vs roman Hindi/Telugu. Knobs: `SIMILAR_REREAD` (2, 0 = off), `SIMILAR_MARGIN` (0.10).

## Measured (generated sounds, tests/test_evidence.py, qa/audio/)
Silero said "not a voice" for every one of: white, pink, brown noise, fan hum, traffic, music, typing, clicks, door slam, claps, breathing, laugh-like bursts, each at -50, -35 and -20 dB. Real speech clips (English, Indian English, Hindi, Telugu, Spanish, and a one-word "Yes") over pink noise, a fan and traffic at 20, 10 and 4 dB above the room were all accepted. Background speech (five voices mixed) at -60, -50 and -46 dB was refused; the speaker was still accepted with that background 14 dB lower.

## Limits (honest)
- A TV or a crowd as loud as a soft speaker at the microphone (about -42 dB and louder) is a voice, and level alone cannot tell it from the person. The existing echo cancel, the "speak closer" note and the headset advice still apply.
- Hindi vs Urdu spoken is the same language; only the letters differ (Urdu letters -> Urdu). Whisper "Urdu" for a Hindi pair is still sent back as Hindi (`RETRY_AS`).
- Word lists are everyday words, not a dictionary: a very short sentence of words both neighbours use is decided by the call's languages and the person's last sentences, not by the words.
- Not testable here: a real microphone (the browser pane has none), the paid recognisers (Deepgram, Sarvam, Groq Whisper) and real far-field audio. The checks use generated sounds and a stand-in recogniser; run a real call with a headset and without one to confirm.

## Test cases
| # | Case | Where |
|---|------|-------|
| 1-36 | each of 12 room sounds at 3 levels never vouches for words | test_evidence.py |
| 37-96 | 5 speech clips x 4 rooms x 3 loudness gaps are heard | test_evidence.py |
| 97 | one-word "Yes" over a fan is heard | test_evidence.py |
| 98-100 | a TV/people far behind (-60/-50/-46 dB) is not taken for the person | test_evidence.py |
| 101-102 | the person with a softer TV behind is heard; a far voice after a loud person is refused | test_evidence.py |
| 103-108 | decision rules: never connected, no voice, near voice, far voice sure and unsure, old voice | test_evidence.py |
| 109-111 | in the call: words out of noise are not shown or translated; far voice asks once; speech-to-speech only refuses "no voice" | test_evidence.py |
| 112-131 | 20 sentences in close languages decide by their words | test_similar_language.py |
| 132-139 | one or two words never overrule; shared words count for neither; pair and recent language break only ties | test_similar_language.py |
| 140-147 | roman Hindi/Telugu vs English; mixed sentences | test_similar_language.py |
| 148-154 | the wrapper: relabel and re-read, listen again per candidate, tie, one word, no neighbour, a failing re-read | test_similar_language.py |

## Other bugs found while testing the whole site
- Hindi and Telugu Settings showed nine labels in English (Microphone, Speaker, System default, Voice volume, Text size, Save conversations and its help line, Reset settings, the call hint). Added to `frontend/src/strings.js`; the page was rebuilt (`frontend/dist`).
- Tests that could not run on Windows (node file addresses, a too-long environment variable) now run; five tests that described older markup were brought up to date (history drawer, developer panel, voice chip, translator context, Reset settings reload).
- Found, not changed: `DebugPanel.jsx` keeps an unused engine filter (`engFilter`, `.eng-tabs` styles) and a "Saved" tab entry whose list is no longer drawn (the developer panel became "latency only").

## Update JK: the pause was counted twice
The voice detector needs 0.2 s of silence before it says "stopped", and Pipecat's turn timer (the person's "Wait after I pause") started only after that, so "Fast 0.2 s" waited about 0.4 s, plus whatever the recogniser still needed (Sarvam's words arrive about 0.6 s after the stop). Now the detector's silence is the first part of the pause and the timer is only what is left: `turn_timer_secs = setting - VAD_STOP_SECS` (never below 0). The pause after the voice stops equals the setting. "Very fast 0.1 s" is real too: that setting lowers the detector's own silence to 0.1 s (`vad_stop_for`), so a breath between words can end a sentence early there; the other settings keep 0.2 s. The recogniser's own time is not a pause and is still added when it is slower than the pause.

Also removed so the pause is exactly the setting: the hidden 1.7 s minimum of "Slow" (`SLOW_MIN_FINISHED`), and the extra hold for a sentence that stops mid-way ("and...", no full stop). Both only for the one-pause setting (the live app). What can still be longer than the setting is only the recogniser's own time before the words arrive.

## Update JK: what the translator is told besides the words
- **The other person's last sentence** (two devices, said in the last 2 minutes) goes in the `<context>` line as `other person: ...`, so a short answer ("tomorrow", "the red one") is understood from the question it answers. (`LatestOnly._other_said`, `make_prompt`.)
- **Words the recogniser was unsure of.** Deepgram scores every word; words under 0.6 (`UNSURE_BELOW`, 0 = off) that are in the sentence are sent as `<unsure>sun</unsure>` after the speech. The translator is told they are the likeliest mistakes and to repair them from the meaning and context, and that words not listed are probably right. This is the usual way speech-recognition error correction uses word confidences. Sarvam gives no word scores, so nothing is listed there.
- The translation prompt also gained the interpreter rules added in update JK (questions vs statements without punctuation, self-corrections, gender, tone, mixed speech, family words, numbers and spelled letters, text meant to be spoken aloud); the speech-to-speech guide got the same short version (`direct.py::guide_text`).
- Looked at and left as it was on purpose: the extra "repair the recogniser's words" model call (`ASR_REPAIR`, +0.3-0.8 s, off), and starting the voice at the first clause (`CLAUSE_VOICE`, off: joins sound less smooth). Both are one setting away if you want them.

## Update JL: translate while the person is still finishing (off by default)
Set `SPECULATE=1` in `.env` to turn it on. When the recogniser's partial text stays the same for 0.35 s (`SPECULATE_WAIT`) and has 4+ words (`SPECULATE_MIN_WORDS`), it is translated in the background with the same prompt and model. If the final text has the same words (case and punctuation ignored), the saved translation is used and the model call is skipped. If the person kept talking, the guess is thrown away. Nothing is shown or spoken from a guess. It is not used when the recogniser flagged unsure words, on the backup translator, or on the speech-to-speech engine. It only works with a recogniser that sends partial text (Deepgram); Sarvam sends none. The cost is more translator calls. Look for `SPECULATIVE:` in the log. Code: `speculate.py`.
