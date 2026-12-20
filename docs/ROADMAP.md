# What I would do with more time

These are choices I made on purpose to ship a working version on free services, and what I would change next.

## Speed
- **Paid server.** The free Render server has a small share of one processor and sleeps when idle. It is the main reason
  the voice sometimes breaks up and the delay is 1 to 2.5 s rather than about 1 s. A dedicated server (or Pipecat Cloud)
  comes first.
- **Shorter pause for English.** The 0.7 s wait after speech is tuned for Hindi and Telugu speakers who pause mid-sentence.
  English could use about 0.4 s. I kept one value so a pause never cuts a sentence in two.
- **Stream the translation into the voice sooner.** Today the first sentence is translated, then spoken. Starting the
  voice on the first clause would save a few hundred milliseconds.

## Reliability
- **Backup translation model.** The free translation model allows about 100 sentences a day. The switch is one setting
  (`GROQ_MODEL`), but an automatic fallback to a second model when the first refuses is not built, because I could not
  test the failure path honestly.
- **Automatic reconnect** after a dropped connection (now the person presses Start again).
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
