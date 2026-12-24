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
BAD_BODY = json.dumps({"detail": "bad_request"}).encode()
MAX_START_BYTES = 64 * 1024  # the page sends a few hundred bytes to /start; the server keeps what it receives, so a stranger cannot make it keep megabytes
MAX_OFFER_BYTES = 256 * 1024  # a real connection offer is a few thousand bytes; anything near this is not one


class SessionGate:
    """ASGI middleware: refuse new calls (POST /start and a first POST /api/offer) while `busy()` is true.

    A follow-up offer for a call that is already running carries a `pc_id`; it always passes.
    """

    def __init__(self, app, busy, max_per_hour=0, clock=time.monotonic, max_lookups_per_min=0, trust_cloudflare=False):
        self.app = app
        self.trust_cloudflare = trust_cloudflare  # only true when Cloudflare really sits in front: otherwise anyone could invent this header
        self.busy = busy
        self.max_lookups_per_min = max_lookups_per_min
        self.max_per_hour = max_per_hour  # new calls one network address may start in an hour (0 = no limit)
        self._clock = clock
        self._starts = defaultdict(deque)
        self._lookups = defaultdict(deque)

    def _who(self, scope) -> str:
        """The caller's address. Behind the host's proxy the last X-Forwarded-For entry is the one the proxy added."""
        headers = dict(scope.get("headers", []))
        # CF-Connecting-IP is set by Cloudflare, but behind Caddy any caller can send it with a made-up value and get a fresh
        # allowance every time. So it counts only when TRUST_CLOUDFLARE_IP=1 (the old tunnel set-up).
        real = headers.get(b"cf-connecting-ip", b"").strip() if self.trust_cloudflare else b""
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
        if scope["type"] == "websocket":
            # This app talks only over WebRTC. The runner also leaves plain websocket doors open (/ws, /ws-client, for phone systems):
            # nobody here uses them, each one started a call that crashed or waited with no limit. Shut them.
            await receive()  # the "connect" message
            return await send({"type": "websocket.close", "code": 1008})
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
                return await self._answer(send, 503, BUSY_BODY, b"30")
            if self._too_many(scope):
                return await self._answer(send, 429, TOO_MANY_BODY, b"600")
            # The page always sends a JSON object. Anything else (broken text, a list, a number) used to start a call that nobody could
            # use, or crash the server with a 500: refuse it here, and never keep more than MAX_START_BYTES of a stranger's body.
            body = await self._read(receive, MAX_START_BYTES)
            if body is None:
                return  # the caller left
            if body is False:
                return await self._answer(send, 413, TOO_LARGE_BODY, b"60")
            if body.strip():
                try:
                    ok = isinstance(json.loads(body), dict)
                except (ValueError, RecursionError):
                    ok = False
                if not ok:
                    return await self._answer(send, 400, BAD_BODY, b"0")
            return await self.app(scope, self._replay(body, receive), send)
        if path.endswith("/api/offer"):
            # "/api/offer" itself (no /sessions/<id>/ in front) starts a call without /start. It must count like a start,
            # or the hourly limit could be walked around by calling it directly.
            direct = path == "/api/offer"
            if not direct and not self.busy():
                return await self.app(scope, receive, send)
            body = await self._read(receive, MAX_OFFER_BYTES)
            if body is None:
                return  # the caller left: nothing to answer
            if body is False:
                return await self._answer(send, 413, TOO_LARGE_BODY, b"60")  # never hold a stranger's huge body in memory
            try:
                renegotiation = bool(json.loads(body or b"{}").get("pc_id"))
            except (ValueError, AttributeError, RecursionError):
                renegotiation = False
            if not renegotiation:
                if self.busy():
                    return await self._answer(send, 503, BUSY_BODY, b"30")
                if direct and self._too_many(scope):
                    return await self._answer(send, 429, TOO_MANY_BODY, b"600")
            return await self.app(scope, self._replay(body, receive), send)
        return await self.app(scope, receive, send)

    @staticmethod
    async def _read(receive, limit):
        """The whole request body, or None if the caller left, or False if it is bigger than `limit`."""
        chunks, size, more = [], 0, True
        while more:
            message = await receive()
            if message.get("type") == "http.disconnect":
                return None
            part = message.get("body", b"")
            size += len(part)
            if size > limit:
                return False
            chunks.append(part)
            more = message.get("more_body", False)
        return b"".join(chunks)

    @staticmethod
    def _replay(body, receive):
        """Hand a body that was already read on to the app, unchanged; later calls go to the real receive (disconnect and so on)."""
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        return replay

    @staticmethod
    async def _answer(send, status, body, retry_after):
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [(b"content-type", b"application/json"), (b"retry-after", retry_after), (b"x-content-type-options", b"nosniff"), (b"cache-control", b"no-store")],
            }
        )
        await send({"type": "http.response.body", "body": body})
