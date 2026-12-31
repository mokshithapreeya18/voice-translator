> **Update FW:** the tables below were worked out with the earlier defaults (finished-sentence wait 0.8 s, turn timer 0.5 s). On request the app now runs a turn timer of 0.2 s by default, a Dispatcher wait of about 0.1 s, and lets the person type their own timer (100 to 3000 ms). The tests that pin these tables use the old 0.8 s explicitly. Shorter waits mean a speaker who pauses mid-sentence is cut in two more often; the person can raise the timer.

> **Status:** this is the research behind the earlier two-wait design (Fast / Normally / Slowly, with the call learning). The live app now uses one wait, the speed setting, and does not learn; see the "Current app" note in `docs/INTERVIEW_GUIDE.md`.

# How the three speed settings were decided (update DN, 24 Dec 2026; waits raised in update DO)

> **Update DO (24 Dec 2026, afternoon).** After a real test the page cut a person who pauses to think while speaking, in "Normally". The cause was my own update DL: counting the wait from the real stop took away about 0.5 s of hidden tolerance. `FINISHED_WAIT` went from 0.6 to **0.8**, so Normally now joins a pause of up to 1.0 s in English (was 0.8 s) and costs each sentence 0.2 s more (the delay you feel after you stop is 1.2 s; it was 1.0 s after DL and 1.5 s before DL). Every table below is for 0.8. This is a modelled choice from the published pause distributions; it is not yet measured on real calls. The rule it follows is the one below: Normally's first wait now sits at the 90th percentile of between-utterance pauses (0.97 s).

The page asks "How I speak": **Fast**, **Normally**, **Slowly**. This page explains what each one means, what published research it rests on,
what it cannot promise, and what happens when a person does not match their setting. Every number here can be reproduced:
`python scripts/pause_model.py` (research maths, waits read from the real code) and `python scripts/tolerance_scan.py` (the real Dispatcher against scripted pauses).

**Labels used on this page.** *Source* = a study or document I read this week (listed at the end). *Fit* = my calculation from a source's published numbers.
*Simulation* = the app's own logic run against scripted speakers (not real people). *My choice* = an engineering decision no experiment backs.

## 60-second version (what to say in an interview)

A live interpreter has to guess, from silence, whether a speaker has finished or is only pausing. Wait too short and a sentence is translated in two halves;
wait too long and the listener sits in silence. This is the classic **cut-in rate against latency** trade-off in turn-taking research (Raux and Eskenazi 2008; Skantze 2021).
Silence alone cannot settle it: pauses inside a person's speech and gaps between speakers overlap in length (Heldner and Edlund 2010), so the app also reads the text
(a full stop, or a word a sentence cannot end on) and waits longer when the text looks unfinished. That gives two waits per setting.
People differ: speaking-rate research finds slow speakers use more pauses with a wider range of lengths and fast speakers drop the longest ones (Demol et al. 2007),
and pausing habits are personal and persist across languages (speaker-specificity study, Paris-Saclay). So the person chooses how they speak, and the app also learns during the call.
The settings are anchored to published pause-length distributions (fluent Dutch conversation, task dialogue in English and Swedish), not to Hindi or Telugu,
because I found no such study; the app counts possible cut sentences so that real calls can settle what the papers cannot.

## What "How I speak" means

| Setting | Meant for | What it changes |
|---|---|---|
| Fast | Speakers who talk in smooth runs and rarely stop mid-sentence | Shortest waits: translation starts soonest |
| Normally | Typical conversational speakers | Middle waits |
| Slowly | People who pause a lot to think or find a word (for example when speaking a second language, or carefully) | Longest waits: fewest cut sentences, translation starts later |

It is about **how long you pause**, not how fast the words come out. (Talking speed and pause length are different things: a fast talker can still stop to think.)
One device with "I tap when I'm done" has no guessing at all; the setting only matters when the app decides by itself.

## The evidence (Source)

