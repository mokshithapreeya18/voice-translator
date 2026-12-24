# Knowing when the app is down (free)

The backend answers `GET /health` with `{"status":"ok"}` (see `landing.py`). An outside checker that calls it every few minutes and emails you is the only way to learn about an outage while you are away. Nothing inside the server can tell you when the whole server is down.

**Free option (not tested from the build machine: check the signup screens yourself):** UptimeRobot's free plan, an "HTTP(s)" monitor on `https://voice-interpreter.duckdns.org/health`, 5-minute interval, alert to your email. If any screen asks for payment, stop: the free plan does not need it.

Optional: also tick "keyword" and set it to `ok` so a wrong page that answers 200 is still reported.

**After a server restart:** the app returns by itself only if you ran `scripts/oracle_autostart.sh` once. `scripts/oracle_update.sh` now prints a NOTE when that is not set up.
