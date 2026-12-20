"""What a person sees when they open the backend address in a browser, and a health check for monitors.

Pipecat's runner puts its own generic test page ("Pipecat UI") at `/` and `/client`. A visitor who opens the server
address would see that page instead of this app. This middleware answers those addresses first.
"""
import html
import os

FRONTEND_URL = os.getenv("FRONTEND_URL", "https://voice-translator-tau.vercel.app")


def landing_page(frontend_url: str = FRONTEND_URL) -> bytes:
    link = html.escape(frontend_url, quote=True)
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>Voice Interpreter server</title></head>"
        "<body style='font-family:system-ui,sans-serif;max-width:32rem;margin:3rem auto;padding:0 1rem;line-height:1.5'>"
        "<h1>Voice Interpreter server</h1>"
        "<p>This is the server behind the app. It is running.</p>"
        f"<p><a href='{link}'>Open the app</a></p>"
        "</body></html>"
    ).encode()


class Landing:
    """ASGI middleware. `/` and `/client...` show a short page that links to the app. `/health` answers `{"status":"ok"}`.
    GET and HEAD both work, so an uptime monitor that sends HEAD sees a healthy server, not "405 Method Not Allowed"."""

    def __init__(self, app, frontend_url: str = FRONTEND_URL):
        self.app = app
        self.page = landing_page(frontend_url)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD"):
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/") or "/"
        if path == "/health":
            body, kind = b'{"status":"ok"}', b"application/json"
        elif path == "/" or path == "/client" or path.startswith("/client/"):
            body, kind = self.page, b"text/html; charset=utf-8"
        else:
            return await self.app(scope, receive, send)
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", kind), (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": b"" if scope["method"] == "HEAD" else body})