| Finding | Numbers | Where from | Use in this app |
|---|---|---|---|
| People change turns fast | The most common gap between speakers is about 200 ms, in 10 languages | Stivers et al. 2009 (PNAS); Heldner and Edlund 2010 | The floor: nothing should wait less than about 0.2 s; also why long waits feel slow |
| Pauses inside a turn and gaps between turns overlap | Task dialogue: median pause 580 ms (English) and 640 ms (Swedish); 56.0 % and 59.6 % of pauses are over 500 ms; 27.7 % and 31.0 % over 1000 ms. A 500 ms silence threshold also catches 47.5 to 51.1 % of between-speaker gaps | Heldner and Edlund 2010, Table 7 and Section 4.3 | A clock alone cannot tell "paused" from "finished"; a 500 ms wait would cut about half of such pauses; read the text too |
| Pauses inside an utterance are short, between utterances longer | Dutch conversation: within an utterance mean 300 ms, median 280, SD 210; between utterances of one turn mean 520, median 450, SD 380 | ten Bosch et al. 2005, as listed in Heldner and Edlund 2010, Table 2 | Population P1 (fluent mid-sentence pauses) and P2 |
| Three kinds of pause | Brief under 200 ms, medium 200 to 1000 ms, long over 1000 ms; the long ones occur only in spontaneous speech. In spontaneous French 2.8 % of pauses were over 2000 ms, none in read speech | Campione and Véronis 2002 (about 6000 pauses, five languages) | Why a wait of about 1 s handles the "medium" pauses and the unfinished-sentence wait exists for the "long" ones |
| Pause length is roughly log-normal | The logarithm of pause length is well approximated by a bi-Gaussian, at slow, normal and fast speaking rates (4 hours of read speech, six European languages) | Demol, Verhelst and Verhoeve 2007 | Justifies fitting log-normal curves |
| Slow and fast speakers differ in the tail | Slow speech: more pauses and a wider range of lengths. Fast speech: fewer pauses, the longest dropped | Demol et al. 2007 | Why there are three settings, and why Slow is longer than Normal by a lot rather than a little |
| Pausing is personal | Number and length of pauses are speaker-specific, and stay so when the same people speak a second language | Speaker-idiosyncrasy study (LISN, Paris-Saclay); second-language reading studies | Why the person sets it, and why the app also learns inside the call |
| Second-language speakers pause more | More pauses, slower speech; mid-clause pause rate is what separates first from second language | Trouvain et al. 2016; Studies in Second Language Acquisition 2023 | Many of our users speak English as a second language: the Slowly setting exists for them |
| Products use two waits | LiveKit: a minimum delay 0.5 s and a maximum 3.0 s after a turn-detector model decides how likely the turn is over | LiveKit docs (current) | Same shape as ours: short wait when the sentence looks finished, long when it does not |
| Adaptive thresholds beat fixed ones | Using dialogue features to set the wait cut average latency by up to 24 % at the same cut-in rate | Raux and Eskenazi 2008 | Why the wait depends on the text and on what this call has taught us |

**Not found:** a published pause-length distribution for Hindi or Telugu conversation. One 25-minute study of hesitations in Urdu/Hindi dialogue exists (Interspeech 2022) but I did not
use it: it reports filler words, not the pause-length distribution I need. Demol et al. say long pauses follow similar strategies across the six languages they studied, which is
the only (indirect) support for using the same pause tolerance for Hindi and Telugu as for English.

## Method (Fit)

1. Fit a log-normal curve to each published population (from mean and SD, or from median and mean).
2. **Check the fit against numbers it was not fitted to.** The two task-dialogue populations were fitted from median and mean, then compared with the authors' own percentages of pauses over 500 ms and over 1000 ms:

| Population | Published | Fit says |
|---|---|---|
| P3 Task dialogue, English (n = 12,002) | 56.0 % over 500 ms, 27.7 % over 1000 ms | 56.5 % and 27.3 % |
| P4 Task dialogue, Swedish (n = 1,496) | 59.6 % over 500 ms, 31.0 % over 1000 ms | 60.4 % and 31.6 % |
| P1 Fluent mid-utterance (Dutch), fitted from mean 300 and SD 210 | median 280 ms | median 246 ms (12 % lower) |
| P2 Between utterances in a turn (Dutch), fitted from mean 520 and SD 380 | median 450 ms | median 420 ms (7 % lower) |

