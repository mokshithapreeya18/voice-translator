# Backend needs from the frontend round (engines and saved reports)

Nothing is required. The page works with the server as it is.

Optional, only if the backend wants it:
- Send `pipeline.engine` as exactly `"direct"` or `"standard"` (already the case). Anything else is shown as Standard.
- If the backend ever flags a translation written in the wrong script, send it as a field on the sentence log entry and the report can print it; the page has no such field today.
