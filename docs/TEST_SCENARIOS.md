# Test scenarios from the assignment

One page for a reviewer. For each of the six scenarios: how to try it on the live URL, what should happen, what is covered by
automated tests in this repository, and what has only been checked by hand. The **Live result** column is filled only from real
calls; "Not re-checked live" means it has not been repeated by hand yet, not that it failed.

Noise, soft voices, several voices, headphones, pauses and network drops are in `docs/TEST_MATRIX.md`.

Run all automated tests: `pip install -r requirements.txt -r requirements-dev.txt` then `python -m pytest -q`
(they use stand-in services, so they need no keys and do not call any speech or translation service).

| # | Scenario | Try it on the live URL | Should happen | Automated coverage | Live result |
|---|---|---|---|---|---|
| 1 | Hindi to English | Two devices (or one device, two cards). Speak Hindi on the Hindi side. | The other side hears English; the page shows the Hindi words and the English words | `tests/test_conversation.py` direction tests (`test_auto_direction_follows_the_language_that_was_spoken`), `tests/test_bot.py` translation prompt tests | Passed live, 1 Jan 2027: 5 of 5 sentences, Cascading |
| 2 | English to Hindi | Speak English on the English side. | The other side hears Hindi | same tests, other direction | Passed live, 1 Jan 2027: 5 of 5 sentences, Cascading and Speech-to-speech |
| 3 | Switch direction without restarting | While connected, change your language (button "I speak"), or tap the other card on one device. Then speak. | No restart. The next sentence goes the new way. A sentence in the middle is sent as it was, and the app says "say it again" if part of it was lost. Telugu to English/Hindi in a two-device call switches the speech recogniser without reconnecting | `tests/test_bot.py`: `test_should_retranslate_only_when_the_direction_really_changes`, `test_repeated_settings_do_not_count_as_a_language_change`, `test_a_manual_switch_sends_the_microphone_audio_to_the_other_recogniser_and_the_settings_follow_it`; 27 cases in `docs/LANGUAGE_CHANGE.md` | Controls checked live with no errors; not spoken after a live switch yet |
| 4 | Longer sentences with numbers and proper nouns | Say: "My flight AI 302 leaves Hyderabad at 6:45 in the morning and costs 12,500 rupees." (and a Hindi or Telugu one) | Numbers and names are kept, not translated word for word | `tests/test_bot.py`: `test_the_instructions_forbid_swapping_words`, `test_clean_terms_keeps_names_in_any_script_and_drops_anything_that_could_act_as_an_instruction`; `scripts/compare_translation.py` compares models on the app's own sentences | Passed live in Cascading (6:45, Hyderabad, 7 o'clock, 2 people); Speech-to-speech misheard one word once |
| 5 | Interruption while translated audio is playing | Speak while the other side's voice is playing. | By design a translation is never cut off (see `docs/ARCHITECTURE.md`, "Interruptions (barge-in): a deliberate choice"). Your out-of-turn speech is not translated; the page says "Please wait" and you say it again | `tests/test_floor.py`: `test_a_translation_in_flight_or_playing_is_never_interrupted`, `test_by_default_nothing_said_out_of_turn_is_kept_and_the_person_is_told_once` | By design not cut off; no live check needed |
| 6 | Microphone permission and network failures | Block the microphone in the browser; turn Wi-Fi off during a call and back on. | Plain message with the next step; the chat stays; the page reconnects by itself and says what was lost | `scripts/e2e_reconnect.py` (real browser, kills and restarts the server, checks the reconnect screens); the cases in `docs/INTERRUPTIONS.md`; message text in `frontend/src/strings.js` (English, Hindi, Telugu) | Not re-checked live yet (automated tests only) |

## Known limits a reviewer should know

- **Barge-in is off on purpose.** The assignment says "ideally". An interpreter that stops mid-translation loses the meaning; the reasoning and the way to turn it on are in `docs/ARCHITECTURE.md`.
- **Hindi and Telugu screen texts were written with AI help.** The owner reports that native Hindi and Telugu speakers tested them and they worked fine; no written record of that check is kept here.
- **Free services have limits** (speech, translation and voice credit). When one fails the app switches to a backup or says so; see `docs/ARCHITECTURE.md`.
- **The server is on a free-trial cloud account.** If it does not answer, see `docs/ORACLE.md`.
