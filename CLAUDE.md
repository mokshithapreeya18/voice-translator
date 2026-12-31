# Live Voice Translator

## Run and test
- Backend: `python serve.py` (port 7860). Page: `python -m http.server 5173 --directory frontend\dist` (serves the BUILT page: after UI edits run `npx vite build` in `frontend/`).
- Tests (Windows): `PYTHONUTF8=1 python -m pytest -q tests -p no:cacheprovider`. Show failures only. `test_us_zone` and "paging file too small" errors are memory glitches: re-run alone.

## Map
- `bot.py` pipeline, prompts, timing; `conversation.py` seats, gates, narrator, dispatcher; `direct.py` speech-to-speech; `evidence.py` voice proof (noise); `langid.py` language from whole sentence; `speculate.py` early translation (off); `languages.py`, `voices.py`; UI in `frontend/src`.

## Rules
- Never hide, merge or remove a feature in UI work. Keep layout; offer 3-4 options. Design A is the fallback (tag `design-a-current`).
- The pause shown on the page must equal the real wait. Do not add hidden waits.
- Simple words in replies; the user works in the browser, not a terminal.
- Every behaviour change gets a test.

## Never
- Never read or print `.env`; never ask for keys in chat.
- Never push, publish or install without asking. Only stop processes you started (:5173 and :7860 are the user's).
- Every change to a project file must also be copied, same path and name, into `C:\Users\SRbab\Downloads\UPLOAD-TO-GITHUB-NEW` in the same turn, without being asked (add new files to its READ-ME-FIRST.txt list). Never copy `frontend/dist`.
