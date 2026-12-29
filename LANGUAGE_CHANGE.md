# Changing a language at any moment: every case and what happens

Rule for all cases: a sentence that is being translated or played is never cut off. What was already said is sent as it was said.
Anything that depends on the new language starts after that. "OD" = one device, "TD" = two devices.
Status words: BUILT = in the code and covered by the unit tests of the rules; NOT TESTED LIVE = needs two real devices and the real services.

| # | Situation when the language is changed | What happens | Mode |
|---|---|---|---|
| 1 | Nobody is talking, nothing is on its way | New language is used from the next sentence | OD, TD |
| 2 | The person is in the middle of a sentence (words heard, not sent) | The words heard so far are sent first, as said, in the old setting. A notice asks them to say the rest again (new, update EK) | OD, TD |
| 3 | Their sentence is being translated or played | It finishes the old way, never cut off. OD: it is then translated again into the new language (existing). TD: the listener's language did not change, so nothing to repeat | OD, TD |
| 4 | OD: the other (target) language changes while a sentence is on its way | Sentence finishes first, then the same words are translated again into the new language (existing) | OD |
| 5 | OD: the two cards are swapped / the other card is tapped while a sentence is on its way | The sentence finishes, the new speaker may start at once; what they say meanwhile is kept and translated right after (existing) | OD |
| 6 | TD: I change my language right after the other person spoke | Their last sentence (within 45 s, and I have not spoken since) is translated again into my new language after the first version finishes (update EJ) | TD |
| 7 | TD: the other person changes their language right after I spoke | Same, the other way round: my last sentence is translated again for them (update EJ) | TD |
| 8 | A to B and back to A within seconds | Only the newest choice counts. The sentence is only repeated if it was not already translated into the language that is finally chosen (uses the language the sentence really went into, update EK) | OD, TD |
| 9 | Both people change at the same moment | Each change repeats the other person's last sentence for the person who changed. Worst case both hear one repeat; nothing is lost | TD |
| 10 | The new language needs the other speech recogniser (Telugu with English or Hindi, two devices) | Words waiting are sent first, a sentence on its way is allowed to finish (at most 12 s), then the SERVER TELLS the page to reconnect to the same room with the new language (update EN: a message, no longer an error; in the first real test an error text "start a new call" was shown) | TD |
| 10b | Same as 10, with update EO | Telugu <-> English/Hindi no longer reconnects: both speech recognisers (Sarvam and Deepgram) are kept ready in a call with two devices and only the one that hears the microphone is switched (about a second at most). If that is not possible (a recogniser is not usable, or a key is missing, or `SEAMLESS_STT=0`), case 10 (reconnect) is the fallback. NOT TESTED LIVE: how long the idle recogniser's connection stays open on the real services | TD |
| 11 | The new language is the same as the other person's | Not allowed: an alert says so, nothing is translated, nothing is lost (existing) | OD, TD |
| 12 | The voice for the new language while a sentence is still being spoken | The voice keeps its language until that sentence has been spoken; the next sentence sets it by itself (OD existing; TD added in update EK) | OD, TD |
| 13 | I change language while the other person is speaking to me | Their words are translated into my NEW language when they are sent (the direction is fixed at that moment) | TD |
| 14 | The other person is not there (alone in the call) | The change is saved; nothing is translated until they are in (existing) | TD |
| 15 | The connection is down at the moment of the change | The page remembers the choice and sends it when it reconnects (existing) | OD, TD |
| 16 | Live voice engine (speech to speech) | The connections are moved to the new languages (existing, tested). There is no text step to repeat, so cases 4, 6, 7 do not apply: the next sentence uses the new language | OD, TD |
| 17 | The microphone is closed for a moment while the Deepgram recogniser changes language | The page shows "Switching language", then the microphone opens again (existing) | TD |
| 18 | Two quick taps on the language (or two devices changing together) | Language requests are handled one after the other (update EL). Two changes can never be half applied together | OD, TD |
| 19 | I change language while the other person is already speaking again | If they speak again before the repeat starts, the repeat is skipped (the conversation moved on); their new sentence goes into my new language | TD |
| 20 | I change to a language the other person's sentence was already spoken in | Nothing to translate (it is the same language); if it is also the language of the other person the "same language" alert shows | OD, TD |
| 21 | A language the server does not know, or the same on both sides | The request is refused and nothing changes (existing) | OD, TD |
| 22 | The language needs a reconnect while the OTHER person's sentence is on its way to me or playing to me | The reconnect waits for it too (at most 12 s), so I do not miss it (update EL) | TD |
| 23 | One device, tap-to-stop mode: the language changes while I am still holding the turn | Same as case 2: the words so far go as they were said, then "say that again" | OD |
| 24 | One device, automatic second language: a language is changed before the second one is known | The choice is saved; the first speech in the other language teaches the pair (existing) | OD |

