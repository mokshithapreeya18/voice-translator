# What I would do with more time

These are choices I made on purpose to ship a working version on free services, and what I would change next.

## Speed
- **Paid server.** The free Render server has a small share of one processor and sleeps when idle. It is the main reason
  the voice sometimes breaks up and the delay is 1 to 2.5 s rather than about 1 s. A dedicated server (or Pipecat Cloud)
  comes first.
- **Smaller waits without more cut sentences.** The fixed waits in `docs/PAUSE_RESEARCH.md` could be replaced for English and Hindi by Pipecat's Smart Turn v3.2 (a small audio model that decides if a turn is over; Telugu is not on its list). Deferred: it cannot be validated from here on real Hindi or Telugu audio.
- **Stream the translation into the voice sooner.** Today the first sentence is translated, then spoken. Starting the
  voice on the first clause would save a few hundred milliseconds.

## Reliability
- **Measure one-device mode.** It uses Whisper on Groq with the tapped language fixed. It is tested with simulated audio and text only, not on the live server: delay and Hindi/Telugu accuracy are unknown. If it is too slow, a streaming recogniser per direction (Soniox is wired in; Gladia and Sarvam are options) is the next step.
- **Check the two newest safety nets on a real run.** The backup translation model, the automatic reconnect and the per-address limit are tested with fake frames and requests only. Nobody has yet watched them work against a real rate limit or a real dropped network.
- **Alerts** when the speech or translation service reaches its free limit, instead of finding out from a user.

## Quality
- **A larger test set** of sentences (numbers, names, slang, mixed Hindi and English) checked by fluent speakers, run
  automatically after every change.
- **Mixed-language speech (Hinglish).** Speech recognition listens to one language at a time, so a sentence that mixes
  two languages is recognised poorly. Needs a recogniser that handles several languages at once.
- **Voice choice per language**, tested with listeners.

## Product
- Two devices in the same room (no echo cancellation yet), a spoken "your turn" cue, saving or exporting the transcript,
  and more languages.
- Accounts or a passcode for rooms (now: a random six-character code that only works while the room is open).

- Speech-to-speech with headphones: keep the microphone open while the translation plays, for true simultaneous interpreting (needs a safe way to stop two connections hearing each other's voice).
- Speech-to-speech: a preset voice per language instead of copying the speaker's voice.

## Hold the voice, not the translation (idea, needs approval: costs one extra translation per cut)

Send the text to translation at the short wait, but do not let the voice start until the long wait is over; if the person speaks again, drop that translation and translate the joined text. The translation time then overlaps the waiting time, so a longer protection against cuts costs less delay. Extra cost: one wasted translation (and its voice if it is made early) each time a cut happens. Not built; it changes the central path and needs a measurement on real calls first.
