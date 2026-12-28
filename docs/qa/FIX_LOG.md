# Fix log (update IS)
- B1: `frontend/src/App.jsx` `readyWatch`/`readyGaveUp`: 25 s after the connection opens, if the translator is not ready, show "The server did not answer. Wait a minute, then reload." and disconnect. Cleared on ready/disconnect. Retested in a real browser: message appears at ~25 s.
- B2: `serve.py` `os.environ.setdefault("PIPECAT_ALLOWED_ORIGINS", <localhost pages>)`. A deployed server's own value still wins.
- B3/B4/B5: `frontend/src/styles.css` (end of file). Re-ran `qa/ui_audit.py`: no horizontal scroll at 768, 390, 320 (and 280 in One device); axe: 0 violations.
- Regression tests: `tests/test_qa_regressions.py` (3 tests; source-level checks of the three fixes) plus the existing suite.
- update IT: Headphones/Noise filter moved from the call screen into Settings as switches (one-device). 716 passed.
- update IU: headphones auto-detected from device names (default device, conservative); manual choice wins; Auto reset. Simulated device lists in qa/headphones_detect.py (6 cases as designed). Real devices not tested.
