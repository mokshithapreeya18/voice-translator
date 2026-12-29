# Fix log (update IS)
- B1: `frontend/src/App.jsx` `readyWatch`/`readyGaveUp`: 25 s after the connection opens, if the translator is not ready, show "The server did not answer. Wait a minute, then reload." and disconnect. Cleared on ready/disconnect. Retested in a real browser: message appears at ~25 s.
- B2: `serve.py` `os.environ.setdefault("PIPECAT_ALLOWED_ORIGINS", <localhost pages>)`. A deployed server's own value still wins.
- B3/B4/B5: `frontend/src/styles.css` (end of file). Re-ran `qa/ui_audit.py`: no horizontal scroll at 768, 390, 320 (and 280 in One device); axe: 0 violations.
- Regression tests: `tests/test_qa_regressions.py` (3 tests; source-level checks of the three fixes) plus the existing suite.
- update IT: Headphones/Noise filter moved from the call screen into Settings as switches (one-device). 716 passed.
- update IU: headphones auto-detected from device names (default device, conservative); manual choice wins; Auto reset. Simulated device lists in qa/headphones_detect.py (6 cases as designed). Real devices not tested.
- update IV: recheck_pair now also requires the other-language reading to score >= -0.32 (env PAIR_RECHECK_ACCEPT); real log showed English -0.75 replaced by Telugu-looking nonsense at -0.40. One device now passes the typed name as a spelling hint. Threshold is a judgement from one sample.
- update IW: latency. conversation.py: full stops are learned per kind of writing (latin vs other). Her log: Telugu lines waited 1.21 s and 1.41 s in 'Pause wait' because English full stops made Telugu look unfinished. Expected effect: removes about that wait for complete Telugu/Hindi sentences without a full stop; NOT measured live.
- update IX: timing separation. A sentence spoken while the previous translation plays is queued (by design); that time is now reported as its own part 'queued' (chip, log line 'QUEUED behind the previous translation', CSV column queued_secs), removed from 'Pause wait', and removed from the delay used for the typical (median) delay; 'felt' keeps the total.
- update IY: the no-full-stop wait fix generalised: full stops learned per writing system (unicode script) not just latin/other; Chinese/Japanese/Urdu/Greek sentence endings added; Chinese/Japanese counted by letters (2 = a word).
- update IZ: whisper_weak_pair(): with More languages ON and the call's pair including te/ta/kn/ml/or (env WHISPER_WEAK_LANGS) and both languages heard by Saaras, Saaras listens (language=None detect) instead of Whisper; Deepgram multilingual route and the in-call Whisper standby are skipped for such pairs. Trade-off: other languages outside Sarvam's 22+English are not heard in those calls. Pair is read at call start. NOT tested with live audio; Sarvam credit is used.
- update JA: US deployment. voices.DEFAULT_ZONE from env ZONE (default india; page cannot change it); US server: DEEPGRAM_ENGLISH default en-US, Hindi and Telugu heard by Sarvam (US_SARVAM_LISTENS, evidence: arXiv 2604.19151); scripts/us_setup.sh, scripts/translator.us.env.example, docs/US_DEPLOY.md; page footer region tag (VITE_REGION); SERVER ZONE startup log. Not tested on a real US server.
- update JB: US audit against current vendor pages (docs/US_AUDIT.md). US_SARVAM_LISTENS default now empty (Deepgram first for every language it has, per owner rule); US env template sets TRANSLATE_FIRST=gemini; python-dotenv 1.2.5, edge-tts 7.4.3 (loguru kept 0.7.3: Pipecat needs ~=0.7.3); stamp JB.

