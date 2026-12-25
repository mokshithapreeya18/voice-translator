# Frontend needs (Update FH)
- `translation` and `original` messages may carry `script_mismatch: true` (only when the letters do not match the language). The Developer report can count them per call (suggest: a line "Language checks: N mismatches"); no new alert is required.
- `original.lang` can now differ from the chosen card language when the letters are clearly another language: show the flag/font of `lang`.
- Standard `translation.lang` is now always the language that sentence was asked for.
