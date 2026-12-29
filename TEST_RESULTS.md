# Test results (28 Dec 2026, update IS)

## Performed
- axe-core WCAG A/AA scan, home screen, tablet/mobile/small/tiny x One/Two devices: 0 violations (after fixes). Earlier laptop/desktop: 0 violations.
- Horizontal overflow: none at 768/390/320; 280 px Two devices overflows 10 px (B7, open).
- Real browser call attempt (fake microphone, local server without API keys, double click on Start): connection opens, translator cannot start; BEFORE fix stuck on "Connected" (B1); AFTER fix error shown at ~25 s. Console showed only the expected connect failure.
- HTTP: `/health` ok with security headers; `/start` bad JSON -> 400; CORS: live server refuses an unknown origin; local server now local-only by default.
- Full pytest suite and `vite build`: see the end of this file.

## NOT performed (no way to do it here; nothing is claimed)
- Real two-person calls, real speech in EN/TE/HI, interruptions, simultaneous speech, quiet/loud speech, noise/TV, hallucination-from-silence on live audio: need API keys and real audio paths. These are covered only by unit tests on the logic.
- Real echo-cancellation benefit with physical speakers (synthetic simulation only).
- Latency/quality measurements (no invented numbers).
- Real phones/Safari/Firefox.
- Hindi/Telugu wording (needs a native speaker).

## Suggested manual test (10 minutes, two phones)
1. Two devices, EN <-> HI, speak 5 sentences each way; note anything dropped/wrong.
2. Speak softly; speak while the other's translation plays (with and without headphones).
3. Kill Wi-Fi 10 s and restore; refresh mid-call; wrong room code.

## Automated suite (update IS)
716 passed, 0 failed (pytest, 2m30s); `npx vite build` OK.
