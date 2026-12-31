"""What a person sees when they open the backend address in a browser, and a health check for monitors.

Pipecat's runner puts its own generic test page ("Pipecat UI") at `/` and `/client`. A visitor who opens the server
address would see that page instead of this app. This middleware answers those addresses first.
"""
import html
import json
import os

FRONTEND_URL = os.getenv("FRONTEND_URL", "https://voice-translator-tau.vercel.app")


def landing_page(frontend_url: str = FRONTEND_URL) -> bytes:
    link = html.escape(frontend_url, quote=True)
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>Live Voice Translator server</title></head>"
        "<body style='font-family:system-ui,sans-serif;max-width:32rem;margin:3rem auto;padding:0 1rem;line-height:1.5'>"
        "<h1>Live Voice Translator server</h1>"
        "<p>This is the server behind the app. It is running.</p>"
        f"<p><a href='{link}'>Open the app</a></p>"
        "</body></html>"
    ).encode()


# Sent with the pages this file answers: no guessing of file types, no referrer, no framing, and the short page may use only its own style.
SAFE_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
    (b"content-security-policy", b"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"),
]

HIDDEN = {"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}


class Landing:
    """ASGI middleware. `/` and `/client...` show a short page that links to the app. `/health` answers `{"status":"ok"}` plus any details given (the relay status).
    `/room/<code>` says whether a conversation code is open, waiting for a second person, or full (so the invite page
    can tell a visitor before they join). GET and HEAD both work, so an uptime monitor that sends HEAD sees a healthy
    server, not "405 Method Not Allowed"."""

    def __init__(self, app, frontend_url: str = FRONTEND_URL, room_info=None, health_details=None):
        self.app = app
        self.page = landing_page(frontend_url)
        self.room_info = room_info  # callable(code) -> dict, or None
        self.health_details = health_details  # callable() -> dict added to /health (the owner sees at a glance if the relay is missing), or None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD"):
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/") or "/"
        if path in HIDDEN:  # the framework's own API pages: nobody needs them on the public address
            await send({"type": "http.response.start", "status": 404, "headers": [(b"content-type", b"application/json")]})
            return await send({"type": "http.response.body", "body": b'{"detail":"Not Found"}'})
        if path == "/health":
            body, kind = json.dumps({"status": "ok", **(self.health_details() if self.health_details else {})}).encode(), b"application/json"
        elif path == "/" or path == "/client" or path.startswith("/client/"):
            body, kind = self.page, b"text/html; charset=utf-8"
        elif path.startswith("/room/") and self.room_info is not None and path.count("/") == 2:
            body, kind = json.dumps(self.room_info(path.split("/")[2])).encode(), b"application/json"
        else:
            return await self.app(scope, receive, send)
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", kind), (b"cache-control", b"no-store"), *SAFE_HEADERS]})
        await send({"type": "http.response.body", "body": b"" if scope["method"] == "HEAD" else body})
