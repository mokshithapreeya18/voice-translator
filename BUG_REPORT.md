# Bug report (QA pass, update IS)

| ID | Sev | Found by | Bug | Status |
|---|---|---|---|---|
| B1 | P1 | `qa/flow_start.py` (real browser, fake mic, keyless local server) | When the server accepts the connection but the translator cannot start (missing key / crash), the page stayed on "Connected / Muted" for ever, no error, nothing to tell the person. | Fixed (25 s watchdog, message "The server did not answer...") |
| B2 | P2 | curl | With `PIPECAT_ALLOWED_ORIGINS` unset the server reflected ANY website origin with credentials allowed. (The live server has it set: verified an evil origin gets no allow header.) | Fixed: local-only default in `serve.py` |
| B3 | P2 | `qa/ui_audit.py` | Phones (320 and 390 px): header ran past the right edge (sideways scroll, clipped "Screen EN"). | Fixed; 280 px home screen in One device fits |
| B4 | P2 | `qa/ui_audit.py` | Phones: the fixed round developer tab covered the "Wait after I pause" menu and cards. | Fixed: hidden under 700 px (inspector is still in Technical details) |
| B5 | P3 | axe / size scan | Checkboxes 22x22 px (< 24 px). | Fixed: 24x24 minimum |
| B6 | P3 | curl | `POST /api/offer` with garbage SDP returns HTTP 200 with a bogus answer; unknown and open room codes look the same; `/status` lacks the security headers `/health` has. | Open (observations; behaviour of the Pipecat runner; not changed to avoid breaking the connection flow) |
| B7 | P3 | `qa/ui_audit.py` | 280 px wide Two devices: three language labels overflow by ~10 px. | Open (below the smallest common phone width of 320 px) |
