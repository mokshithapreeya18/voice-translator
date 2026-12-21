"""Turn people away politely when the free server is full.

Without this, the 4th visitor's browser waits forever for a bot that never starts. With it, the
server answers at once with "503 server_busy", and the page says so.
"""
import json
import time
from collections import defaultdict, deque

BUSY_BODY = json.dumps({"detail": "server_busy"}).encode()
TOO_MANY_BODY = json.dumps({"detail": "too_many_sessions"}).encode()
TOO_LARGE_BODY = json.dumps({"detail": "request_too_large"}).encode()
MAX_START_BYTES = 64 * 1024  # the page sends a few hundred bytes to /start; the server keeps what it receives, so a stranger cannot make it keep megabytes
MAX_OFFER_BYTES = 256 * 1024  # a real connection offer is a few thousand bytes; anything near this is not one


class SessionGate:
    """ASGI middleware: refuse new calls (POST /start and a first POST /api/offer) while `busy()` is true.

    A follow-up offer for a call that is already running carries a `pc_id`; it always passes.
    """

    def __init__(self, app, busy, max_per_hour=0, clock=time.monotonic, max_lookups_per_min=0):
        self.app = app
        self.busy = busy
        self.max_lookups_per_min = max_lookups_per_min
        self.max_per_hour = max_per_hour  # new calls one network address may start in an hour (0 = no limit)
        self._clock = clock
        self._starts = defaultdict(deque)
        self._lookups = defaultdict(deque)

    @staticmethod
    def _who(scope) -> str:
        """The caller's address. Behind the host's proxy the last X-Forwarded-For entry is the one the proxy added."""
        headers = dict(scope.get("headers", []))
        real = headers.get(b"cf-connecting-ip", b"").strip()  # set by Cloudflare (the tunnel); a caller cannot choose it
        if real:
            return real.decode("latin-1")
        value = headers.get(b"x-forwarded-for", b"").strip()
        if value:
            return value.decode("latin-1").split(",")[-1].strip()
        client = scope.get("client")
        return client[0] if client else "unknown"

    def _hit(self, book, scope, limit, window) -> bool:
        """Count one request from this address; True when it is over `limit` within `window` seconds."""
        if not limit:
            return False
        who, now = self._who(scope), self._clock()
        times = book[who]
        while times and now - times[0] > window:
            times.popleft()
        if len(times) >= limit:
            return True
        times.append(now)
        if len(book) > 5000:  # forget addresses that have gone quiet, so the table cannot grow forever
            for key in [k for k, v in book.items() if not v or now - v[-1] > window]:
                del book[key]
        return False

    def _too_many(self, scope) -> bool:
        return self._hit(self._starts, scope, self.max_per_hour, 3600)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] in ("GET", "HEAD") and scope["path"].startswith("/room/"):
            # Checking codes one after another is how someone would try to guess a conversation: slow that down.
            if self._hit(self._lookups, scope, self.max_lookups_per_min, 60):
                return await self._answer(send, 429, TOO_MANY_BODY, b"60")
            return await self.app(scope, receive, send)
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/")
        if path.endswith("/start"):
            declared = dict(scope.get("headers", [])).get(b"content-length", b"0")
            if declared.isdigit() and int(declared) > MAX_START_BYTES:
                return await self._answer(send, 413, TOO_LARGE_BODY, b"60")
            if self.busy():
                refuse = True
            elif self._too_many(scope):
                return await self._answer(send, 429, TOO_MANY_BODY, b"600")
            else:
                refuse = False
        elif path.endswith("/api/offer"):
            if not self.busy():
                return await self.app(scope, receive, send)
            chunks, more = [], True
            size = 0
            while more:  # read the body so we can look at it, then hand it on unchanged
                message = await receive()
                if message.get("type") == "http.disconnect":
                    return  # the caller left: nothing to answer
                part = message.get("body", b"")
                size += len(part)
                if size > MAX_OFFER_BYTES:
                    return await self._answer(send, 413, TOO_LARGE_BODY, b"60")  # never hold a stranger's huge body in memory
                chunks.append(part)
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
        await self._answer(send, 503, BUSY_BODY, b"30")

    @staticmethod
    async def _answer(send, status, body, retry_after):
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [(b"content-type", b"application/json"), (b"retry-after", retry_after)],
            }
        )
        await send({"type": "http.response.body", "body": body})
