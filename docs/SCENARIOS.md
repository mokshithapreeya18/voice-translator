# Real-world scenarios and limits

Status: **built** (works as designed, still to be shown on the live site), **partly**, or **not covered**.

| Situation | Status | How it is handled |
|---|---|---|
| Face to face, one phone between two people | Built | One device, two cards with a tap-to-speak button each; whoever speaks next taps theirs |
| Don't know the other person's language | Not covered | Both languages are chosen first; the app does not guess. Only English, Hindi and Telugu are offered for now |
| Someone taps the wrong card, or mixes two languages (Hinglish) | Partly | Whisper is told the tapped language, so speech in the other language is transcribed poorly until the right card is tapped. Accuracy is not yet measured |
| No headphones | Built | The microphone is closed while the translation plays, so the app does not hear and translate itself. What is said meanwhile is kept and translated right after |
| Two people on a call, each on their own device | Built | Two devices, one code. Each hears the other in their own language |
| Two phones side by side | Not covered | Each microphone can hear the other phone. Use headphones or sit apart |
| People who cannot read | Not covered | Translations are spoken, but starting needs reading. There are no spoken instructions |
| Hearing-impaired | Partly | The transcript shows both sides in both languages. There are no visual alerts |
| Slow or hesitant speakers | Partly | A pause of 0.7 s ends a turn (`PAUSE_SECS`); Hindi and Telugu wait a little longer. A sentence that stops mid-way, or one the voice detector still hears as speech, is held back. Words said after a short pause are joined to the previous words. A pause longer than the wait still splits the sentence |
| Network drop, phone locks its screen | Not covered | The call ends with a message; press Start again. A room has to be rejoined |
| Noisy place, several people on one phone | Not covered | One microphone, no speaker separation |
| More than two people | Not covered | A third person is refused |
| Free quota used up | Partly | Groq's free plan lists 100 requests a day for this model; the page shows an error. the voice falls back from Speechify to Piper by itself |

Not built, in order of value: automatic reconnect, spoken instructions, a screen that stays awake, more languages, more than two people.

