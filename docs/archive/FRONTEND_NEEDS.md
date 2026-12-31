# Backend fields for the Developer panel (update FG)
In `pipeline_info`, `waits` now also has:
- `vad_stop` (seconds, Standard 0.1 / Live voice 0.2 unless VAD_STOP_SECS)
- `continue_context` (bool; false = each piece is its own sentence)
- `by_speed`: `{fast|normal|slow: {turn_timer, after_stop, finished, incomplete}}` seconds, so the panel can show the row for the chosen speed.
Existing keys unchanged: pause, after_stop, finished, extra_other_languages, incomplete (base values at Normal).
No new RTVI messages. The speed setting still arrives as `patience` 0/1/2/3.
