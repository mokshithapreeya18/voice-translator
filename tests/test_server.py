"""The small web layer in front of the Pipecat server: the landing page, the health check, and "server busy"."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gate import SessionGate  # noqa: E402
from landing import Landing  # noqa: E402


async def _call(middleware, method, path, body=b""):
    sent = []
    reached = []

    async def inner(scope, receive, send):
        reached.append(path)
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        sent.append(message)

    app = middleware(inner)
    await app({"type": "http", "method": method, "path": path}, receive, send)
    start = next(m for m in sent if m["type"] == "http.response.start")
    payload = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], payload, bool(reached), dict(start["headers"])


def _landing(frontend="https://example.test/app"):
    return lambda inner: Landing(inner, frontend_url=frontend)


def test_server_address_shows_a_page_linking_to_the_app_not_the_pipecat_test_page():
    for path in ("/", "/client", "/client/", "/client/index.html"):
        status, body, reached, _ = asyncio.run(_call(_landing(), "GET", path))
        assert status == 200 and not reached, path
        assert b"https://example.test/app" in body and b"Pipecat" not in body


def test_health_check_answers_get_and_head():
    for method in ("GET", "HEAD"):
        status, body, reached, headers = asyncio.run(_call(_landing(), method, "/health"))
        assert status == 200 and not reached
        assert headers[b"content-type"] == b"application/json"
        assert (json.loads(body) == {"status": "ok"}) if method == "GET" else body == b""


def test_head_on_the_root_is_ok_for_uptime_monitors():
    status, body, _, _ = asyncio.run(_call(_landing(), "HEAD", "/"))
    assert status == 200 and body == b""


def test_other_addresses_and_methods_reach_the_real_server():
    for method, path in (("POST", "/start"), ("GET", "/status"), ("POST", "/"), ("GET", "/api/offer")):
        status, _, reached, _ = asyncio.run(_call(_landing(), method, path))
        assert reached and status == 204, (method, path)


def test_the_link_in_the_landing_page_cannot_break_out_of_the_html():
    _, body, _, _ = asyncio.run(_call(_landing("https://x.test/'><script>alert(1)</script>"), "GET", "/"))
    assert b"<script>" not in body


def _gate(busy):
    return lambda inner: SessionGate(inner, busy=lambda: busy)


def test_a_full_server_refuses_a_new_call_at_once():
    status, body, reached, headers = asyncio.run(_call(_gate(True), "POST", "/start"))
    assert status == 503 and not reached
    assert json.loads(body) == {"detail": "server_busy"} and headers[b"retry-after"] == b"30"


def test_a_free_server_lets_a_new_call_in():
    status, _, reached, _ = asyncio.run(_call(_gate(False), "POST", "/start"))
    assert reached and status == 204


def test_a_full_server_refuses_a_first_offer_but_lets_a_running_call_renegotiate():
    first, _, reached_first, _ = asyncio.run(_call(_gate(True), "POST", "/sessions/abc/api/offer", b'{"sdp":"x"}'))
    assert first == 503 and not reached_first
    again, _, reached_again, _ = asyncio.run(
        _call(_gate(True), "POST", "/sessions/abc/api/offer", b'{"sdp":"x","pc_id":"pc-1"}')
    )
    assert reached_again and again == 204


def test_other_requests_pass_even_when_the_server_is_full():
    for method, path in (("GET", "/status"), ("OPTIONS", "/start"), ("PATCH", "/sessions/abc/api/offer")):
        status, _, reached, _ = asyncio.run(_call(_gate(True), method, path))
        assert reached and status == 204, (method, path)


def test_room_status_is_answered_for_the_invite_page():
    seen = []

    def info(code):
        seen.append(code)
        return {"state": "waiting", "partner_lang": "en"}

    status, body, reached, headers = asyncio.run(
        _call(lambda inner: Landing(inner, frontend_url="https://x.test", room_info=info), "GET", "/room/ABCD23")
    )
    assert status == 200 and not reached and headers[b"cache-control"] == b"no-store"
    assert json.loads(body) == {"state": "waiting", "partner_lang": "en"} and seen == ["ABCD23"]


def test_room_status_needs_exactly_one_code_and_a_provider():
    plain = lambda inner: Landing(inner, frontend_url="https://x.test")  # noqa: E731
    status, _, reached, _ = asyncio.run(_call(plain, "GET", "/room/ABCD23"))
    assert reached  # no provider: left to the real server
    with_info = lambda inner: Landing(inner, frontend_url="https://x.test", room_info=lambda c: {})  # noqa: E731
    for path in ("/room", "/room/", "/room/a/b"):
        _, _, reached, _ = asyncio.run(_call(with_info, "GET", path))
        assert reached, path


def test_one_network_address_cannot_start_unlimited_calls():
    clock = [0.0]
    make = lambda inner: SessionGate(inner, busy=lambda: False, max_per_hour=2, clock=lambda: clock[0])  # noqa: E731

    async def start(app_headers):
        sent, reached = [], []

        async def inner(scope, receive, send):
            reached.append(1)
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(m):
            sent.append(m)

        await app_headers["app"]({"type": "http", "method": "POST", "path": "/start", "headers": app_headers["h"]}, receive, send)
        return next(m for m in sent if m["type"] == "http.response.start")["status"]

    async def run():
        async def inner(scope, receive, send):
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        app = make(inner)
        me = [(b"x-forwarded-for", b"1.1.1.1, 9.9.9.9")]
        other = [(b"x-forwarded-for", b"1.1.1.1, 8.8.8.8")]
        out = [await start({"app": app, "h": me}) for _ in range(3)]
        out.append(await start({"app": app, "h": other}))  # someone else at the same proxy-added address list
        clock[0] += 3601
        out.append(await start({"app": app, "h": me}))  # an hour later
        return out

    assert asyncio.run(run()) == [204, 204, 429, 204, 204]


def test_checking_room_codes_one_after_another_is_slowed_down():
    clock = [0.0]

    async def run():
        async def inner(scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"{}"})

        app = SessionGate(inner, busy=lambda: False, max_lookups_per_min=3, clock=lambda: clock[0])
        out = []
        for _ in range(5):
            sent = []

            async def send(m):
                sent.append(m)

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            await app({"type": "http", "method": "GET", "path": "/room/ABCDEF", "headers": [(b"x-forwarded-for", b"5.5.5.5")]}, receive, send)
            out.append(sent[0]["status"])
        clock[0] += 61
        sent = []

        async def send2(m):
            sent.append(m)

        await app({"type": "http", "method": "GET", "path": "/room/ABCDEF", "headers": [(b"x-forwarded-for", b"5.5.5.5")]}, receive, send2)
        return out + [sent[0]["status"]]

    assert asyncio.run(run()) == [200, 200, 200, 429, 429, 200]
