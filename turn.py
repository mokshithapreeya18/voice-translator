"""Free TURN relay credentials (Hugging Face + Cloudflare, 1 GB/month, no card).

WebRTC between a browser and a server on different networks usually needs a TURN relay.
The credentials are fetched once at startup and handed to the browser by the Pipecat runner.
"""
import asyncio
import dataclasses
import json
import os
import threading
import time
import urllib.parse
import urllib.request

from loguru import logger

TURN_URL = "https://fastrtc-turn-service.hf.space/credentials"
TTL_SECS = 12 * 3600
REFRESH_SECS = 5 * 60  # fetch fresh relay passwords this often
CRED_FETCHED_AT = 0.0  # when the passwords in use were fetched


def _url_rank(url: str) -> int:
    """Lower is tried first. The server (aiortc) uses only the FIRST TURN address it supports.
    Default: plain UDP first, because live audio over UDP stays smooth, while audio carried inside a TCP/TLS
    relay stalls whenever one packet is lost. Set TURN_FIRST=tls to put TLS over TCP first instead."""
    u = url.lower()
    tls_first = os.getenv("TURN_FIRST", "udp").lower() == "tls"
    if u.startswith("turns:"):
        return 0 if tls_first else 2
    if u.startswith("turn:") and "transport=tcp" in u:
        return 1
    if u.startswith("turn:"):
        return 2 if tls_first else 0
    return 3  # stun: and anything else


def normalize(payload) -> list[dict]:
    """Cloudflare answers {"iceServers": [...]} (sometimes a single object). Return a list of dicts."""
    servers = payload.get("iceServers", payload) if isinstance(payload, dict) else payload
    if isinstance(servers, dict):
        servers = [servers]
    out = []
    for s in servers:
        urls = s.get("urls")
        urls = urls if isinstance(urls, list) else [urls]
        entry = {"urls": sorted(urls, key=_url_rank)}
        if s.get("username"):
            entry["username"] = s["username"]
        if s.get("credential"):
            entry["credential"] = s["credential"]
        out.append(entry)
    return out


PROBE_SECS = 7
LIVE_PROBE_SECS = 2  # per-call test; a working address answers in ~0.3 s
RETRY_DEADLINE_SECS = 12
TURN_REPORT: list[str] = []  # filled at startup, printed with every session by bot.py
UDP_BLOCKED = False  # set at startup when every UDP relay test failed: the refresh must not bring the STUN addresses back


async def _probe(uri: str, username, credential) -> tuple[bool, float]:
    """Can THIS machine get a relay address from this TURN uri? (the server's own network may block some)"""
    from aioice import Connection
    from aiortc.rtcicetransport import parse_stun_turn_uri

    t0 = time.time()
    conn = None
    try:
        p = parse_stun_turn_uri(uri)
        conn = Connection(
            ice_controlling=False,
            components=1,
            turn_server=(p["host"], p["port"]),
            turn_username=username,
            turn_password=credential,
            turn_ssl=p["scheme"] == "turns",
            turn_transport=p["transport"],
        )
        await asyncio.wait_for(conn.gather_candidates(), PROBE_SECS)
        ok = any(c.type == "relay" for c in conn.local_candidates)
    except Exception:
        ok = False
    finally:
        if conn is not None:
            try:
                await asyncio.wait_for(conn.close(), 3)
            except Exception:
                pass
    return ok, time.time() - t0


def drop_stun_if_udp_blocked(servers: list[dict], ok_by_url: dict) -> tuple[list[dict], int]:
    """A stun: address is asked over UDP, and the library waits up to 5 s for an answer on EVERY call. When this server's own tests show
    UDP is blocked (all UDP relay tests failed, at least one TCP one worked), no STUN answer can ever come: take those addresses out.
    If UDP works, or nothing was tested, the list is returned as it was."""
    udp = [ok for u, ok in ok_by_url.items() if "transport=udp" in u.lower()]
    tcp = [ok for u, ok in ok_by_url.items() if "transport=udp" not in u.lower()]
    if not udp or any(udp) or not any(tcp):
        return servers, 0
    out, dropped = [], 0
    for s in servers:
        keep = [u for u in s["urls"] if not u.lower().startswith("stun:")]
        dropped += len(s["urls"]) - len(keep)
        if keep:
            out.append({**s, "urls": keep})
    return out, dropped


