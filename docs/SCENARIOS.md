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
| Free quota used up | Partly | Groq's free plan lists 100 requests a day for this model; the page shows an error. Cartesia's voice falls back to Edge by itself |

Not built, in order of value: automatic reconnect, spoken instructions, a screen that stays awake, more languages, more than two people.

## Two devices (checked offline with simulated audio and words; not yet timed on two real devices)
- One person speaks, the other tries to talk over them: the other microphone is closed, the speaker is never cut off.
- Both start at the same moment: one gets the turn; the other may leak under 0.1 s before being closed.
- The second person speaks while waiting: up to 60 s is kept and translated after the first translation has played.
- Hindi speaker with a pause of 1 to 2 s in the middle of a sentence: one translation, not two.
- Not covered: two devices in one room without headphones (each microphone hears the other's speaker).


Different speakers and talking over the translation:

- **Slow speaker who pauses in the middle of a sentence** (Built, not yet tried on real speech): Waits 2 s (normal) after text that is not a finished sentence, longer after "and"/"when"; "Wait after I pause: Long" and learning during the call extend it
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