## Update JC (29 Dec 2026): calmer look, clearer set-up page, one history drawer, speech ledger
- Look: warm charcoal and clay colours, serif brand, one flat card style (look.css, plus a colour swap in theme.css and styles.css). Voice picker, History, Settings and dialogs use the same colours.
- "Other languages" became the **Any language** card: two chips show the effect ("English -> Hindi" off, "Any language -> Hindi" on) and one short line says what happens. Same name in the call bar.
- The developer panel is now in ONE place: History drawer, tab "Speed details". Removed from Settings. The edge tab is labelled "Open history" (it never opened the developer panel).
- History tabs are named: This call, Earlier calls, Speed details. Settings pop-up is titled "Settings". Engine cards say what they do in plain words.
- Call bar: Stop is a red pill and no longer overlaps "Network" on phones (checked at 390, 360 and 320 px).
- Missed speech: new log line `SPEECH LEDGER` when the voice detector heard 0.6 s or more of speech and NO recognised words came back within 3.5 s. It changes no behaviour; it makes the next test log show exactly which moments were lost. Test: tests/test_conversation.py (speech ledger).
- Not proven live: real audio, Hindi and Telugu wording (needs a native speaker).

## Update JD (29 Dec 2026): new colours, fewer buttons
- Colours changed from the clay/charcoal set to midnight navy with a teal accent, and plain sans type (no serif).
- First screen reduced: engine choice, voice and "wait after I pause" now sit behind ONE row ("Standard · Aparna"). Tap to open. Alerts about the engine stay visible outside the row.
- Faded demo bubbles hidden on phones. "Any language" chips no longer cut off. Page title fits at 360 px.

## Update JE (29 Dec 2026): noise turned into the speaker's own name
- Cause: the page added the person's own name (and, in a room, the other person's) to the recogniser's "keyterm" list. Keyterm biasing makes Deepgram and Sarvam write a listed word when they hear noise, coughs, claps, TV or silence, and sometimes insert it into real sentences.
- Fix 1: only words typed into "special words" are sent as keyterms; names are no longer added automatically.
- Fix 2: a result made only of a listed name (or a near spelling) is ignored; a name inside a real sentence is kept.
- Fix 3: the translation instruction says a listed name is only for spelling and must never be added.
- Not changed: translating long speech in parallel while the person is still talking (a larger change, needs live testing).