The first two agree within a point. The Dutch fits put the middle a little too short, so they are slightly **optimistic** about short waits; the tail, which is what matters, comes from the SD.

3. For each setting, read the real waits out of the real Dispatcher and ask what share of each population is shorter than the wait (= would be joined, not cut).

Share of pauses shorter than a given length, from the fits:

| Population | 90 % | 95 % | 99 % | 99.9 % |
|---|---|---|---|---|
| P1 Fluent, inside an utterance (Dutch conversation) | 0.55 s | 0.69 s | 1.07 s | 1.73 s |
| P2 Between utterances within a turn (Dutch conversation) | 0.97 s | 1.23 s | 1.92 s | 3.17 s |
| P3 Task dialogue, all pauses (English) | 1.85 s | 2.56 s | 4.74 s | 9.45 s |
| P4 Task dialogue, all pauses (Swedish) | 2.12 s | 2.97 s | 5.62 s | 11.48 s |

**Caution about the populations.** All include the pause between two *sentences*, which does not matter to us (two sentences translated apart is fine). So these curves are cautious for
the pauses that do matter (inside a sentence). They are Dutch, English and Swedish, not Hindi or Telugu. P3 and P4 are map-task dialogues in which people were thinking hard: that is the
"hesitant speaker" picture.

## Two numbers per wait (Simulation, read from the real code)

For each setting there are **two** times, and they are different things:

* **Wait after you stop** = how long after your voice really stops before the sentence is sent. This is what you feel as delay.
* **Longest pause joined** = the longest silence in the middle of your sentence that the app still treats as the same sentence. It is **0.2 s shorter** than the wait after you stop, because the
  voice detector needs 0.2 s of voice before it reports "talking again" (Silero `start_secs` 0.2), while the wait is counted from its stop report. I missed this until update DN; the
  earlier pages of this project quoted the first number as if it were the second. The scan below measures the second one.

Longest pause joined (`tolerance_scan.py`, one sentence, pauses tried in 0.1 s steps; steps are rounded down, so read "0.6" as "0.6 to 0.7"):

| Setting | English: full stop at every pause (worst case) | English: full stop only where a sentence ends | Hindi or Telugu: recogniser never writes a full stop | Wait after you stop (English, worst case) |
|---|---|---|---|---|
| Fast | 0.7 s | 1.6 s | 0.9 s | 1.0 s |
| Normally | 1.0 s | 2.2 s | 1.2 s | 1.2 s |
| Slowly | 1.7 s | 3.8 s | 2.0 s | 1.9 s |

* *Full stop at every pause*: the recogniser (Deepgram) writes a full stop wherever you pause, so the text always looks finished: only the **first** wait protects the sentence. This is the worst case.
* *Full stop only where a sentence ends*: the text of a half sentence looks unfinished, so the **second** wait (first plus 1.2 s times the setting) applies.
* *Never writes a full stop* (some Hindi and Telugu output): the app cannot tell, so every text is treated as finished and only the first wait protects it. **This is the reason Hindi and Telugu get +0.2 s (times the setting) on the first wait**
  (`INDIC_EXTRA_WAIT`, now 0.2 s in the code as well as on your server). It is not a claim that Hindi speakers pause longer: there is no such evidence.
* In the scan, Telugu's second wait is longer (up to 2.3 s for Fast) because Sarvam's words arrive about 0.8 s after the voice and a sentence is only judged once its words are here. That is a side effect, in the safe direction.

## What each setting covers (Fit + real code)

First wait = the longest silence joined when the text looks finished; second = when it looks unfinished. Share of each population joined, "first / second":

| Setting | first | second | P1 fluent mid-utterance | P2 between utterances | P3 task dialogue (English) |
|---|---|---|---|---|---|
| Fast | 0.76 s | 1.60 s | 96.3 % / 99.8 % | 81.8 % / 98.0 % | 61.8 % / 86.9 % |
| Normally | 1.00 s | 2.20 s | 98.7 % / 100.0 % | 90.8 % / 99.4 % | 72.7 % / 93.0 % |
| Slowly | 1.70 s | 3.86 s | 99.9 % / 100.0 % | 98.4 % / 100.0 % | 88.3 % / 98.2 % |