async def prefer_working(servers: list[dict]) -> list[dict]:
    """Test every turn:/turns: address from this machine and put the ones that work first.
    The server (aiortc) only uses the first TURN address it supports, so the order matters."""
    jobs = []
    for si, s in enumerate(servers):
        for u in s["urls"]:
            if u.lower().startswith(("turn:", "turns:")):
                jobs.append((si, u, _probe(u, s.get("username"), s.get("credential"))))
    results = await asyncio.gather(*[j[2] for j in jobs]) if jobs else []
    status = {}
    for (si, u, _), (ok, secs) in zip(jobs, results):
        status[(si, u)] = ok
        logger.info(f"TURN test {'OK  ' if ok else 'FAIL'} ({secs:.1f}s): {u}")
        TURN_REPORT.append(f"{'OK' if ok else 'FAIL'} {secs:.1f}s {u}")
    out = []
    for si, s in enumerate(servers):
        urls = sorted(s["urls"], key=lambda u: (0 if status.get((si, u)) else 1, _url_rank(u)))
        out.append({**s, "urls": urls})
    out, dropped = drop_stun_if_udp_blocked(out, {u: ok for (_, u), ok in status.items()})
    if dropped:
        global UDP_BLOCKED
        UDP_BLOCKED = True
        logger.info(f"UDP does not work from this server (every UDP relay test failed, a TCP one worked): dropped {dropped} STUN address(es), so a call does not wait 5 s for them")
    if jobs and not any(status.values()):
        logger.error("TURN test: NO relay address works from this server. Cross-network calls will fail.")
    return out