| 25 | Live voice engine: the language changes while a sentence is being said or spoken | The old connection is kept until the sentence has been spoken (at most 15 s), then the connections move to the new language. The voice is never cut off (update EM) | OD, TD |
| 26 | The other person's last sentence was said in pieces (they paused in the middle of a thought) | The whole thought is remembered and translated again as one, not only the last piece (update EM) | TD |
| 27 | I come back (reconnect, including the reconnect for a new language) and the other person spoke while I was away | If their last sentence (within 45 s) went into a language other than mine, it is translated again into mine and played. The text catch-up of what was missed may also show the first version in my old language, so one sentence can appear twice | TD |

## Limits that remain
- A sentence more than 45 s old is never repeated (on purpose).
- After a reconnect, the written catch-up still shows missed sentences in the language they were first translated into; only the LAST sentence (case 27) is repeated in the new language.
- Everything here is built and the rules are unit-tested, but not proven with two real devices and the real services.

## What is not covered
- A sentence that was said more than 45 s ago is not repeated (it would confuse a conversation that moved on).
- Cases 6, 7, 9, 10 and 12 (TD) need two real devices and the real services to prove; only the rules are unit-tested. NOT TESTED LIVE.
- The new notice text in Hindi and Telugu needs a native speaker's check.


## Live voice (speech to speech) against every case above (update FA)

Live voice has no text step: Gemini takes audio and gives audio, so a finished sentence cannot be translated again into a new language. That is the one
real difference. Every other case is handled; this is what happens in each. BUILT = in the code. NOT TESTED LIVE = needs two real devices and Gemini.

| Case | Live voice |
|---|---|
| 1 Nobody talking | New language from the next sentence (the connections are moved when quiet) |
| 2, 23 Change in the middle of a sentence | The sentence goes on in the old setting and is spoken; a "say it again" notice is shown (added in FA, it was missing) |
| 3, 4, 5 A sentence is on its way, one device | It finishes the old way, never cut off. It is NOT repeated in the new language (needs text). One device: the notice "Language changed. Say it again." is shown so the person can repeat it (update FB). The next sentence uses the new language |
| 6, 7, 27 The other person's last sentence, two devices | NOT repeated in the new language (same reason). Their next sentence uses it |
| 8, 18 Quick changes | Only the newest choice counts; changes are handled one after the other |
| 9 Both change together | Each side moves when its sentence is spoken (at most 15 s) |
| 10, 17 Telugu with English or Hindi | Not needed: Gemini hears all three |
| 11, 20, 21 Same language / unknown language | Refused by the shared rule before the engine is involved |
| 12, 25 Voice while a sentence is spoken | The old connection is kept until the sentence is spoken, then replaced |
| 13 Change while the other person is speaking to me | Their sentence finishes in the old language; the next one uses the new one |
| 14, 15 Partner absent / connection down | Same as Standard (shared code) |
| 16 First sentence after a change | The connection is opened again, so that first sentence can be a little slower |