**The rule the values follow (and the honest history).** The multipliers 0.7, 1.0 and 1.8 were my engineering choice first. This analysis then checked them, and they satisfy this rule, which is the explanation to give:

> The first wait is a tax on **every** sentence (a finished sentence waits it out even when the speaker really is done), so it is set by the *fluent* speakers' mid-sentence pauses: about 96 % of them for Fast and about 99 % for Normally (with the first wait at 0.6 s these were 93 % and 97 %).
> The long tail is handled by the **second** wait (about 99 to 100 % of fluent and conversational pauses), by the **Slowly** setting (98 % of between-utterance pauses and 88 % of hesitant task-dialogue pauses on the first wait alone), and by what the call learns.

Until update DN I had not pushed Normally's first wait up to the 90th percentile of between-utterance pauses (0.97 s), because that costs every sentence about 0.2 s to protect against pauses that mostly sit between sentences, where a split is harmless. A real test then showed cut sentences in Normally, so update DO did exactly that (first wait 1.00 s, 90.8 % of between-utterance pauses joined). The price is 0.2 s on every sentence. If real calls still show cuts, the next step is not a longer wait for everyone: it is a smarter end-of-turn signal (see `docs/ROADMAP.md`).

## Every case: who is speaking, what the setting is (Fit)

Chance that **one** mid-sentence pause is longer than the first wait (the sentence is cut), English, worst case (text always looks finished):

| Kind of speaker | Fast | Normally | Slowly |
|---|---|---|---|
| P1 fluent conversation | 3.7 % | 1.3 % | 0.1 % |
| P2 pausing between phrases | 18.2 % | 9.2 % | 1.6 % |
| P3 hesitant, thinking hard | 38.2 % | 27.3 % | 11.7 % |

With the **second** wait (text looks unfinished) the same cells are: P1 0.2 / 0.0 / 0.0 %, P2 2.0 / 0.6 / 0.0 %, P3 13.1 / 7.0 / 1.8 %.

### What a cut looks like, and what happens next

1. The first half is translated and spoken. The second half is translated as a new sentence on its own (the translator is given only the newest words, by design: see `LatestOnly` in `docs/ARCHITECTURE.md`), so a fragment can come out clumsier than the whole sentence would have.
2. The server sees you start again right after, and counts it: **Possible cuts** on the Developer panel ("likely" if the first half looked unfinished; "maybe" if it looked finished, which is often just your next sentence).
3. The wait for the rest of this call grows (`learned`): +0.8 s after a likely cut (+0.5 s, half applied to the first wait, after a finished-looking one), at most 3 s, fading by 0.3 s each time a sentence is not followed by more within 4 s.
4. After the **second likely cut** in a call the page offers, once, to switch to the next setting up ("Being translated before you finish? Set 'How I speak' to 'Slowly'").

Waits (first / second, English, seconds of silence joined) as the call learns from cuts:

| Setting | no cut | after 1 likely cut | after 2 | after 3 | after 4 or more (cap 3.0) |
|---|---|---|---|---|---|
| Fast | 0.76 / 1.60 | 1.16 / 2.80 | 1.56 / 4.00 | 1.96 / 5.20 | 2.26 / 6.10 |
| Normally | 1.00 / 2.20 | 1.40 / 3.40 | 1.80 / 4.60 | 2.20 / 5.80 | 2.50 / 6.70 |
| Slowly | 1.70 / 3.86 | 2.04 / 5.00 | 2.44 / 6.20 | 2.84 / 7.40 | 3.14 / 8.30 |

So a Fast speaker who gets cut once already has a second wait (2.80 s) above the 99th percentile of between-utterance pauses (1.92 s), and a first wait (1.16 s) between the 90th and 95th (0.97 s and 1.23 s). The price of learning: that wait is paid by every later sentence in the call until it fades.

### Other corner cases