def fetch_turn_servers(token: str) -> list[dict]:
    req = urllib.request.Request(
        f"{TURN_URL}?{urllib.parse.urlencode({'ttl': TTL_SECS})}",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:  # nosec B310: TURN_URL is a fixed https address, never built from a caller's input
        return normalize(json.load(resp))


def fetch_with_retries(token: str, tries: int = 3, pause: float = 3.0) -> list[dict]:
    """The free key service sometimes answers HTTP 500 for a moment: try a few times before giving up."""
    for i in range(tries):
        try:
            return fetch_turn_servers(token)
        except Exception as e:
            if i == tries - 1:
                raise
            logger.warning(f"TURN credentials: try {i + 1} of {tries} failed ({e}); trying again")
            time.sleep(pause)
    raise RuntimeError("unreachable")


def setup_ice() -> None:
    """Put TURN servers into PIPECAT_ICE_SERVERS, which the Pipecat runner reads."""
    if os.getenv("PIPECAT_ICE_SERVERS"):
        logger.info("Using ICE servers from PIPECAT_ICE_SERVERS")
        return
    token = os.getenv("HF_TOKEN", "").strip()
    if not token:
        logger.warning("HF_TOKEN not set: running without a TURN relay (fine on one computer only)")
        return
    try:
        servers = fetch_with_retries(token)
        global CRED_FETCHED_AT
        CRED_FETCHED_AT = time.time()
        try:
            servers = asyncio.run(prefer_working(servers))
        except Exception as e:
            logger.warning(f"TURN self-test skipped: {e}")
        os.environ["PIPECAT_ICE_SERVERS"] = json.dumps(servers)
        logger.info(f"TURN relay ready ({len(servers)} ICE server entries, valid {TTL_SECS // 3600} h)")
    except Exception as e:
        logger.error(f"Could not get TURN credentials: {e}. Continuing without a relay.")


def _has_relay(description) -> bool:
    return description is not None and any(
        line.startswith("a=candidate") and " typ relay" in line for line in description.sdp.splitlines()
    )


def _uris(ice_servers) -> list[tuple[int, str]]:
    """(server index, uri) for every turn:/turns: address in an ICE server list, in order."""
    out = []
    for si, s in enumerate(ice_servers):
        urls = s.urls if isinstance(s.urls, list) else [s.urls]
        out += [(si, u) for u in urls if u.lower().startswith(("turn:", "turns:"))]
    return out


async def _relay_test_now(ice_servers) -> tuple[set[str], str]:
    """Ask every relay address at once, right now. Returns (the ones that answered, a one-line report)."""
    jobs = _uris(ice_servers)
    if not jobs:
        return set(), "no TURN address configured"

    async def one(si, u):
        s = ice_servers[si]
        try:
            return await asyncio.wait_for(_probe(u, s.username, s.credential), LIVE_PROBE_SECS)
        except Exception:
            return False, float(LIVE_PROBE_SECS)

    results = await asyncio.gather(*[one(si, u) for si, u in jobs])
    working = {u for (_, u), (ok, _) in zip(jobs, results) if ok}
    report = " | ".join(f"{'OK' if ok else 'FAIL'} {secs:.1f}s {u}" for (_, u), (ok, secs) in zip(jobs, results))
    return working, report


def _put_working_first(ice_servers, working: set[str]):
    """Same servers, but the addresses that answered come first (the server only uses the first TURN address)."""
    out = []
    for s in ice_servers:
        urls = s.urls if isinstance(s.urls, list) else [s.urls]
        out.append(dataclasses.replace(s, urls=sorted(urls, key=lambda u: 0 if u in working else 1)))
    return out


def install_relay_retry() -> None:
    """Sometimes the server gets no relay address for a call, and then that call can never connect.
    When that happens: test every relay address right now (one line in the log says which ones answer),
    put a working one first, and gather once more. The whole thing stays under ~12 s, because the
    browser gives up on the answer after about 14 s (seen in the logs) and starts a new session."""
    if "turn" not in os.getenv("PIPECAT_ICE_SERVERS", "") and not os.getenv("HF_TOKEN", "").strip():
        return  # (with a key but no relay yet, the relay may still arrive from the background retry)
    from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection

    original = SmallWebRTCConnection._create_answer

    async def create_answer_with_relay(self, sdp, type):
        t0 = time.time()
        await original(self, sdp, type)
        if _has_relay(self._answer) or not _uris(self.ice_servers):
            return  # got a relay, or none is configured (yet): nothing to retry
        working, report = await _relay_test_now(self.ice_servers)
        logger.warning(f"No relay address in the server offer. Relay test just now: {report}")
        if not working:
            logger.warning("No relay address answers right now, so this call will probably not connect.")
            return
        if time.time() - t0 > RETRY_DEADLINE_SECS - 5:
            logger.warning("Too late to gather again (the browser would give up), sending the answer as it is.")
            return
        self.ice_servers = _put_working_first(self.ice_servers, working)
        self._pc.remove_all_listeners()
        await self._close()
        self._initialize()
        await original(self, sdp, type)
        logger.info(f"Second try got a relay address: {_has_relay(self._answer)} ({time.time() - t0:.1f}s in total)")

    SmallWebRTCConnection._create_answer = create_answer_with_relay


def credential_age_minutes() -> float:
    return (time.time() - CRED_FETCHED_AT) / 60 if CRED_FETCHED_AT else -1.0


_ice_dict_lists: list = []  # the list the Pipecat runner hands to every browser
_handlers: list = []  # the object that gives every server-side call its ICE servers


def _keep_first(servers: list[dict], first_url: str | None) -> list[dict]:
    """Keep the address that is already first (it was tested at startup) first in the fresh list."""
    if not first_url:
        return servers
    return [{**s, "urls": sorted(s["urls"], key=lambda u: 0 if u == first_url else 1)} for s in servers]


def _apply_fresh(servers: list[dict]) -> None:
    """Swap the new relay passwords into everything that hands them out. Calls already running keep
    working; calls started after this use the fresh passwords."""
    from pipecat.transports.smallwebrtc.connection import IceServer

    global CRED_FETCHED_AT
    first = None
    if _ice_dict_lists and _ice_dict_lists[0]:
        urls = _ice_dict_lists[0][0].get("urls") or []
        first = urls[0] if urls else None
    servers = _keep_first(servers, first)
    if UDP_BLOCKED:
        servers = [{**s, "urls": [u for u in s["urls"] if not u.lower().startswith("stun:")]} for s in servers]
        servers = [s for s in servers if s["urls"]]
    for lst in _ice_dict_lists:
        lst[:] = servers
    for h in _handlers:
        h.update_ice_servers([IceServer(**s) for s in servers])
    os.environ["PIPECAT_ICE_SERVERS"] = json.dumps(servers)
    CRED_FETCHED_AT = time.time()


NO_RELAY_RETRY_SECS = 30  # while the server has no relay at all (the key service was down at startup), try again this often


def _refresh_loop(token: str) -> None:
    while True:
        time.sleep(REFRESH_SECS if CRED_FETCHED_AT else NO_RELAY_RETRY_SECS)
        try:
            first_time = not CRED_FETCHED_AT
            servers = fetch_turn_servers(token)
            if first_time:  # the startup fetch failed: do the startup tests now, so the best address goes first
                try:
                    servers = asyncio.run(prefer_working(servers))
                except Exception as e:
                    logger.warning(f"TURN self-test skipped: {e}")
            _apply_fresh(servers)
            logger.info("TURN relay ready (it was missing at startup)" if first_time else "TURN passwords refreshed")
        except Exception as e:  # keep the old ones, try again next round
            logger.warning(f"TURN refresh failed ({e}); keeping the old passwords" if CRED_FETCHED_AT else f"TURN still not available ({e}); no relay yet, trying again in {NO_RELAY_RETRY_SECS} s")


def install_credential_refresh() -> None:
    """The relay passwords come from a free service and are fetched at startup. If they expire after a while,
    every call started later gets no relay (on the server AND in the browser). So fetch fresh ones every few
    minutes and hand those to new calls."""
    token = os.getenv("HF_TOKEN", "").strip()
    if not token:
        return
    import pipecat.runner.run as run
    from pipecat.transports.smallwebrtc.request_handler import SmallWebRTCRequestHandler

    orig_parse = run._parse_ice_servers

    def parse(value):
        out = orig_parse(value)
        _ice_dict_lists.append(out)
        return out

    run._parse_ice_servers = parse

    orig_init = SmallWebRTCRequestHandler.__init__

    def init(self, *a, **k):
        orig_init(self, *a, **k)
        _handlers.append(self)

    SmallWebRTCRequestHandler.__init__ = init
    threading.Thread(target=_refresh_loop, args=(token,), daemon=True, name="turn-refresh").start()
