# Security and privacy review (update DS, 24 Dec 2026)

What was checked, what was fixed, what is left. Nothing here is a penetration test by an outside party: it is a careful review of this project's own code and set-up, plus automated scans (listed at the end).

## What a visitor's data does and where it goes

| Data | Where it goes | Stored? |
|---|---|---|
| Voice | The server, then the speech service: Sarvam or Deepgram (Standard), Google (Live voice). Never anywhere else. | Not by this app. The vendors' own rules apply; on Google's free tier Google may use audio to improve its products, and the page says so before Live voice is used. |
| Words and translations | Translation service (Sarvam, with Groq as backup) and the voice service | Not stored. Spoken text is kept out of the server log (`LOG_TRANSCRIPTS=0`). A room keeps the last 40 lines in memory for a person who reconnects, for 3 minutes after it empties. |
| Display name (two devices) | The other person | Kept in the visitor's own browser only. Limited to 24 characters, no angle brackets. |
| Room code | In the invite link | Random, 6 characters from 32 symbols (`crypto.getRandomValues`). |
| Page loads | Vercel (the page), Google Fonts (the letters), Daily's CDN (the microphone library, see below) | Those companies see the visitor's address as for any website. |

## Controls in place

| Risk | Control |
|---|---|
| Keys leaking | Keys live only in `~/translator.env` on the server (mode 600) and a local `.env`; both are git-ignored. The page holds no key. The packaging scan finds 0 key-shaped strings. **New:** every log line is cleaned before it is written: the real values of anything named KEY, TOKEN, SECRET, PASSWORD or CREDENTIAL, and anything shaped like a key, become `xxx` (`redact.py`, tested). |
| Using up the free allowances | At most 3 calls at once; 20 new calls an hour and 60 room checks a minute per address; oversized requests refused (413); an unused connection is closed after 60 s; a silent call ends after 5 minutes; a call ends after 4 hours at most. |
| **Faking the address to dodge those limits (fixed)** | The limits read the caller's address. The old code believed a `CF-Connecting-IP` header from anyone, but behind Caddy nobody sets it for us, so a caller could send a new made-up value every time and never hit the limit. It is now believed only when `TRUST_CLOUDFLARE_IP=1` (the old Cloudflare tunnel set-up). Tested. |
| Other websites using the server from a visitor's browser | Set `PIPECAT_ALLOWED_ORIGINS=https://voice-translator-tau.vercel.app` on the server (browser-side only; someone calling the server directly is held back by the limits above). |
| **Starting calls without being counted (fixed)** | The hourly limit was checked on `/start` only. Calling `/api/offer` directly also starts a call, and was not counted: a caller could keep all 3 slots busy for ever. It now counts as a start. Found by probing the running server. |
| **Broken start requests (fixed)** | Broken text sent to `/start` still started a call that nobody could use, and a JSON list made the server answer 500. The page always sends a JSON object (or nothing), so anything else is refused with 400 before it reaches the server. |
| **Unused websocket doors (fixed)** | The Pipecat runner also leaves `/ws` and `/ws-client` open (for phone systems). Nobody here uses them; one crashed with a stack trace per connection and the other waited with no time limit. They are now shut (403). |
| Guessing room codes | About a billion codes, 60 checks a minute per address, codes die when the room empties, a join needs a started call (20 an hour). |
| Bad input | Languages are checked against a fixed list; room codes are cleaned to letters and digits; names stripped of control characters and angle brackets; resend text capped at 1500 characters; start requests capped at 64 KB, offers at 256 KB. |
| Browser attacks (clickjacking, type confusion, referrer leaks, plugins) | **New** `frontend/vercel.json`: `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` (the room code is in the link), `Permissions-Policy` (microphone only for this site; camera, location, payment, USB off), HSTS, `Cross-Origin-Opener-Policy`, and a Content-Security-Policy that forbids plug-ins, framing, forms and foreign `<base>`. The page never inserts raw HTML (React escapes everything; there is no `dangerouslySetInnerHTML`, `eval` or `innerHTML`). |
| The server's own short pages | **New** safe headers on `/`, `/health` and the busy/limit answers. The framework's API documentation pages (`/docs`, `/redoc`, `/openapi.json`) answer 404. |
| Container | Runs as a normal user, not root. **New:** started with all Linux capabilities dropped, `no-new-privileges` and a process ceiling; a built-in health check. |
| Page crash | **New:** a plain reload screen instead of a blank page. |
| Known-vulnerable libraries | `npm audit`: 0 vulnerabilities. `pip-audit`: one finding, in Pillow (ImageMath on a crafted TIFF), pulled in by Pipecat. This app never opens images or uses ImageMath, so it cannot be reached; there is no fixed version yet. Re-check before any future release. |

## Honest limits (not fixed, and why)

1. **The microphone library comes from Daily's servers.** Pipecat's browser client uses Daily's code to open the microphone, and loads it when a call starts (`c.daily.co`). That is a third-party script, so a Content-Security-Policy that blocks foreign scripts would break calls and was deliberately **not** added. Daily's error reporting (Sentry) can also receive reports from a visitor's browser. Replacing it means writing our own microphone handling; that is possible, but it changes the one part that must not break in a demo, and it cannot be tested on real phones from here. A clear message now appears if a network or blocker stops that download (before, it wrongly said the server could not be reached).
2. **Google Fonts** sends the visitor's address to Google. Fonts could be hosted on our own page; that was not possible from the build machine.
3. **One person can hold the 3 free call slots for a while** (each lasts up to the silence limit if it stays connected). Per-address concurrent limits would need the server to know each caller's address at call start; not built.
4. **The room code is the only secret of a room.** Share the link privately.
5. **No login.** The app is a public demo; anyone may start a call within the limits above.
6. **Port 7860 must stay closed to the internet.** Only Caddy (ports 80 and 443) should be reachable. Check from your own computer: `curl.exe -m 8 http://129.203.30.215:7860/health` should time out or be refused.
7. Hindi and Telugu texts need a native-speaker check.

## Automated checks run

`bandit` (Python security scan): no issues except one reviewed and marked (a fixed https address). `pyflakes`: unused imports removed. `eslint`: 0 errors. `axe-core` (accessibility), run on every main screen at phone width: 0 failures after the fixes below. `npm audit` and `pip-audit` as above.

## Accessibility fixes in the same update

Low-contrast text made readable (the Stop button and the other person's name were 3.8:1 and 2.8:1, now at least 4.8:1); the page heading stays for screen readers during a call; the conversation can be scrolled with the keyboard; region labels (Languages, Conversation, Transcript, How you use it) are now translated, they were English only; tap areas of the small close buttons, "Got it" and the signal button are now about 44 px.