| Case | What happens | Why |
|---|---|---|
| Text ends on a word a sentence cannot end on ("and", "because", "और") | +0.6 s times the setting on top of the second wait, even if a full stop was written | Syntax tells more about the end of a turn than silence does (De Ruiter, Mitterer and Enfield 2006, "Projecting the end of a speaker's turn"; from my knowledge of that paper, not opened this week) |
| Pause longer than the second wait (over 3.9 s even in Slowly) | Cut; counted; wait grows | Nothing sensible waits longer: LiveKit's own maximum is 3.0 s |
| Recogniser slow (Sarvam words about 0.8 s after the voice) | The time already spent waiting for the words counts toward the wait | Otherwise you wait for the recogniser and then again for the pause (update CK) |
| Recogniser never writes a full stop | Only the first wait applies; Hindi and Telugu get +0.2 s times the setting | See above |
| One device, "I tap when I'm done" | No guessing: the tap ends the turn; the setting does not matter | You said you were finished |
| Two devices | Same waits; the other person's microphone stays closed while your held sentence is waiting, so your sentence is not thrown away as out of turn | Floor logic, `docs/ARCHITECTURE.md` |
| Live voice engine (Gemini) | Different: the model translates as you talk; the setting scales how long its voice is held back (1.0 s times the setting) and when a bubble closes | `docs/WAIT_TIMES.md` |

## What this cannot promise

* Nothing here was measured on real Hindi or Telugu speakers; it is the English, Dutch and Swedish literature plus simulation.
* The simulations use scripted speakers whose pauses are exact; real people vary. The scripted recogniser delays (Deepgram 0.2 s, Sarvam 0.8 s) came from your own Developer reports, not from a controlled test.
* How often a recogniser writes a full stop in the middle of a sentence is unknown for our setup. It decides how often the "worst case" row applies. The **Possible cuts** counter is how to find out.

## How to settle it with real calls (5 minutes)

1. Say 10 sentences normally, in each language you care about, on automatic (not tap), setting Normally.
2. Say 5 sentences where you stop to think in the middle ("I would like to… [1 s] …book a table").
3. Developer panel, Copy report. Look at **Possible cuts**, "likely": 0 or 1 is fine; 2 or more means Normally is too short for you: choose Slowly, or raise `FINISHED_WAIT` on the server (default 0.8 since update DO).
4. If nothing is ever cut and the delay feels long, lower it (Fast, or `FINISHED_WAIT=0.6`).

## Sources (all opened this week unless stated)

* Stivers et al. 2009, "Universals and cultural variation in turn-taking in conversation", PNAS (listed in `docs/WAIT_TIMES.md`, not re-opened today).
* Heldner and Edlund 2010, "Pauses, gaps and overlaps in conversations", Journal of Phonetics 38: 555-568. staff.fnwi.uva.nl/r.fernandezrovira/teaching/cosp/cosp2016/docs/HeldnerEdlund2010.pdf (Tables 2 and 7, Section 4.3).
* Campione and Véronis 2002, "A large-scale multilingual study of silent pause duration", Speech Prosody 2002. mail.sprosig.org/sp2002/pdf/campione-veronis.pdf
* Demol, Verhelst and Verhoeve 2007, "The duration of speech pauses in a multilingual environment", Interspeech 2007 (abstract only). isca-archive.org/interspeech_2007/demol07_interspeech.html
* ten Bosch, Oostdijk and Boves 2005, "On temporal aspects of turn taking in conversational dialogues", Speech Communication (numbers taken from Heldner and Edlund's Table 2, not the paper itself).
* Raux and Eskenazi 2008, "Optimizing Endpointing Thresholds using Dialogue Features in a Spoken Dialogue System", SIGdial (abstract: up to 24 % lower latency at the same cut-in rate). aclanthology.org/W08-0101
* Skantze 2021, "Turn-taking in Conversational Systems and Human-Robot Interaction: A Review" (overview; silence thresholds trade interruptions against delay).
* Trouvain et al. 2016, pausing in first and second language (coli.uni-saarland.de/~moebius/documents/trouvain_etal_sp2016.pdf); Studies in Second Language Acquisition 2023, mid-clause pausing in first and second language speech.
* "Speaker-idiosyncrasy in pausing behavior: evidence from a cross-linguistic study" (hal-02271346, LISN, Paris-Saclay).
* LiveKit turn-taking documentation (docs.livekit.io/agents/logic/turns/tuning): minimum endpointing delay 0.5 s, maximum 3.0 s.
