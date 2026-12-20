"""Turn people away politely when the free server is full.

Without this, the 4th visitor's browser waits forever for a bot that never starts. With it, the
server answers at once with "503 server_busy", and the page says so.
"""
import json

BUSY_BODY = json.dumps({"detail": "server_busy"}).encode()


class SessionGate:
    """ASGI middleware: refuse new calls (POST /start and a first POST /api/offer) while `busy()` is true.

    A follow-up offer for a call that is already running carries a `pc_id`; it always passes.
    """

    def __init__(self, app, busy):
        self.app = app
        self.busy = busy

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/")
        if path.endswith("/start"):
            refuse = self.busy()
        elif path.endswith("/api/offer"):
            if not self.busy():
                return await self.app(scope, receive, send)
            chunks, more = [], True
            while more:  # read the body so we can look at it, then hand it on unchanged
                message = await receive()
                chunks.append(message.get("body", b""))
                more = message.get("more_body", False)
            body = b"".join(chunks)
            try:
                renegotiation = bool(json.loads(body or b"{}").get("pc_id"))
            except (ValueError, AttributeError):
                renegotiation = False
            refuse = not renegotiation
            if not refuse:
                sent = False

                async def replay():
                    nonlocal sent
                    if sent:
                        return await receive()
                    sent = True
                    return {"type": "http.request", "body": body, "more_body": False}

                return await self.app(scope, replay, send)
        else:
            refuse = False
        if not refuse:
            return await self.app(scope, receive, send)
        await send(
            {
                "type": "http.response.start",
                "status": 503,
                "headers": [(b"content-type", b"application/json"), (b"retry-after", b"30")],
            }
        )
        await send({"type": "http.response.body", "body": BUSY_BODY})
