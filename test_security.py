"""Secrets stay out of logs; the short public pages carry safe headers."""
import asyncio

from landing import SAFE_HEADERS
from redact import make_cleaner, secret_values
from tests.test_server import _call, _landing


def test_a_secret_from_the_environment_is_hidden_wherever_it_appears():
    clean = make_cleaner({"SARVAM_API_KEY": "sarvam-secret-value-123", "PATH": "/usr/bin", "DEBUG_MODE": "on"})
    line = "GET https://api.example/v1?x=sarvam-secret-value-123 failed: bad key sarvam-secret-value-123"
    assert "sarvam-secret-value-123" not in clean(line)
    assert clean("ordinary text on and /usr/bin") == "ordinary text on and /usr/bin"  # settings and paths are left alone


def test_short_values_are_not_treated_as_secrets():
    assert secret_values({"MY_TOKEN": "1", "OTHER_KEY": "abc"}) == []  # would blot out ordinary words


def test_things_that_look_like_keys_are_hidden_even_if_not_in_the_environment():
    clean = make_cleaner({})
    for leaked in ("gs" + "k_abcdefghijklmnop1234", "AI" + "zaSyA1234567890abcdefghijkl", "sk" + "_car_abcdefghijk", "h" + "f_abcdefghijklmn",  # written in pieces so a key scanner does not flag this file
                   "Authorization: Bearer abcdefghijklmnop.qrs", "https://x.test/v1?api_key=abcdefghijkl&a=1"):
        out = clean(f"error calling {leaked}")
        assert "abcdefghijk" not in out and "xxx" in out, out


def test_a_normal_log_line_is_not_changed():
    line = "DIRECT [hi]: closing a connection nobody used for 30s (room K7M2QX)"
    assert make_cleaner({"A_KEY": "longsecretvalue99"})(line) == line


def test_the_public_pages_send_safe_headers():
    names = {k for k, _ in SAFE_HEADERS}
    assert {b"x-content-type-options", b"referrer-policy", b"x-frame-options", b"content-security-policy"} <= names
    status, _, _, headers = asyncio.run(_call(_landing(), "GET", "/health"))
    sent = {k.lower() for k, _ in headers} if not isinstance(headers, dict) else {k.lower().encode() if isinstance(k, str) else k for k in headers}
    assert status == 200 and b"x-content-type-options" in sent


# ---- what the gate accepts at the two doors that start a call ----
from gate import SessionGate  # noqa: E402


def _post(app, path, body=b"", headers=()):
    got = {}

    async def inner(scope, receive, send):
        chunks = b""
        while True:
            m = await receive()
            chunks += m.get("body", b"")
            if not m.get("more_body"):
                break
        got["body"] = chunks
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    out = []

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(m):
        out.append(m)

    wrapped = app(inner) if callable(app) and not isinstance(app, SessionGate) else app
    asyncio.run(wrapped({"type": "http", "method": "POST", "path": path, "headers": list(headers)}, receive, send))
    return out[0]["status"], got.get("body")


def test_a_start_request_must_be_a_json_object_or_empty():
    make = lambda inner: SessionGate(inner, busy=lambda: False)  # noqa: E731
    for bad in (b"{not json", b"[1,2,3]", b"42", b'"text"', b"null", b"\xff\xfe"):
        assert _post(make, "/start", bad)[0] == 400, bad
    for fine in (b"", b"{}", b'{"body": {"source": "en"}}'):
        status, seen = _post(make, "/start", fine)
        assert status == 204 and seen == fine  # the real server gets exactly what the page sent


def test_calling_the_offer_address_directly_counts_as_starting_a_call():
    # the limit is kept by the gate, so one gate must serve all the calls
    holder = {}

    def shared(inner):
        holder.setdefault("g", SessionGate(inner, busy=lambda: False, max_per_hour=2))
        holder["g"].app = inner
        return holder["g"]

    results = [_post(shared, "/api/offer", b'{"sdp":"x","type":"offer"}')[0] for _ in range(3)]
    assert results == [204, 204, 429]
    # a call that is already running renegotiates freely, and the page's own path under /sessions is not counted twice
    assert _post(shared, "/api/offer", b'{"sdp":"x","pc_id":"pc-1"}')[0] == 204
    assert _post(shared, "/sessions/abc/api/offer", b'{"sdp":"x"}')[0] == 204


def test_unused_websocket_doors_are_shut():
    sent, reached = [], []

    async def inner(scope, receive, send):
        reached.append(1)

    async def receive():
        return {"type": "websocket.connect"}

    async def send(m):
        sent.append(m)

    asyncio.run(SessionGate(inner, busy=lambda: False)({"type": "websocket", "path": "/ws-client", "headers": []}, receive, send))
    assert sent == [{"type": "websocket.close", "code": 1008}] and not reached