## Two devices (checked offline with simulated audio and words; not yet timed on two real devices)
- One person speaks, the other tries to talk over them: the other microphone is closed, the speaker is never cut off.
- Both start at the same moment: one gets the turn; the other may leak under 0.1 s before being closed.
- The second person speaks while waiting: up to 60 s is kept and translated after the first translation has played.
- Hindi speaker with a pause of 1 to 2 s in the middle of a sentence: one translation, not two.
- Not covered: two devices in one room without headphones (each microphone hears the other's speaker).


Different speakers and talking over the translation:

- **Slow speaker who pauses in the middle of a sentence** (Built, not yet tried on real speech): Waits 2 s (normal) after text that is not a finished sentence, longer after "and"/"when"; "My speed: Long" and learning during the call extend it
- **Fast speaker** (Built): A finished sentence is sent right after the pause; "Short" shortens the other waits
- **Someone talks while the translation plays** (Built): The translation is never cut off; what is said meanwhile is kept and translated right after

Speech-to-speech (speech to speech):

- **One device, either person speaks, nobody taps** (Built, tested with a fake model, not tried with the real one): both languages are heard; whichever is not the language spoken answers.
- **Key refused, free allowance used up, region or model not available** (Built): the page says why and restarts the call on Cascading, keeping the transcript.
- **No `GEMINI_API_KEY` on the server** (Built): Cascading is used and the page says so.
- **Long pause between sentences (more than 2 minutes)** (Built): the model closes the idle connection; it is reopened on the next speech, with the first words kept in a buffer.
- **Someone talks while the translation plays** (Built): the microphone is closed meanwhile; what is said is kept (up to 60 s) and sent afterwards.
- **Speech in a third language** (Not handled specially): both connections may answer; only the first is played.

## Attack testing (adversarial checks, all offline)
What was thrown at the app on purpose, and what it does. Each line with a test name is covered by a test in `tests/`.

- **Random speech sequences into the sentence timer** (300 random runs, English, Hindi and Telugu timings, odd text such as empty strings, 500-character words and sentences ending on "and"): every word was translated exactly once and in order, nothing was left over, and no timer kept running. The fuzz script is not part of the repo.
- **Random room activity** (3,000 random join, leave, claim and release sequences across 5 people and 3 codes): a room never holds more than two people and a person is never in two rooms. This found that `Hub.join` allowed two rooms; fixed (`test_a_seat_is_never_in_two_rooms_and_a_refused_join_changes_nothing`).
- **Random text and audio into the Direct segmenter** (3,000 streams) and **hostile microphone audio** (300 streams with odd byte counts, 8 to 48 kHz, stereo, empty frames): no crashes.
- **Garbage from Google** (numbers where text should be, empty fields, half a sample of audio, missing fields): ignored, the connection stays up and the next real sentence works. This found that one bad message used to end the connection; fixed (`test_garbage_messages_from_the_model_never_break_the_call`).
- **A failing callback** (the page is gone while a delay is being reported): the translation still plays and shows (`test_a_crashing_latency_callback_does_not_kill_the_voice`).
- **Closing the call while Google is still connecting, a connection that never opens, the partner closing their tab mid-sentence, changing language mid-call**: no hang, nothing sent for an empty room, connections follow the languages.
- **A "set languages" request that is rejected** no longer changes the saved pair, and a request that is not an object is rejected, not crashed on.
- **A stranger sending a huge request to a full server**: refused with 413 before it is held in memory (256 KB limit); garbage bodies get the normal "busy" answer; a caller who hangs up mid-request is ignored.
- **A sentence held back on purpose in a room** keeps the speaking turn, so the other person cannot take it and make the waiting sentence stale (`test_a_sentence_held_back_on_purpose_keeps_the_floor_until_it_is_sent`).
- **The page with corrupted saved settings, storage that throws, injected script in the address, null bytes, a 5,000-character code, repeated parameters, and the server unreachable** (12 cases in a real browser): no white screen, no console errors, nothing injected ran.
- **A call that is started and never connects** is cancelled by Pipecat's own idle timeout after 300 s, which frees its slot. Until then it counts towards `MAX_SESSIONS`.

Not covered: real Google, Groq, Deepgram or Cartesia behaviour (no access from the test environment), real microphones and echo, and slow real networks.

## Speaking while a translation plays, and knowing whose turn it is
- **Said while a translation plays, one device or two devices in separate rooms** (Built): the microphone is paused so it cannot hear the translation, but what is said is kept (up to 60 s) and translated right after. Kept speech is chosen by a detector that is more sensitive than the one that decides who has the floor: a soft talker or weak laptop microphone is kept (tested down to peaks of about 700 on a 32,767 scale), and quiet room noise is mostly not replayed (under 20 % in a test). Before this, a soft talker had only about 16 % of their speech kept.
- **Two devices in the same room** (By design, not kept): each microphone also hears the other person's speaker, so nothing said out of turn can be kept. The page says so when this option is chosen.
- **What each person's page says in a room** (Built): "You're speaking" while talking; "Your sentence is being translated for them, please wait until it has finished playing" from the end of the sentence until it has played on their speaker; "Wait, the other person is speaking" with their live words while they talk; "Their translation is coming or playing for you, wait until it ends, if you speak now it is kept" while it is made and played. The bar at the top is striped while a sentence is being translated or played. A note says when the microphone is paused and that what is said is kept (one device as well as two).
- **A sentence that gets stuck** (Built): the waiting state expires after 25 s, so a page can never say "translating" for ever. The floor itself always expires.

## Nothing lost while a translation plays (Built)
- **Keep limit:** 60 s of speech said while the microphone is paused. Beyond that the page says so, and the server logs `KEPT:` with kept and over-limit seconds.
- **Catch-up:** kept speech is replayed faster than real time (2.0x cascading, 1.25x speech-to-speech, fractional credit) so the queue always drains even while new live audio arrives.
- **Echo check, found by testing:** the earlier check dropped any answer that shared words with the question (7 of 10 sample answers). It now needs at least 4 heard words, matched in order in blocks of 3 or more, at 85 % overlap. In the test, 10 of 10 ordinary answers were kept and 6 of 6 real echoes were still dropped. Hindi and Telugu words are split on spaces, not cut at vowel signs.
- **Never silent:** if words are still set aside as echo, the page shows "Set aside, not translated: ..." with a dismiss button, so the speaker can repeat them.
- **Not measured:** how a real recogniser reacts to sped-up replay, and real microphone echo. Simulated rigs lost 0 words; the live result needs checking with the Render log lines `KEPT:` and `Ignored words that repeat the translation`.
- **Closed-microphone log:** every 250 frames while the microphone is closed, the server logs `MIC CLOSED: loudest ..., background ..., counted as speech ..., kept so far ...`. This shows whether the microphone heard anything at all. The keep detector is now more sensitive (peak 300, 2 frames in a row, factor 2.0).

## Wi-Fi drops and comes back (Built, same idea as meeting apps)
- Page: when the network returns, the dead connection is closed and a new one starts at once; up to 6 attempts, none wasted while offline.
- Rooms: each tab has a random ID. A returning person replaces their own stale seat immediately, and may walk back into their room for 3 minutes (`REJOIN_SECS`) even if it emptied while both were offline. A stranger still cannot open or enter a room.
- The other person sees "disconnected, may be reconnecting" and the call continues by itself when they return.
- Not tested with real networks.
- **A sentence in the middle of translation when the network drops** (Built): the page remembers the last sentence whose translation had not arrived (or whose voice was still playing), plus words still being recognised. After it reconnects it sends that text again (`retranslate`), and it is translated and spoken like a normal sentence. With speech-to-speech (audio only) this is not possible: the page says which sentence to say again. Speech that was only stored on the server, and what the other person said in a room during the drop, is lost.

## Two people, and the network drops (Built; simulated, not tried on real networks)
| What happens | What the app does |
|---|---|
| Speaker drops while their sentence is still being translated | Their page sends the unfinished text again after it reconnects; it is translated and spoken to the listener. |
| Listener drops while a translation is playing to them | The voice for that sentence is lost for them. On return they are sent the text of everything they missed (original and translation) from the room's journal. |
| Speaker drops, the listener talks meanwhile | The speaker is shown the listener's lines (text) when they return. |
| Both drop | The room and its last 40 lines are kept for 3 minutes. Either can walk back in; a stranger cannot. After 3 minutes the room is forgotten. |
| Someone speaks while the other person is gone (not yet noticed, or noticed) | The sentence is not lost: it is held (up to 3) and translated as soon as the other person is back. The speaker is told it is waiting. |
| Network flaps on and off | A reconnect is not started while one is already running. |
| Free server asleep when the network returns | The page waits (up to 90 s) until the server answers, then reconnects. |
| Stranger or a late joiner | Never sent the room's history; only a returning seat with the same tab ID is. |
| Not covered | Stored (kept) speech on a dropped server; the voice of a sentence the listener missed (they get the text); speech-to-speech (audio only, so the page says what to say again). |

## Simple recovery rules (Built; simulated, not tried on real networks)
These replace the earlier idea of recording the microphone in the browser and sending it again (removed: more moving parts, more privacy surface, and the person knows where they stopped).
- **A finished sentence was being translated or spoken when the connection dropped:** after reconnecting, the page sends that sentence's text again and it is translated from the start.
- **The person was still in the middle of saying something:** that half sentence is not translated. The page shows "Your connection dropped while you were saying: ... Please say the whole sentence again." The half line is removed from the transcript.
- **Two people, one connection is poor:** the server notices when a person's microphone audio stops arriving for 4 s and tells the other person ("The other person's connection is poor..."). It clears by itself when audio returns.
- **Two people, one comes back:** they keep their earlier transcript and are shown the lines they missed. What the other person was saying at the moment of the drop is not recovered; they know, and say it again.
- Not known: whether every browser sends a steady audio stream when the microphone is muted (the poor-connection notice depends on it).

## Connection lost in the middle of a sentence, two people (Built; simulated, not tried on real networks)
| Situation | What happens |
|---|---|
| A was in the middle of a sentence (the voice detector never saw the end, or what was heard does not look finished) when A's audio stopped for 4 s | The half sentence is forgotten on the server. It is not translated and B never hears half of it. B is told "connection is poor" and "their sentence was cut off", and the half line disappears from B's screen. When A is back, A is told what to say again. |
| A had finished the sentence (stopped, full stop) and then the connection went | It is translated and spoken to B as normal. A only misses B's answers until back. |
| B speaks while A is offline | B's sentence is translated; the text waits in the room's journal and A sees it on return. A does not hear the voice. B is told A's connection is poor, so B knows A may not have heard. |
| Both lose the connection | Both sentences that were half-said are dropped; both are told to say them again; the room is kept for 3 minutes. |
| Same for one person on one device | The half sentence is not translated (nobody is waiting for it); the person is told to say it again. |
Judging "finished": a full stop or question mark that is not after a joining word ("and", "but", ...). A speaker who pauses at a full stop and then carries on, and loses the connection exactly then, may have the first part translated; this cannot be told apart.

**Final rule (update M):** if a person's microphone audio stops, whatever of theirs has not yet been sent for translation is thrown away, whether or not it looked finished. They are told to say it again. A sentence already sent for translation before the audio stopped finishes and is spoken to the listener. This replaces the earlier "does it look finished?" guess.

## The speaker stops to think in the middle of a sentence (Built; one device and two devices; not tried with real speakers)
Real interpreters wait for a thought to finish, and when a speaker pauses mid-thought they carry on from there instead of starting over. The app does the same, in three layers:
1. **Open thoughts wait longer.** A pause after a word that cannot end a sentence ("My name is", "I will", "I want it from", "um", Hindi "का/ने/तक") is treated as a pause inside the sentence: it waits the longer mid-sentence time (up to 6 s) instead of translating. Words like "can/do/is" count as open only when nothing closes them ("Yes I can." is finished).
2. **If a piece still goes out alone, the next piece is a continuation.** Within 12 s the model is shown the previous piece and its translation, so "Mokshita." after "Hi. My name is" is translated as the continuation, not out of nowhere. (Whether the model does this well in Hindi/Telugu has not been measured.)
3. **"I'll tap Done" mode** (fourth choice next to Short / Normal / Long, cascading only). Nothing is sent on a pause: the person taps **Done** and everything said is translated at once, in one device and in a room. If they forget, it is sent after 20 s. This is the walkie-talkie "over" that real interpreter booths and push-to-talk apps use, and it cannot cut a thought. Speech-to-speech has no turns, so it does not offer it.

**Final rule on dropped connections (update O):** whatever the person said last that has not been translated yet is dropped, wherever it had got to, and they are asked to say it again ("Your connection dropped while you were saying: ... Please say the whole sentence again."). Nothing is re-sent automatically. A sentence whose translation had already arrived is left alone, so it is never said twice. This replaces the automatic "translate it again" step.

## Alone in a room, and who is speaking (Built; update P; simulated, not tried with real speakers)
| Situation | What happens |
|---|---|
| Only one person is in the room | Their microphone is closed on the server: only silence reaches speech recognition. Nothing is heard, recorded, kept, shown or translated. The page says so. When the other person joins they see no earlier speech, and the person who waited does not get anything "sent later". |
| The other person leaves in the middle of a sentence | What was half heard is forgotten at once. Late words that arrive afterwards are ignored. |
| Both people started to talk at the same time before either knew | The floor goes to whoever the sound detector heard first; the other one's speech is kept (up to 60 s) and translated right after, as before. |
| The other person is speaking | A banner stays at the top of the page: "The other person is speaking" with moving bars. It comes from the sound detector, so it also appears for Hindi and Telugu, where the recogniser sends no partial words. Live words are shown under it when the recogniser does send them. |
| Their sentence is being recognised, translated or played | The banner says "Translating what they said" (striped). It never goes back to "free" while any part is still in flight, even when that takes longer than the floor timer. |
| You talk while they are talking, or while their translation plays | Nothing stops. What you say is kept and translated right after (up to 60 s). |
| Chat | Not built (dropped on purpose: too much). |
| Hearing the speaker's own voice in their language too | Not built. It would need a second audio path per person (mixing and resampling, extra CPU on a 0.1 CPU server) and would make the translation harder to follow, since two voices would overlap. The banner and the translated voice are the signs instead. |

## Which engine does a room use? (Built; update Q; tested with simulated rooms and a mocked page, not with real speakers or a real Gemini key)

**Rule:** the person who creates the room chooses the engine (Cascading or Speech-to-speech). Everybody who joins with the link or a code uses the same one. The visitor sees it already chosen, with the text "Chosen by the person who started this conversation", and the buttons are locked.

Why: each person's microphone runs through its own pipeline, built when the call starts. A visitor who chose the other engine would run a different pipeline from the creator, which is confusing and hard to explain ("who is using what?"). One choice per room removes the question.

| Case | What happens |
|---|---|
| Creator picks Speech-to-speech, visitor opens the link | The page asks the server (`/room/CODE`) before Join, adopts the creator's engine and locks the buttons. |
| The visitor presses Join before that answer arrives | The server refuses the join with `engine_mismatch:<engine>`; the page switches to that engine by itself, says so, and joins again (once; a second refusal is shown as an error, so there is no loop). |
| A visitor tries to force the other engine (an old page, a hand-made request) | The server enforces the rule; the page cannot override it. |
| Speech-to-speech stops working (key refused, free limit reached, model or region) | The room carries on with Cascading: the server records Cascading as the room's engine, so the person who reconnects is not turned away. A visitor whose Speech-to-speech failed is let in with Cascading only when the page says so (`engine_failed`); the flag never lets anyone switch to Speech-to-speech. |
| The creator leaves and a third person arrives | The room keeps the engine that was chosen until it is empty; then it is forgotten and the next creator chooses. |
| One device (no room) | Unchanged: the person chooses. |

What the invite check reveals: besides the state and the other person's language, it now also says which engine the room uses, and only for a code that is in use.

Not tested: a real room with a real Gemini key. Both engines are covered by simulated tests; Cascading has been run live on two devices (update O).

## The start request really carries the engine and languages (update W)
Found 22 Dec 2026 by starting a local server and watching what the bot received. Pipecat gives the bot only what is inside the `body` field of the start request. The page had put `engine`, `mode`, `source` and `target` next to it, so the bot always saw an empty body: Speech-to-speech could never start, and every call began with the default languages and was then corrected by the first language message. The page now sends them inside `body`.
Tested: a local server with a probe bot printed `{}` for the old shape and the full values for the new shape (real HTTP and a real WebRTC offer). Not tested: the page in a browser end to end (the sandbox cannot load the call library), a real Gemini key, real speakers.
What changes for people: Speech-to-speech can now run. One device with Cascading now uses the recogniser the design intended for it (Whisper on Groq, which tells the two languages apart), not the one the call used by accident (Deepgram, which reconnects when the language changes). Delays measured before update W on one device came from the accidental path and must be measured again.

## Different people and devices (update X)
Built: the page starts in the language of the phone or computer when it is English, Hindi or Telugu (a joiner gets their own language, not just "the other one"); a plain message when the browser cannot make a live call (old browser, no https); a heads-up when the link is open inside another app's own browser (Instagram, Facebook, LinkedIn, Android WebView), which often blocks the microphone; microphone-blocked help for computers, iPhone and Android; the screen is kept awake during a call (a sleeping phone stops the microphone); the layout fits widths from 320 px to 1920 px, sideways phones and enlarged text without sideways scrolling, with the Start and microphone buttons always on screen; light colours are fixed so a browser's forced dark mode cannot make text unreadable.
Tested: headless Chrome with emulated screen sizes, language settings and a faked in-app browser, checking that Start and the microphones are on screen and nothing scrolls sideways.
Not tested: real iOS Safari, real Android phones, Firefox, Mac and Linux machines, screen readers, Bluetooth headsets. Wake Lock is not available in every browser; where it is missing the call still works but the phone may sleep.

## Who is speaking, sounds, and people coming and going (update Y)
Why: in a two-device call you cannot hear the other person, only the translation. The page now says whose turn it is in ways that do not depend on sight or on being able to read, and tells you when the other person arrives, leaves or drops.

| Case | What happens |
|---|---|
| Whose turn it is (two devices) | One status block with a distinct icon, a short sentence and a colour: you can speak (mic), you are speaking (mic), translating for them (hourglass), they are speaking (ear), their translation is playing (speaker). When your own mic is muted it says so, instead of "mic is open". The old Listening / Processing / Speaking strip is shown only on one device, where it is true. |
| A person who cannot read the page's language | "Screen language" (English, Hindi, Telugu) is separate from the language they speak, remembered on that device, and set from the phone's language the first time. |
| A person who cannot see the page | Sound cues: a short tone when they start speaking and when you may speak; different tones for joined, back, left, connection lost, call ended. With "Beeps and voice" the browser also speaks a short phrase in the screen language, if the device has a voice for it. Without a voice you get tones only. Phones also vibrate when that is supported. |
| Sound cues and the microphone | A spoken phrase could be heard by the microphone and translated. So tones are the safe level, but the default is "Beeps and voice" because people who cannot see or read the page need the spoken phrase most; anyone who finds the microphone picks it up can switch to "Beeps". Phrases for someone leaving or the connection dropping are also spoken at the default level, because nothing is being translated then (you are alone in the room). Turn-by-turn phrases are spoken only at "Beeps and voice", with a note to use headphones. |
| Both speak at once (sound cues) | The server gives the floor to whoever it heard first (see the table above); the other person's speech is kept and translated right after. The one who lost the floor gets only a short tone, never a spoken phrase, because they are talking and their own microphone would hear the phrase. They see "They are speaking. Please wait." and the note that what they say is being kept. |
| The other person presses End or closes the page | The page sends a `bye` message first. The server tells the other person "left the call" (popup, tone, phrase). |
| The other person's connection drops | No `bye` arrives, so the other person sees "connection dropped, they may be back in a moment" (popup, tone, phrase). When they return: "the other person is back". |
| My own connection drops | A tone and phrase "your connection dropped, reconnecting", plus the existing reconnect popup. When I am back, the other person is not announced as new. |
| A new conversation after an old one | The transcript, the set-aside notes and the captions are cleared on every new start, and the page tells the server `fresh`, so the server does not replay the last conversation of the same code. Automatic reconnects (after a drop) keep the transcript and still catch up. |
| The room code | Only the person who started the conversation sees it, and only behind "Show code" while they wait. Copy and Share send one ready message with the link and the code (in the screen language, plus English when that is different). After the other person joins, no code is shown. This is convenience, not protection: the link contains the code. What keeps strangers out is the two-person limit and a code that cannot be guessed. |
| A sentence whose translation has not arrived | Shows "Translating…" with a spinner. After 30 seconds, with the Cascading engine, it says no translation came through and asks to say it again. (Not shown for Speech-to-speech, which may not send text.) |
| Engine, delays and technical lines | Moved into Settings, folded during a call. The per-sentence delay is off by default and has a tick box. |

Tested: the server rule (left vs lost, cleared on return, no note for an empty room) with unit tests; the page in headless Chrome at 320, 390 px widths in English, Hindi and Telugu for each status, the invite card and the popups (no sideways scrolling, no page errors).
Not tested: sound (tones, spoken phrases, vibration) on any real device; whether a Hindi or Telugu voice exists on a given phone; the `bye` message and the popups on two real devices; the Telugu text shape (the test machine has no good Telugu font); the Hindi and Telugu wording needs a native speaker.

## Nothing said out of turn is kept (update Y, decision changed 22 Dec 2026)
Why: a sentence translated 20 seconds late, after the conversation has moved on, has lost its context and can confuse more than it helps. So: whoever has the floor (or whose translation is playing) is never interrupted, and anything said by the other person meanwhile is **not stored**.
| Case | What happens |
|---|---|
| Both speak at once | The first one the server heard keeps the floor. The other microphone is closed. What the second person says is dropped, not queued. They see "That was not heard, because it was not your turn. Please say it again when the translation has finished." (popup), and hear a tone and the same short phrase. Told once per stretch, not on every word. |
| Speaking while the translation plays (one device, tap to speak) | The same: dropped and told once. |
| Two devices in one room | Unchanged: nothing was kept there and no message is sent. |
| Someone wants the old behaviour | `KEEP_SPEECH=1` in the server's environment file. The old tests run with it switched on. |
Earlier lines in this file and in the README about "kept for up to 60 seconds" describe the old behaviour; this section replaces them.
Tested: unit tests that nothing reaches the pipeline and nothing is stored while out of turn, that the person is told exactly once per stretch and again for the next stretch, and that the old behaviour still works when switched on. Not tested: with two real microphones and real speech (how reliably the server tells a real interruption from noise).

## The code is never shown on screen (update Y)
Like a meeting app, the person who made the room does not read a code from the screen. They use "Copy invite message" or "Share invite", which put the link and the code together in one message. The same two buttons stay in Settings during the whole call, so the invitation can be sent again (for example to someone who dropped) without leaving the call. Joiners cannot send an invitation. Typing a code still works for someone who only has the code.

## Microphone: one automatic mode, with a normal mute and a push-to-talk (update Y)
There is one mode, automatic: the microphone is open and the app hears when someone speaks and when they pause. A separate "tap to talk" mode was built and then removed, because it would be a second setting to explain and the real apps (Zoom, Meet) do not have one. Instead the mic button works like Zoom's:
| Action | Result |
|---|---|
| Tap the mic button | Mute / unmute, as before. While muted the status says so, and says how to talk anyway. |
| Hold the mic button while muted (about a third of a second), or hold the Space bar on a computer | The microphone is open while held (the button turns red). Letting go translates what was said right away (the same "finish now" message as "I'll tap Done") and mutes again half a second later, so the last words are not cut off. |
| A short press | Just a tap: it mutes or unmutes. |
| Space while typing or on a button | Ignored. |
| Someone finishes and it is my turn, but I am muted | The tone plays and the phrase is "Your turn. Your mic is off", so a muted person is not left waiting in silence. |
| The call ends or the connection drops while holding | The hold is cancelled. |
Not tested with real fingers, keyboards or microphones: only that the page builds, shows the states, and the tests pass.

## Speaking while muted, and "it is automatic" (update Y)
| Case | What happens |
|---|---|
| Muted, nobody else has the floor, and the person speaks for about 0.7 seconds | A red notice: "You are speaking, but your mic is muted." with an Unmute button, a tone and the spoken phrase "Your mic is muted". It goes away after 9 seconds or when they unmute. It does not come back for 20 seconds. |
| A cough, a door or short noise | Ignored (it has to be sustained, and louder than the room's quiet level). |
| The other person is speaking, or their translation is playing | Not checked, so the translated voice from the speaker cannot set it off. |
| Where the sound is measured | On the person's own device only, with a short separate microphone stream that is never sent. It is closed as soon as the mic is unmuted or the call ends. |
| iPhone and iPad | Not checked: a second microphone stream can interrupt the call there. The status line still says the mic is muted. |
| First call on a device | A short note once: "It is automatic: just speak, there is nothing to press. Tap the mic to mute." with a Got it button. It disappears after 20 seconds and is not shown again on that device. |
Not tested with real microphones and real speech; see the note in the build report.

## The call bar (update Y)
A row of small round buttons with a short label under each, in the order a meeting app uses, with a red Leave at the end. Only what is useful in a two-person interpreted call is there; screen sharing, video, chat and reactions are left out on purpose.
| Button | What it does | Who sees it |
|---|---|---|
| Mute / Unmute | Tap to mute or unmute. Hold while muted to talk (see the microphone section). Blue when open, outlined red when muted. | Everyone |
| Invite | Shares the invitation (link and code together) again. | The person who created the room |
| Sound / Sound off | Turns the tones and spoken cues off, and back on to what they were. | Everyone |
| Settings | Opens or closes the Settings section. | Everyone |
| Leave (red) | Asks "Leave this conversation?" with Stay and Leave, so a stray tap cannot end a call. The other person is told "left". | Everyone |
The question before leaving says what will happen: in a room, that the other person will be told; on one device, that the conversation on screen will be cleared. Escape or tapping outside means Stay. On a 320 px wide phone the labels shrink and wrap, and nothing runs off the screen (checked in English, Hindi and Telugu).
Not tested on real phones.

The call bar is for calls between two devices only, where it works like a meeting. On one shared device the bottom of the screen is the simple pair it was before: a Mic on / Mic muted button (tap to mute, hold to talk while muted) and an End button, with no Invite, Sound, Settings or Leave confirmation, because nobody is invited, nobody is told anything, and the screen is in the person's hands.

## One device keeps it simple (update Y)
The call bar (Mute, Invite, Sound, Settings, red Leave with a question) is for calls between two devices, which are like a meeting. On one shared device the bottom of the screen is only the microphone button and End, with no question before ending, because nobody else is told and there is nothing to confirm. The Settings section is still on the page for sound cues and waiting time.
Sound cues on one device: when a translation has been spoken and the turn passes to the other card, a tone plays and the phone says "You can speak" in the language of the person whose turn it is (in Hindi for the Hindi speaker). If the device has no voice for that language, only the tone plays. The microphone is switched off while the phrase is spoken, so it is never heard or translated. A tap on a card by the person does not trigger it (they already know). Lost connection, "not heard" and call-ended cues work the same as before. Cues can be turned off in Settings, and start on "Beeps and voice".
Not tested with real voices on a real phone.

## Sound cues, simplified (22 Dec 2026): this replaces every earlier line about spoken cues
After looking at how Zoom, Google Meet and Microsoft Teams handle sound, the spoken phrases were removed.
| What the real apps do | Source |
|---|---|
| Zoom plays no sound when someone joins by default; the chime is an option the host turns on. | Brown University and George Mason University Zoom guides |
| Meet plays a chime for the first five people to join, then goes silent. | Google Meet help |
| Teams users complain that a repeated beep on every join is annoying, and ask for a personal off switch. | Microsoft Q&A and Tech Community threads |
| Spoken "muted" / "unmuted" and "someone entered" announcements in Zoom come from screen-reader alerts, and ordinary users ask how to turn them off. | Zoom Community threads |
| Zoom's "you are muted" box is visual (and many people find it in the way), but it is kept because speaking while muted is the most common mistake in calls. | Zoom Community threads |
What the page does now:
- **Short tones only**, on by default, with one on/off switch (Settings, or the speaker button in the two-device call bar). No spoken phrases, no voices, so nothing depends on the device having a voice for Hindi or Telugu, and nothing can be picked up by the microphone.
- **Tones play for:** the other person joined, came back, left, or dropped; the call ended; the connection was lost; "that was not heard" (spoke out of turn).
- **No tones for turns.** Who is speaking is shown on the screen by the status block, and the translated voice is itself the sound that tells you it is your turn. This is also true on one device.
- **Speaking while muted** shows the red notice with an Unmute button, without a sound (like Zoom).
- A person who chose "Beeps and voice" in an earlier build is moved to "On" (tones). A person who chose "Off" stays off.
Earlier lines in this file that mention spoken phrases, turn tones or "Beeps and voice" describe the previous build.

## A clean call screen (22 Dec 2026)
During a call the screen is the conversation, who is speaking, and a row of buttons, like a meeting app. Everything else lives behind the gear.
| Part | Two devices (a meeting) | One device (a phone passed between two people) |
|---|---|---|
| Top | Only "Connected". The title and the screen-language picker are hidden during a call. | The same. |
| Who is speaking | One line with an icon: you can speak, you are speaking, they are speaking (and what they are saying), wait for the translation. A slim line under it shows the two languages. | The two language cards, with the active speaker highlighted and a large "Tap to speak" on each, because here the people take turns on one phone. The Listening / Processing / Speaking strip underneath. |
| Middle | The conversation. | The conversation. |
| Buttons | Mute, Share (only for the person who made the room), Settings, and a red Leave that asks first. | Mute, Settings, and a red End that ends at once. |
| Behind Settings | My language, screen language, copy the conversation, wait time, same-room option, sound on or off, technical details and the measured delays. | The same, without the room items. |
Share sends the invitation (link and code together) again at any time; it was the "Invite" button. The code is never on the screen. While waiting for the other person the screen says so in one line.
Not tested on real phones, only in screenshots at 390 and 320 pixels wide.

## Share is for both people (22 Dec 2026)
The Share button is in the call bar for the person who made the room and for the person who joined, so if the creator drops out or is unreachable the other person can still send the invitation (link and code together). This replaces the earlier line "Joiners cannot send an invitation". The room still holds two people; a third gets "room full".

## Connection strength (two-device calls only, 22 Dec 2026)
Like the bars in a meeting app: three bars next to "Connected" (green = good, amber = fair, red = weak), with a short word when it is not good. Nothing is shown on one device, where the other person is in the room.
| Case | What happens |
|---|---|
| How it is measured | Every 4 seconds the page asks the server's /health address and times the answer. The last 8 answers are judged: all came back and they were quick = good; one missing, or slow = fair; three or more missing, or very slow = weak; the last three missing, or the browser says it is offline = no connection. This measures the same internet path the voice uses, not the voice stream itself (the WebRTC library does not expose its own statistics). |
| Weak for about 8 seconds | A red notice: "Your connection is weak. Translations may be slow or cut off. Move closer to your Wi-Fi router, or switch to another network." and one tone. It can be dismissed and does not come back until the connection has been good again. |
| Back to good | The notice goes away by itself and the bars turn green. |
| The page is in the background | No measuring (nothing to warn about, and it saves battery). |
| The other person's connection | Unchanged: the server already tells this page when the other person's link is bad ("peer link"). |
Tested with a local server that was fast, then slow, then fast: good, then weak with the notice, then good with the notice gone. Not tested on a real mobile network.

## One device: one microphone control (22 Dec 2026)
Before, the bottom "Mute" and the "Tap to speak" buttons on the two cards both looked like microphone buttons. Now the cards are the only ones, as in Google Translate's conversation mode:
| Action | Result |
|---|---|
| The card that is listening shows "Listening…" (solid colour) | Whose turn it is. The turn also passes by itself after each translation. |
| Tap the other card | Hands the turn to that person at once. |
| Tap the card that is listening | Pauses the microphone: "Paused. Tap to continue" (grey, dashed). Tap it again, or the other card, to carry on. |
| Between the cards | The ⇄ button swaps the two languages. (A direction line with an arrow under the cards was tried and removed.) |
| Bottom buttons | Settings and a red End. There is no separate Mute, except in speech-to-speech mode, which has no turns and no cards to tap. |
Main need on one device, as I understand it: two people share one phone, each talks in their own language, and the only questions are "is it my turn?" and "what did they say?". So the screen shows whose turn it is, the translation in large text, and one way to pause.
Not tested on real phones.

## Sound: one beep with every alert (22 Dec 2026)
There is no sound-cue feature: no setting, no spoken phrases, no vibration, no different tones. One short beep plays together with each alert that appears on screen:
| Alert | Why it beeps |
|---|---|
| Partner joined, came back, left or dropped | You cannot hear them leave. |
| My connection dropped (reconnecting), and when it is back | The person may not be looking at the screen. |
| My connection is weak (two devices) | Translations may be slow. |
| The other person's connection is weak | Same. |
| The call ended (nobody spoke for a while, or the server ended it) | Nothing else would tell them. |
| Connection lost for good, microphone refused, invalid code, any other error | Action is needed. |
| "Not heard": spoke out of turn | They must say it again. |
| A sentence was cut off or the other person's was cut | Same. |
| "You are muted" while speaking | Like Zoom's banner, with a beep. |
| Speech-to-speech failed and the room moved to Cascading | The way it works has changed. |
No beep: a note that echo was set aside (information only), copying the invite, tapping Start.
Limit: a browser allows sound only after the person has tapped something, so it is unlocked when the call starts. If it still refuses, the popup alone is shown. Not heard on a real phone yet.
This replaces every earlier line in this file about sound cues; older sections are kept only as history.

## Connection bars always visible (22 Dec 2026)
Calls show four signal bars in the header all the time (since 22 Dec on one device too), as in a meeting app: good = four green bars, fair = two orange, weak = one red, offline = none lit (red words). The words appear only when the connection is not good. One device has no bars. The popup and beep for a weak connection are unchanged.

## Hints on every control, no words beside the bars (22 Dec 2026)
- The connection bars have no words beside them any more: colour and number of bars say it (four green = strong, two orange = fair, one red = weak, none lit = no connection). Hovering shows "Connection: strong / fair / weak"; screen readers read the same text.
- Every call-bar button has a hint (a tooltip on a computer, a spoken name for screen readers): Mute ("hold to talk while muted") / Turn your microphone on, Share, Settings, Leave this conversation / End the call. The language selectors, swap button, close (×) buttons and the listening card also have hints.
- Phones have no hover, so there the buttons keep their visible words (Mute, Share, Settings, Leave) and a weak connection still shows its popup and beep.

## Strict-user audit, 22 Dec 2026
Checked in a headless browser at 320, 360, 390, 768 and 1280 px, in English, Hindi and Telugu, on the start screen, one device, two devices (their turn, my turn, muted, waiting alone): no sideways scrolling, no clipped buttons, no page errors.
Found and fixed:
- "How is this different?" was 17 px high, too small to tap. Now 44 px.
- The start screen said "Waking the free server… only the first time". That was true for the Render fallback, not for the always-on Oracle server. Now "Connecting to the server… this can take a few seconds"; the error text was made neutral as well.
- 71 unused texts (old mic-mode, floor and invite wording) removed from the three languages; every text the page uses was checked to exist in all three.
- Docs still said the backend runs behind a changing Cloudflare tunnel and that out-of-turn speech is kept. Corrected in README, ORACLE.md and ARCHITECTURE.md.
Known, not fixed:
- A join/leave popup covers the status line for up to 6 seconds.
- Nothing here has been tried on real phones, real microphones, Safari or Firefox.
- The server does not yet start by itself after a restart (`oracle_autostart.sh` not run).

## One way to start (22 Dec 2026)
Before the call there were two ways to start: the "Tap to speak" buttons on the language cards and the big Start button. Two devices also showed a "Tap to speak" card although nothing is tapped to speak there. Now before the call the cards only choose the language, and the one Start button starts. After Start on one device the cards become the turn buttons (left person first; tap the other card to hand over, tap the listening card to pause). The ⇄ between the cards still swaps the two languages.

## Settings sheet during a call (22 Dec 2026)
Settings used to open inside the page and got squeezed and cut off at the bottom (found by looking at a screenshot). During a call they now open as a sheet above the call bar, scroll inside if long, and have a Close button. The duplicate "I speak" label in two-device settings is gone.

## Plain-language pass (22 Dec 2026)
For people who are not technical:
- The big button just says **Start** (and **Join** when someone invited you). Before, it said "Start interpreting" / "Start a conversation" with the engine name underneath.
- **"I'll tap Done" is removed.** Wait time is Short / Normal / Long, inside a closed "More options" drop-down. A saved "I'll tap Done" choice becomes Normal.
- The steps ("How it works") are in a drop-down. The "Listening / Processing / Speaking" row shows only during a call. Notes under the tabs are one short line.
- The connection bars are a **button**: tap them and a small label says "Connection: strong / fair / weak". (On a phone there is no hover, so a tap is the only way to read it.)
- One device: **End** is a plain dark button with just the word, no phone symbol and not red, because ending there only stops the app, nobody else is told. Two devices keep the red **Leave** with its symbol (the other person is told, so it asks first).
- The swap arrow between the two language cards is centred.
One device: End is only the word "End" in a dark button, with no phone symbol. Two devices keep the red hang-up symbol with "Leave".

## No swap arrow; connection bars on one device too (22 Dec 2026)
- The ⇄ swap arrow between the language cards is removed (it replaces the earlier lines about it). To switch direction, pick the languages in the two drop-downs: choosing the language the other side already has trades places with it, so the two can never be the same. On one device, tap the other card to hand over the turn.
- The connection bars now show on **one device as well as two** (top right, tap for the label), with the same weak-connection banner and beep, because a one-device call also needs the internet.

## Alerts, in one professional style (22 Dec 2026)
Events (someone joined, left or lost their connection, an error) are short dark messages at the top, the way Zoom and Meet show them, with a small icon and a close button; they leave by themselves. States (weak connection, muted while speaking) are quiet light notices, not large red boxes. Texts were shortened ("Weak connection. Translations may be slow. Try moving closer to your Wi-Fi.", "Not heard: it wasn't your turn. Please say it again."). One beep goes with each, as before.
The connection bars are a **Network** button in the bottom bar (both modes): tap it for "Connection: strong / fair / weak". The header bars were removed.

## Simple start screen (22 Dec 2026)
Everything a person needs is visible before pressing Start, with no "More options" folder: **Engine** (a drop-down: Cascading or Speech-to-speech, with one line saying what it does), **Talking speed** (a drop-down: Fast, Normal, Slow; it sets how long the app waits after a pause before translating) and, on two devices, the "We are in the same room" tick box. "How is this different?" is replaced by that one line. Only the step-by-step help stays folded ("How it works").

## One device: language buttons at the bottom (22 Dec 2026)
The two "Tap to speak" cards at the top were hard to reach while a phone lies between two people. During a call on one device the two language buttons are now big and sit at the bottom, within thumb reach, as in Google Translate's conversation mode, above Settings, Network and End. The filled button is the one listening ("Listening…", then "Translating…" and "Playing translation…"); tap the other one to hand over; tap the filled one to pause ("Paused. Tap to continue"). The turn still passes by itself after each translation. The two language drop-downs at the top stay for changing a language during the call. Not tried on a real phone.

## Names and the share icon (22 Dec 2026)
- **Share icon:** the old three-dots icon was easy to read as "add person". It is now the usual box with an arrow pointing up, as on phones.
- **Names (two devices):** like Zoom and Meet, "Your name" is the first thing on the Two devices screen and Start or Join stays off until it is filled in ("Type your name to continue"). It is remembered on that device. Up to 24 characters; the server removes control characters and angle brackets (`clean_name`). The server still accepts an empty name (an older page or a link from another client): the other person then sees "The other person".
- Where names show: the invite screen ("Ravi is waiting for you"), the two language cards ("Mokshitha (you)" and "Ravi speaks"), the join, back, left and lost-connection pop-ups ("Ravi joined."), and above each line of the transcript.
- **Privacy note:** the name is shown to anyone who holds the room code before they join, the same as a meeting invite page. It is kept only in memory on the server for the length of the call and is not written to any file.
- One device: no names (there is only one person using the phone).
- Not tried: names in Hindi or Telugu script on a real phone; very long names on a 320 px screen (the field stops at 24 characters).
- **Name asked first, and in the invite (22 Dec 2026):** the "Your name" box is at the top of the Two devices start screen and is focused straight away when no name is saved yet (a saved name is not asked again). The Share message now reads "Mokshitha invites you to a voice interpreter call. Link: … Code: …" (Hindi and Telugu too, with English added below). With no name typed it falls back to "Join my voice interpreter call."

## Strict-user audit after names (22 Dec 2026)
Found and fixed:
- **Name lost at the worst moment:** when the other person left, the page forgot their name and said "The other person left the call." It now remembers the name for the rest of that call and says "Ravi left the call."
- **Long names:** a single 24-letter word with no spaces pushed the page sideways in the pop-ups, the language line and the card labels (checked at 320, 360, 390 and 768 px, in English, Hindi and Telugu, with Latin, Devanagari and Telugu names). Pop-ups and the language line now wrap, and card labels cut with "…". Normal names with spaces were never a problem.
Checked and fine: layout sweep 320 to 1280 px and the landscape, tablet and foldable sizes (no sideways scroll, no page errors); 223 tests; ESLint clean; the server starts with the new code and answers /health. A name typed as plain text is shown as plain text (React does not run it as HTML), and the server also strips angle brackets and control characters.
Known and left alone: the name cannot be changed during a call (leave and join again); two people may type the same name (your own is always marked "(you)"); not tried on a real phone, with a real second person, or with names read aloud.

## Join with a code is at the top (22 Dec 2026)
On the Two devices start screen the "Have a code?" box now sits right under "Your name", not at the very bottom of the page where it could not be seen without scrolling. The Join button stays grey until a valid code is typed, and Enter also joins. If the person opened an invite link the box is hidden (the link already holds the code).
Process note: while moving the box a careless edit removed the call bar from the file; it was caught by the test run and restored from the last package before anything was sent. The checks (223 tests, dock, call bars, layout) were run again after the restore.

## Name window, code box on top, "Call ended" (22 Dec 2026)
- **Name window:** the first time Two devices opens with no saved name, a small window asks "What is your name?" ("The other person will see it, like in a meeting."). It is optional: Skip, Escape or a tap outside closes it, it is not asked again, and Start and Join work without a name (the other person then sees "The other person"). The name box stays on the page for changing it before a call.
- **Code box first:** "Have a code? Enter it here" is now the top item of the Two devices start screen, above the name, engine and language cards, so a person who was given a code sees it without scrolling. (Opening the invite link skips the box: the code is already in the link.)
- **Call ended:** after End or Leave a "Call ended" card shows the call length (m:ss) and who it was with, with Done, and Rejoin when the other person was still in the call. It goes away when a new call starts or the mode is switched. If the other person leaves, the call is not ended for you: you see "Ravi left the call" and the page keeps waiting, as before.
- Not tried on a real phone or with a real second person.

## Welcome window asks name and language (22 Dec 2026)
The small window before Two devices is now "Before you start": Your name (optional) and "I speak" (any of the languages). A host sees it the first time Two devices opens (never again after Continue or Skip). A person who opens an invite link sees it every time, with the saved name filled in, before they join, so they can confirm who they are and which language they speak. Skip keeps what was there. Continue saves the name and sets the language on the card. Not tried on a real phone.

## "Before you start" window: name and language (22 Dec 2026)
- Two devices: a small window asks for the name (optional) and the language the person speaks. A host sees it once (the first time Two devices opens). A person who opens an invite link sees it every time they open the link, with the last name and language already filled in, because the language decides who they can talk to. Continue saves both; Skip keeps the language chosen but no name; Escape or a tap outside does the same as Skip.
- If the joiner picks the language the inviter speaks, a note under the language box says to pick another (the existing "you both speak" warning still appears if they go ahead).
- No name: the other person sees "The other person" in the pop-ups, the card label and above each transcript line; the person themselves sees "You". Nothing is blocked.

## Setup window: name and language, name required (22 Dec 2026)
- On Two devices, a window "Before you start" asks for **name** and **the language you speak** before the page is used. A host is asked until a name exists; a person who opens an invite link is asked every time (the name is filled in, they confirm the language). If the host's language is the same as the joiner's, the window says so and asks for another one.
- **The name is required** (this replaces the earlier "optional" rule): Continue stays grey until a name is typed, Start and Join are disabled without one (the page says "Type your name to continue."), and an outside tap or Escape does not close the window. A person who opened Two devices by mistake is not stuck: "Use one device" closes it and goes back to One device.
- Not tried on a real phone or with a real second person.

## Share window and the setup window every time (22 Dec 2026)
- **Share:** the Share button opens a small window with the code, the link, **Copy link** and **Share invite**. After each tap it says what happened in green: "Link copied." or, for Share invite on a laptop (no share window), "Invite copied. It has your name, the link and the code." On a phone Share invite opens the phone's own share window with "Mokshitha invites you to a voice interpreter call. Link: … Code: …". If the browser refuses to copy it says so and the link can be selected by hand.
- **Setup window every time:** it now opens each time Two devices is opened, with the saved name filled in, so the language is confirmed too (before, a saved name meant it never opened again). It does not open if a call is already running.
- Not tried: the real phone share window; copying inside in-app browsers (WhatsApp, Instagram) that block the clipboard.

## 22 Dec 2026, evening: second real test with a family member
Problems reported and what was done:
- **"I left and he was not told."** The server and page logic is covered by tests and by a page-level check (the page shows "Ravi left the call." and now also a red, lasting card "Ravi left the call. You can wait for them to come back, share the invite again, or leave."). Not proven as the cause of the real miss, so the server now (1) tells the other page even if re-pointing the pipeline fails or one page cannot be reached (two new tests) and (2) writes a log line `LEFT ROOM: telling N other person(s); reason: ...` so the next real test can be checked in the server log.
- **Talking speed in the setup window** (Fast, Normal, Slow, with a one-line hint). On One device there is no window: Engine and Talking speed are visible on the start screen.
- **Frame:** tablets and computers show the app inside a bordered, rounded card on a tinted background; phones use the full screen. Checked at 320, 360, 390, 768, 820, 1180 and 1280 px.
- **First screen = language:** shown once, before anything else, with three big buttons each written in its own script (English, हिन्दी, తెలుగు) plus a greeting, and the heading in all three scripts so it can be read without English. The language that matches the phone is outlined. The choice sets both the screen language and "I speak", and can be changed later (globe at the top, or the setup window).
- **Same language on both sides:** nothing is translated (the server skips it and logs "Skipped a translation (same)"), the page shows "You both speak English. One of you needs to choose another language." (now in all three screen languages), and the joiner's setup window warns before they join ("Ravi speaks English too. Pick a different language.").
- **Messages were English only** (errors, expired link, same language...): now in English, Hindi and Telugu. "Could not start audio source" (microphone busy) now has its own plain message.
Not tried: real phones, a real second person, a native reading of the Hindi and Telugu text.

## Two devices: side rail (22 Dec 2026)
During a call, a vertical rail on the left shows what the app is doing, with one icon per step: ear = Listening, hourglass = Translating, speaker = Speaking. The active step is a dark filled circle; when the microphone is muted none is lit. The conversation fills the space to its right. The wide text status above it ("They are speaking. Please wait.") stays, because words are clearer than icons alone. One device keeps its own layout. Checked in English, Hindi and Telugu at 320, 390 and 820 px (labels do not wrap, no sideways scroll). Not tried on a real phone.

## Plain status words and the "wait" alert (22 Dec 2026)
Middle ground between icons and text, for people who are not used to computers: the side rail shows the step with an icon, and one short line says it in words, with the other person's name: "Mic is open. You can speak." / "Ravi is speaking. Please wait." / "Translating… please wait." / "Listen. The translation is playing." / "Your mic is off. Tap the mic button to turn it on."
- **Speaking out of turn** (while the other person has the floor, or while your last sentence is still being translated): the server notices at once and the page shows an amber alert with a pause icon, with a beep: "Not heard. Ravi is speaking. Wait, then say it again." or "Not heard. Your last sentence is still being translated. Wait, then say it again." It goes away by itself after 6 seconds. It is shown once per stretch of speech, not for every word.
- **Alerts no longer cover the status line** during a call: they take their own space above it and push the page down, then go away.
- Not tried on a real phone or with two real people. The Hindi and Telugu wording is mine.

## Side rail removed (22 Dec 2026)
The side rail (ear / hourglass / speaker) and the top status line said the same thing twice, which was too much. Now there is one thing: the coloured status line with its icon and short words. The icons-only steps remain on One device.

## Clearer symbols and a louder "Not heard" error (22 Dec 2026)
The ear, hourglass and speaker did not say who is doing what. Now: a microphone means YOU are speaking (and the other person sees "Ravi is speaking" with a person-with-sound-waves icon); two swapping arrows mean translating; a loudspeaker means the translation is playing. One device uses the same three. Speaking out of turn shows a bolder amber error at the top with a short shake (no shake if the phone is set to reduce motion).

## Side strip is back, with the three modes (22 Dec 2026)
Sideways strip, three modes: mic = You, swapping arrows (or loudspeaker while it plays) = Translation, person with sound waves = the other person (their name). The lit one is the one happening now; it turns green when your mic is open, blue when you speak, orange when they speak. The top shows just one plain sentence (no second set of icons) plus the error alert when someone speaks out of turn.

## Strip does the work; top line only for "mic open" and interruptions (22 Dec 2026)
The top line now appears only when the mic is open ("Mic is open. You can speak.") and the amber error when someone speaks out of turn. Everything else is shown by the side strip lighting up: green = your mic is open, blue = you are speaking, purple = translation (loudspeaker while it plays), orange = the other person is speaking. Under the icon only the first word of a name shows, cut at 8 letters with "…" (for example "Mokshith…"); the full name is on the cards and the language line.

## Other person shown by their first letter (22 Dec 2026)
Names do not fit under an icon, so the circle for the other person shows the first letter of their name ("R", "V", or a whole Telugu syllable like "శ్రీ"), the label under it is the fixed word "Them", and the full name stays on the cards, the language line and the toasts. It works for any name length and any script.

## Clearer first screen, one-tap language change, prettier look (22 Dec 2026)
- First screen now asks a question people understand, "Which language do you speak?" (also in Hindi and Telugu), with a speech-bubble icon on every button and "Tap one." underneath.
- During a call the line "Mokshitha (you): English  ✎ Change" is a button; it opens Settings with "I speak" at the top. The new language applies from the next sentence (the server is told at once). If both people end up on the same language, the page shows a warning and the server skips the translation until one changes.
- Look: soft colour background, rounder cards with gentle shadows, gradient Start button, language chips, white call bar. Layout unchanged; layout sweep 320 to 1280 wide in English, Hindi and Telugu shows no sideways scroll.

## Why the other person might not see "left the call" (review, 22 Dec 2026)
Reading the leave path again, two real weak spots (not yet proven to be what happened on the real call):
1. The server re-pointed the other person's translation pipeline BEFORE telling their page. If that step was slow or stuck, the page was never told. Now the page is told first, and the pipeline step has a time limit.
2. The server waited for the network connection to close before telling the other person. Closing a WebRTC connection from the browser is not always noticed quickly. Now the "goodbye" message the page sends when you press End/Leave (or close the page) makes the server tell the other person immediately; the later connection close is harmless (tested).
Still possible: the server on Oracle was running old code. It needs `git pull` and `oracle_update.sh`.

## Bug sweep after the new look (22 Dec 2026)
Found and fixed:
1. The live words the other person is saying ("They are saying: ...") had disappeared when the top status line was reduced to "mic is open" only. Restored as its own line.
2. Screen readers were no longer told whose turn it is once the big top line was hidden. Added a hidden status line that says it ("Ravi is speaking. Please wait.").
3. A very long unbroken name (24 letters) pushed the page sideways on a 320 px phone through the new language pills. They now wrap inside the pill. Re-swept 320 to 1280 wide in English, Hindi and Telugu: no sideways scroll, no page errors.
Checked and fine: all 130 text keys exist in English, Hindi and Telugu; 227 automated tests pass; lint clean.
Not tested: real phones, other browsers, real voices, two real people.

## Muted while speaking was not warning (22 Dec 2026, found by the user's own test)
Cause: the "you seem to be speaking but you are muted" check opened a SECOND microphone, which some laptops refuse (the same laptop that shows "Could not start audio source"), and the check failed silently. Fix: it now listens through a copy of the call's own microphone track. A copy has its own on/off switch, so it hears while the call's track is muted, needs no second microphone, and also works on iPhones. Proved in a test browser with a fake microphone: the copy heard sound (level 0.12) while the muted original heard nothing (0). Also the audio listener is now resumed explicitly, and a failure is written to the browser console instead of being swallowed. Not proven on real laptops and phones: please test once (mute, speak, expect the "You are muted" bar and a beep).

## Three sizes (22 Dec 2026)
- Phone: one column, as before.
- Tablet (700 to 999 wide): a wider card.
- Desktop (1000 and wider): in a call, a left panel (status, language chips, alerts, call buttons) and a big conversation area on the right; before a call the form stays a comfortable card in the middle. Swept 320 to 1280 wide in English, Hindi and Telugu: no sideways scroll, no page errors.

## Every interruption and alert, in one table (22 Dec 2026)
| What happens | What the person sees and hears | Where handled |
|---|---|---|
| They speak, I speak at the same time | Amber "Not heard. Ravi is speaking. Wait, then say it again." + beep; their circle is lit orange | server floor, page alert |
| My last sentence is still being translated and I speak | Amber "Not heard. Your last sentence is still being translated..." + beep | same |
| The translation is playing on my phone and I speak | Amber "Not heard. The translation is playing. Wait, then say it again." + beep (new today) | same |
| I am muted and speak | "You are muted" bar with Unmute button + beep (now listens through a copy of the call's own microphone) | page |
| My microphone stops (headphones or Bluetooth unplugged, another app or a phone call takes it) | Amber "Your microphone stopped. Check your headphones or other apps..." + beep; clears when sound returns (new today) | page, track events |
| The other person leaves on purpose / loses connection | Toast plus a red card "Ravi left the call." / "lost their connection." | server tells at once |
| The other person joins or comes back | Toast "Ravi joined." / "is back." | server |
| My connection is weak, drops, comes back | Weak-network warning, "reconnecting", beep when it drops and when it is back | page |
| I have no network | Offline notice; reconnects by itself when the network returns | page |
| Same language on both sides | Warning while choosing, warning during the call, translation skipped until one changes | page and server |
| Microphone refused / busy / not found | Plain message saying which and what to do | page |
| Code wrong / room full / link expired / engine mismatch / server busy / too many calls | Plain message each, in English, Hindi and Telugu | page |
| Speech-to-speech fails | Room drops to Cascading, both told | server |
| Call time limit / idle | Call-ended message with the reason | server |
| Echo or a cut-off sentence | Small "say it again" note under the cards | server |
| Screen locks (phone) | Screen is kept awake during a call where the browser allows it | page |
Not tested for real: Bluetooth/headphone unplug on a real device, a phone call arriving mid-call, a locked screen on iOS.

## Language asked once, small dropdowns on phone (22 Dec 2026)
- The language is picked once, on the first screen. The "Before you start" window no longer asks it again (it shows the "I speak" choice only when you would end up on the same language as the person who invited you). The in-call Settings no longer repeat "Screen language"; changing your language during a call is still one tap on the "Change" pill.
- On phones the language pickers are small one-line dropdowns instead of big cards. Desktop is unchanged.

## "Left the call" window, call-ended page, page-language pill (22 Dec 2026)
- When the other person leaves or loses connection, a window pops up in the middle: "Ravi left the call." (or "lost their connection") with two buttons, "Wait for them" and "End call". The red banner at the top is gone; after "Wait for them" a calm waiting card remains. If they come back and leave again, the window appears again.
- After a call ends, the whole screen becomes a "Call ended" page (who with, how long) with "Back to main page" (and "Rejoin" only if the other person was still there). Tapping it goes to the main page.
- The page language is a tiny pill in the top corner (globe + EN / हिं / తె); tapping it lists the full names.
- A crash was caught while testing this (an effect used the room state before it existed) and fixed before packaging; sweeps re-run clean.

## Top drop-downs in a call: language and pause (22 Dec 2026)
Inspired by the user's sketch: at the top of a two-device call there are two small drop-downs. "My language" opens a list (tick on the current one) and the new language applies from the next sentence. "My speed" opens Short / Normal / Long pause with a Done button. Escape or tapping outside closes them. They replace the "Change" pill and the repeated "I speak" and talking-speed boxes in Settings, so each choice lives in one place. Desktop shows the same bar, bigger, at the top of the left panel. Fixed on the way: on desktop the "Mic is open" line sat above the header (grid row), and join toasts were pushed sideways.

## Design v3 and "My speed" (22 Dec 2026)
A full visual redo, same features:
- Look: very light background with a soft glow at the top, almost no borders or boxes; iris blue = me, coral = the other person, teal = translation, amber = warnings; Bricolage Grotesque for headings and Figtree for text (Hindi and Telugu use Noto).
- Conversation is a messenger: my sentences on the right in a blue bubble, theirs on the left in white.
- The three steps are a thin timeline of three circles (no container). The status sentence is plain coloured words with a small pulse.
- Controls: one dark floating dock at the bottom (mic, share, settings, network, leave); End on one device is a white pill.
- Top of a call: status on the left, globe (page language) in the corner, then two drop-downs "My language" and "My speed" (Fast / Normal / Slow, as before).
- Windows (leave, share, name, left-the-call) have rounder corners and a blurred backdrop.
- Checked: layouts 320 to 1280 wide in English, Hindi and Telugu, no sideways scroll (one 6 px overflow at 320 wide caused by the new dock was found and fixed).
- Not checked: how the real web fonts look (the test machine cannot download them), real phones.


## 22 Dec: Design v4, the call is its own dark screen

- During a call the page turns dark and immersive (like FaceTime/Meet). Before and after the call it stays light.
- Two big faces at the top: you (purple) and the other person (coral). Initial letter, name, language under each.
- The speaker gets a glowing ring. Your ring is green when your mic is open, grey with an amber mic-off badge when muted.
- The middle connector shows what the translator is doing: teal spinning arrows while translating, teal speaker while the translation plays.
- Their messages are white bubbles on the left, yours glow purple on the right. Controls are a frosted-glass dock.
- Menus, windows (Leave, Share, name) and the settings sheet stay light and readable on the dark screen. On desktop, settings are glass-styled in the left panel.
- Speed menu: Fast / Normal / Slow, each with a short hint ("Translates sooner", "Balanced", "Waits longer when you pause").
- Animations stop for people who turn on reduced motion.

## 22 Dec (evening): Design v5, chat first, no boxes
- The two people are a slim strip down the left edge (initial, short name, language, speaking ring, translation connector between them). The conversation gets the full width and height.
- Dropdowns are plain words with a hairline, notices are a thin coloured line, settings on desktop is a flat list. Bubbles have one squared corner like real chat apps.

## 22 Dec (late): Design v6, tidy bordered panels
- Back to clear boxes, but tidy: the people strip, the conversation, notices, dropdowns, settings and the control bar all use the same hairline border and rounded corners on the dark call screen.

## 22 Dec (night): Design v7, the call band
- One calm panel. Top of it is the call band: you on the left, the other person on the right, and ONE status pill in the middle: Your turn (green) / You're speaking (purple) / They're speaking (coral) / Translating… (teal) / Playing… (teal) / Mic is off (amber). A hairline separates it from the conversation, which takes all the rest.
- The old separate "Mic is open" line is gone (the pill says it; screen readers still get the full sentence). Same layout on phone, tablet and desktop, only the sizes grow.

## 23 Dec: Design v8, Zoom style (final)
- During a call the whole screen is the conversation. Top: a thin bar with who is on the call and ONE status pill (Your turn / You're speaking / They're speaking / Translating… / Playing… / Mic is off); connection dot, signal bars and the page-language globe sit above it.
- Everything else is in the icon bar at the bottom: Mute, Language, Speed, Share, Settings, Leave. Language and Speed open small pop-up menus above the bar. Settings opens as a drawer (side drawer on desktop, bottom sheet on phone), never as a permanent panel.
- Desktop is one wide screen (no more left panel). Notices float over the chat.
- Network quality moved to the signal bars at the top (Network button remains on the one-device screen).

## 23 Dec (later): no side panel, "Wait time", floating notices
- The settings side panel is gone. In a call the bottom bar has "More": Copy conversation, We are in the same room (tick), Technical details (a centred window, not a panel).
- "My speed" was misleading, so it is now "Wait time" (timer icon): how long the app waits after you pause before translating. Short = translates right after I stop; Normal = balanced; Long = waits if I pause a lot. Same wording in the first-screen setup window and in Hindi/Telugu.
- A healthy connection shows nothing at the top; the connection dot and signal bars appear only when something is wrong.
- Every notice floats and never pushes the chat: joined/left toasts and amber "not heard" alerts at the top, the weak-connection warning, the "you are speaking but muted" bar with an Unmute button and the saved-sentences note just above the icon bar.

## 23 Dec (night): speaking glow
- Whoever is talking is shown the way Zoom and Meet do it: a thin white ring and a soft pulsing glow around their circle (purple for you, coral for the other person), and their name gets a little brighter. Your circle has a green ring while your mic is open and waiting. The middle pill shows the translation step (Translating… / Playing…).

## 23 Dec (night): one design on every screen (v12)
- The whole app now shares the night-sky look: start page, One device / Two devices, joining by link, first language picker, "Call ended" page, waiting for the other person, the One-device call and the two-person call.
- Same parts everywhere: glass panels with thin borders, a glass switch for One device / Two devices, violet gradient buttons, coral and teal language accents, soft glow instead of hard shadows.
- Small windows (your name, Share, Leave, technical details) stay white cards so they stand out on the dark page.
- Checked at 320 to 1280 px in English, Hindi and Telugu: nothing scrolls sideways.

## 23 Dec 2026, update AJ: full-screen desktop and one-device translator
- Root cause of the missing language popup and the blank "Call ended" card: a blur filter on the page container trapped the full-window overlays inside the card. The filter is removed; both overlays now cover the whole window.
- The language popup shows once per browser (first visit). Open a private window to see it again.
- Desktop (700px and wider) uses the full window; no card. Start page is two columns on wide screens.
- One device is a plain translator, not a call: Stop button, swap-languages button, no call wording.
- Two-device call: clock and call length at top-left, network signal chip (word + bars, tap for details) at top, More menu has Copy conversation, same room, Larger text, Technical details.

## 23 Dec 2026, update AL: one device shows each language once
- The two big talk buttons carry the language names. The language boxes at the top are gone during translation.
- To change a language mid-conversation: bottom bar, Language. A small window opens with both pickers and a swap arrow.

## 23 Dec 2026, update AM: one device, a language under each mic
- One device: two big mic buttons, each with its own language picker underneath. Tap the picker to change that side's language at any time. No arrow, no pickers at the top.
- Speed setting renamed to "How I speak": Fast / Normally / Slowly (Slowly waits longer before translating). The hint only shows when Slowly is chosen.
- Name window title is now "What's your name?".

## 23 Dec 2026, update AN: muted-speech alert and turn label
- The "you are speaking but your mic is muted" alert reacts to quieter speech and repeats every 8 seconds while the person keeps talking.
- The call band no longer says "Your turn" (the app cannot know whose turn it is). It says "Mic is on". Whoever starts speaking first holds the floor; the other person's speech is held until they finish.

## 23 Dec 2026, update AO: name window language bug, "You can speak"
- Fixed: choosing a language in the first-visit popup and then pressing Continue in the name window changed the language back to English. The name window now only changes the language if the person changed it there.
- The call band says "You can speak" when the mic is on and nobody is talking.
- On very narrow phones (under 360px) the network chip shows bars only, so it no longer touches the language button.

## 23 Dec 2026, update AP: "Anyone can speak"
- When the mic is open and nobody is talking, the call band says "Anyone can speak" (the app cannot know whose turn it is).

## 23 Dec 2026, update AQ: audit round
- Escape now closes the Settings window during a call and the name window (same as "Use one device").
- Speech-to-speech on one device: the two language boxes no longer leave a gap where the swap arrow used to be.
- Phone start page: the privacy line and version stamp are no longer hidden behind the Start button.

## 23 Dec 2026, update AR: name box, call ended page, muted listener
- Fixed: text typed in the name window was white on a white box (invisible). Light pop-up windows now force dark text in their boxes.
- "Call ended" page redesigned: icon, large title, who and how long, Rejoin (when possible) and Back to main page.
- Muted-speech listener: if the copy of the call microphone turns out to be silent for 2 seconds, it switches to a separate microphone stream.

## 23 Dec 2026, update AS: muted-mic alert back to the method that worked
- The alert worked in earlier versions (it opened its own microphone stream). A later change made it listen through a copy of the call's microphone track, which can be silent on some devices, so the alert never fired. Restored the earlier method, unchanged.

## 23 Dec 2026, update AT: ended page on top, muted alert on phones
- "Call ended" page is now drawn directly on the page body, so nothing in the layout (the two-column start page) can squeeze it into half the screen.
- Muted-speech alert: adaptive sensitivity (phone microphones are quieter than laptops), automatic gain on the listening stream. iPhone: listens through a copy of the call microphone, because a second microphone stream can cut the call there.

## 23 Dec 2026, update AU: name window
- Removed the "Use one device" button (it was misleading). The window has one Continue button and a small close (x), which still returns to the One device tab.

## 23 Dec 2026, update AV: no joining in the host's language
- A person opening an invite link now sees, before joining, who is waiting and in which language. The name window always shows an "I speak" picker for joiners, pre-set to a different language.
- Picking the same language as the host shows "{name} speaks {language} too. Pick a different language." and disables Continue and Join until it is changed. The in-call same-language warning stays as a second safety net.

## 23 Dec 2026, update AW: readable notices, centred alerts, desktop call design
- Fixed: the "X is waiting for you" note and the same-language warning on the start page were white on white (phone). They are now solid dark and amber boxes.
- Tablets and desktops: alerts (toasts, "you are speaking but your mic is muted", weak connection) appear in the middle of the screen, larger, with a dim backdrop for the mic alert.
- Desktop call: narrower, centred conversation (940 px), bigger name tiles with larger avatars, speech bubbles no longer pinned to the far edges.

## 23 Dec 2026, update AY: pop-ups centred, no scroll on the desktop start page
- All pop-up windows (language, name, share, leave, call ended) are drawn directly on the page body, so they are centred on the whole window and dim the whole page. Before, on wide screens, they were squeezed into the right-hand column.
- Desktop start page: the empty "How it works" box is hidden on big screens, so the page fits without scrolling at normal window heights.

## Update AZ (23 Dec 2026): desktop start page with a live example
- Problem: on wide screens the start page was a form on the right and empty space on the left.
- Fix: from 1000 px wide, the left side shows the headline "One device: "Speak your language. Be heard in theirs." Two devices: "Speak your language. Be heard in theirs. And hear them in yours." (changed on 2 Jan 2027 from "Speak yours. Hear yours. From anywhere.", which did not say what the mode is)" plus a sample conversation (English and Hindi). It is decoration only (`aria-hidden`), shows no real data, and is hidden on phones and tablets.
- Checked: no scroll on the desktop start page at 1912x900, 1280x720, 1280x680 and 1100x760; phone layout unchanged.

## Update BA (23 Dec 2026): speaking during a translation, one device
- Out-of-turn speech is not kept (server default). On one device the "Not heard" notice now says the translation is playing, instead of the two-device "X is speaking" text.

## Update BB (23 Dec 2026): faster alerts
- Muted-mic alert now reacts about 0.5 s after speech starts (measured with a test file whose speech starts at 3.0 s: alert at 3.5 s). It calibrates for 0.2 s instead of 0.6 s, checks every 50 ms, and may repeat after 12 s instead of 20 s.
- The "Not heard" alert for speaking out of turn comes from the server as soon as it hears speech (about 0.1 s of sound). If it feels slow on the live site, the server was busy or is still the old version.

## Update BC (23 Dec 2026): language asked every time the link is opened
- The "Choose your language" window now shows each time the link is opened in a new tab or window (kept for the tab, so a reload does not ask again). The page then switches to that language.
- With an invite link, the language window comes first and the name window follows it.

## Update BD (23 Dec 2026): a call that ends by itself shows the "Call ended" card
- Before: when the call ended without the person pressing Leave (5 minutes of silence, safety limit, or a connection that could not be restored after 6 automatic tries), the page only showed a red error line.
- Now: the same "Call ended" card appears, with the reason, **Rejoin** (two devices) or **Start again** (one device), and **Back to main page**.
- A dropped connection is first retried automatically (up to 6 times, waiting a little longer each time, and at once when the network comes back). The sentence being said is kept and sent again. The other person sees "X lost connection" and can carry on waiting.

## Update BE (23 Dec 2026): copy the conversation, alerts stay longer
- A small "Copy the conversation" button sits above the call bar whenever there is something said (one device and two devices). In two devices each line starts with the speaker's name and language. The same button is on the "Call ended" card and in More.
- Alerts stay on screen as long as it takes to notice and read them: 1.5 s plus 2.5 words per second (a slow reading speed, about 150 words a minute), 30% longer in Hindi and Telugu, never under 4 s or over 9 s. Examples: "Ravi joined." 4 s; "You are speaking, but your mic is muted." 4.7 s; "Not heard. Your last sentence is still being translated. Wait, then say it again." 7.1 s. The x closes any alert sooner. These are reasoned values, not user-tested ones.

## Update BF (23 Dec 2026): a second voice (Sarvam) between Cartesia and Edge
- Why: Cartesia's free plan is small (about 18.5K credits a month, 89% used on 23 Dec). Edge TTS is free but less natural.
- Now: the voice tries Cartesia, then Sarvam Bulbul (made for Indian languages, free credits, no card), then Edge. A voice without its key is skipped. The page needs no change.
- `TTS_ORDER` changes the order. `TTS_ORDER=edge` uses only the free voice, to save credits while testing.
- Tested: the voice order, a missing key, and that a language change reaches Sarvam (Telugu becomes te-IN). NOT tested: a real Sarvam call with a real key.

## Update BF (23 Dec 2026): a sent sentence closes its speaker's microphone, and a language change is handled calmly
**Speaking while your own sentence is being translated (two devices).** Before: the person who had just spoken still held the floor, so what they said next was accepted and translated as another sentence. Now: once the app decides a sentence is finished and sends it to be translated, that person's microphone is closed until the translation has finished playing (at least 0.6 s, never more than 30 s). If they speak meanwhile they get the "Not heard" alert once and can say it again. The other person's microphone was already closed during this time. Nothing is stored (as before).
**Changing language in the middle of a call.** Cause: Deepgram listens in one language at a time; to change it, the connection is closed and opened again, and audio sent in between is dropped, so the first words after a change were lost or misheard without any sign. Now: when the language changes, the person's microphone is closed until Deepgram is connected again (at most 3 s) and the page shows "Switching language... one moment, then speak." The other person's conversation is not interrupted.
- Tested: the sealing (a sent sentence closes the microphone, reopens when the translation is done, never blocks longer than 30 s), the microphone closed while switching, and that sending a sentence seals the speaker. NOT tested: a real Deepgram reconnect time on the Oracle server, real speech.
- Not solved: speaking a different language without changing the selector. Deepgram needs the language in advance; the page's language buttons are the way to change it.

## Update BG, 23 Dec 2026: developer panel

Why: the latency felt slow and nobody could see where the time goes.
What: More > "Developer panel" (or add `?debug=1` to the link). It shows the numbered list of components a sentence passes (who owns each: browser, our code, model, service), the measured time of each stage for the last sentence (recognise, built-in wait, translate, voice), totals for the call, ping to the server, a table of sentences, and a "Copy report" button (no keys, no personal data).
Honest limits: the stage times are the server's own marks per sentence; the built-in wait shown at the top is calculated from the settings in the code, not measured; the hints are rules of thumb; ping is page to server only (the audio path over WebRTC cannot be timed from the page). Tested with sample numbers on a demo page only (labelled SAMPLE); not yet with a real call.

### Update BG, part 2: the panel names each service
Each measured sentence now carries the name of the service that did each stage (for example Deepgram Nova-3, Groq openai/gpt-oss-120b, Cartesia), so a slow stage points at one service. The panel also shows Pipecat's own first-byte and processing timings per service, a 1.0 s goal with a proposed budget per stage (a target we chose, not a measurement), colour status per stage, and a separate view for the speech-to-speech engine (Gemini) with its own steps. "Copy report" contains all of it. Not tested with a real call yet; screenshots use sample numbers marked SAMPLE.

### Update BG, part 3: every component on the path is timed
The server now records a timeline for each sentence, in seconds from the real end of the speech: the voice detector confirming silence, the turn timer deciding the turn is over, the last words from the recogniser, the Dispatcher sending the sentence, the first translated words, the first sound. The panel turns it into one row per component (Silero VAD, Turn timer, speech recognition, Dispatcher, translation, voice), plus server health (busiest delay, processor use) and ping. The recogniser runs at the same time as the voice detector and the turn timer, so only the extra time it kept the sentence waiting is counted; the rows add up to the total, and anything that does not is shown as "Not accounted for". The microphone gate and Handoff do no waiting of their own, so they have no row; their cost would show as server lag. Not yet checked on a real call.

### Update BG, part 4: shorter built-in waits (all modes, one device included)
Why: the only large latency we can calculate from the code is our own deliberate waiting. One device and two devices share the same turn timer and Dispatcher, so they share the same waits; one device recognises with Whisper on Groq (after each pause) instead of streaming Deepgram, which probably still finishes inside the turn timer (unverified: the panel's "Waiting for the last words" row will show it).
What changed: silence that ends a turn 0.7 to 0.5 s, first wait after stop 0.25 to 0.2 s, finished-sentence wait 0.9 to 0.6 s, extra wait for Hindi and Telugu 0.65 to 0.45 s, and that extra now follows the speed setting too (Fast shortens it, Slowly lengthens it). All are environment settings (PAUSE_SECS, AFTER_STOP_SECS, FINISHED_WAIT, INDIC_EXTRA_WAIT), so they can be put back without code changes. The "learned" wait still lengthens the wait for a speaker who carries on after a pause.
Calculated, not measured: English at Normal speed about 0.7 s of built-in waiting after the voice detector (before about 1.15 s), Hindi and Telugu about 1.15 s (before about 1.8 s), assuming the turn timer and the Dispatcher timer add up. Real numbers need a call.
Risk: a person who pauses 0.6 to 1 s in the middle of a thought may get two translations. Test with a slow speaker; if it happens, raise FINISHED_WAIT to 0.8.

### Update BH: the first real report found the biggest delay
A real two-device report showed every sentence of the other-language speaker waiting exactly 3.00 s in the Dispatcher (finished wait 1.0 s plus the 2.0 s "unfinished sentence" wait). The recogniser gave those sentences no full stop, so they all looked unfinished. Now: if a recogniser has returned no punctuation at all for this speaker in this call, a piece of three or more words that does not end on a connector counts as finished; the unfinished wait is 1.2 s (was 2.0) and the connector extra 0.6 s (was 1.0). The panel and the server log now say why the Dispatcher waited ("no full stop at the end" or "ends on a word a sentence cannot end on"). Not yet re-measured. Risk: a speaker who pauses mid-thought in such a language may get two translations; the "learned" wait still adapts.

## Changing language during a call (update BI)

| Situation | What happens |
|---|---|
| I change MY language while words I already said are waiting to be sent | Those words are translated right away as the old setting meant (like pressing Done), then the new language starts clean. Before: they could be joined to new-language words into a sentence nobody said. Test: `test_language_change_pending_only_with_waiting_words` |
| One device: I change the OTHER language while words wait | Same: waiting words go first, with the old pair |
| A translation is already being made or played when I change | It finishes in the language it started with (`turn_target` is fixed when the sentence leaves the Gate); the new choice applies from the next sentence |
| Two devices, both pick the same language | Nothing is translated ("same language" notice on both pages); choosing a different one starts translating again |
| One device, I pick the same language on both sides | The page swaps the sides; the server also refuses ("The two languages must be different") |
| Change that needs the other speech recogniser | Server answers `restart_needed`; the page tells the person to start again (not silently broken) |
| Deepgram reconnects for the new language | Microphone held closed up to 3 s with a "switching" notice, so no half-heard words |
| Someone speaks another language without changing the selector | NOT solved in two-device mode (known limit, documented); one device with Auto detects per sentence |
| Speech-to-speech engine | Gemini detects language itself; its docs warn it can struggle with very rapid switches. Untested by us |
| Several changes in a row | Each is applied in order; the last one wins |

Not yet tested on real calls: all rows above are checked by unit tests or code reading only.

## Update BK (23 Dec 2026): voice is Speechify first, Piper second
- Why: Cartesia's free allowance (20K characters a month) ran out in 2-3 days. Speechify's free plan shows 333K characters a month for Simba 3.5 (the model with Telugu and Hindi) and says it pauses instead of charging when used up.
- Now: default `TTS_ORDER=speechify,piper`. Piper runs on the server itself (voices downloaded while the image is built), so it needs no key and has no limit; it sounds plainer. Edge is no longer added by default; it is used only if no other voice is set up, so the app is never silent.
- Not tested from here: the real Speechify and Piper voices (the sandbox cannot reach them). Telugu quality needs a native-speaker listen. If the Piper download fails during the build, the build log shows a `PIPER:` line and the app skips Piper for that language.

## Update BL (23 Dec 2026): Groq no longer needed once a Sarvam key is set
- Now: with `SARVAM_API_KEY` set, translation is Sarvam (`sarvam-105b`, reasoning off), Telugu listening is Sarvam, one-device listening is Sarvam with language detection, English and Hindi listening stay on Deepgram. No Groq key is needed. Without a Sarvam key everything works as before on Groq.
- Backup: Sarvam's credit is one pool for all its models, so a second Sarvam model cannot cover "no credit left". If `GROQ_API_KEY` is set, Groq takes over from Sarvam when Sarvam reports a limit or no credit, and the failed sentence is sent again; new calls start on Groq for 6 hours after a switch. `TRANSLATE_BACKUP_PROVIDER=off` disables it. Tested with a simulated error and an offline switch only.
- Risk to check first: **one device now uses Sarvam instead of Whisper.** It is built for it (the sentence arrives tagged with its language) and tested with simulated audio, but never with the real service. The "tap a language to correct the guess" button does not apply to Sarvam. If one-device calls misbehave, set `STT_PAIR_PROVIDER=groq` in the server file and restart; nothing else changes.
- Optional, off by default: `CLAUSE_VOICE=1` makes the voice start at the first comma of a translation (when at least 28 characters have gathered) instead of waiting for the first full stop. It should lower the wait on long sentences. The price: each piece is a separate voice request, so the join can sound less smooth, and Speechify limits requests to 1 a second. Try it with the Latency inspector open and listen; if it sounds worse, leave it off.


## Update BN (23 Dec 2026): each language keeps its own voice

Found in the first real test: on one device the translated Hindi was spoken by the English voice, so it sounded like an English speaker reading Hindi. Cause: the Speechify voice was chosen once, when the call started (for the first target language); later language changes only changed the language label sent with the text, not the voice. Piper already switched voice per language; Speechify did not.
Fix: every Speechify request now uses the voice of the language that is current at that moment (SPEECHIFY_VOICE_TE / _HI / _EN). A test changes the language three times through the app's own settings update and checks that the voice changes each time. Not yet confirmed by ear on the real service.


## Update BO (23 Dec 2026): one-device screen and faster listening

From the first real one-device report (4 sentences only, so a rough first look): median 2.38 s from stop to first sound; on average listening (Sarvam) about 1.0 s, built-in waits about 0.9 s, voice about 0.9 s, translation about 0.2 s.
- Bubbles: on one device the server labels every sentence "me", and the page pushed every "me" bubble to the right in one colour. Bubbles now sit on the side of their language (left language left, right language right) in that language's colour.
- After Stop on one device the page is simply ready again: no "Call ended" card and no duration (one device is not a call). If the server stops it on its own (nobody spoke, connection lost) a short "Translator stopped" card with the reason is shown.
- The banner "It is automatic: just speak, nothing to press" is now only shown where it is true (two devices, speech-to-speech). On one device the tip says to tap the language of whoever speaks.
- Listening speed: Sarvam finishes a sentence only after 1000 ms of silence by default (its documentation). The app now asks for 500 ms (SARVAM_SILENCE_MS, allowed 200 to 1500). This is a guess to be tuned by ear: lower is faster but can split a sentence when someone pauses to think.
Not measured yet: the new report numbers after this change.


## Update BP and BQ (23 Dec 2026): India first

Measured on the real server (one device, 4 sentences): the Speechify voice took 0.88 s on average to the first sound, although Speechify's own documentation quotes 74 to 75 ms from US East. Speechify has no India or Asia region (streaming always runs in US East), so every sentence crosses from Hyderabad to the United States and back. Likely the main cause; not proven.
Researched where each component runs (see docs/COMPARISON.md, "Where every component runs, seen from India"):
- Listening, English and Hindi: Deepgram has an India endpoint (api.in.deepgram.com; same keys and prices; Nova-3 works; Whisper does not). The app was using the global (US) endpoint. Now the default is the India endpoint (DEEPGRAM_BASE_URL goes back to the global one).
- Voice: the default order is now Sarvam (India, one persistent connection, language change without reconnecting), then Speechify, then Piper (on the server). Change it with TTS_ORDER.
- Not confirmed: whether Groq (translation backup only) has an India location; whether Deepgram's text-to-speech speaks Hindi or Telugu (nothing found, not used).
Not measured yet: the new numbers with these changes.


## Update BR (23 Dec 2026): Speechify taken out of the default voice chain
- Why: Speechify's streaming runs only in US East (its docs list no India or Asia region), so it is the slowest hop for users in India. Sarvam's voice runs in India and Piper runs on our own Hyderabad server.
- Now: default `TTS_ORDER=sarvam,piper`. If Sarvam fails (no key, credit used up, error) Piper takes over, free and unlimited, but plainer. Speechify code is kept and returns only if `speechify` is added to `TTS_ORDER`; its keys and voice ids in the server file are then ignored.
- Cost to know: Sarvam voice is paid per character (Bulbul v3: INR 3 per 1,000 characters, Sarvam pricing page, 23 Dec 2026), drawn from the same INR 100 credit as listening and translation.
- Not measured yet: how Sarvam's voice and Piper sound in Telugu, Hindi and English on this app, and how fast each starts. The real report after this update will show it.

## Update BS (23 Dec 2026): the Developer report now shows the text on screen
- Why: Hindi (and Telugu) text looked messy on screen, and the report had only numbers, so the cause could not be told from the report. Nothing in the code that sends or draws the text splits words: the server sends each translated sentence whole, and the page loads Noto Sans Devanagari / Telugu.
- Now: the report ends with "TEXT ON SCREEN": the last 8 sentences (heard and translated words) with a count of the scripts used (Devanagari, Telugu, Latin, digits, one-letter words, replacement mark, invisible characters). Broken letters, English letters inside Hindi, or split words show up in those counts.
- Also: font weight 700 is now requested for the Hindi and Telugu fonts (the page used weight 700 but only 400, 600 and 800 were loaded).
- Speed tuning needs no upload: FINISHED_WAIT, AFTER_STOP_SECS, INDIC_EXTRA_WAIT, PAUSE_SECS and SARVAM_SILENCE_MS are settings in the server file (see .env.example).

## Update BT (23 Dec 2026): engine cards and true privacy text
- Audit of speech-to-speech (`direct.py`): it already uses the newest model, covers one device (two connections, nothing to tap) and two devices (one connection), closes idle connections, replaces a connection on GoAway, drops to Cascading by itself when the key, region or free allowance fails, keeps the echo protection and shows the same transcript and Developer report as Cascading. What was out of date was on the page.
- Fixed: the privacy line for Cascading still named Groq and Cartesia. It now names Sarvam and Deepgram for listening, Sarvam for translation and voice, and the server's own voice as the backup (English, Hindi and Telugu; Hindi and Telugu wording needs a native-speaker check).
- Fixed: the README still described Speechify as the first voice and a 0.7 s pause.
- New: the engine is chosen with two large cards (Cascading, Speech-to-speech), each with a one-line path, instead of a small dropdown.
- Not measured: how fast and how good speech-to-speech is from India. Run one device and two devices on the Speech-to-speech engine and read the Developer report.

## Update BU (23 Dec 2026, replaced by BV): Automatic or Tap to talk, and Send now (both engines, one or two devices)
- Why: the app only worked hands-free. Some people (slow speakers, noisy rooms, a pause in the middle of a thought) want to decide themselves when a sentence is finished, and speech-to-speech ignored the "end of turn" signal completely.
- New setting "Talking": **Automatic** (default; it sends when you pause, as before) or **Tap to talk** (the microphone is closed until you tap; tap again to send; nothing is sent on a timer). It is remembered on this device and can be changed during a call. It is in the pre-call options, in Settings during a one-device call, and in the Speed menu in a two-device call.
- New button **Send now** (Automatic only): shown while the microphone is open. It translates what you have said right now without waiting for the pause. In Tap to talk, the microphone button itself is the "Done" button (its label changes to Talk / Done). Holding the mic button or Space (push to talk) still works.
- Speech-to-speech: "Send now" / Done now stops sending sound after a 0.3 s tail, tells the model the speech has ended (`audio_stream_end`) and closes the bubble as soon as the translation has come back. If the model ever refuses that signal, it is not asked again on that call and the normal pause decides (tested).
- Cascading: "Send now" / Done ends the turn on the server at once. In Tap to talk the 20 s safety net stays (if someone forgets to tap Done, the sentence is still sent).
- Defaults and waits are unchanged: nothing is cut off, interruptions stay off.
- Also fixed: in the one-device screen the card that was waiting (paused) had dark text on a dark background; it is now readable.
- Not yet measured with real people: how much time Send now saves in each engine (it should save roughly the pause, 0.8 to 1.6 s, but only a real report can show it). Hindi and Telugu wording of the new labels needs a native-speaker check.

## Update BV (23 Dec 2026): speech-to-speech keeps listening; one hands-free mode, no choosing
- Bug found in speech-to-speech (one device, reported as "it hears Hi, and then nothing"): the Gemini model starts speaking its translation after the first words, while the person is still talking. On one device that voice comes out of the speaker the microphone listens to, so the microphone gate closes while it plays, and the rest of the sentence was dropped (the page then said "Not heard. The translation is playing."). Cascading never had this because it waits for the end of the sentence.
- Fix: the translated voice is held back while the person is talking and for 1.0 s after the last sound (times "How I speak": 0.7 / 1.0 / 1.8). The model keeps translating meanwhile, so most of the translation is ready when the pause comes. "Send now" plays it at once. Tunable on the server without an upload: `DIRECT_HOLD_SECS` in `~/translator.env`. Two devices hold too (one speech is never played in pieces) but at most 8 s, because nothing can be heard back on the other person's device.
- Also: if the microphone is muted in the middle of a sentence (no sound arrives, so the voice detector never says "stopped"), the held voice is released after 1.5 s instead of waiting for ever.
- Removed again: the "Automatic / Tap to talk" choice. There is one hands-free mode. The two things people need work at the same time: it sends when you pause, and **Send now** appears while a sentence is being said (it also plays a held translation at once). Holding the mic button or Space on a muted microphone still works as push to talk in two-device calls.
- One device, Cascading: the language of each sentence is detected (Sarvam tells English, Hindi and Telugu apart) and decides the direction. Before, the app assumed that after each translation it was the other person's turn, so an English speaker who carried on was treated as Hindi. Now it never assumes a turn: whoever speaks, in any order, is translated into the other language. Where a language cannot be detected (not the case for the current setup) the old turn-passing is kept.
- One device, both engines: the same screen. Two cards, both "Listening…"; the card of the language that was heard lights up while its sentence is translated and played. Tapping a card pauses or resumes the microphone. The old speech-to-speech layout (language bars and a separate status line) is gone.
- Not measured: how long the 1.0 s hold adds in practice (it overlaps the model's own delay, so it should be less than 1 s), and how well language detection does on very short words like "ok" or "hi" (those are the likely mistakes). The next Developer report shows both. Hindi and Telugu wording of the unchanged strings still needs a native-speaker check.

## Update BW (23 Dec 2026): hold a card to say who is speaking; better detection for mixed sentences
- Why: hands-free detection alone is not enough in the real world. Very short words ("ok", "hi"), Hinglish (Hindi with English words in one sentence), a noisy room, or a recogniser that tags the wrong language all give a wrong direction, and the person had no way to fix it before the sentence was translated.
- Hands-free stays the default. Nothing to choose.
- New (one device, both engines): press and hold the card of the language you speak (about a third of a second). That language is then certain, with no detection. The microphone is open only while the card is held (if it was paused, it opens for the hold and pauses again after), and letting go sends the sentence at once. A short tap still pauses or resumes the microphone. After letting go, the language holds only until that sentence has been translated (at most 8 s), then it is hands-free again. In speech-to-speech the sound goes only to the connection that translates from that language, so the model cannot guess wrong either.
- Better detection: when most letters of a sentence are Devanagari (or Telugu) and only one of the two chosen languages is written that way, that language wins even if the recogniser said English. A Hindi sentence with a few English words is Hindi. Latin text keeps the recogniser's answer (romanised Hindi).
- The hint on the page now says so, in one sentence, for one device.
- Not built (decided against for now): a "wrong language, translate the other way" button on each bubble. It needs the sentence to be sent through the translator again in the other direction, which speech-to-speech cannot do (it only has sound).
- Not measured: how often detection is wrong in real use. If the Developer report shows wrong directions, say which words, and the next step can be tuned from that. Hindi and Telugu wording of the new strings needs a native-speaker check.

## Update BX (23 Dec 2026): one device is tap-to-choose again (both engines); speech-to-speech is told the spoken language
- Why: in real use, hands-free detection on one device mixed up Hindi and Telugu (and sometimes reversed the direction). Detection cannot be made reliable enough for short sentences, mixed Hindi/English speech and noisy rooms, so Updates BV (detect every sentence) and BW (hold a card) are replaced. Update BV's held voice, Send now and the muted-microphone safety stay.
- One device now: tap the card of whoever speaks. That card stays selected until the other card is tapped; the app never passes the turn by itself and never guesses the language. Tapping the selected card pauses or resumes the microphone. After a translation has played, the other card pulses gently as an invitation to reply (the app does not switch for you). Same screen for Cascading and Speech-to-speech.
- Cascading: the speech recogniser (Sarvam Saaras) is told the language of the selected card, instead of detecting it itself. That removes the Hindi/Telugu mix-ups at the source. The language is changed live when the other card is tapped (Saaras takes this without reconnecting, per Pipecat's Sarvam service).
- Speech-to-speech, one device: the sound goes only to the connection that translates INTO the other language (before: both connections heard everything and the model decided). Both connections stay open, so tapping the other card is instant.
- Speech-to-speech, all modes: each connection now tells Google's transcription which language is spoken into it (`language_codes`, a documented option in the Google SDK). Without it the model tries to recognise any of 70+ languages, which is a likely cause of poor or wrong input text. If Google's server ever refuses this setting, the app connects without it (once, logged) instead of failing.
- Not verified: I cannot reach Google's service from here, so how much the hint improves the input text is NOT measured. The next speech-to-speech Developer report (TEXT ON SCREEN) will show it. The translated voice is still held until you pause (Update BV).
- Hindi and Telugu wording of the changed hints and steps needs a native-speaker check.

## Update BY: speech-to-speech voice that breaks up (status: unverified against the real model)

Reported: the translated voice is "robotic and broken, half I could not hear". Checked and ruled out by reading the code and Pipecat:
nothing in the speech-to-speech pipeline sends an interruption (no user aggregator, no RTVI turn strategy), so the output queue is not
cleared mid-sentence. Changes, each aimed at a plausible cause (not proven, Google cannot be reached from the build machine):
- A piece of voice ending in the middle of a 16-bit sample used to lose that byte, which shifts every later sample (crackle, robot voice).
  The odd byte is now kept and put in front of the next piece.
- Playback starts only when 0.6 s of the voice is already here (never waits more than 0.8 s), so a slow trickle does not play as short
  pieces with silences between them.
- The Developer report now prints for each sentence: pieces, seconds of sound, breaks in the voice, and the pace the model sent it at
  (1 = same speed it plays; below 1 means the model is too slow and a stutter is expected). That tells slow model from our bug.

## Update BZ: developer reports are saved

The Developer report of every conversation is saved in the browser (localStorage) a few seconds after each sentence and when the page is
closed, one entry per conversation (up to 40; the oldest go first if the browser is full). The panel's "Saved" button and tab list them,
open one, copy it or delete it. Clearing the browser's site data removes them. They are per browser: another phone or browser has its own.

## Update CA: the page remembers the person

No database is needed: these are kept in the browser (localStorage), like any app's settings. The first-visit language window is shown once
(it used to come back every time the app was opened). Remembered: page language, the language the person speaks, the language they
translate to, the name used on two devices (it was already remembered; the window shows it filled in), reading size, speed, the
"how I speak" patience. Not remembered on purpose: the engine (every visit starts on Cascading). It is per browser and per device; clearing
the browser's site data forgets it; private windows forget it when closed. Changing the page language (top right) or the speaking
languages updates what is remembered.

## Update CB: the two-devices name window is asked only once

The window ("your name, your language, how you speak") opens on Two devices only while no name is saved. After that it is skipped; the
name field and the language cards on the page change them, and Start still needs a name (a person who clears the name gets the window
back). Tested: no saved name shows the window, a saved name does not.

## Update CC: alerts and interruptions, checked again after updates BU to CB

Checked by reading the code and by tests (one device as it is now: tap-to-choose, no detection, no turn passing):
- Speaking while a translation plays (either engine): nothing reaches the recogniser, nothing is stored, the person is told once per
  stretch ("Not heard. The translation is playing..."), the microphone opens again by itself, and the next stretch tells them again.
  New tests use the real one-device seat settings (the older test used the retired `alternate` mode).
- Speaking before the voice starts (still translating): not an interruption, nobody is told off, it becomes the next sentence.
- Speech-to-speech never emits an `InterruptionFrame` (no aggregator, no turn strategy): the voice is never cleared mid-sentence.
- Every text the page uses exists in English, Hindi and Telugu (checked by a script). Hindi and Telugu still need a native check.
- The muted-speech, microphone-stopped, weak-connection, offline, peer-left, same-language and start-error alerts were not touched by these
  updates; two-device floor rules passed their full test set.
- Found and fixed: ARCHITECTURE.md still described the old modes (Whisper on Groq for one device, "the turn passes by itself", and "what
  is said meanwhile is kept" for two devices). It now describes what the code does.
- Not tested for real: Bluetooth or headphone unplug, a phone call arriving mid-conversation, a locked screen, two real microphones.

## Update CD: one device is manual; speech-to-speech keeps its input flowing

Asked for: one device manual. "Whoever wants to speak taps the mic and speaks, then taps stop; then the other person." Done for both engines:
- Tap a card: it records ("Speaking... tap when done"). Tap it again: Stop. The cards wait while the translation is made and played, then
  the other person taps their card. The old "Send now" button is gone (Stop does its job). Two devices are unchanged (automatic).
- The microphone is open only while recording; a pause never sends half a sentence; a forgotten Stop sends the sentence after 20 s.
- After Stop the page waits 0.7 s (last words reach the recogniser), then ends the turn and closes the microphone at 1.1 s. Cascading waits up to 3 s for words
  the recogniser has not delivered yet.
- Speech-to-speech "stops in the middle": the likely cause found in Google's forum is model-side (last words of a translation cut off, first word
  garbled at session start, worse when audio is sent in bursts). What we do ourselves: keep the input going in real time as silence until the
  model has finished (before, the stream stopped 1.5 s after the speaker, or even sooner on Send now), send a shorter burst (0.5 s) at the start,
  never close a sentence as "nothing came back" while the model is still working, never close it while its voice plays. Unverified until she
  tests it on the real server; the Developer report's "voice:" lines (pieces, breaks, pace) tell slow model from our bug.
- Not tested: a real phone, real microphones, the real Gemini service.

## Update CE: simpler screens (asked: "as layman as possible")

- One device: the "How I speak" speed menu is gone (it does nothing in manual mode). Two devices keep it.
- Start screen: each engine card has one plain sentence ("Hears, writes, translates, then speaks." / "One model listens and speaks directly.");
  the extra line below, and the repeated "Press Start, then speak.", were removed.
- Settings during a call: only "Copy the conversation" and a closed "Technical details" (engine, latency inspector, delays). Everything
  technical is folded away until opened.
- Found and fixed: the Settings window was drawn UNDER the two cards on a phone, so text overlapped. It is now above them.

## Update CF (replaced by CG): one device is just two mics (this went too far: see CG)

Asked for: "In one to one, keep two mics. Tap the mic, speak, tap to stop. Nothing else."
- The one-device screen while in use: the conversation, two mics (each shows its language and "Tap to speak" / "Speaking... tap when done" /
  "Translating..." / "Playing..."), and one End button. Removed from this screen: the Listening / Processing / Speaking strip, the "how to"
  note, the Copy button (it is on the start screen after End), Settings, Network, and the language boxes under the mics (change a language on the
  start screen). Two devices keep their own controls.
- "Technical details" (engine, latency inspector, saved reports) now always sits, folded, on the start screen, so the developer reports can be
  reached without Settings.
- Speech-to-speech model: gemini-4-live-translate is real (released 2 Dec 2026, a drop-in upgrade of gemini-3.5-live-translate-preview).
  The setting GEMINI_MODEL in the server's environment file switches back to the older model for comparison.

## Update CG: one device is two mics you tap, with the whole screen back

Asked for (after CF): "Keep two mics that do nothing unless I click them, like Zoom. Do not assume anyone speaks first. Why did you change the
interface? Where are Settings, the signal button?" CF removed too much. CG puts back everything that was there and changes only the mics.
- Back on the one-device screen: language boxes under the mics, the Listening / Processing / Speaking strip, the "how to" note, the Copy
  button, **Settings**, **Network** (signal) and **Stop** (same words as before).
- Mics: both idle (crossed-out mic, "Tap to speak") when the call starts. Press Start: no mic starts. Tap one: it records ("Speaking... tap
  when done"). Tap it again: it stops and the translation is made. Tapping the OTHER mic while one records only stops the first one. While a
  translation is made or played both mics wait; they are free again afterwards. A mic tapped by accident and tapped off at once (nothing
  heard, under 1.5 s) is not made to wait for a translation.
- Server (both engines): in one-device mode the first real sound after a tap is the start of speech and Stop is the end; the voice detector
  no longer decides, and the last sound after Stop does not begin a new stretch (tested). The 20 s forgot-to-Stop net counts real sound only.
- Speech-to-speech voice: a fixed preset voice ("Kore") instead of the model copying each speaker's voice; if the service refuses it, the
  call continues with the model's own voice. `GEMINI_VOICE=clone` restores the old behaviour.
- Not tested: real phones, real microphones, the real Gemini service. Hindi and Telugu wording needs a native check.

## Update CH (replaced by CI): one device is face to face (research first, then built; she did not like it)

Asked for: "It is not easy to understand. Look at how real translator apps look and do the same for one device. Think it through yourself."
What the research found (Google, Apple, Microsoft, Samsung, Pocketalk, Timekettle, Microsoft Research, the Skype Translator team):
- Real apps do not put two microphones side by side. They split the screen into two halves, one per person; each half has its own mic and
  shows the conversation in that person's language; the top half can be turned upside down for the person opposite.
- Automatic hands-free mode is where the complaints are (cut off mid-sentence, wrong language, a no-button beta "not ready"), and
  language detection is hardest for short, mixed Hindi/English speech. So manual stays; every real app keeps it as the safe mode.
- The other person is usually a stranger who does not know the app, so each half speaks to its person in that person's own language.
Built:
- One half per person. The half shows: the language picker (small), messages in that language (the other person's words, translated, big;
  what this person said, small and grey), the live words while speaking, and one big mic button.
- Each mic says what is happening, in the half's own language: Tap to speak / Speaking... tap when done / Translating... / Playing... /
  Please wait. While one person records, the other half says "Please wait" (tapping it still stops the first person, so nobody is locked out).
- "Face to face" button in the bottom bar turns the top half around (remembered). On a wide screen (laptop) the halves are side by side
  and the button is hidden.
- Settings, Network and Stop stay. The Listening/Processing/Speaking strip and the "Copy the conversation" pill are hidden on this
  screen only (the mic of each half now shows the same state; Copy is in Settings).
- Messages from a language pair that was changed mid-call are not shown in the halves (they stay in "Copy the conversation").
- Not tested: real phones, real microphones, the real Gemini service. Hindi and Telugu wording needs a native check.

## Update CI: one chat again, a translation bug, speech to speech back to its first settings

Asked for: cancel the face-to-face style ("two screens", "I like the whole one chat and one colour per language"), fix "not translating properly",
look at the latency, and find out why speech to speech stopped working.
- One device is again ONE conversation with a colour per language and, under it, the two mics with their language boxes, the phases strip, the
  copy button, Settings, Network and Stop (the screen of update CG). Both mics idle until tapped.
- Found in her Developer report (Telugu): the translation model repeated the instruction line ("Translate into తెలుగు (తెలుగు లిపిలో):") before the
  translation. It was shown on the page and read out by the voice. New step `CleanTranslation` right after the translation model drops an echoed
  instruction line (a real sentence that merely starts with those words is kept; tested), and the prompt now says never to repeat the first line.
- Latency in that report: "wait 2.4-3.5 s" is mostly the time between the end of her voice and her tap on Stop, plus the 0.7 s the page waits for the
  last words. The report counts from when the voice stopped, so it looks like our wait. The report line now says how long after the voice stopped
  Stop was tapped. Recognition (Sarvam) 0.8 s, translation 0.15 s and voice 0.26 s are normal. Not changed: the 0.7 s (it protects the last words).
- Speech to speech: since update CE three things were changed that she had not asked for; they are put back: the model is again
  gemini-3.5-live-translate-preview and the voice is again the model's own (cloned) voice. gemini-4-live-translate and the preset voice stay
  available with GEMINI_MODEL / GEMINI_VOICE in the server file. One device (both engines): the start of speech is the first real sound after a tap
  (a codec's hiss of up to +-40 is not speech; tested), the voice detector may also start it, and only the tap ends it.
- Not known: why speech to speech failed. The cause could not be reproduced here (no access to Google). If it still fails, the Developer report of a
  speech-to-speech call and the server log line (`journalctl`/`podman logs translator | tail -50`) will show it.

## Update CJ: faster Stop on one device, speech to speech back to its first settings

**Why.** After update CI the person reported that speech to speech "was working fine, then suddenly stopped" with no limit used, and that waiting felt long.

**Speech to speech: what was compared.** The Dec 21 `direct.py` (the version that worked) against the CI version.
Changes made since it worked: (1) a language hint for the transcript (`language_codes`), (2) the model default `gemini-4-live-translate`, (3) a preset voice, (4) a different start of speech on one device (the tap), (5) a short 0.5 s pre-roll and a real-time silence tail, (6) one device sends audio only to the connection into the other language.
Google's page for this model (last updated 2026-09-16) lists `input_audio_transcription` as an empty setting and does not document `language_codes`. Items (2) and (3) were already put back in CI. In CJ the language hint is also **off by default** (`GEMINI_HINT=1` turns it on). Config now matches the first working version.

**What other people report** (Google developer forum, 2026): free-tier projects losing real-time behaviour since 25 Aug with no error, sessions that open healthy and return only silence, and quality that differs between sessions on the same audio ("reconnecting re-rolls it"); the gemini-4 model dropping first words after pauses. None of it is a limit being used up.
**What we could not do:** reproduce it. We cannot reach Google from here, so the real cause is **not proven**.

**Safety net added (so it can be diagnosed and survived):**
- Server log now says per sentence how much voice was sent, how many pieces of words Google wrote, how many pieces of translation and how many seconds of voice came back, and how long the connection had been open.
- If Google writes the words but returns no translation, that connection is replaced (a new draw). Twice in a row: the page switches to Cascading with a clear message (`directFailed_silent`) instead of failing silently.

**Waits.** See `docs/WAIT_TIMES.md`. One device: the page waits 0.45 s after the tap (was 0.7 s) and the server now waits for words still being recognised, including a second piece of the same breath, instead of relying on a fixed timer.

**CJ also adds `scripts/test_gemini_translate.py`:** a test of Google's live translation on its own (no app code), run on the server with `podman exec translator python scripts/test_gemini_translate.py`. It plays one spoken sentence to each model twice and prints whether Google answered, was "born mute" (wrote the words, returned nothing) or was dead, with timings. It separates "Google" from "our code".

## Update CK: the pause wait is counted from when the voice stopped
From a real two-device report: the "wait" (1.0 to 1.5 s) started again when the words arrived, after the recogniser's own 0.8 s (Telugu), so the person waited for both. Now the wait is the silence after the voice stopped, and time the recogniser already took counts. The silence the speaker gets before a sentence is closed is unchanged, so the chance of cutting a sentence in two is the same as designed. The learned extra wait also fades by 0.3 s after each clean turn.

## Update CL: the speech-to-speech connection bug (found in the server log)
Log line: `DIRECT [te]: could not connect: TypeError: ... missing 1 required positional argument: 'voiced'`. Cause: in update CI the model's own cloned voice became the default (no preset voice), and the function that opens the Google connection then was called with one argument instead of two. So from CI on, speech to speech could not connect at all, and the page said "network". Google was not involved. The tests missed it because they use a fake opener; a new test now runs the real opener (with Google's client replaced) for every combination of preset voice and language hint, and fails on the old code.

## Update CM: "stuck after the translation" on one device, and a translating cue
Reported: speech to speech now translates, but after the voice ended the page stayed on "Translating" for 2 to 3 s with the mics locked.
Cause: the bubble (and with it the end of the voice, which unlocks the page) closed only after 1.6 s of silence from the model, as if the person might still be talking. After a Stop tap they have said they are done, so it now closes after 0.7 s of silence from the model (0.35 s when the model also says it finished). Part of the wait is Google's own delay before it finishes the last words; that cannot be removed here.
New cue: while the translation is on its way, a dashed chat-style bubble shows a letter that fades between the two scripts (A and अ), animated dots and "Translating into <language>". While the voice plays it shows sound bars and "Speaking <language>". It also says the mic rests for a moment and comes back by itself. Hindi and Telugu text need a native-speaker check.

## Update CN: the mic opens right after the translated voice ends (one device)
Request: "right after the translation is done, open the mics; the pause is useless". What still held the mic after the voice: (1) the bubble waited 0.7 s of silence from the model, (2) the page waited for that to close, (3) the server keeps the microphone shut for 0.35 s after the voice ends (`ECHO_TAIL_SECS`).
Changed: (1) is now 0.25 s, and 0 s when the model says it has finished, so the bubble and the page are released as soon as the voice has played. (3) stays: it is the time the sound of the speaker takes to die away in the room, and without it the app would hear its own translation and translate it again. If it ever feels long, it is one number.
Risk: if the model pauses for more than 0.25 s in the middle of its translation, the rest becomes a second short bubble. The voice is never cut. The server log now says how often the model reported "finished" (`said "finished"`), which tells us whether the 0 s rule is reliable.

**CO (middle ground):** after trying the CN numbers the person asked for a middle ground. The wait after the model's last sound, once Stop was tapped, is now 0.45 s (was 0.7 s in CM, 0.25 s in CN), and 0.15 s when the model also says it finished. The 0.35 s echo tail is unchanged.

## Update CP: the page is released the moment the voice has played (one device)
Reported: with CO the mics still opened more than 1 s after the translation ended.
Likely cause (not measured): the bubble waited for quiet from ALL of Google's streams, and the written text (input and output transcription) can arrive well after the voice, so the wait started again at every late piece of text. The page was released only when the bubble closed.
Changed: the page is now released by the VOICE alone: once the translated voice has finished playing (server clock) and either Google said it finished (`turn_complete`, or now also `generation_complete`) or no new voice came for 0.15 s, the page gets "voice stopped" and opens the microphones. The text bubble closes on its own timer. If the person taps again before the text bubble has closed, the old bubble is closed first so the two sentences are never mixed. The log line "DIRECT: the voice is done (...)" says which rule released the page. The 0.35 s echo tail on the server stays (it only silences the first 0.35 s after the voice, before a person can tap and start talking).

## Update CQ: audit of speech to speech with two devices
What was checked: every branch of `direct.py` that runs when there is a room (two devices), against what was changed for one device in CI to CP.
Found and fixed:
1. **The other person could not answer for as long as the sentence stayed open.** The sentence closes (and gives the floor back) only after the model has been quiet for 1.6 s, and late text from Google restarted that wait, so the listener's reply was blocked for no reason, the same fault as the mic lock on one device. Now, once the translated voice has finished playing and the model said it finished (or no new voice for 0.15 s), the sentence closes after 0.45 s of quiet (0.15 s if the model said it finished). A speaker who is still talking never triggers this.
2. **A false fail-over.** The CJ "mute connection" check could count a sentence as a Google fault when the person simply spoke the language the connection translates INTO (wrong mic, or the other language): the model correctly says nothing. Two of those in a row would have switched the room to Cascading with a wrong message. It now ignores a connection whose language matches what was heard (by the language Google reports, or by the script for Hindi and Telugu).
Not changed, but worth knowing: the translated voice is held until the speaker has been quiet for 1.0 s x the speed setting (`DIRECT_HOLD_SECS`). On one device that is needed (the voice would close the same microphone). With two devices in different rooms there is no echo reason; it only hides stalls in Google's stream. It is left at 1.0 s because the real cost cannot be known without a real report: look at "gaps" (breaks in the voice) in a two-device speech-to-speech report, and if there are none, try `DIRECT_HOLD_SECS=0.5` on the server.

## Update CR: the same alerts on one device as with two devices
Question asked: with two devices, speaking while the mic is closed gives "Not heard, wait" (the server sees the speech, for both Cascading and speech-to-speech, because the same HalfDuplex gate sits in front of both). Does one device have the same?
Found: no. On one device (a) tapping a mic while it said "Translating…" did nothing and said nothing (the button was disabled), and (b) speaking while no mic was on showed nothing (the "you are speaking but muted" check ran only with two devices). On one device the browser itself switches the mic off between taps, so the server hears nothing and cannot send "missed"; the page has to do it.
Fixed:
1. The mics stay tappable while translating. A tap shows "Translation is going on. Please wait a moment, then tap the mic." with the usual beep, and the message goes away by itself when the mics are free again.
2. The speaking detector (sound level measured on the device only, never sent) now also runs on one device while no mic is recording. Speaking then shows "You are speaking, but no mic is on. Tap a mic first, then speak.", or the "please wait" message if a translation is going on. It rests while the translated voice plays out of the same speaker, so it does not mistake the voice for the person. Like the two-device version, it is not run on an iPhone unless it can listen through a copy of the call's own stream.
Not alerts, on purpose: "someone else is speaking / do not interrupt" belongs to conversation turns, which one device does not have.
Not tested with a real microphone (the sandbox has none): the screens were checked in a browser preview, the level detector is the same code as with two devices.

## Update CS: lost internet and other interruptions, one device compared with two devices
Question asked: are the alerts for a dropped connection there on one device too?
Already the same in both modes (not tied to the mode in the code): the "You are offline" note, the "Connection dropped. Reconnecting (try n of 6)" note and its beeps (dropped, and back again), the "Weak connection" pop-up with a beep after about 8 s of bad answers, the "your microphone stopped" alert (headphones unplugged, another app took the mic), "your browser is blocking the translated voice", automatic reconnect the moment the network returns, the screen kept awake, and the "say it again" note for the sentence that was lost when the line dropped.
Found and fixed:
1. **A tap during a reconnect started a new conversation.** While the page reconnects, `live` is false, so the page looked like the start screen (Start button, language cards) in the pauses between attempts. A tap on a card (one device) or on Start (two devices) began a NEW call: it wiped the transcript and left the old retry running next to it (two connections). Now a reconnect in progress counts as "busy": Start is disabled and says connecting, the mode and engine switches are locked, and on one device a tap on a card means "try now" (it reconnects at once and keeps the transcript; if there is still no network it says so with a beep).
2. **One device had no signal bars** in the header (only two devices did), although the same measurement ran. Now both show it.
3. **The beep for "you are offline" came late** (after the connection check failed three times, about 8-12 s). Now it beeps the moment the browser says the network is gone, while a call is running.
Not changed, to be honest: when the line drops while someone is speaking on one device, the half sentence is lost (the audio never arrived); the page says "say it again" after it reconnects. Nothing can recover sound that never left the phone.
Not tested with a real network cut (the sandbox cannot cut a real connection): the reconnect code was read and the screens were previewed; the real test is airplane mode on and off during a call, one device and two devices.

## Update CT: a full test pass of everything changed on 23 Dec 2026
How it was tested: pyflakes on all Python (no undefined names), eslint on the page (no undefined names, no hook-rule errors), the whole test suite from an unzipped copy of the package, the real backend started locally with dummy keys and a real Chromium with a fake microphone (`?media=wav`, which does not need Daily's servers; the vendors' own services cannot be reached from the test machine, so translations were NOT tested, only calls, rooms, reconnects and screens), the screens in English, Hindi and Telugu at 360 px and 1280 px.
Found and fixed:
1. **The page could get stuck "busy" (introduced by CS).** If an automatic reconnect failed for a reason that ends the retries (microphone refused, a refusal from the server), the new "reconnecting counts as busy" rule was never switched off, so Start stayed disabled for ever. Every exit now clears it, plus a safety net that does so when the call has ended or a failure stopped the retries (a plain error while a retry is still waiting does not count: the dropped line reports one).
2. **A failed reconnect attempt ended all retrying (older bug).** With the server down for a few seconds (a restart), attempt 1 failed to fetch and the page gave up with "Could not reach the server", although it has 6 attempts. Now a failure that is only network or "server busy" tries again (2, 4, 6, 6, 6, 6 s apart); other failures (room gone, microphone) still stop at once. Tested for real: server killed and restarted after 5 s and after 14 s: the page came back by itself; server down for good: after the 6th attempt one clear error and Start works again. `scripts/e2e_reconnect.py` repeats this test.
3. **A planned engine restart could flash the start screen for 0.6 s** (a tap then began a new call). Now it counts as busy.
4. **A stale error was shown next to "Reconnecting (try n of 6)"** (the dropped line reports one). It is hidden while the page reconnects by itself.
5. **On a phone, the one-device notes covered the two mic buttons** ("Weak connection", "You are speaking but no mic is on", "kept"). They now appear at the top (phones) or above the mics (wide screens) and stack when there are two.
6. **A leftover "close soon" from a Stop tap with nothing open** (speech to speech) was inherited by the next sentence, which could then close after only 0.45 s of quiet while the person was just pausing. A new speech now clears it (regression test added).
7. **Out-of-date numbers in the docs and `.env.example`** (the pause was written as 0.7 s, the code uses 0.5 s; incomplete wait 2.0 vs 1.2; Hindi/Telugu extra 0.65 vs 0.45). Corrected.
Seen, not changed: when the backend process dies (not the internet), the browser itself takes about 16 s to notice. The page shows "No connection" after about 10 s and reconnects after about 16 s. Reconnecting earlier from the health check alone was rejected on purpose: if only the health address were blocked while the voice still worked, the page would tear down a working call.
Not tested (cannot be, from here): real speech recognition, translation and voices (vendor services blocked), speech to speech with Google, a real phone microphone and speaker, and a real network cut on a phone.

## Update CU: long sentences are never cut off (Cascading, one device), and the speech-to-speech mic is freed on time
Reported on 23 Dec 2026 from a Developer report (one device, English to Telugu, Cascading) and from speech to speech.
1. **A long sentence was sent in the middle (Cascading, one device).** Cause: in "I tap when I am done" mode every piece of words the recogniser returned still started the automatic timers (0.9 s fallback, the "finished" wait). When the recogniser returned nothing for 8 s while the person was still talking, the sentence was sent after 8 s (`max_hold`), the translation played, the speaker's microphone closed while the voice played, and the rest of what she said was lost with a "Not heard" alert. The Developer report showed it as "recognise 18.6 s + wait 8.0 s" with no "Stop was tapped" note. Fix: on one device, words arriving never start a translation, however long the gaps between them. Only the person's Stop tap does, plus the long safety wait (20 s) armed when the voice stops, for a forgotten tap. Two devices: the limit while someone is still speaking is now 15 s (was 8 s), and a send forced while the person is still speaking no longer shuts their microphone. Test: `test_done_mode_never_sends_in_the_middle_of_a_long_sentence_however_the_words_arrive` (fails on the old code), `test_a_forced_send_while_the_person_is_still_talking_does_not_seal_the_seat`.
2. **Speech to speech: the mic stayed shut after the translation (one device).** Found with the real server and a real browser, with a scripted stand-in for Google. With a clean ending the mic came back about 0.1 to 0.25 s after the voice. When the model sends quiet padding pieces after the voice (or its "finished" signal is late), each piece counted as "voice is still coming" and was queued in front of the speaker's "finished" signal: with 2 s of padding the mic came back about 2.1 s late. Fix (server): pieces whose loudest sample is below `AUDIBLE_PEAK` (150 of 32767) are padding. A pause between two words is kept (played when more voice follows); padding at the end is thrown away. After the fix the same test releases the mic about 0.15 s after the voice ends, with or without padding and with or without the "finished" signal. Tests: `test_silent_padding_after_the_voice_does_not_hold_the_page_back` and `test_a_pause_inside_the_voice_is_kept_but_padding_at_the_end_is_not` (both fail without the filter). Fix (page): a second, independent safety: after Stop, once the translated voice has been heard from this speaker and then 1.2 s of silence follow, the cards are freed, whatever the page's events say.
3. New log lines: "the voice is done (... n s after the last sound): the page is released", and "threw away n s of silent padding". The Developer report voice summary shows `padding_dropped` when it happened.
**Not testable from here:** what the real Google service sends. If the mic is still late after this update, run `podman logs translator 2>&1 | grep -E "DIRECT|the voice is done" | tail -30` and send the output with a Developer report.

## Update CV: speech to speech wrote Telugu speech in Kannada script
Reported on 23 Dec 2026. Cause: in speech to speech the app did not tell Google which language the speaker uses (`GEMINI_HINT` was off since update CG, because the hint was wrongly suspected of a connection problem that turned out to be a different bug). Google's own page for the model says its language detection "can struggle with closely related languages" and that such errors mainly affect the input transcript while "the language codes and final translation" stay accurate. Telugu and Kannada are close relatives, so the transcript of Telugu speech came out in Kannada script. 
Fix: (1) the language hint (`language_codes`, described in Google's SDK as hints about the languages in the audio) is now on by default and is always the language the person speaks (one device: the other language of the pair, for the connection that hears it; two devices: the person's own language). If the service ever refuses it, the connection opens again without it (existing `HintedConnect`). `GEMINI_HINT=0` turns it off. (2) Safety net: Telugu and Kannada scripts are laid out identically in Unicode (every letter 0x80 apart), so if the transcript still arrives in the neighbouring script, the same letters are moved into the expected script (`languages.fix_sibling_script`), and the language is marked as the expected one. Only Telugu/Kannada are repaired; other scripts are never touched. Tests: `test_telugu_written_in_kannada_script_is_put_back_into_telugu`, `test_the_speech_to_speech_transcript_shows_telugu_even_when_the_model_writes_kannada`, `test_the_language_hint_is_on_by_default`.
Cascading, one device and two devices: not affected by this. The speech recogniser is always told the language (Sarvam Saaras gets the tapped or own language, Deepgram the person's language); only the old two-language "pair" detection mode could mix languages and the page does not use it. Hindi: the same hint now applies to Hindi in speech to speech (Google could otherwise tag it as a neighbour such as Marathi or Urdu). Not repaired by the safety net: Urdu script (a different alphabet that cannot be mapped letter for letter), which the hint is meant to prevent.
Not testable from here: whether the real Google service now returns Telugu script with the hint on. If the Developer report or the log still shows `language hint was refused`, send me that line: `podman logs translator 2>&1 | grep -i "hint" | tail`.

## Update CW: a long speech, "Finished? Tap here", and a better translation prompt (23 to 24 Dec 2026)
Report: one device, English to Telugu, Cascading, one speech of 143 words (about a minute). 
**What the report showed.** The whole speech was recognised and translated in one piece, nothing was cut (the update CU fix works). The sentence took 21.2 s because the server waited exactly 20.0 s (`MANUAL_FALLBACK_SECS`) for the Stop tap: the report had no "Stop was tapped" note, which is how a tap is recorded. (From the report alone we cannot tell whether the tap was forgotten, late or lost.) 
**Changes.** (1) The Developer report now says so when the safety wait ended it: "one device: no Stop tap came for 20 s after the voice stopped, so the safety wait sent what was said". (2) On one device, when the person has gone quiet for 4 s and the mic is still open, the button changes from "Speaking… tap when done" to "Finished? Tap here to translate" and pulses, so a forgotten tap is noticed after 4 s instead of 20 s (en/hi/te; the Hindi and Telugu wording needs a native speaker). The 20 s safety wait itself is unchanged on purpose: shortening it would cut a person who is only thinking. 
(3) **A real risk found while reading the report:** the translation model was limited to 512 tokens (`max_tokens`). Telugu and Hindi use several tokens per word, so a speech of a minute or more could be cut off in the middle of the translation. The limit is now 2048 (`MAX_TRANSLATION_TOKENS`); it is only a ceiling, short sentences are not slower. 
(4) **Translation prompt.** The Telugu translation of the report's speech wrote the fillers as sounds ("అహ్", "అండ్ ఉమ్") and used an English word where a Telugu one is as common. The prompt now says: translate everything in order and leave nothing out; write the way people really talk (polite, not bookish; "మీరు"/"आप"); leave fillers (um, uh, you know, well, repeated words) out, never write their sound; everyday English words may stay in the target script; names by sound; avoid wording that depends on a gender that is not known. This is a prompt change, not a measured improvement: translation quality cannot be measured from the workspace (the vendor is blocked) and we have no Telugu reference translations. Check it with the same speech again. 
**Model choice, researched, not changed.** A public third-party test (github.com/shivanathd/sarvam-field-test, FLEURS/FLORES sentences, 32 sentences per language, formal prose, one reference translation, so differences under about 2 points are noise) found for English into Indian languages (chrF++): sarvam-translate:v1 51.8, Mayura 49.8, Gemini Flash 49.7, sarvam-105b 45.6 (the model this app uses); into English: Gemini Flash 64.3, sarvam-105b 57.8, sarvam-translate 52.5. So the model in use was the weakest of those tested into Indian languages, and a dedicated translator or Gemini could be more accurate. They were not switched on because: they cannot be tested from here (vendor hosts are blocked), their speed in this app is unknown (the current model answers in about 0.2 s), sarvam-translate is formal-style only and limited to 2000 characters per request, and its paid per-character price would use the shared Sarvam free credit about 100 times faster than the current model (the same test measured about ₹115 for 640 translations against ₹1.4 for sarvam-105b). Gemini would use the free tier of the Gemini key the app already has. If a switch is wanted, it must be added behind a setting, tried with Developer reports on real speech, and kept only if it is better and fast enough.
Added to update CW: in speech to speech on one device the server now tells the page when it hears the person start and stop (`{"type": "voice", "state": "started" | "stopped"}`), because that engine sends no "user stopped speaking" event of its own on one device (taps decide). The "Finished? Tap here to translate" button text uses it. Checked in a real browser with a recorded speech file as the microphone: the button changed 4 s after the speech ended, and went back to normal when the Stop tap came.

## Update CX: "Translating…" and then "No translation came through" while the person was still speaking (one device, Cascading)
Reported on 24 Dec 2026: during a long speech, for 20 to 30 seconds the page said there was no translation, and then the text and the voice came all at once. Cause: on one device nothing is translated until the person taps Stop (that is the design), but the page showed every recognised piece with a "Translating…" spinner, and after 30 s since the words first appeared it changed to the red "No translation came through. Please say it again." The 30 s was counted from the first words, not from the Stop tap, so any speech longer than 30 s showed the failure while the person was still talking, and the translation that followed looked like a mistake. 
Fix: while the mic is open (one device, the newest line) the line says "Heard so far. Tap the mic when you are done and it will be translated." (en/hi/te; Hindi and Telugu wording needs a native speaker), no spinner and no failure; after Stop the 30 s is counted from the Stop tap. Two devices are unchanged (there the translation does start by itself). 
How long a long speech takes after the person finishes (from the Developer report of a 143-word speech, English to Telugu): recognising the last words 0.72 s, translating (first words) 0.22 s, voice (first sound) 0.23 s, i.e. about 1.2 s after the voice stopped if it is sent at once; with a Stop tap add the page's 0.45 s and the last-words settle of at most 0.3 s: about 1.5 to 2 s. That second figure is a calculation from the measured parts, not a measurement of a tap. The translation of the whole 143 words took 0.76 s in total (Pipecat's own timing), so a long speech is not slower to start. 
Translation accuracy: `scripts/compare_translation.py` runs 12 sentences (en/hi/te in every direction, with fillers, numbers, names, long and short) through the current model and two Gemini models that are free of charge on Google's free tier, with the app's own instructions, and prints what each wrote and how long it took. `TRANSLATE_FIRST=gemini` (off by default) makes Gemini the first translator with Sarvam taking over on any error. Third-party benchmark numbers are in update CW; they are for a different Gemini model (3.8 Flash) than the one that is free-checked here (3.5 Flash / 3.1 Flash-Lite), so the comparison run on the server is what decides. Free-tier terms: Google's pricing page says content on the free tier may be used to improve Google's products (already true for speech to speech).

## Update CY: long speeches with two devices (24 Dec 2026)
Question: how are long sentences handled with two devices? Audit result, by engine.
**Cascading, two devices.** A long speech is sent in parts: each time the speaker pauses long enough for the app to think a sentence is finished (about 1 s at "Normally", longer when the sentence sounds unfinished, "How I speak" changes it), the part is translated and played on the other person's device. While a part is being translated and played, the speaker's microphone was *sealed* (so the translation could not be extended or overlap) and **whatever the speaker said meanwhile was thrown away** with the "not heard" alert. For a long speech with a pause every 10 to 20 s that loses the beginning of every following part (the same kind of cut-off as the one-device bug of update CU). Reproduced with a test (`test_a_long_speech_with_a_pause_is_not_lost_while_its_first_part_is_being_translated`, failed before the fix). 
Fix: speech the speaker says while their own earlier part is being translated is the next part of the same speech, so it is **kept** (up to 60 s, the existing `SAVE_MAX_SECS`) and played into the recogniser as soon as the first part has finished playing, a little faster than real time, then translated. The page says "Your microphone is paused until the translation has played. What you say now is kept and translated right after." (existing text, en/hi/te). Nothing is added to the delay of the first part. The second part cannot play before the first has finished anyway; the only thing lost is that its recognition starts after the first part has played instead of during it. If the OTHER person starts talking before the kept part is played, the kept part is dropped and the speaker is told "not heard" (it would arrive after the conversation moved on). Two devices in the same room are excluded (each microphone hears the other, so nothing is kept there, as before). What the other person says while it is not their turn is still not kept (unchanged, `KEEP_SPEECH`). 
Other limits of this path, unchanged: a sentence is also sent if the recogniser returns nothing for 15 s while the person still talks (`max_hold`; it was 8 s before update CU), and sending in the middle of speech no longer seals the microphone. 
**Speech to speech, two devices.** The model translates while the person talks; the voice is held until a pause of about 1 s (times "How I speak"), but at most `HOLD_MAX_ROOM_SECS` = 8 s, after which it plays in parts while the speaker is still talking, and every piece is played. Nothing is sealed there. Test added: `test_two_devices_a_long_unbroken_speech_is_played_in_parts_not_all_at_the_end` (passed on the existing code). So with a speech that has no pause at all, the other person hears the first part about 8 s after the speaker began, then the rest follows. That 8 s is a choice (not researched); it can be lowered once Developer reports from real two-device calls show whether shorter pieces sound choppy.
**Not tested:** real recognisers with a recorded long speech through two real devices (vendor hosts are blocked here); the tests drive the microphone gate, the floor and the speech-to-speech engine with a stand-in for Google.

## CZ. Very long speeches, all four modes (24 Dec 2026)

Audit of long speech for one device and two devices, Cascading and Speech to speech, plus a bug sweep.

1. **Cascading (both device modes): the start of a very long speech was silently cut off.** The request builder kept only the last 3000 characters of a turn (`[-3000:]`). A one-device speech of several minutes (said before the Stop tap) lost its beginning with no message. Fix: `split_for_translation` cuts the speech at sentence ends (full stop, ?, !, the Hindi danda) into pieces of at most `MAX_REQUEST_CHARS` = 1000 characters (about 1.5 minutes of English), sent to the model one after the other and played in order; a run of words with no full stop is cut at a space. A normal speech (under 1000 characters) is one request exactly as before. Tests: `test_a_very_long_speech_is_translated_in_pieces_and_nothing_is_dropped` (every word, in order, each piece ends at a sentence end; failed before) and `test_split_for_translation_edge_cases` (empty, short, no full stop, Hindi danda, 2500 characters without a space).
2. **One device: the page freed the cards while a long translation was still playing.** The page's own safety timer (45 s after the last change) ended "translating" even when the voice was still coming out, so after a speech longer than about 45 s of translated voice the cards looked free while the voice played. Fix: while the voice is playing the safety timer is 300 s; the page's voice-ended check now waits 1.8 s of silence (was 1.2 s) so a gap between two sentences of the voice does not free it.
3. **One device, Speech to speech, a 30 s speech (real browser, real server, scripted stand-in for Google that answers every 2 s of speech).** All 21 pieces of words and voice came back (31.5 s of voice), nothing lost, no error shown, the mic came back at the end of the voice (about 0.05 s after). Not tested: the real Google model with a minute-long speech (blocked here). Held voice is kept in memory until the Stop tap: 60 s of voice is about 3 MB, no concern.
4. **Two devices, both engines:** unchanged from CY (the speaker's next part is kept and played; Speech to speech plays in parts after at most 8 s).
5. **Text to speech:** the translation is handed to the voice one sentence at a time as the model writes it (clause by clause only when `CLAUSE_VOICE=1`, which is off), so a long translation is spoken in pieces, not as one request. (Corrected 24 Dec: this line first said clauses.)
6. **Bug sweep:** pyflakes clean (only unused imports), eslint 0 errors, 319 tests pass.

## DA. Fast, Normal and Slow checked with a simulation (24 Dec 2026)

Asked: optimise for all speaking speeds, at no extra cost. Nothing that costs credit was changed (no paid translator, no new voice model, no extra Sarvam calls). Method and table: "Checked for Fast, Normal and Slow" in `docs/WAIT_TIMES.md`; script: `scripts/simulate_waits.py`.

1. **Found:** English in Slow waited 1.28 s after the voice stopped, Hindi and Telugu 2.09 s, so a slow English speaker who paused 1.7 s in the middle of a sentence was sent in two parts (3 of 6 simulated English cases in Normal with a slow speaker, 2 of 6 in Slow). **Fix:** `Dispatcher.SLOW_MIN_FINISHED` = 1.7 s for the Slow setting in every language. English Slow is now 1.90 s from the last word instead of 1.48 s; Hindi and Telugu Slow are unchanged (2.29 s). Test: `test_slow_setting_is_as_patient_in_english_as_in_hindi_and_the_other_settings_are_unchanged`.
2. **Checked, no change:** Fast (0.7) is the lowest setting that still did not split a normal speaker; Normal is unchanged; a slower recogniser (Sarvam 1.3 s) only changes the wait through the credit rule.
3. **Speech to speech:** its own waits (`DIRECT_HOLD_SECS` x setting, bubble close) were read, not simulated; the one-device mode ignores the setting.

## DB. A one-device microphone nobody closes (24 Dec 2026)

Asked: what if they never tap Stop? Cases, from the code and a real browser against the real server with a scripted stand-in for Google:
1. **Spoke, then forgot to tap Stop.** Already handled: after 4 s of quiet the button says "Finished? Tap here to translate"; after 20 s the server sends what was said (`MANUAL_FALLBACK_SECS`). Unchanged.
2. **Tapped the mic and nobody spoke.** Before: the mic stayed open (and kept streaming sound to the listening service, paid by the hour) until the server's idle limit of 300 s ended the whole session. Now: the page closes the microphone by itself after 60 s without any voice, words or translation, with a note ("The microphone turned off because nobody spoke for a minute. Tap to speak again."). Nothing is sent. Tested with the limit set to 10 s: the mic closed 10.0 s after the tap.
3. **The mic stays "speaking" for ever** (television, people talking in the room): nothing would ever be sent, and what was heard piled up. Now: after 5 minutes open, the page does what a Stop tap does (everything said so far is translated) and closes the mic, with a note. Tested with the limit set to 15 s: the translation started at 15.0 s and the mic was back at 18.6 s.
- 60 s and 5 minutes are my own choices, not research (60 s is three times the 20 s send wait; 5 minutes is the server's existing idle limit). `?recidle=` and `?recmax=` (seconds) change them for testing.
- Not changed: two devices (the floor and the idle end already decide there). Hindi and Telugu texts of the two notes need a native check.

## DC. Every time value checked (24 Dec 2026)
- About 90 waits and limits were listed and sorted into: backed by a source, own data, or my choice (table in `docs/WAIT_TIMES.md`).
- Two values were contradicted by the evidence and changed: the page now keeps trying to reconnect for about 3 minutes (1, 2, 4, 8, 16, then 30 s, ten tries), the same time the server keeps the person's seat; alerts may stay up to 12 s so the longest Hindi one is not cut.
- Everything else is kept and honestly labelled. Nothing costs credit.
- Tested: the schedule (unit test), and a real browser killing and restoring the backend (short outage comes back by itself; long outage ends with one clear error and a working Start).

## DD. One device: translates by itself while the mic is on (24 Dec 2026)
Asked for: "even if the mic is on, translation should happen; they switch the mic off when they are done."
- **New default on one device ("Auto"):** tap a card, speak, pause. The translation starts after the pause (the same waiting rules as two devices: Fast / Normal / Slow, longer for Hindi and Telugu, longer if the sentence stops on a word like "and"). No Stop tap is needed.
- **The mic stays on for the same person.** While the translated voice plays, the microphone is closed on the server so it cannot hear its own speaker (same as before); afterwards the same card says "Listening…" again, so the person can carry on or stop. Tap the card again = done (anything not yet translated is translated at once). Tap the other card to hand over.
- **"I tap Stop myself"** stays as a choice (button next to Settings, "Auto" / "I tap Stop"): nothing is sent until the tap, so a long pause to think can never split a sentence. Both engines (Cascading and Speech-to-speech).
- Stop with nothing waiting to be translated frees the cards at once (before: up to 7 s of "please wait").
- The 5 minute microphone limit now restarts after every translation; the 60 s of silence limit still closes a forgotten mic.
- **Known limits (said plainly):** (1) a pause longer than the wait splits one thought into two translations, and speech during the voice playing is not heard (the page says so); Slow or "I tap Stop myself" avoids that. (2) The mic is fixed to the tapped card's language: if the other person answers without tapping their card, their words are heard in the wrong language. (3) Not tried with real Sarvam or real Google; the page and server were run in a real browser against a scripted fake Google (Speech-to-speech), and the pause logic is the unit-tested two-device Dispatcher.
- Help texts (tapFirst, soloStep2, autoHintSolo, halfEmpty) and new strings (recAuto, soloSendLabel, soloTapShort, soloAutoShort, soloTapOpt, soloTapTip) in Hindi and Telugu need a native-speaker check.

## DE. Easier for every kind of user (24 Dec 2026)
Asked for: think like every sort of user, find the flaws, fix them. What I looked at (real browser, 360 px phone, English / Hindi / Telugu) and changed:
| Who / situation | Flaw found | Change |
|---|---|---|
| Someone who has never heard of "Cascading" or "Speech-to-speech" | Two jargon words are the first choice on the start screen | The cards are now **Standard** and **Live voice**; the technical name stays in the line under each ("Cascading: hears, writes, translates, then speaks." / "Speech-to-speech: ..."). |
| First-time user on one device | Idle mics were drawn crossed out, which looks like "broken or muted" | Idle mics are a plain microphone. |
| Anyone | My own new option "I tap Stop" clashed with the red **Stop** button, which ends the whole session | The option is now **"I tap the mic when I'm done"**, the button label says **Manual** (or **Auto**), and the menu has a heading "When should it translate?". |
| The second person, impatient | Tapping their card while the first translation was still playing only gave "please wait" and they had to tap again | The tap is remembered: their card says "You're next: starts after this translation" and starts listening by itself. Tapping it again cancels. |
| Anyone when something breaks | The page showed vendor text ("Error connecting to Sarvam TTS Websocket: ...") | The person sees one plain sentence ("Something went wrong. Press Start to try again. If it keeps happening, tell the person who gave you this link."). The exact text goes into the Developer report as "last error (exact text)". |
| Someone who reads Hindi or Telugu | Same jargon and the same clashes | All of the above are also in Hindi and Telugu (need a native-speaker check). |
- Not changed, on purpose: the red **Stop** button (it ends the one-device session) and the two-device screens (reviewed in earlier updates).
- Still open (said plainly): a pop-up message can sit on top of the "how to use" hint for a few seconds; nobody has tried the page with a screen reader on a real phone.

## Update DF: two devices, both engines (Standard and Live voice)

Checked in two real browsers (two phones at 360 px wide) in one room, on both engines. Standard ran the real Cascading pipeline with fake vendors, Live voice ran against a fake Google session. Speech, translation, both transcripts and the turn indicators worked the same on both engines. Flaws found and fixed:

| Who and where | Flaw | Fix |
|---|---|---|
| Person who starts a room, waiting alone | The invite card had an invisible icon (white on white) and no button. The only way to share was the small Share button in the bottom bar. | The card now has a clear "Share invite link" button and a visible icon. |
| Person who joins a room (both engines) | The engine cards looked greyed out with no reason. The explanation was below the Join button area. | The "chosen by the person who started this" note now sits directly under the cards, and is never hidden on short desktop windows. |
| Both people, My speed menu | Three words (Fast, Normally, Slowly) with no title. | Title "How I speak", same as one device and the setup screen. |
| Both people, More menu | "We are in the same room" had no explanation. | Short line under it: turn on if both phones are close together. |

Known limits: not tried with real Sarvam, Deepgram or Google; Hindi and Telugu wording needs a native speaker. On a short joiner screen the "waiting for you" bar can cover part of the engine note until you scroll.

## Update DG: the delay is counted from when you stop talking (both engines)

Problem: the speech-to-speech engine counted its delay from the START of the speech, and the Developer panel showed "You are talking" and times "from the start of your speech". How long a person talks is not a delay, so those numbers were misleading and could not be compared with the Standard engine.

Now, for both engines: delay = from the real end of the speech to the first translated sound.
- Server: the stop mark is the real end of the speech (the voice detector's short wait is subtracted, as the Standard engine does). The latency log and the number shown under each sentence use it. The old measure is only used when no end of speech was seen (a long speech played in parts), and then the sentence is marked as counted from the start and left out of the median.
- Developer panel: the "You are talking" bar and the "from the start" rows are gone from the timeline and the sentence table. They stay in the copied report under "For the record".
- Median and the "copy results" text now say "measured from when the speaker stopped" for both engines.
- Old `latency_log.csv` rows for the speech-to-speech engine say `start`; do not mix them with new rows.

## Update DH: the dashboard, checked per engine and per mode

What the Latency inspector measures, by engine and mode. In every case the start is the real end of the speech (the voice detector's stop minus its 0.2 s of confirming silence) and the end is the first translated sound leaving the server.

| Engine and mode | Counted from | Parts shown | Notes |
|---|---|---|---|
| Standard, one device, automatic | voice stopped | voice detector, turn timer, speech recognition (extra wait only), dispatcher, translation, voice | the speech recogniser runs in parallel with the timer |
| Standard, one device, "I tap when done" | **the tap on Done** | the same | the time before the tap is reported as `tap_gap` and is not a delay (before update DH it was counted as delay) |
| Standard, two devices | voice stopped | the same | numbers appear on the speaker's phone only |
| Live voice (any mode) | voice stopped (one device manual: the tap) | Gemini's own time (`model_wait`) + our deliberate hold (`held`) | `model_wait` is 0 when its first voice arrived while the person was still talking; `connection_set_up` is shown when the sentence had to open the connection |

Other changes in update DH:

- **Bug fixed:** in Live voice the delay was sent to the page when the first sound left the server, but the sentence's line only appears when the sentence is finished, so the page dropped the measurement. The page now keeps it until the line exists (up to one minute).
- **Estimate of when it is heard:** the page reads the browser's WebRTC statistics (round trip, playback buffer, route) and shows delay + round trip + playback buffer, labelled as an estimate. Not available: what the phone's speaker adds. With two devices it uses the speaker's phone only.
- Standard "Voice" stage: Components shows Pipecat's own first-byte time for the voice service and the rest (the translator finishing its first sentence), labelled approximate.
- The Timeline tab has a "What this measures" box for the engine and mode in use; the copied report starts with the same text.
- The turn timer and voice detector are capped at the moment the sentence was sent, so the parts always add up to the total in tap mode.

## Update DI: the Telugu backup voice (Piper)

Piper added a Telugu voice called `google` (OpenSLR 66, a blend of 39 volunteer speakers). The app took the first voice in alphabetical order, so after the next rebuild `google` became the Telugu backup. Now an explicit order is used: `maya` (one studio-recorded speaker, IIT Madras IndicTTS), `padmavathi` (one speaker, AI4Bharat IndicVoices-R), `venkatesh`, and `google` only if nothing else exists. `PIPER_VOICE_TE` in `~/translator.env` still overrides it. Hindi and English are unchanged. The choice is by dataset description, not by ear: a native Telugu speaker should listen. The dataset licences differ (IndicTTS: see its licence PDF; IndicVoices-R: CC-BY-4.0): fine for a demo, check before commercial use.

## Update DJ: backup voice check, dropped connection with nothing to quote, goal removed

- **Telugu backup voice (Piper):** the order `maya`, `padmavathi`, `venkatesh`, `google` from update DI is unchanged and tested (with `google`, `maya` and `padmavathi` on disk the app takes `maya`; without `maya` it takes `padmavathi`). New: the server log line `PIPER: backup voices in use: te ..., hi ..., en ...` at the start of each call, and the Latency inspector's Components list shows the Piper file per language, so a wrong voice is seen at once. `PIPER_VOICE_TE` in `~/translator.env` forces one. A Docker build downloads the voice, so the server must be rebuilt (`oracle_update.sh`) before the change shows.
- **Dropped connection:** already handled in both modes and both engines: the "Connection dropped. Reconnecting" note with beeps, the weak-connection pop-up, "You are offline", and the "Your connection dropped while you were saying: ... Please say the whole sentence again" note. Gap fixed: when the drop came before any words were on the screen (for example Live voice, whose line appears only when the sentence ends), nothing was said. Now, if the person was speaking (within 30 s) or a translation was being made, the page says "The connection dropped while you were speaking or while it was being translated. Please say it again." Hindi and Telugu wording needs a native check. Tested in a real browser with the network switched off mid-speech: the normal note appears (the fake model sends live words); the no-text note is a small code path not reproduced by the fake.
- **The 1 s goal is gone from the Latency inspector:** no goal line, colours, "within goal", per-stage budgets. The panel shows selected sentence, median, slowest and fastest. Findings now name the largest part of the delay.

## Update DK: stray `<speech>` tags and a copy of the speech in the translation

Reported 24 Dec 2026 (English to Telugu): the Telugu line on the screen, and the voice, contained `<speech>సో హౌ ఆర్ యూ డూయింగ్ టుడే?</speech>` (the English spelled in Telugu letters, between the tags the request uses) followed by the real translation.
Cause: the translation model copied the speech, in tags, before translating. The step that cleaned an echoed instruction line did not know about tags.
Fix (`CleanTranslation`, `head_verdict`, `TagStripper` in `conversation.py`): the first words of an answer are held until it is clear what they are; then
- a `<speech>…</speech>` block followed by more text is dropped and the translation after it is kept;
- tags around the whole answer (`<speech>`, `<translation>`, `<output>`, `<answer>`) are removed and the inside kept;
- a label such as `Translation:` is dropped;
- tags appearing later (even split into pieces like `</`, `speech`, `>`) are taken out while the answer streams, so nothing reaches the page or the voice;
- normal answers still stream piece by piece with no added wait (tested); a held start costs time only when the model really wrote a tag first.
The instruction now also says never to write the original speech again, not even in the target script. Nine new tests. Not done: a check that an answer is in the right script (an English answer for a Telugu request would need a second translation call, which costs credit).

Correction to update DH (found from a real report, 24 Dec 2026): the "estimated heard" figure added the browser's average playback buffer (945 ms in that report, jitter only 8 ms, route relay). That average is taken over the whole call and is inflated when the server sends a sentence's audio faster than it plays, so it overstated the delay of the first sound. The estimate now adds only the connection's round trip; the buffer is still shown, labelled as not added. (Takes effect with the next zip.)


## Update DL: the pause wait no longer stacks on Pipecat's turn timer

**What was found (from a real Developer report, one device, Normal, median 2.14 s, about 1.8 s of it our own waiting).** The Dispatcher's
pause wait (`finished_wait()`: 0.2 + 0.6 x speed, plus the Hindi/Telugu extra) was counted from `UserStoppedSpeakingFrame`. That frame is the end of
Pipecat's turn timer, which only fires 0.7 to 0.9 s after the person really stopped (the longer of its 0.5 s speech timeout and the recogniser's
final words). The waits in `docs/WAIT_TIMES.md` were designed and simulated from the voice detector's stop (real stop + 0.2 s), so in the real
pipeline every wait was about 0.5 s longer than designed.

**What changed.** The Dispatcher remembers the moment of the voice detector's `VADUserStoppedSpeakingFrame` (cleared when the person starts again)
and counts the silence credit from it. Nothing was made shorter in the settings: the same waits now start when they were meant to.
`DISPATCH_FROM=turn` in `~/translator.env` (then `bash scripts/oracle_update.sh restart`) goes back to the old clock without a new upload.

**Simulation (a calculation, not a measurement)**, `scripts/simulate_waits.py` now sends the voice detector stop and the turn end separately
(`SIM_TURN=0.5`), server settings `extra 0.2`, scripted speakers:

| Setting Normal, median wait after the last word | before | after |
|---|---|---|
| English | 1.50 s | 1.00 s |
| Hindi | 1.70 s | 1.20 s |
| Telugu | 1.80 s | 1.20 s |

Cut sentences at Normal: Hindi and Telugu 0 of 9 scenarios for all three scripted speakers, before and after. English: the scripted slow speaker (pauses
of about 1.1 to 1.5 s inside a sentence) split 2 of 6 before and 3 of 6 after; that speaker is what the Slow setting is for (0 of 6 splits). One trade-off: at the
Fast setting the scripted slow speaker in Hindi and Telugu now splits in every scenario (it did not before, because the old clock was 0.5 s more
patient). Fast is for quick speakers; a slow speaker should use Normal or Slow.

**Corner cases checked:** tap mode (one device) ignores the clock; speaking again clears the old stop; no detector stop (clock falls back to the turn end);
the unfinished-sentence extra wait and the learned wait are unchanged; two-device floor claims use the same delay.


## Update DM: the dashboard counts possible cut sentences

**Gap found when auditing the dashboard.** Every number on it was speed. A sentence cut in two shows a good delay for its first half, so the
dashboard looked best exactly when the translation was worst. Also worth knowing: the delay ends when the first translated sound leaves the server
(the rest of a long sentence's voice is not counted), and it says nothing about whether the translation was right.

**What changed (Standard only).** The Dispatcher counts, for the speaker, when the person starts talking again right after a translation went out:
- "likely": within 4 s after a sentence that did not look finished (no full stop, or ended on a word a sentence cannot end on).
- "maybe": within 2 s after a finished-looking sentence. Often just the next sentence, so it is shown separately and never added to "likely".
One device with "I tap when done" counts nothing (starting again after a tap is a new sentence). Live voice has no such count (Gemini decides sentence ends).
Shown as the "Possible cuts" tile and as a line in the copied report. These are what the server saw, not a judgement by a listener; a real cut also needs your eyes on the transcript.

Also: speaker labels in the simulation ("fast / normal / slow") really mean short / medium / long pauses inside a sentence. Cuts depend on pause length, not talking speed.


## Update DN: the three speed settings explained and checked

**Why.** The settings (Fast 0.7 / Normally 1.0 / Slowly 1.8) were my judgement; you asked for them to be explainable with research and for every case to be covered.
Everything is in `docs/PAUSE_RESEARCH.md` (what each setting means, the published numbers, the fits and how they were checked, coverage for every kind of speaker, what a cut looks like and how the call recovers).
`docs/INTERVIEW_GUIDE.md` explains every other part of the app the same way (what, why, what was rejected, what is unproven).

**Found while doing it (my own errors):**
1. The longest pause that is still joined is **0.2 s shorter** than the wait after you stop, because the voice detector needs 0.2 s of voice before it reports "talking again" (Silero `start_secs`). The simulation did not model that. Real values (scan, `scripts/tolerance_scan.py`): English 0.6 / 0.8 / 1.7 s when the recogniser writes a full stop at every pause; 1.4 / 2.0 / 3.8 s when it writes one only at real sentence ends. Hindi and Telugu with a recogniser that never writes a full stop: 0.7 / 1.0 / 1.7 s.
2. `INDIC_EXTRA_WAIT` was 0.45 s in the code and 0.2 s on your server; the code default is now 0.2 s. Its reason is documented properly: no full stop means no text clue, so only the first wait protects a Hindi or Telugu sentence.

**Changed in the app:** after the **second likely cut** in a call the page offers once "Being translated before you finish? Set 'How I speak' to 'Slowly'" with a button that does it (strings in three languages; Hindi and Telugu need a native check). The Possible-cuts counter (update DM) feeds it. No wait value was changed.

**Not changed, on purpose:** the multipliers. The analysis shows they satisfy a stated rule (first wait covers about 93 % / 97 % of fluent speakers' mid-sentence pauses for Fast / Normally and about 98 % of between-phrase pauses for Slowly; second wait about 97 to 100 %). Raising Normally's first wait to the 90th percentile of between-utterance pauses (0.97 s) would cost every sentence about 0.2 s; that is the first thing to revisit if real calls show cuts.

## Update DO (24 Dec 2026): longer wait, because Normally cut a person who pauses to think

What she saw: pausing mid-sentence in "Normally", the first half was translated at once and the microphone closed while it played. Before update DL this did not happen as often but the delay was too long.
Cause (mine): update DL counted the wait from the real stop of the voice instead of from Pipecat's turn end, which removed about 0.5 s of hidden tolerance. I had called that a saving.
Change: `FINISHED_WAIT` 0.6 to 0.8 (code default; the server file still holds its own value, so `FINISHED_WAIT=0.8` must be set there). English Normally: pause joined up to 1.0 s (was 0.8), delay you feel after you stop 1.2 s (1.5 s before DL, 1.0 s after DL). Hindi and Telugu Normally: 1.2 s joined. Fast English 0.7 s, Slowly unchanged for English (1.7 s).
Model (not measured): a hesitant speaker (task-dialogue pauses) is cut at one mid-sentence pause about 27 % of the time in Normally (was 36 %); a fluent speaker 1.3 % (was 3.1 %). That is better, not solved. Tests, tables and `docs/PAUSE_RESEARCH.md` were updated to match.
Not done, on purpose: Smart Turn (no published accuracy for any language, Telugu not supported, cannot be tested on real speech here) and translating early while holding the voice (adds one translation call at each cut; waits for her approval because of the money rule).

## Update DP (24 Dec 2026): Live voice (speech to speech) tells the person what is happening

What she saw: after speaking, the page said "translating" and then quietly went back to listening, with nothing shown; and the translated text only appeared after the whole sentence, not while she spoke.
Found in `direct.py` (by reading the code and by simulated Google replies; **not** reproduced against the real Google service, which cannot be reached from the build machine):
1. A sentence for which Google returned no translation was dropped with only a log line. The page waited 9 s on "translating" and returned to listening. Now the page gets a notice ("heard, but not translated: ... say it again"; with a check that the right language is selected).
2. If Google returned nothing at all (no words heard, no translation, no voice), the sentence was never even closed, so there was not even a log line. Now, 6 s after the person stopped, a notice is shown, the connections that were used are replaced (a new connection is a new draw), and three such sentences in a row make the page offer the Standard engine. A cough or room noise (under 1.5 s of speech sent) is not reported.
3. Voice but no text: the sentence was dropped and the bubble waited 6 s for text. Now it closes with the voice and shows the heard words with "..." as the translation.
4. New live line "Translation so far: ..." under the speaker's live words, for the speaker and (two devices) for the other person in their own language. It is replaced by the finished bubble. It is not shown while the other person has the floor.
Also fixed on the page: the "set aside" notices (echo, connection dropped, not translated) had light text on a pale background and could not be read.
Not changed on purpose: the translated voice still waits until the speaker pauses (one device: the microphone would hear it; two devices: held at most 8 s). That is a decision, see `DIRECT_HOLD_SECS`.

## Update DQ (24 Dec 2026): full safety audit of both engines, one device and two devices

You asked for every error and corner case of Live voice (Google speech to speech) and Standard (cascading) to be looked for and solved, once and for all. Found by reading every loop, timer and error path, and then tested with simulated failures (the real Google, Sarvam and Groq services cannot be reached from the build machine, so none of this was reproduced against them). Nothing below costs credit: no extra Sarvam calls, no paid service.

**Live voice (Google), found and fixed**
1. The clock loop of the interpreter had no safety net. One unexpected error ended it silently and the page stayed on "translating" for ever (no bubble closed, no voice released). Each step is now guarded: an error is logged, the next step runs 0.1 s later, and after 20 errors in a row the person is told to say it again.
2. A connection that kept returning instantly with nothing in it could spin at full speed and freeze the whole server. After 50 empty passes it is treated as lost, with a short pause between passes.
3. Error texts were matched by pieces of words ("rate" inside "generate", "401" inside a bigger number), so an ordinary network error could be taken for "limit reached" or "wrong key" and switch the engine off. They are now matched as whole words.
4. One failed first connection (one bad moment on a phone network) switched Live voice off for the whole call. Now three failed attempts in a row are needed (a connection that does not open within 15 s still counts at once; a refused key, limit, model or region still counts at once).
5. After a failed connection a new attempt was made for every piece of microphone sound (about 50 a second). Now the next attempt waits 2 s, then 4 s, up to 10 s; speech meanwhile is kept (up to 12 s) and old speech older than 20 s is forgotten.
6. If the connection never opened, the "say it again" notice never came (nothing counted as sent). Speech waiting for a connection now counts.

**Standard (cascading), found and fixed**
1. A translation request that got no answer waited up to 10 minutes (library default). Now 2.5 s of silence gives it up (`LLM_WAIT_SECS`; a long translation that keeps arriving is never cut), with no silent retries inside the library (update KY), so the backup translator takes the sentence at once instead of after a 6 to 14 s stall.
2. If the translator ended with no words (error, refusal, only tags) the page said "translating" for up to 25 s and then showed nothing. Now, 2 s later (long enough for a repeat on the backup), the person is told "not translated, say it again" with their words, and "translating" is cleared.
3. With a Groq backup key set, the backup took over only for "limit reached". A translator that is down, unreachable, too slow or refusing the key now also hands the sentence to the backup (free). Only a real limit is remembered for the next calls; a blip does not move the next calls to the backup for hours.
4. An error while handing a sentence to the translator ended the sending timer silently: the sentence was lost, the floor and the two-device "sealed" state stayed held. Now it is logged, released, and the person is told.
5. The background loops of a call (call timer, link watch, turn passer, load watch, connect watch) had no safety net. Each now restarts after an error (up to 20 times).
6. One device: if the voice or translator died without reporting that it had finished, the "still speaking / still writing" flags stayed on and the turn never passed to the other card. After the safety time (25 s past the last sound, plus 5 s) they are cleared. The turn is not passed, because the sentence did not play.

**Looked at and found already safe:** the page leaves "processing" by itself after 9 s; Sarvam speech recognition reopens a dropped connection by itself (speech during the gap is not heard, which the page shows as nothing heard); a stuck two-device "sealed" state lets go after 30 s at most.

**Not changed, on purpose:** the translate-early-and-hold-the-voice idea (one extra translation call per cut; needs your OK), and any paid option.

## Update DR (24 Dec 2026): interruption handling (internet drops and other interruptions)

What she saw: turned the internet off and on in the middle of a translation: the chat stayed, the translation stopped.

Found by reading the code and then **testing in a real browser against the real local server** (the speech and translation services cannot be reached from the build machine, so those parts only show their failure path):
1. One device: after reconnecting, the microphone stayed closed and the page said nothing. You spoke, nothing happened, with the old chat on screen. Now the card that was recording gets its microphone back and the page says "Back online. The microphone is open again".
2. Closing the dead connection had no time limit and a connection attempt had no time limit; either could hang for ever. Now 2.5 s and 30 s.
3. If the router lost internet but the phone still showed wifi, the browser never noticed, the call looked alive and nothing was translated. The server now sends a sign of life every 3 s and the page reconnects after four missed ones (about 12 s). Tested for real by freezing the server process.
4. A sentence already recognised but not translated was only dropped with "say it again". Now it is translated again by itself (up to 60 s of outage), as you asked. A sentence still being spoken, and any Live voice sentence, shows its words and asks you to say it again.
5. Two devices: a person who had muted themselves was unmuted by a reconnect. Now the mute is kept. The other person's pending line says "This will be translated when they are back".
6. The speech recogniser could stop for good (Pipecat gives up after three reopenings) while the call stayed open and deaf. Now the person is told, the session restarts with a fresh recogniser, and after four restarts in a row without a working sentence the page stops and says the service is down.
7. A non-fatal service error showed "Something went wrong. Press Start to try again" in the middle of a working call. Now only fatal errors do; service problems get their own note ("translation service had a problem, switched to the backup", "voice service had a problem").
8. New notes: slow translation after 8 s, slow connect after 12 s, server waking after 15 s, back online with the next step, lines added while away.

Everything is listed with the exact wording in `docs/INTERRUPTIONS.md`. Nothing here costs credit.


## Update DS (24 Dec 2026): full security and quality review

Details and reasons in `docs/SECURITY.md`. Found by reading the code, probing the running server with hostile requests, scanning every screen with an accessibility checker at phone width, and running static scans.

1. The per-address limits believed a header anyone can send (`CF-Connecting-IP`), so a caller could dodge them. Now believed only with `TRUST_CLOUDFLARE_IP=1`.
2. Calling `/api/offer` directly started calls without being counted. Now counted.
3. Broken or non-object `/start` bodies started a useless call or crashed with a 500. Now refused with 400.
4. `/ws` and `/ws-client` accepted connections nobody uses. Now shut.
5. Log lines are cleaned of anything that is, or looks like, a key (`redact.py`).
6. The page had no security headers. Added (`frontend/vercel.json`). A full script policy was deliberately not added: the microphone library loads from Daily's servers (see SECURITY.md).
7. If that library cannot be downloaded (blocked network, ad blocker) the page said "could not reach the server". It now says what is wrong and what to try.
8. Two copies of the "keep the screen on" code ran together and could leave a lock behind when a call ended. One copy remains, and it releases the lock if the call ended while the browser was answering.
9. A crash in the page left a blank screen. It now shows a reload screen.
10. Accessibility: contrast of the Stop button and the other person's name, a heading during a call, keyboard scrolling of the conversation, translated region labels, tap areas of small buttons.
11. The container is started with fewer powers and has a health check.
12. Tests: strings in the three languages (nothing missing, same placeholders, own script), secrets removal, headers, the two call-starting doors, the websocket doors.

## Update DT (24 Dec 2026): a sentence split at a very short pause

Reported on one device, Standard, "Normally", the sentence ending by itself: a very short pause started a new bubble. By reading the code and the simulation (`docs/PAUSE_RESEARCH.md`) a pause that short should be joined: Normally keeps a sentence open for about 1.0 s of silence when it looks finished, longer when it does not. The real recogniser cannot be reached from the build machine, so the cause was not reproduced. What changed: every sentence sent now writes one log line (`DISPATCHER: sent ... last words ... ago, voice stopped ... ago ...`) and every call writes the waits in force (`WAITS in force: ...`), so the next test shows which wait ran out, or whether a server setting (`PAUSE_SECS`, `FINISHED_WAIT`, `INCOMPLETE_WAIT`, `SARVAM_SILENCE_MS` in `~/translator.env`) overrides the defaults. Also: the pale language label on the sample bubble on wide screens now has enough contrast; every screen was scanned at phone, tablet and desktop sizes (0 failures).

## Update DU (24 Dec 2026): a little more patience in the middle of a sentence

After update DT the tester asked for a small increase in the wait only while a sentence is still unfinished, and no change to the wait at the end of a sentence. `INCOMPLETE_WAIT` default 1.2 s -> 1.5 s (bot.py, .env.example, docs/WAIT_TIMES.md). Not measured with real speech: a hand-picked tuning step; `WAITS in force` and `DISPATCHER:` log lines (update DT) show whether it was enough. A value set in `~/translator.env` overrides it.

## Update DV (24 Dec 2026): failure-handling review

Reviewed every failure path against the code. Already handled: a tab waking up on a dead connection, lost or taken microphone, service credit or limit reached (next backup takes over), crash (`--restart=always`). Added: `oracle_update.sh` now warns when the app would not start after a server restart; `docs/UPTIME.md` describes the free outside health check. Not tested: real phones (screen lock, calls, Bluetooth, iOS Safari).

## Update DW and DX (24 Dec 2026): the same language on both sides

Before: on one device, choosing the other side's language swapped the two sides silently, which surprised the tester. A first fix (DW) greyed the other side's language out, but that got in the way of changing a language in the middle of a conversation, so it was dropped. Now (DX): every language can always be picked. If both sides end up the same, that is only a draft: a warning says "Both sides are X. Pick a different language on one side to continue.", Start and the two talk buttons are disabled (a turn already being recorded can still be ended), nothing is saved or sent to the server, and the last valid pair stays in force (`lastOk` in `App.jsx`). Changing the other side clears the warning at once. Two devices: unchanged (the existing warning and disabled Start when you pick the partner's language). Checked in a real browser before the call and in the call view (warning, buttons disabled, nothing saved, cleared by changing the other side; axe clean). Hindi and Telugu texts need a native speaker's check.

## Update DY (24 Dec 2026): alone in a room, and where "Technical details" lives

Two devices, alone in the room: before, the microphone was open and what the person said (for example "hi") was recognised and written down although nobody could hear it, using up the free quotas. Now the page switches the microphone OFF as soon as it is in a room with nobody else (also when the other person drops out), shows "Your microphone stays off until they join. Turn it on only if you want to speak anyway." with a button "Turn on my microphone anyway", and switches the microphone back ON by itself when the other person arrives (only if the page, not the person, had switched it off; a person who muted themselves stays muted). Pressing the mic button while alone counts as choosing to speak anyway and shows "Your microphone is on, but nobody has joined yet, so nobody will hear what you say." The "you are muted" prompt is not shown while alone. Also a reconnect keeps the right state (`aloneMuted` is counted as "mic was on"). Not tested with a real second person (the build machine has no real call), only the page behaviour in a real browser with a demo room; please test with two real devices.

"Technical details" and the round pulse button: the floating pulse button (bottom-left) is gone and "Technical details" no longer sits above Start. Before a call there is a gear in the header (next to the title on wide screens, top right on phones) that opens a small window with the same contents (the Latency inspector button is inside it); during a call it is still in Settings. Escape or the cross closes it. Checked at 6 screen sizes (axe 0 violations, no overflow).

## Update DZ (25 Dec 2026 early, written 24 Dec evening): noise holding the floor, and slower-looking turn indicators

Reported with two devices in different rooms: after one person finished, noise from outside kept "the floor" on their side, so the other person's speech was not taken and nothing was translated. Cause (by reading the code, not measured on a real call): any loud sound claims the floor for 0.8 s and renews it while it lasts, and the other person's microphone is replaced by silence meanwhile; the existing noise guard only lets go after 4 s of sound the voice detector never calls speech, and not at all while it keeps calling the noise speech. Now (`HalfDuplex._take_over`, `Floor.claimed_at`, `Seat.confirmed_at`): a floor holder that has had no confirmed speech for 1.5 s (or 5 s if the detector keeps calling the sound speech), has no recognised words waiting, nothing being translated or played, and is not sealed, loses the floor to the other person as soon as that person has been loud for 0.4 s without a break. The last half second of their audio is played first, so the first word is not lost. A real speaker (words in flight, a sentence being translated or played, recent confirmed speech) is never interrupted; two devices in one room never use this. A log line `FLOOR: ... takes it` shows each take-over. Tests added: 6 (404 pass).

Slow indicators: `SPEECH_LINGER` 0.7 s -> 0.35 s (the detector's own 0.5 s hang already bridges the gaps between words), and the floor state is checked every 0.05 s instead of 0.1 s. Together the page says "speaking" about 0.35 s less after someone stops, and a change is announced up to 0.05 s sooner. These are small, calculated changes; the real delay was not measured on a real call. To measure it: after a test, `podman logs --since 10m translator 2>&1 | grep -E "FLOOR|MIC CLOSED|Loud sound|takes it" | tail -40` (each line has a time).

## Update EA (24 Dec 2026): new name and header tools

The product is now called **Live Voice Translator** (page heading, browser tab, share text, server landing page, README; Hindi and Telugu headings are transliterations and need a native speaker's look). The web address is unchanged. The two small tool buttons (developer panel / health check, and technical details) moved out of the middle of the page: they sit in the right-hand corner of the header after the language button, never beside the title (before a call; during a call both are in Settings). Checked at four screen sizes, axe 0 violations.

## Update EB: names and special words, clear close buttons
- Problem: a name such as "Radhika" was heard as another word and the translation changed it. A speech recogniser guesses words it has not been told about.
- New field "Names and special words" (before the call and in Settings during it; comma separated, remembered on the device). In two-device calls the two typed names are added by themselves.
- What it does: Sarvam listening gets them as `keyterms` (changed live), Deepgram as `keyterm` (set when the call starts, because changing it reconnects), and the translation request carries them on its first line so names are kept as spoken. Cleaned on the server: letters, digits, space . ' - only, 40 characters each, 20 words.
- Not measured here: how much it improves recognition (vendor feature, needs a real call). It adds no extra paid calls.
- Every alert now has a round, bold close button (44 px); a closed alert stays closed while its cause lasts.

## Update EC: red Close buttons, language change inside a two-device call, quality check
- Every alert has a red box that says Close (in the page language), not a cross.
- Two devices: changing between Telugu and English/Hindi in the middle of a call used to say "start a new call" (these use different speech recognisers, chosen when the connection starts). Now the page reconnects to the same room by itself with the new language (a few seconds; the other person may see a short "back" note). Changes among English and Hindi and all changes in one-device mode stay instant. Same language on both sides is still refused with a warning.
- Log line `QUALITY CHECK` at the start of each call names the listening service, the translation model, and whether the backup is in use, so a bad-quality call can be traced to its cause.
- Not tested with two real devices.

## Update ED: less text
Removed the explanation lines that repeated what the screen already shows: "Pick both languages, then press Start", "Each person uses their own phone...", the two engine card descriptions (now a hover/long-press tip), "The other person will use this engine too", the note under the names box (now a tip), "The other person will see your name...", "Talk with someone who speaks another language", and the weak-connection second line. The privacy sentence moved inside "How it works". The version stamp stays, small.

## Update EE: designer pass (icons instead of captions)
- Start screen: mode tabs with phone icons; language pickers without captions (mic = I speak, speaker = they speak) and a swap button between them (one device); engine cards are icon plus name; "Names and special words" is one quiet row that opens on tap and shows a count when filled; code, name and speed fields lost their captions; connection state is a dot (word kept for screen readers).
- In a call: the talk buttons show only a mic until something is happening; the copy button is an icon; the first-use tip shows only in two-device calls.
- Checked: 6 screen sizes, axe 0 problems, no sideways scrolling. Not checked on real phones.

## Update EF: translation quality research and fixes
See docs/QUALITY_RESEARCH.md. Changed: Deepgram English listens as Indian English (en-IN); the translation instruction no longer invites the model to correct words; the Gemini translation default is gemini-3.8-flash (free list); the compare script lists the current free Gemini models. Not changed (needs a decision): Gemini as first translator; Sarvam for English and Hindi listening in two-device calls.

## Update EG: microphone filter switch
Technical details has "Noise filter on my microphone", off by default, with the browser's own report next to it (on/off). Not tested with a real Daily microphone; if the report does not change when the switch is flipped, the setting could not be applied on that browser.

## Update EH: names rule and optional context
The line sent with every sentence now says that a word that sounds like a listed name is that name. `TRANSLATE_CONTEXT=N` (default 0, off) sends the speaker's last N sentences as a context block. The compare script has `--context` to test it. Not measured.

## Update EI: night look kept, engine lines back
The light redesign was dropped on request: the dark violet and coral colours stay. The two engine cards show their short line again (Cascading / Speech-to-speech), the name pop-up has its sentence back, and the Names and special words box is gone (only your name and the other person's are passed on, automatically). Small polish: the Got it button. Accessibility check 0 violations at 6 sizes.

## Update EJ: language change inside a two-device call
When one person changes their language in a call, the last sentence the OTHER person spoke (within 45 s, and only if that person has not spoken since) is translated again into the new language and delivered to the person who changed. A sentence that is still being translated or played finishes first (never cut off); then the new version follows. Both directions work the same way (A changes, or B changes). Not covered: Live voice engine (no text step to repeat); a change that needs the other speech recogniser still reconnects the page (EC). Not tested with two real devices. The stopwatch icon next to the speed choice is gone: it now says "How I speak" in words, also in the name window.

## Update EK: every language-change case
All cases are listed in `docs/LANGUAGE_CHANGE.md`. New in this update: a "say that again" notice when the language is changed mid-sentence (one and two devices); two-device changes that need a reconnect first send the words waiting and let the sentence on its way finish; the repeat of the other person's last sentence uses the language it really went into and is replaced by the newest choice; the voice no longer changes language while a sentence is being produced in a two-device call.

## Update EL: more language-change cases
Language requests are handled one at a time; a reconnect for a new language also waits for the other person's sentence that is on its way to me. `docs/LANGUAGE_CHANGE.md` now lists 24 cases and 3 known limits.

## Update EM: the three known limits of the language change are built
Live voice connections wait for the sentence being spoken before they move to the new language (`DirectInterpreter.refresh`, up to 15 s); a thought said in pieces is repeated as a whole; a person who reconnects gets the other person's last sentence in their current language. Unit-tested; not proven live.

## Update EN: reconnect for a language is a message; noise filter back on; plainer notices
- Real test (two devices, change to Telugu) showed "start a new call". The server now sends a message (`restart_language`) and the page reconnects to the same room by itself; the old error path is kept only as a fallback for an old server.
- The browser's noise filter on the microphone is back ON by default (switch in Settings; a person's own choice is kept).
- "Not heard" notice: needs 0.8 s of steady sound and shows at most once every 20 s (tiny sounds no longer trigger it), page and server.
- Notices: shorter plain wording (English, Hindi, Telugu; native check needed), shown at least 9 s.
- Research on noise: see docs/QUALITY_RESEARCH.md item 8.

## Update EO: seamless language change between Telugu and English/Hindi
Two-device calls build both speech recognisers (Sarvam for Telugu, Deepgram for English and Hindi) behind a Pipecat service switcher. A change between the two groups sends the words heard so far, switches which recogniser hears the microphone, and sends it the new language; no reconnect. Only the active one receives audio (so only it is billed). Fallback: the reconnect of update EN (also used when a key is missing, a recogniser is unusable, or `SEAMLESS_STT=0`). Unit-tested: that a switch frame moves the audio to the other service. NOT tested with the real services: whether the idle recogniser's connection survives a long idle time (Deepgram sends keep-alive messages itself; Sarvam's connection may be closed by the server while idle, in which case the switch falls back or reconnects on first audio, costing about a second).

## Update EP: simpler alerts and clearer language labels
- Every alert rewritten as one short plain line in English, Hindi and Telugu (for example "Please wait. Translating."). Button words inside alerts use the same word as the button in that language.
- A test checks that each language table holds only its own script (no Hindi in the Telugu table, none in English) and that the four "please wait" lines stay short.
- The screen-language button now reads "Screen" + code; the bottom button reads "I speak" so the two are not mixed up.
- Messages are stored as finished text; when the screen language changes they are cleared so nothing stays in the old language.
- Not proven: the exact cause of the Hindi notices the brother saw. The tables were checked and are clean; the leftover-text case above is the one real way found. Hindi/Telugu wording needs a native-speaker check.

## Update EQ: one bubble, one translation
Seen on a real screenshot: after a language change the same sentence was translated again and the bubble showed the Hindi and the Telugu translation joined together. A translation into a different language than the one already shown now replaces it; pieces of one thought in the same language are still joined. Checked in code and by build only, not on a live call.

## Update ER: tester pass
- "Language changed. Say it again." appeared when nothing was changed. Cause: the page repeats its settings for other reasons (name, speed, coming back online) and the server compared the chosen language with the direction of the last sentence (which follows who spoke), not with the previous choice. Now only a real change of the person's own choice counts (`language_really_changed`). The same check guards the one-device "translate the last sentence again" so a repeated setting can no longer produce a second translation of a sentence.
- Checked in the Pipecat source: with two recognisers behind the switcher, both start and stay connected; only the active one receives audio; a language update is delivered only to the active one; the switcher reports itself unusable only when its services are, so the service watch still works.
- Not proven live: everything above is unit-tested or read from source, not run with real devices.

## Update ES: whole-interface wording pass
About 45 more texts shortened to one plain line in English, Hindi and Telugu: problem messages, "connection dropped" messages, kept-while-playing, waiting for the other person, the how-to steps, engine fallbacks ("Live voice is not available. Using Standard."), the unsupported-browser and server messages. Wording uses the same names as the buttons (Live voice, Standard). Checked on screenshots (phone size, Hindi and Telugu): no sideways overflow; the bottom "I speak" label fits. Not done: privacy text, the long engine descriptions and the developer panel stay long on purpose (they are read only by people who open them). Hindi/Telugu wording needs a native-speaker check.

## Update ET: small real-life additions
- Leave guard: during a live call the browser asks before the page is closed, refreshed or swiped back (an accidental swipe used to end the call). Only while live; the page never reloads itself.
- Background nudge: when someone speaks while this page is in another tab or app, the tab title gets a dot and the phone buzzes once; both clear when the page is visible again.
- Checked in code and build only (browsers show their own wording for the leave question; some phone browsers skip it; vibration works on Android Chrome, not on iPhone).
- Already existed and was left as is: keep-screen-on during a call, larger text (More menu), copy the conversation, share the invite.

## Update EU/EV: alerts only for true cases (no alert removed)
Every alert stays. An earlier attempt to silence some alerts was taken back. What changed is that alerts fire only when their condition is true:
- "Language changed" only after a real change of the person's own choice (update ER).
- "Their internet is weak" is no longer shown when the other person simply switched their microphone off: the page now tells the server when the microphone is switched on or off (`mic-state`), and a switched-off microphone is never judged as a weak connection. A microphone that is on and silent for 4 s still is.
- Audited and found already tied to a real event: "changing language" (only when the recogniser really must change language), "microphone stopped" (the browser's own track-ended event), "not heard" (steady sound for 0.8 s, at most once per 20 s).
- Not proven: whether a muted browser sends silence or nothing; the fix is correct in both cases. On some screens the page may not report every way a microphone gets switched off (e.g. an automatic pause), in which case the old 4 s rule still applies there.

## Update EW: strict-tester audit
Backend probed on a local server: health 200; bad JSON 400; 3 MB body 413; forged session id 404; wrong origin refused in the preflight, the right one allowed; per-address start limit gives 429 after the allowance; security headers present on the landing page; names and words are cleaned of angle brackets and control characters before they reach a prompt. Frontend: axe (wcag2a, wcag2aa, best-practice), sideways overflow and console errors on 4 pages x 4 sizes x 3 screen languages (48 combinations): 0 problems. Fixed: the Docker image did not contain `compare_translation.py` that the docs tell you to run inside it; README still said the page text follows the spoken language; `.env.example` had old names and lacked the newer switches; architecture doc now describes the two-recogniser switch.
Not proven (needs real devices): the seamless recogniser switch with real services (an idle Sarvam connection may be closed by the server), mute detection on every way a microphone can be switched off, all new Hindi/Telugu wording (native check), the Oracle server after the update.

## Update EX: reviewer pass against the assignment
Checked every requirement and grading item against the repository. Found and fixed: a clean install (`pip install -r requirements.txt`) failed one test because `google-api-core` was missing (needed only when Gemini translation is switched on; now listed and pinned); the performance report had no deployed-stack section and no quick way to fill its tables (`scripts/analyze_latency.py --markdown` prints paste-ready rows; the report now says which stack the numbers belong to and marks the old Render text as historical); there was no single page for the six assignment test scenarios (`docs/TEST_SCENARIOS.md`, with only real test names and "to record" where no live result exists); the screenshots were two old images (now 10 current previews in three languages); README button names were out of date. Clean-install check: fresh virtual environment, 425 tests pass.
Still only the developer can supply: real call latency numbers, real-call screenshots, the demo video, the live results column, a native-speaker check of Hindi and Telugu text, and the server staying up after the free-trial credit ends (19 Jan 2027).

## Update EY: developer report fixes (found in a real report)
From a real Live voice report: (1) the finding "Gemini heard your first words late: check the connection" fired because those numbers start at the beginning of the speech and so include how long the person talked; it now compares with the talking time and fires only when Gemini's text of the words came more than 1.5 s after the person stopped. (2) The report listed Sarvam service timings in a Live voice call: they were left over from an earlier Standard call on the same page; the timings are now cleared when a new call starts. Not changed: the deliberate 0.72 s hold in Live voice (it keeps the voice from playing in pieces); the page's speed setting "Fast" shortens it, at the risk of the voice starting before a slow speaker has finished. Needs a real call to judge.


## Update EZ: one device, Deepgram hears English and Hindi

Before: on one device the Standard engine listened to all three languages through Sarvam (paid from the Sarvam credit). Now English and Hindi are heard by
Deepgram (its own free credit) and only Telugu by Sarvam. Each language has its own recogniser, kept ready behind a manual switcher; tapping the other
card only changes which one gets the microphone, so nothing reconnects and the idle ones receive no audio (so are not billed).
Switch back with `SOLO_DEEPGRAM=0`. Needs both keys. Unit-tested (provider choice, fallbacks); the real switch with live services is not proven yet.


## Update FA: Live voice language changes

Audit of Live voice against every language-change case. Fixed: changing language while you are in the middle of a sentence now shows the same "say it again" notice
as Standard (it was only for Standard). Not possible: repeating a finished sentence in the new language (Live voice is audio in, audio out, there is no text step);
the table in docs/LANGUAGE_CHANGE.md says so case by case. Seen in a real report (not changed): a 0.12 s noise after a language change was translated as "Uh, huh?".
Unit-tested only; not proven with real devices.

## Update FE: full stop in Live voice text

Gemini leaves out the full stop between two English sentences ("Mokshita It's nice"). The text now gets one when a piece starting with a capital letter comes after a pause of 0.8 s or more and the text before it has no punctuation (SENTENCE_GAP_SECS in direct.py). Only the written text changes, never the voice. Unit-tested; not proven with real Gemini.

## Update FF: newest versions of what we use (checked 25 Dec 2026)

| Part | Used now | Newest found | Action |
|---|---|---|---|
| Voice (Sarvam) | `bulbul:v4-flash`, one voice per language (en `aparna_en_companion`, hi `aparna_hi_customer`, te `kavitha_te_conversation`, from Sarvam's best-practice page) | v4 Flash | Switched from v3 (v3 is the fallback with `SARVAM_MODEL=bulbul:v3`). Sarvam's site lists v4 Flash at ₹20 per 10,000 characters against ₹30 for v3. The voice follows the language when the direction changes |
| Listening (Sarvam) | `saaras:v4` | `saaras:v4` | already newest |
| Translation (Sarvam) | `sarvam-105b` | the only supported Sarvam chat model | already newest |
| Listening (Deepgram) | Nova-3 | Nova-3 is the newest Nova; Flux STT is a newer family built for voice agents with its own turn detection | NOT switched: it changes how turns are detected and was not tested; Flux Multilingual lists Hindi and English but not Telugu |
| Live voice (Gemini) | `gemini-4-live-translate` | same | default changed from the 3.5 preview (it was already tested on the server) |
| Python packages | pipecat-ai 1.19.0, google-genai 3.12.0, others | same | already newest; loguru 0.8.0 exists but Pipecat 1.19.0 requires 0.7.x, so it stays |
| Page packages | React 19.3.1, Vite 8.4.6, plugin-react 6.4.0, Pipecat client 1.20.0 | same | refreshed |
| Server image | Python 3.12 | newer Python versions exist | NOT changed: 3.12 is supported and a change could break the wheels (onnx, Piper) |

Not tested with the real services: the v4 voices (Sarvam answers 400 and the free Piper voice takes over if a voice name is wrong).


## Update FG (backend): speed setting, voice detector, no merging

Nothing here was measured on a live call; unit-tested only.

**1. The speed setting (Fast / Normal / Slow = 0.7 / 1.0 / 1.8) now scales every wait, live, also when changed during a call.** Before, the short wait after the voice stops (`AFTER_STOP_SECS` 0.2) and the "no more words" fallback (`PAUSE_SECS + 0.4`) did not scale, and Pipecat's turn timer (`PAUSE_SECS` 0.5) was fixed.

| Wait | Fast 0.7 | Normal 1.0 | Slow 1.8 |
|---|---|---|---|
| Pipecat turn timer | 0.35 s | 0.50 s | 0.90 s |
| After the voice stops | 0.14 s | 0.20 s | 0.36 s |
| Finished-looking sentence waits (English, total) | 0.70 s | 1.00 s | 1.80 s |
| Hindi / Telugu (extra 0.2 times the setting) | 0.84 s | 1.20 s | 2.16 s |
| Words stop mid-sentence (extra) | 1.05 s | 1.50 s | 2.70 s (cap 6 s) |

Side effects: Fast is 0.06 s quicker than before, Slow 0.1 to 0.16 s more patient. The percentage tables in `docs/PAUSE_RESEARCH.md` were computed before this and are not recomputed (the tests carry the new numbers). The Developer report `waits` has `by_speed` with these numbers, `vad_stop` and `continue_context`.

**2. No merging after a sentence went to translation.** `CONTINUE_CONTEXT` is off by default: a piece said after a sentence was sent is a new sentence, translated alone, never given the earlier one as context. Words that come BEFORE the sentence is sent are still joined (that is the pause waiting above). Trade-off: a speaker who pauses longer than the wait gets two translations, the second a fragment. Side effect: when the other person changes language, "say it again" re-translates the last sentence only (not the earlier pieces). Set `CONTINUE_CONTEXT=1` for the old behaviour.
Two devices: the existing rule is kept. While the sentence is translated and played to the other person, the speaker's mic is kept open by the page; their continuing speech is recognised-safe (saved, up to 60 s) and translated right after as its own sentence, never lost, but not in parallel: it waits for the first translation to finish playing. Real parallel recognition with a queued dispatch was NOT built: per-seat state (`seat.said`, stage, Handoff, `LatestOnly`) assumes one sentence in flight, and a mistake there could drop or double-play sentences. One device: echo protection is kept (mic closed while the voice plays without headphones), speech said meanwhile is kept and translated afterwards.

**3. `VAD_STOP_SECS`** (Silero silence before "stopped"): Standard 0.1 s (Pipecat default 0.2), Live voice 0.2 s. Range 0.05 to 1.0. Effect: the translation can start up to 0.1 s sooner; a breath inside a sentence is more likely to look like a stop (the Dispatcher's finished-wait is counted from the stop and Pipecat's turn timer still protects). Latency "after you stopped" is counted from the VAD stop minus its silence, so the number gets honest, not smaller by magic.

**4. Latency ≤ 1 s (Standard).** Not claimed. Done: VAD 0.1 s; Fast now 0.14 s + 0.56 s waits; Bulbul v4 Flash (Sarvam says under 250 ms to first audio). Optional, off: `SARVAM_MIN_BUFFER` / `SARVAM_MAX_CHUNK` (Pipecat defaults 50 and 150 characters; text shorter than the buffer is only spoken at the end of the sentence). With Normal, the waits alone are 1.0 s, so under 1 s total needs Fast: that is the honest limit.

## Update FH (language mismatch hunt)

Report: "sometimes the language chosen does not match the translation". Found by reading the code paths (not reproduced on a live call):

1. **Translation bubble label could name the NEXT sentence's language.** The Gate sets `turn_target` for sentence 2 while sentence 1's answer is still arriving (more likely now that new speech is never merged). Every translation request now queues the language it was asked for (`seat.targets`, filled in `LatestOnly`, taken in the translation `Narrator`), so each bubble names its own language. Retries on the backup model re-queue the same entry; the queue is capped at 8.
2. **Original bubble label followed the card, not the letters** (two devices and one device with a tapped card): English words heard by a Hindi listener were labelled Hindi. The label now follows the script when it is clearly different (12+ letters); the direction of the translation is NOT changed.
3. **One device: if the separate recogniser for a tapped language cannot be used**, the active one is set to the new language and a `LANGUAGE CHECK` line is logged (before it was silent).
4. **Safety net, log only, no extra call, no credit:** a translation whose script does not match the language asked for (Hindi asked, Latin letters back) is counted in `seat.mismatches`, logged as `LANGUAGE CHECK`, and the `translation`/`original` message carries `script_mismatch: true`. Nothing is blocked or altered.

Checked and found correct: the direction is pinned when the sentence is sent (`pinned_target`), so a card tap a moment later does not turn it round; the TTS language update travels in order behind the earlier sentence; Live voice labels each bubble with its own connection's target.

Limits: unit-tested with fakes only, not on a live call. A sentence that mixes two languages is judged by its majority script. Latin script for Hindi (Hinglish typed in English letters) is flagged as a mismatch on purpose.

## Update FI (one device, automatic direction)

**What the person gets (Standard, one device):** one microphone that is simply listening. Nothing is tapped. Whichever of the two chosen languages is spoken, the
sentence is translated into the other one. A different language than the two chosen is not translated and earns one short notice. (Live voice already worked
like this: both languages are heard at once and the model answers whichever was spoken.)

**How it works (the page starts the call in mode `pair`; the server does the rest):**
1. **Listening:** ONE Deepgram Nova-3 streaming connection with `language=multi` and `language_hint=<the two languages>` (Deepgram: hints bias, they do not
   restrict, and they stay fixed for the life of a connection). Its own free credit, no Sarvam call. Names given by the person go in as `keyterm` (Deepgram's keyterm page
   says Nova-3 takes them in multilingual mode too; `DEEPGRAM_MULTI_KEYTERMS=0` leaves them out). `AUTO_STT=sarvam` uses Sarvam Saaras (`language=None`) instead,
   with the same rules below.
2. **Direction per sentence = the letters first** (`conversation.pair_language`): Devanagari = Hindi, Telugu letters = Telugu, Latin = English, as far as that
   language is one of the two. The recogniser's own label only breaks ties the letters cannot (Latin letters can be English, or Hindi/Telugu written in Latin
   letters: if the recogniser says it is one of the pair, it is that language). A mixed sentence goes by most of its letters. Numbers only: the language of the
   sentence before.
3. **Decided when the sentence is sent** (`Dispatcher.flush_with` -> `sentence_language`): the whole sentence (all the pieces joined) is judged then, from its letters and the
   labels its own pieces got. The result (target, "skip" reason) travels with the request, so the next sentence heard a moment later cannot turn this one round.
4. **Not in the pair:** speech in neither language (Tamil letters; Hindi while the pair is English + Telugu; English while the pair is Hindi + Telugu) is NOT
   translated and no bubble is made. One notice goes to the page (`dropped`, reason `no_translation`, `why: "other_language"`, at most one every 20 s); a short noise
   (under 6 letters) is dropped quietly. Words that were heard before the pair was changed and no longer fit are announced the same way (never lost silently).
5. **Changing the pair live:** a pair with the same two languages swapped changes nothing in Deepgram. A different pair (English + Hindi -> English + Telugu) sends the
   new hints, which makes Deepgram reconnect once: the microphone is closed meanwhile (the existing `switching` / `lang_ready` messages) and speech kept while it was
   closed is replayed.
6. **Safety:** `MultilingualDeepgramSTTService` cleans Deepgram's language tags (`hi-Latn` -> `hi`) before Pipecat reads them, because an unknown tag would otherwise throw
   the whole result away. `force-language` still works as a manual correction for the next sentence. Mute (`mic-state`) is unchanged. Echo protection, the Dispatcher, the turn timer by speed,
   no-merge-after-send, History and the language-check from update FH all stay.

**Built and unit-tested (43 tests, `tests/test_auto_direction.py`, fakes only):** letter rules for en/hi/te/mixed/Latin-Hindi/numbers; a third language is refused with one notice
and no translation; the direction is pinned at send time; a swap does not change Deepgram's hints but a new pair does; the Deepgram query really contains `language=multi` and the
hints (inspected on the service object); keyterms reach it; the tapping and two-device recognisers are unchanged; Live voice objects untouched; an unfamiliar language tag does not lose a result.

**NOT proven live (needs real calls):** how well Deepgram's multilingual model hears **Telugu** (the docs list it among 55 languages, nobody here has measured it) and whether
the `languages` label it returns is reliable on short sentences; **Hinglish** (English and Hindi in one sentence, and Hindi written in Latin letters); **Hindi against Telugu**
(the pair most likely to be mixed up: the letters decide, so a misheard Telugu sentence that is written in Devanagari would go as Hindi); the effect of the hints; how long the
reconnect gap is when a different pair is chosen; and Deepgram's recommended `endpointing=100` for code-switching (not set: Pipecat's voice detector sends the end of speech).

**A short real test (8 sentences, one device, English + Hindi first, then English + Telugu):**
1. English: "Where is the nearest railway station?"  2. Hindi: "मुझे पानी चाहिए" (no tapping between them: the direction must flip by itself).
3. Hindi with an English word: "मैं कल office जाऊँगा".  4. Hindi in Latin letters: "kya aap mujhe sun sakte hain".
5. Numbers: "my number is nine eight seven six five four three two one zero".  6. Change to English + Telugu while the call runs, then Telugu: "నేను ఇంటికి వెళ్తున్నాను".
7. Say a Hindi sentence while the pair is English + Telugu: it must NOT be translated, one notice.  8. Mute the microphone, speak, unmute, speak: only the second is translated.
Switch with `AUTO_STT=sarvam` (and `restart`) and repeat 6 and 7 if Telugu sounds wrong with Deepgram.


## Update FJ (voice choice and preview)

The person can choose the voice that speaks the translation and listen to a short sample before choosing. Backend only; the page's side is in `FRONTEND_NEEDS4.md`.

**What was built (and unit-tested with fakes: `tests/test_voices.py`, 24 tests)**
- `voices.py` (new): the lists, a strict whitelist, the preview maker with its disk cache, and two web routes (`GET /voices`, `GET /voice-preview`).
- **Standard:** the call body may carry `voices` = `{"en": id, "hi": id, "te": id}`. Each choice is kept only if it is on the list *for that language*. The voice a person hears is the **listener's** choice (in a room the speaker's pipeline makes the sound, so it reads the other person's choice). Order of preference: the listener's choice, then `SARVAM_VOICE_<LANG>` from the environment, then the built-in default (en `aparna_en_companion`, hi `aparna_hi_customer`, te `kavitha_te_conversation`: the same voices as before).
- **During the call:** `set-voice` changes one language's voice. It is applied at the **start of the next sentence**, never inside one (tested). No language change is needed.
- **Live voice:** the call body may carry `live_voice` (one of 30 Google preset names, or `copy`). Google says a voice cannot change inside a running connection (live-translate page), so a voice chosen during the call is used the **next time a connection opens** (after a quiet moment, or when the languages change). The default stays what `GEMINI_VOICE` says, else `copy` (the model copies each speaker's voice, its own default).
- **Never silence:** a name that is not on the list never reaches a vendor. A name that is on the list but the service refuses (Sarvam error text naming the speaker, Google refusing the voice at connect, a preview answered 400) is remembered as bad (`mark_bad`), dropped from the list, and the default voice speaks from the next sentence on. The sentence where Sarvam refused still goes through the existing failover (Piper/Edge), so it is spoken. Tested for Sarvam, for Google's connect and for the preview.
- The Developer report (`pipeline`) has a new `voices` field: the voice used for each language (or the Live voice), and which ones the person chose.

**Preview and its cost**
- Sample line per language (about 45 characters). Made once with the same Sarvam call the app uses, then stored in `VOICE_PREVIEW_DIR` (default `/tmp/voice-preview`). Every later play is free. Cost of one new Sarvam preview is about **Rs 0.1** (45 characters at Sarvam's listed Rs 20 per 10,000). All 23 Standard voices once is about Rs 2.3. The folder is inside the container: rebuilding the container empties it (each voice is then made once more).
- Limits: 10 previews per minute per address (`x-forwarded-for` like the other routes), at most `VOICE_PREVIEW_DAILY_MAX` (default 60) **new** Sarvam previews per day, counted in a small file so a restart does not reset it; failing calls count too, so a failing paid service cannot be hit in a loop. `VOICE_PREVIEW=0` turns all previews off. Without `SARVAM_API_KEY` the answer is 503, never a crash.
- **Live voice previews** use Google's text-to-speech model `gemini-3.8-flash-tts` (changeable with `GEMINI_PREVIEW_MODEL`). Google's pricing page (25 Dec 2026) lists both input and output as "Free of charge" on the free tier (the free tier may use the sample text to improve Google's products; the text is only the fixed sample line). If the key's project were on a paid tier, the same page prices audio at $9 per million tokens (25 tokens per second): a 4-second sample is under Rs 0.1. Capped at `VOICE_PREVIEW_LIVE_DAILY_MAX` (30). `GEMINI_PREVIEW=0` turns it off.
- `copy` (the model's own voice copying) has no preview: it sounds like the person who is speaking.

**Not proven live. Be honest about these**
- Every voice name comes from the vendors' documentation (Sarvam "Voices" and "Best practices", Google "Configure language and voice", 25 Dec 2026). None was played against the real services from here. The catalog is a **curated subset** (9 English, 11 Hindi, 3 Telugu); Sarvam lists 200+ and its full catalog page is interactive, so I could not read it automatically.
- Gender is shown only where Sarvam's own best-practice tables state it (aparna, sanchita, simran, zarina, aarti female; shubh, sunny, ratan male). Other names have no gender label on purpose. `tarun_te_narration` is narration style (it reads like a story) and is labelled so.
- Whether Sarvam's REST endpoint accepts `language_code` exactly as written on its API page (the older SDK used `target_language_code`) is untested: if it answers 422/400 the preview marks the voice bad. If every preview fails this way, look at the log line `VOICE: sarvam voice ... was refused` and tell Claude.
- Whether Gemini Live Translate accepts every one of the 30 names is untested (its own page only shows `Kore`); the refusal path is handled.
- The Hindi and Telugu **sample sentences were written by Claude** and need a native speaker's check (`SAMPLES` in `voices.py`).
- A voice picked during a Live voice call is heard only after the next connection opens; the page should say "from the next sentence or after a short pause" without promising more.
- Voice names in a room: the choice of the **listener** is used; a person who joins late with no choice hears the defaults.

### Update FJ, later the same day: two voices per language
At the user's request the voice choice was cut to one female and one male voice per language (Standard) and Kore and Puck (Live voice) plus "Same as the speaker". Standard: English Aparna (female) and Sunny (male), Hindi Aparna (female) and Shubh (male) (genders as stated in Sarvam's docs), Telugu Kavitha and Tarun (Sarvam's docs do not state their gender: listen to confirm). Google does not state a gender for Kore and Puck. A voice saved earlier that is no longer on the list is forgotten by the page and the default speaks.

### Update FK: voice copy, enrol once (backend)
**What it does.** Before a call the person records 8 to 20 seconds (a passage in their language is shown) and agrees it is their own voice. `POST /voice-clone/create?language=<en|hi|te>&consent=yes` (body: a mono 16-bit WAV, 8 to 48 kHz) is checked here first (length, not silent, size), then sent to Sarvam `POST /voices/create`. The answer is a voice id `svc-<uuid>` and a secret delete token. The page then sends `clones: {lang: id}` when the call starts (or `set-voice` `{engine:"standard", clone:{lang, voice_id|null}}` during it). A sentence is spoken in the copy of the person who SPOKE it, in the TARGET language (Sarvam's copy speaks any supported language). One device: the two languages of the pair, each can have a copy. Two devices: each page sends its own copy.
**Limits.** `VOICE_CLONING=0` or no `SARVAM_API_KEY`: off, the page is told why. 3 copies per hour per address, `CLONE_DAILY_MAX` (20) per day, counted before the vendor call (a failing paid call cannot loop). `CLONE_CALL_MAX_CHARS` (3000) characters per call in a copied voice, then the normal voice. Copies deleted after `CLONE_TTL_HOURS` (24) by a background cleanup (runs at most every 15 min, when the server is used); a failed deletion is retried 5 times and then logged to be removed by hand in Sarvam's dashboard. A voice id this server did not make is ignored.
**Failure.** A request that fails before any audio: the normal voice speaks that sentence (`VOICE: clone fallback`); after 2 failures in a row the copy is left alone for the rest of the call. Failing in the middle of a sentence: the rest of that sentence is not spoken (Sarvam's stream cannot be resumed) and it is logged. `VOICE: clone used` is logged per sentence; the Developer report's pipeline info has `cloning: {enabled, languages, used, fallbacks, characters}`.
**Voice discovery.** Once per server run (first page load) and at most weekly, ONE request with a wrong speaker name and the text "a" makes Sarvam answer 400 with the list of real speaker names. The line `VOICES: sarvam v4 te: [...] hi: [...] en: [...]` is logged and stored; `GET /voices?all=1` returns it under `discovered`. Whether Sarvam bills a refused request is NOT verified (it makes no audio). `VOICE_DISCOVERY=0` turns it off. Use it to pick the Telugu voices from the real list: Sarvam publishes no ranking for Telugu.
**Built and unit-tested (fakes only):** recording checks, consent, limits, registry and delete token (stored as a hash), cleanup and retry, id validation, mapping by speaker language, fallback and no-retry, character cap, preview cache, discovery parsing, routes, `/voices` carries `cloning`.
**NOT proven live:** whether Sarvam's create call is free or what it costs (price not published; speaking is about Rs 2 per 1,000 characters per the pricing page), first-audio delay of the copy stream, how natural Hindi and Telugu sound in a copy of an English speaker's voice, that the API behaves as documented (it is beta), and the Hindi and Telugu passage and consent lines (written by Claude, need a native speaker). Consent and privacy: the recording goes to Sarvam; the copy is deleted after 24 h; nobody can use a copy without its id.

## Update FL (turn timer choice)
- "How I speak" (Fast / Normally / Slowly) is replaced by a **Turn timer** picker, like video quality: 0.3 s, **0.5 s (default)**, 0.9 s, 1.4 s, 2 s. The number is the pause that ends a turn; the server's other waits (finished-sentence wait, hold of the Live voice) scale with it. Saved in the browser; the "translated before I finished" tip suggests the next longer value.
- Ids sent to the server: 0, 1, 2, 4, 5 (3 stays the old "tap Done" mode). Developer report names it "turn timer 0.5 s (default)" and lists `by_speed` per value.
- Silero stop stays 0.2 s for both engines (VAD_STOP_SECS to change).
- No latency numbers are claimed here: read them from the Developer report after 5 tests per language.

## Update FM (75 languages)
- 75 languages are offered (the old 25 plus 50 from Deepgram Nova-3's published list that also have a free Edge voice). English, Hindi and Telugu were designed and checked most; **the rest are not proven live**. Everything except the first 25 is new and unheard.
- Speech recognition: Deepgram where its docs list the language (flag `live`), otherwise Whisper on Groq (Somali, Khmer, Lao, Burmese, Maltese, Irish, Javanese, Sundanese and the Indian ones Deepgram does not list live).
- Voices: Sarvam speaks only English, Hindi, Telugu (we only have voice names for those); other languages use Edge's free voices. Edge is now also the last fallback in every call. At the first sentence the server reads Edge's own voice list and swaps a table name that does not exist for another voice of the same language (log line `EDGE VOICES:`). `EDGE_LAST_RESORT=0` removes the fallback.
- New scripts recognised for one-device direction: Greek, Hebrew, Armenian, Georgian, Ethiopic, Sinhala, Khmer, Lao, Myanmar.
- Missing on purpose (no free Edge voice found): Basque, Belarusian, Punjabi, Odia, Assamese, Konkani and others.
- Voice window and cloning stay English, Hindi, Telugu. Page text exists in English, Hindi, Telugu only (others show English). Native names of the new languages need a native-speaker look.
- `LANGUAGES_ENABLED=en,hi,te` on the server narrows the list; the page list is in `frontend/src/languages.js`.

## Update FN (OpenAI speech to speech)
- Live voice can now run on **OpenAI `gpt-realtime-translate`** as well as Gemini. Set `OPENAI_API_KEY` in `~/translator.env` (never in GitHub) and restart; with both keys the page shows a "Speech model" choice (Gemini / OpenAI) under Live voice. With one key the page uses that one. Choice is remembered in the browser; the server falls back to the other model if the asked one has no key.
- How: `openai_direct.py` opens OpenAI's translation WebSocket (one session per target language, as OpenAI documents) and turns its events (`session.input_transcript.delta`, `session.output_transcript.delta`, `session.output_audio.delta`) into the messages the existing Live voice code already reads, so bubbles, the voice hold, reconnect and the Developer report work the same. Audio is resampled 16 kHz to 24 kHz (what OpenAI wants). Expiry: the session's `expires_at` is watched and a fresh connection opens at the next speech.
- Voice: OpenAI's own page says this model has no voice or prompt setting, so there is **no voice choice and no voice copy** with it (Gemini keeps "Same as the speaker"). The Voice window's Live list applies to Gemini only.
- One device runs a connection per language and both hear everything: a connection stays silent when the words just heard were written in its own language (Telugu/Hindi script). Same-script pairs such as Spanish and French cannot be told apart this way and are **not proven**.
- Not proven live: the real event stream, delay, voice quality, cost (OpenAI lists $0.034 per minute of audio).
- Note on sending audio: Live voice sends the microphone to the model while you speak (plus a short lead-in of 0.5 s and a short tail), not as a never-ending stream with silence. OpenAI recommends sending silence too; if the last words of a sentence come late, say so and the tail can be lengthened.

## Update FO (bug check after FN)
Found and fixed by reading the code, linting the page and building every kind of call (7 engine/mode/language combinations are now a test, `tests/test_run_bot_smoke.py`, and the OpenAI link runs through the real Live voice link in `tests/test_openai_direct.py`):
- Irish and Javanese removed: Whisper (the fallback recogniser) does not offer Irish, and Javanese is `jw` in Whisper, not `jv`. 73 languages remain.
- Whisper names "myanmar", "castilian", "flemish" now map to the right language.
- Edge voice (the last fallback): picks the voice from the script of the words when its language setting is stale (a call that changed language while another voice was speaking).
- Crash screen style had three duplicate keys (harmless, removed). The "Slowly" hint under the turn timer was out of date: reworded in English, Hindi and Telugu.
- Live voice messages no longer say "Google" when OpenAI is the model.
Checked and fine: no undefined names in the Python files or in the page (lint), no hook-order errors, all 73 languages build a valid prompt, voice chain and recogniser choice.

## Update FP/FQ (backups)
- **Speech recognition:** when Deepgram or Sarvam refuses us (key refused, credit or free allowance used up, too many requests, or 3 connection failures in 90 s) it is remembered for 30 minutes (`STT_BAD_SECS`). If it was the one hearing the call, the line is ended and the page reconnects by itself; the new call listens with **Whisper on Groq** (needs `GROQ_API_KEY`). Calls started meanwhile do the same. An idle recogniser that fails (say Sarvam while everyone speaks English) is only remembered, the call is not ended. Log lines: `STT [..]: connection error`, `STT BACKUP`.
- **Live voice:** with both keys, a model that cannot connect (or is refused after connecting: limit, key, region) is replaced by the other one (Gemini <-> OpenAI) for 10 minutes, then the main one is tried first again; the Developer panel names the model that is really answering. If both are refused the call falls back to the standard engine as before. `LIVE_BACKUP=0` turns it off.
- **Not backed up:** the Oracle server itself (one machine). Not proven live: the reconnect after a refused recogniser, and the switch between the two speech models.
- **Translation (update FQ):** the backups are now other companies, because the usual reason for a backup is that the Sarvam credit is gone (Sarvam's own second model shares that credit, so it is off by default: `SARVAM_SECOND_MODEL=gemma4` turns it on). Order: 1) Sarvam 105B, 2) Google Gemini 3.5 Flash-Lite (free tier, needs `GEMINI_API_KEY`; `GEMINI_BACKUP_MODEL`; the bigger Flash is not used because its free tier allows about 20 requests a day), 3) Groq gpt-oss (free tier, outside India: Groq lists no India data centre). When the Sarvam credit runs out, new calls start on step 2 for 6 hours.
- **Listening backup order:** Deepgram (India endpoint) <-> Sarvam Saaras when the other one hears the language (Saaras: Indian languages + English), then Whisper on Groq. Voice: Sarvam -> Piper (runs on the same server) -> Edge (every language).
- Not proven live: Gemini Flash-Lite model id (from a third-party list), a real credit-out switch, Gemini's region (the free tier does not let you choose; not guaranteed India).


## Update FR (who listens to which language)
- Evidence: the Voice of India benchmark (arXiv 2604.19151, spontaneous phone speech) reports word error of 13.0% (Hindi) and 43.1% (Telugu) for Deepgram Nova-3 against 6.2% and 18.9% for Sarvam Saarika 2.5 and 5.0% / 18.2% for Sarvam Audio. It tested those Sarvam models, not Saaras v4, and phone speech, not live streaming: not proven for this app.
- Now: Sarvam listens to Hindi, Telugu and the other Indian languages Saaras hears; Deepgram (India endpoint) listens to English and every other language. One device with an automatic pair that includes an Indian language is heard by Sarvam (it detects which of the two was spoken). Two devices and one device with a tapped language use the same rule.
- Cost: Sarvam listening is paid from the Sarvam credit; Deepgram has its own free credit. Hindi now uses the Sarvam credit too.
- Backup when Sarvam is refused: Deepgram (the best free streaming listener we have for Hindi, weak for Telugu), then Whisper on Groq. Better backups are still being researched.

## Update FS (start screen for every language)
- First screen: search box, the phone's language on top (any of the 73, not only English/Hindi/Telugu), then a two-column list of every language with its own name and the English name. Tapping one sets the language the person speaks; the page's own words stay English, Hindi or Telugu (the only three they exist in).
- Home screen: the fixed "Hello / नमस्ते / నమస్కారం" is replaced by one greeting that changes language every 2.4 s (24 languages), the language's own name under it and a chip with the number of languages. No movement when the phone asks for reduced motion.
- The remembered spoken/target language now accepts any of the 73 (before: only three, so a Tamil speaker was reset on every visit).
- Greeting words are common ones written from memory: a native speaker should look at them.

## Update FT (India first for listening and voice, new home picture)
- **Listening:** Sarvam hears English and the Indian languages it supports (here: Hindi, Telugu, Tamil, Bengali, Marathi, Gujarati, Kannada, Malayalam, Urdu, Nepali). Every other language is heard by Deepgram on its India endpoint (`api.in.deepgram.com`, processing in India per Deepgram's documentation). One device with an automatic pair uses Sarvam when both languages are ones Sarvam hears, otherwise Deepgram.
- **Listening backup:** Sarvam refused -> Deepgram for every language Deepgram can stream; Deepgram refused -> Sarvam where it hears the language. Whisper on Groq is no longer a backup. It remains the only listener for 9 languages that neither streaming service hears (Chinese, Arabic, Thai, Somali, Khmer, Lao, Myanmar, Maltese, Sundanese), slower and outside India.
- **Voice:** Sarvam Bulbul speaks English, Hindi, Telugu and now also Tamil, Bengali, Marathi, Gujarati, Kannada, Malayalam and Punjabi (Sarvam lists 10 Indian languages + English; the other 63 languages have no Sarvam voice, so Edge speaks them). The voice name for the new ones is taken from the list Sarvam gives the server (conversational styles first). Not proven: the first call after a fresh server start may use Edge until that list has been fetched.
- **Home picture:** two speech bubbles: somebody says hello in a changing language, below it the same hello in the language you speak, with the number of languages.

## Update FU (correction: which languages Deepgram can stream)
- Deepgram's own models page (read 26 Dec 2026) lists Chinese, Thai, Arabic, Tamil, Bengali, Gujarati, Marathi and Malayalam for Nova-3. Our table had them marked "not streaming" from an older, cautious reading, so they were heard by Whisper on Groq. They are now heard by Deepgram (India endpoint). The page says "batch or streaming" for Nova-3 without marking each language: streaming per language is not proven here.
- Only 6 languages are left for Whisper on Groq because neither Deepgram nor Sarvam lists them: Somali, Khmer, Lao, Myanmar, Maltese, Sundanese. (Earlier text of update FT said 9: that was wrong for Chinese, Arabic and Thai.)

## Update FV (new look, listening and translation by language)
- **Look:** one design for every page: warm dark "booth", one amber "on air" colour for what can be pressed and what is live, a colour per language for who is speaking; flat panels (no glass, no violet gradients). File `frontend/src/theme.css` (loaded last) plus a recolour of `styles.css`. Wide screen: headline, language count and the greeting bubbles on the left, the controls on the right. The static demo chat was removed (its sentence was English/Hindi only).
- **Bug fixed:** a first-time visitor got the 0.3 s turn timer, not the 0.5 s default (an empty saved value counted as 0).
- **Listening:** Indian languages Sarvam hears -> Sarvam; English and all other languages -> Deepgram (India endpoint). Backup: Deepgram for Sarvam only (every language Deepgram streams). Deepgram has no backup. Whisper on Groq only hears Somali, Khmer, Lao, Myanmar, Maltese, Sundanese.
- **Translation:** Sarvam lists 11 languages for sarvam-105b (10 Indian + English: hi bn ta te gu kn ml mr pa od). A pair inside those: Sarvam -> Gemini -> Groq. A pair with any other language (French, Chinese, Urdu, Nepali ...): Gemini -> Groq -> Sarvam. A limit on Gemini in such a call is not remembered as a Sarvam credit problem.
- **Voice:** Sarvam Bulbul speaks the same 11 (we use en, hi, te, ta, bn, mr, gu, kn, ml, pa). Urdu, Nepali and the other 62 languages are spoken by Edge; Sarvam has no voice for them.


## Update FW (11 languages all on Sarvam, other languages Live voice only, calmer design)
- **Step by step (Standard) offers 11 languages for now:** English, Hindi, Telugu, Tamil, Bengali, Marathi, Gujarati, Kannada, Malayalam, Punjabi, Odia. Sarvam listens (Saaras), translates (sarvam-105b, then Gemini, then Groq if Sarvam is out of credit) and speaks (Bulbul) all of them. Deepgram (India endpoint) is only the listening backup, for the languages it streams. Deepgram has no backup.
- **Any other language is Live voice only:** choosing one switches to Live voice by itself and the Standard card is hidden with a one-line note; choosing an 11-language pair again brings Standard back (only if the switch was automatic). In a room started on Standard, the language lists show only the 11. The lists in `languages.py` (`STANDARD_LANGUAGES`) and `frontend/src/languages.js` (`STANDARD_CODES`) are compared by a test.
- **Why:** nothing found that is natural, free (or with credits) and hosted in India for more voices (Azure Central India is the only confirmed India host with many languages, but its rare-language voices are standard quality; Cartesia has 44 languages but India hosting is not confirmed for normal keys). Other languages for Standard: later.
- **Look:** conversation bubbles are flat panels with a stripe in the speaker's colour; windows (name, share, leave, settings) are dark panels; amber replaces the last blue and violet leftovers.

## Update FX (faster waits, your own turn timer)
- **Turn timer default 0.2 s** (list: 0.1, 0.2, 0.5, 1, 2 s) and **Custom**: the person types any value from 100 to 3000 ms (call bar menu, the settings before a call and the name window). The server accepts a typed value in the same `patience` field (100 to 3000 means milliseconds; 0 to 5 are the list); a typed value is clamped on the page and rejected by the server outside the range.
- **Dispatcher wait about 0.1 s** (FINISHED_WAIT 0.8 -> 0.1, short wait after the stop 0.2 -> 0.1, extra for non-English 0.2 -> 0.05). All of them still scale with the person's timer. The minimum-wait rule for slow speakers now starts at a 1 s timer.
- **Trade-off, honest:** shorter waits give a faster answer but a speaker who pauses in the middle of a sentence is cut in two more often (the page already suggests a longer timer when it sees this). The unfinished-sentence wait stays 1.5 s.

## Update FY (26 Dec 2026)
- Voice: no button in the header any more. A Voice chip sits in the set-up area (every mode, one or two devices) and a Voice button in the call bar. Choosing a voice plays its sample at once; Any / Female / Male filter. Standard: voices for all 11 languages (names from Sarvam's Voices page; genders for the nine non-Hindi/English languages are inferred from first names, unclear names have none). Live: all 30 Gemini presets with Google's gender. OpenAI Live has no voice setting (stated in the window).
- Speech model (Gemini / OpenAI) can be switched in a call (message `set-live-model`; used from the next sentence; refused when the model cannot take the languages). A language change that the model cannot take moves to the other model by itself, else is refused.
- Languages: 82 (added Basque, Belarusian, Hausa, Javanese, Sindhi, Akan, Kinyarwanda). Gemini Live takes 76 of them; OpenAI listens to 63 and speaks 13, so with OpenAI only those 13 are offered. Odia is Standard only.
- Layout follows the width the app really has (Developer panel open, tablet, phone); call bar fits 390 px.
- Not proven live: real calls on any of this, Sarvam voice ids for the new languages, Gemini preview for many languages, model switch mid-call.

## Update FZ (26 Dec 2026)
- A real report (update FY) showed the Dispatcher waiting 0.5 s on "Hi." The cause was the part it "learns" from earlier cut sentences (plus an extra step after the stop and an extra for non-English). In the live app (`one_pause=True`) a sentence that looks finished now adds no wait of its own: the person's pause setting is the whole wait. The longer wait stays only for a sentence that is not finished (e.g. ends on "I", "and"). The setting is renamed "Wait after I pause".
- Not proven live: the new number in a real report. The remaining delay is mostly Sarvam recognition (about 0.85 s), which this does not change.

## Update GA (26 Dec 2026)
- Speaking while a translation plays (one device, two devices, Standard and Live voice): the live microphone stays silent while the voice plays (so the voice is not heard back), but what the person says meanwhile is recorded (up to 60 s) and played into the pipeline right after the voice, so it is translated next. No "Please wait" alert and no beep any more (`KEEP_SPEECH` is on by default; `KEEP_SPEECH=0` brings the old behaviour back). The small note now says "Recording what you say. It is translated right after."
- One case still shows a notice: two devices, when the other person has taken the floor while your kept part was waiting, so it would arrive after the conversation moved on (it is dropped, and you are told).
- Not proven live: echo (the saved copy can contain the translation heard by the microphone on speakers without headphones; the existing echo check drops words that copy the translation), and the 2x replay speed in Standard / 1.25x in Live voice on a real call.

## Update GB (26 Dec 2026)
- "My voice": one recording, said in any language (nothing to read), is used for every language of the standard engine, on one device and on two devices (the page sends the key `all`; the server expands it to the 11 languages and `set-voice` accepts `lang: all`). The recording is labelled with the person's current language when it is sent. Shown in the developer report as `CLONES: my voice on (all languages)`. Live voice still copies each speaker's own voice by itself.
- The Voice window now says it plainly: "Pick a ready voice, or record your own", with "Your own voice" first and "Ready voices" below it (dimmed while the own voice is on).
- Not proven live: whether Sarvam's clone sounds right in the other languages (its page says a clone can speak a language the clip was not recorded in); whether a clip in a language other than the label is accepted and transcribed well.

## Update GC (26 Dec 2026)
- Why: in the Developer report the Turn timer bar ended exactly when Sarvam's words arrived (about 0.87 s), so the wait setting could not help. Sarvam itself waited for 500 ms of silence (`SARVAM_SILENCE_MS`) on top of our own 0.2 s detector.
- Change: Sarvam is now told "speech_end" by our own voice detector (`endpointing="manual"`, default). `SARVAM_ENDPOINTING=vad` in `~/translator.env` plus a restart goes back to the old way.
- Expected (an estimate, not measured): the words come back up to about 0.3 s sooner. After this the "wait after I pause" setting is again the real wait before translating, so a pause longer than the setting can split a sentence (the Dispatcher joins pieces that end on a word a sentence cannot end on, and waits for unfinished sentences).
- Not proven live: real delay, whether manual endpointing changes accuracy, split sentences on thinking pauses.

## Update GD (26 Dec 2026): Live voice on one device, both directions
- Bug: on one device only the connection that translates INTO the second language received the sound (`_send_all` narrowed it). So the first language was understood and the second never was: Telugu speech went into the Telugu connection, which wrote it in the wrong script and "translated" it into Telugu.
- Fix 1: both connections hear everything. The connection into the language that was spoken stays quiet.
- Fix 2: the Segmenter decides which language was spoken from the language code the model gave, else from the letters (Telugu letters = Telugu; Latin letters = English when English is the only Latin language of the pair). A connection into the spoken language is never allowed to own the answer, even when it answers first; an answer already taken from it is dropped.
- Fix 3: Gemini's language hint now names both languages of the pair (it named only the other one, which told the model the audio was never in the connection's own language, so it never stayed quiet).
- Fix 4: OpenAI's session now sends only the documented setting (the target language). The undocumented Whisper block with a one-language hint is off (`OPENAI_TRANSCRIBE=1` puts it back).
- Fix 5: the quiet connection is no longer reported as "heard but returned no translation".
- Two devices: unchanged (each person's language is known).
- Not proven live: everything above was tested with fake connections only. OpenAI's delay (its own pages mention a delay of seconds) is not changed by this.

## Update GE (26 Dec 2026): Live voice, the pause setting and repeated sentences
- Pause setting: in Live voice the translated voice used to wait 1.0 s times the setting (so "0.2 s" really waited 1 s, and 0.1 / 0.5 / 1 / 2 s waited 0.5 / 2.5 / 5 / 10 s). It now waits exactly the chosen pause after the voice detector says you stopped (`DIRECT_HOLD_SECS`, default = `PAUSE_SECS` = 0.2). Saves about 0.8 s on every sentence at the default.
- Repeats: if the connection into the language you spoke answers first (it only repeats your sentence), its voice that is still held back is thrown away when the words show it was a repeat. On one device a first voice waits at most 0.35 s for the words of the sentence (only for pairs whose languages use different scripts, where the letters decide).
- The text shown for what you said now comes from the connection whose words are in the right script (Telugu letters for Telugu), not the other connection's neighbour-script guess.
- Gemini voice: "Same as the speaker" (copies each speaker's own voice) is the first row of the Live voice list and is the default unless the server has `GEMINI_VOICE=Kore` (then Kore is the default, shown as "default" in the Developer report).
- OpenAI: English plus 12 others can be spoken back (13 output languages, from OpenAI's own page), Telugu cannot; the page only offers pairs OpenAI can speak. OpenAI states no delay figure; nothing here changes the model's own time.
- Not proven live: everything above uses fake connections; real Gemini/OpenAI delays and accuracy.

## Update GF (26 Dec 2026): Live voice, language changes and voices by model
- Language change: "Language changed. Say it again." now appears only when the person is talking at that moment. A sentence already said, being translated or played just finishes the old way (before: it also appeared for the first 1.5 s or more after they stopped).
- The next sentence after a change is heard by connections for the NEW languages: they are replaced at the start of that sentence (before they waited for a quiet moment, so a person who spoke soon after changing was heard by connections for the old languages). Audio waits in the queue while the new connection opens. Not done while a translation is still playing.
- Romanised speech: when one connection writes the speech in Latin letters ("mera naam Radha hai") and the other in Devanagari, the non-Latin language is taken as the one spoken (Latin letters can be romanised Hindi; Devanagari cannot come from English speech). The bubble shows the Devanagari words.
- Voices by model: the Voice window shows the voices of the model in use. Gemini: its list and "Same as the speaker", with a sample to play. OpenAI's translate model has no voice setting, so with OpenAI there is no Voice button at all (nothing is switched to Gemini by itself; changing the model changes what is offered). Recording "My voice" is Standard only.
- Server speed: "busiest delay 2 ms" in the report is the time the program takes to react (2 thousandths of a second): healthy. The seconds in the report are Sarvam, Gemini and OpenAI, not our server.
- Not proven live: all of it (fake connections only).

## Update GF, second part (26 Dec 2026): who was speaking, on one device
- Problem: Gemini wrote Telugu speech in Latin letters, and the Telugu connection repeated the speech in Telugu letters instead of staying quiet. The app took Latin letters to mean English, threw away the real English translation and showed the Telugu repeat.
- Now: the decision uses what the connections ANSWER. An answer that repeats what that connection heard is the connection into the spoken language; an answer that is clearly different from what it heard is a translation, so the other language was spoken. Letters of a non-Latin script in the words are still decisive; Latin letters alone are the weakest evidence. Both connections' voices are kept back, tagged, and the one that is really translating is played; nothing the right connection said is lost when the wrong one spoke first. The bubble shows the repeat (in the letters of the spoken language) as what you said.
- Works for any pair, also two languages in the same script. Not proven live: the real model's behaviour; short sentences (under about 12 letters) give no answer-based evidence and fall back to the letters.

## Update GH (26 Dec 2026)
- Choosing the speech model before a call no longer flips back by itself. Before, picking OpenAI for English to Telugu (OpenAI cannot speak Telugu) was undone at once with "Switched model for these languages" and Gemini came back. Now a model that cannot take the two languages is greyed out in the list with "Not for this pair"; if the chosen model cannot take the pair (for example after a language change) the person is told and Start waits. The engine is not changed to Standard behind their back either.
- With OpenAI chosen there is no Voice button (it has no voices); with Gemini the Voice button shows Gemini's voices.

## GN: keep talking while it translates (one device, Standard)
| Situation | What happens |
|---|---|
| Headphones switch ON | The microphone is never closed: what is said is recognised and typed at once and translated in parallel; the new voice plays right after the current one. |
| Speakers (switch OFF, default) | The microphone stays open too, behind an echo gate (`_echo_gate`, the double-talk test of echo cancellers): the first 0.4 s of each voice measures the echo alone; only sound 2.5 times louder than that (and over 1500) goes on, held open 1 s so quiet words and the gaps between words stay; everything else is replaced by silence. The browser's own echo cancellation does the first part, the transcript check against the queued translations the last. |
| Limits | A very quiet speaker over loud speakers can be cut: speak at normal volume or use headphones. Live voice and two devices still record and replay (the old way). `PARALLEL_LISTEN=0` switches the gate and the open microphone off. |

## GP: the same for Live voice, and a more forgiving gate
| Situation | What happens |
|---|---|
| Live voice, one device, speakers | The microphone stays open behind the same echo gate (factor 1.8, minimum 1000): new speech goes to the model while it is speaking; the model translates as a continuous stream, so its voice for the new part follows the current one. `PARALLEL_LISTEN_LIVE=0` goes back to record-and-replay. |
| Live voice with the Headphones switch ON | Nothing is gated. |
| Someone else talking nearby | Not handled: loudness cannot tell voices apart. A close, loud stranger passes like the user. |

## GQ — one-way one device, voices per language, zones, any-language mode

* One device is one direction: my language to the other language. The other person joins from their own phone (a room). Tested by unit tests only; not tried live.
* Pause speeds have names (very fast 0.1 s, fast 0.2 s, normal 0.5 s, slow 1 s, very slow 2 s) and a custom value; they are on the setup page and in the call. Below about 0.4 s the speech recogniser's own time is the limit, so very fast and fast behave alike for many voices.
* Voices: choose the language first, then the voices of that language. A recommended woman and man come first (the first of each kind on the service's own list; Deepgram and Sarvam publish no ranking). English has two groups: India (Sarvam) and US (Deepgram). "My voice" is only offered for Sarvam languages and needs 12 s or more (Sarvam accepts from 5 s and recommends 10 to 15 s).
* Zones: `ZONE=india` (default) or `ZONE=us` in the server's environment; see docs/ZONES.md.
* Any language: on the setup page; the listener detects the language, the translation goes to the other side's language, replies come back in the main language. Switched off, with a notice, where no recogniser can detect the pair.
* Fast speakers: the voice detector confirms speech after 0.1 s instead of 0.2 s (`VAD_START_SECS`), so a quick first word is kept.
