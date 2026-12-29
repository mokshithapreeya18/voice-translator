# Test plan and results (update HC)

Tested offline in a sandbox: the real page in a headless browser, and the real server answering HTTP on a laptop-style local run. Real speech, real voice services and a real second phone were NOT reachable from there, so those rows are marked "needs a live run" and have no result.

## Page (headless Chrome, 320 to 1920 px, English / Hindi / Telugu)
| Case | Result |
|---|---|
| No sideways scroll at 320, 360, 390, 768, 1024, 1280, 1920 px | pass after fix (the "Wait after I pause" row overflowed at 320 px, and in Hindi and Telugu at 390 px) |
| 28 demo states (muted, processing, speaking, weak signal, offline, mic lost, room, ...) show no raw text keys and no errors | pass |
| Tap targets at least 40 px (selects, signal and headphone chips, history handle) | pass after fix (were 30 to 38 px) |
| Screen reader names (close buttons, signal, headphones, room language) | pass after fix |
| Keyboard focus visible, Escape closes menus and history | pass |
| Server unreachable: clear message in about 15 s, Start usable again | pass |
| Microphone loader (daily.co) blocked or hanging | fixed: 20 s limit, and a Cancel button while connecting |
| Invite link opens two-device mode with the code | pass |
| Share sheet: Copy code, Copy link, Share invite | pass |
| History: Conversation and Timings tabs, copy, CSV | pass |

## Server (HTTP, local)
| Case | Result |
|---|---|
| /health, /voices, /voice-preview with bad or missing parameters | pass (400 bad_request, never 500) |
| /start with invalid JSON, plain text, 2 MB body | pass (400 / 413) |
| /start with unknown languages or bad room code | pass (falls back safely) |
| /room/<code> with script text or very long code | pass (state invalid, nothing echoed back) |
| /docs and /openapi.json hidden | pass |
| Path traversal | pass (404) |
| Voice clone without a key | pass (503 no_key) |
| Per-address start limit | finding: the old limit of 20 per hour is easy to hit (every reconnect and every "Other languages too" switch starts a call; phones on one Wi-Fi share one address). Raised to 60. |
| CORS: any website origin is allowed to call /start | known and by design (the page is on a changing Vercel address); calls are limited by the per-address limit and MAX_SESSIONS |

## Live run from the sandbox (28 Dec 2026)
| Case | Result |
|---|---|
| Live server /health, /room, /voices, /docs hidden | pass |
| Deepgram India and US check (listening and speaking all languages) | pass: both "WORKS" |
| Live page loads and the Daily microphone part loads | pass |
| Live call (WebRTC audio) | not possible here: the sandbox only has a web proxy, so the audio connection times out. Not a bug in the app |
| 35 Piper voices download | pass (34 usable) |
| Piper voices make clean audio, 0.1 to 0.6 s per sentence | pass |
| Japanese Piper voice | bug found: needs pyopenjtalk, which the server lacks. Removed, Japanese uses Edge TTS |
| Do the Piper voices sound human | needs a person to listen (samples sent for hi, te, en, es) |

## Needs a live run (not tested)
Speaking in each language, interruptions, real delay numbers, two real phones, Piper voices downloading and sounding human, wrong-language labels in Live voice history. Use the 6 assignment scenarios on the live URL and put the measured numbers in PERFORMANCE.md.