## Update JF (29 Dec 2026): far or soft voices ask for a repeat
- A far voice, a TV or a second speaker gave half-right, half-invented sentences that were translated anyway.
- Now Deepgram's own confidence for each final result is checked. Below `STT_MIN_CONFIDENCE` (default 0.55; set 0 to turn off) nothing is translated and the page shows "Could not hear that clearly. Please say it again." Log line: `UNCLEAR: the recogniser's confidence is ...`.
- Sarvam and Whisper give no such number here, so they are unchanged (Whisper already had its own check in "Any language" mode).
- Open: "I heard you, but no translation came back" appeared twice in one test. Needs the server log around it (the translation provider's error line).

## Update JG (29 Dec 2026): "Only my voice", sound tags, murmurs
- The old "Noise filter" only asked the browser to remove steady noise (a fan). A TV is speech, so it passed. Now the setting is "Only my voice": the server replaces any sound that is not clearly louder than `NEAR_MIN_PEAK` (1500) and `NEAR_REL` (30%) of the person's own recent speech peak with silence; the start of a word is kept (160 ms pre-roll, 0.5 s hold). The browser's auto-gain is turned off while it is on (it would lift a far voice to a close one). If quiet sound is held back for 1.5 s the page says "speak closer/louder" (at most every 30 s) and the log says `NEAR VOICE: ignored ...`.
- It is a choice now: off by default everywhere (before, it was on by itself in a two-device call).
- Also ignored when alone: sound tags ("[Music]", "(coughs)", "*applause*", music notes) and murmurs ("Hmm", "Uh", "Mm-hmm", "हम्म"). Real sentences that start with these words are kept.
- Sarvam's own confidence is used like Deepgram's; HEARD lines now show the confidence.
- Not tested live (no audio here): the loudness limits are first values, tune with NEAR_MIN_PEAK.

## Update JH (29 Dec 2026): second look at JE to JG
- Only my voice: the reference level is now the typical loud chunk of the person's speech (moving average), not the maximum, so one shout no longer silences normal speech for many seconds. Tested.
- Unsure-result check: a single word ("Yes") uses a lower limit (0.35) so short answers are not asked again; sentences still use 0.55.
- Real-browser audit (overflow, contrast, console) at 768, 390, 320 and 280 px: one low-contrast label and one overflow at 280 px fixed; no horizontal scroll left.

## Update JI (29 Dec 2026): plain words, Only my voice removed
- First screen wording: engines are now "Accurate" (sentence by sentence) and "Instant" (speaks as you talk); the options row says "Voice & mode" with the current voice and mode under it; the any-language card says "Understand any language". Calmer headline weight.
- "Only my voice" (JG) is REMOVED: a loudness limit cannot tell a TV from a soft or distant real voice, and the owner prefers never losing a soft voice. The setting is "Noise filter" again (browser filter for steady noise; it does not remove a TV). A far or soft voice is still caught afterwards by the confidence check (JF), which asks the person to say it again.
- Open (needs the server log of a test): speaking while a translation plays (standard and Live voice), and a far voice that is half-right.

## JJ - 29 Dec 2026
- Call screen: nothing in the middle any more. Mic and a new Languages button (I speak / They hear / swap) live in the bottom bar. Network button removed for one device (top signal pill shows it).
- Two-device top (invite card + names row) compressed into a few lines.
- New violet-pink palette; lively colourful hero bubbles restored; phone bar fits 320-390 px.

## JK - 29 Dec 2026
- Engines are named plainly: "Cascading" (speech to text, translate, text to speech) and "Speech to speech" (one model, voice in, voice out), in every language of the page.

## JM - 29 Dec 2026 (unslop pass, method from github.com/heydamir/unslop, CC BY 4.0)
- Direction: warm, quick, plainspoken. Quiet graphite surfaces, ONE accent (sky blue #5aa9ff with dark text), solid headline and Start button, no gradients or glows.
- The colourful hero bubbles stay as the one bright moment; transcript keeps a colour bar per language.
- Radii by size, call-bar labels 11px (hidden except mic and Stop at 360px and below), no coloured halos.

## JO - 29 Dec 2026 (call screen is a chat thread, design "A" from the 21st canvas)
- Call screen only: light lavender, white bubbles for one side and peach for the other, translation large with the original small under it, newest at the bottom, a dashed "Hearing you" bubble while you talk. The home screen, Settings, History and the pop-ups are unchanged.
- Header: the two languages and one word for what is happening (two devices: the other person's name). The three Listening / Processing / Speaking steps are kept for screen readers only.
- Bottom bar: Languages, mic, End (two devices: Leave). Moved into the Languages sheet: Any language, the pause wait (was Speed), the live model, the screen language, and Settings (one device). Two devices: Invite and More are icons in the header (Copy is inside More). Nothing was removed.
- One new word, "End", in en/hi/te (Hindi and Telugu need a native check). One test updated (the Any language switch is now in the Languages sheet).
- Checked with the page's demo mode in a real browser at 390, 320 and 1280 px. Not tested: a real call (no microphone or keys here).

## JP - 29 Dec 2026 (start page and windows match the call screen)
- The whole page now uses the light lavender look: start page, first language question, Voice & mode, Voice list, Settings, name / invite / leave windows, History and developer details. Plum for what you press, peach for the second voice. Layout, wording and behaviour are unchanged.
- Checked with screenshots and an automatic text-contrast check in a real browser (demo mode, sample voice list). Not tested: a real call, the voice-recording (own voice) card, and error windows that need a live server.

## JT - 29 Dec 2026 (light, dark or same as phone)
- The Astryx updates JR and JS were undone on this branch (they remain in git history, commits 9b65418 and 0c306c6); the lavender look (JP) is kept.
- An Appearance choice: Light, Dark, Same as phone. On the start page it is the sun / moon button; during a call it is in the Languages sheet. Light is the default and the choice is remembered on the device. Colours only.
- The two greeting bubbles on the wide start page are both flat now (only one had a shadow).
- The new words in Hindi and Telugu need a native check.

## JU - 29 Dec 2026 (first screen like other apps)
- The first screen no longer shows the question in three languages over a long list. The page is in the device's language (English if not translated), the language you speak is already picked from it, one tap on Continue, "More languages" opens the full searchable list, and a globe changes the words on the page. On desktop it is a small card in the middle.
- "More languages" and the question are new keys in en/hi/te (Hindi and Telugu need a native check). The page is still translated only into en/hi/te.

## JV - 29 Dec 2026 (main screens in all 45 languages)
- The page follows the device's language for any of the 45 languages. About 90 words and sentences (first screen, start page, call screen, common messages) are translated for the 42 that had none (`frontend/src/locales/`). English, Hindi and Telugu stay complete; the rest (detailed errors, History, developer details) shows in English.
- Urdu is shown right to left. Norwegian (nb/nn), Tagalog (fil) and Indonesian browser codes are recognised.
- The translations are machine drafted and NOT checked by native speakers.
- New test: every language has every key with the same {blanks}.

## JW - 29 Dec 2026 (error and connection messages in all 45 languages)
- Batch 1 of the remaining text: 44 error, warning and connection messages translated for the 42 languages (`locales/trouble_*.js`). Machine drafted, NOT checked by native speakers.
- Still English outside en/hi/te: about 250 texts (voice picker, own-voice card, History, engine notes, developer details).
- The locales test now covers these messages too.

## JX - 29 Dec 2026 (call notes in all 45 languages)
- Batch 2: 56 texts (engine notes, delay line, timer, waiting and call-ended messages, sharing) in the 42 languages (`locales/notes_*.js`). Machine drafted, NOT checked by native speakers.
- Still English outside en/hi/te: about 190 texts (voice picker, own-voice card, History, developer panel).

## JY - 29 Dec 2026 (voice screens in all 45 languages)
- Batch 3: 75 texts (voice list and own-voice card, including the consent and privacy lines) in the 42 languages (`locales/voices_*.js`). Machine drafted, NOT checked by native speakers; the consent and privacy wording in particular needs a check.
- Still English outside en/hi/te: History, developer panel and a few settings.

## JZ - 29 Dec 2026 (History in all 45 languages)
- Batch 4: 36 texts (History list, conversation and timing tabs) in the 42 languages (`locales/history_*.js`). Machine drafted, NOT checked by native speakers.
- Still English outside en/hi/te: call status and waiting messages, invite message, some settings and tips, developer panel.

## KA - 29 Dec 2026 (call screen in all 45 languages)
- Batch 5: status words, waiting/reconnecting/problem messages, privacy lines, invite message, tips and signal labels in the 42 languages (`locales/call_*.js`). Machine drafted, NOT checked by native speakers; the privacy lines in particular need a check.
- Texts no screen appears to use were left in English.

## KB - 29 Dec 2026 (polish from a design audit)
- Mic button is now in the true middle of the call bar.
- "Listening" shows once (under the mic), not also in the header.
- Start page: Continue no longer opens with a black focus ring (keyboard focus still shows one on Tab).
- Signal bars: the unfilled bars are visible on the light page. Language codes lost their stretched spacing.
- Removed the heavy shadows on the desktop start card and history tab. Look only; call behaviour unchanged.

## KC - 29 Dec 2026 (design review fixes)
- Connecting notice is small text above Start instead of a dark bar with a red button.
- Newest translation is larger than older ones. One type scale and one font on the start and call screens; 16px side margins and gaps.
- "One device" tab is quieter than Start; swap and picker icons are grey; the repeated "English -> Hindi" chips are gone.
- "Voice & mode" moved into the gear (Settings) window; the version number shows only there.

## KD - 29 Dec 2026 (modes back on the start page)
- Cascading and Speech to speech (with the live model list) are on the start page again. Voice and "Wait after I pause" stay in the gear.

## KE - 29 Dec 2026 (Voice on the start page)
- One Voice button under the two modes. The gear keeps "Wait after I pause".

## KF - 29 Dec 2026 (owner report: dark dropdowns white, desktop start page)
- Dark mode: dropdown lists showed near-white text on white. They now use the theme's card and text colours.
- Desktop start page: no stray top strip, headline lines up with the right column, greeting bubbles sit in one card, Voice row laid out like the other rows.
