# QA test plan (28 Dec 2026, update IS)

Scope: the web page (`frontend/`), the Pipecat server (`bot.py`, `serve.py`, `conversation.py`, `aec.py`, ...), the HTTP surface, the mobile layout, security basics.

## What can and cannot be tested in the build sandbox
| Area | Possible here | Not possible here (needs her server / real devices) |
|---|---|---|
| Page layout, 5 sizes, 2 modes | Yes: Playwright + axe-core (`qa/ui_audit.py`) | Real phones, real browsers other than Chromium |
| Call start with a fake microphone | Yes: Chromium fake mic, local server (`qa/flow_start.py`) | Real speech: no Groq/Deepgram/Sarvam/Gemini keys and no outbound audio |
| HTTP endpoints, CORS, headers, bad input | Yes: curl against the local server | Live server internals |
| Unit/logic (floor, STT judging, AEC, alerts) | Yes: 700+ pytest tests | |
| Two real people, two devices, real voices, echo from real speakers | **No** | Must be done by a person |
| Translation quality, latency | **No** (would be invented) | Needs real keys and a real call; PERFORMANCE.md stays empty of numbers until measured |

## Test areas and status
See TEST_RESULTS.md for outcomes. Areas: 1 home screen (both modes, all sizes); 2 start/stop incl. double click; 3 failure paths (server up but translator cannot start; backend down; mic denied); 4 room codes (garbage, very long); 5 CORS/headers/rate limits; 6 secrets in the built bundle; 7 accessibility (axe, target sizes); 8 regression pytest.
