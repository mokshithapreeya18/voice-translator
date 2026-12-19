"""Free TURN relay credentials (Hugging Face + Cloudflare, 1 GB/month, no card).

WebRTC between a browser and a server on different networks usually needs a TURN relay.
The credentials are fetched once at startup and handed to the browser by the Pipecat runner.
"""
import asyncio
import json
import os
import time
import urllib.parse
import urllib.request

from loguru import logger

TURN_URL = "https://fastrtc-turn-service.hf.space/credentials"
TTL_SECS = 12 * 3600


def _url_rank(url: str) -> int:
    """Lower is tried first. The server (aiortc) uses only the FIRST TURN address it supports, so put the
    sturdiest one first: TLS over TCP (port 443 style) passes firewalls that drop UDP, then plain TCP, then UDP."""
    u = url.lower()
    if u.startswith("turns:"):
        return 0
    if u.startswith("turn:") and "transport=tcp" in u:
        return 1
    if u.startswith("turn:"):
        return 2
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
TURN_REPORT: list[str] = []  # filled at startup, printed with every session by bot.py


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
    if jobs and not any(status.values()):
        logger.error("TURN test: NO relay address works from this server. Cross-network calls will fail.")
    return out


def fetch_turn_servers(token: str) -> list[dict]:
    req = urllib.request.Request(
        f"{TURN_URL}?{urllib.parse.urlencode({'ttl': TTL_SECS})}",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return normalize(json.load(resp))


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
        servers = fetch_turn_servers(token)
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


async def _relay_failure_reason(ice_servers) -> str:
    """Ask the relay again, the same way the server does, and report the real error the library hides."""
    from aioice import Connection
    from aioice.ice import StunProtocol, relayed_candidate
    from aiortc.rtcicetransport import connection_kwargs

    kw = connection_kwargs(ice_servers)
    if "turn_server" not in kw:
        return "no TURN server configured"
    conn = Connection(ice_controlling=False)
    try:
        cand, proto = await asyncio.wait_for(
            relayed_candidate(
                component=1,
                hide_related_address=False,
                protocol_factory=lambda: StunProtocol(conn),
                turn_server=kw["turn_server"],
                turn_username=kw.get("turn_username"),
                turn_password=kw.get("turn_password"),
                turn_ssl=kw.get("turn_ssl", False),
                turn_transport=kw.get("turn_transport", "udp"),
            ),
            5,
        )
        try:
            await proto.close()
        except Exception:
            pass
        return f"relay works when asked again ({kw['turn_server'][0]}:{kw['turn_server'][1]} {kw.get('turn_transport')})"
    except asyncio.TimeoutError:
        return f"timed out after 5 s ({kw['turn_server'][0]}:{kw['turn_server'][1]} {kw.get('turn_transport')})"
    except Exception as e:
        return f"{type(e).__name__}: {e}"


def install_relay_retry(attempts: int = 3) -> None:
    """Sometimes the server gets no relay address for a call (the free relay is flaky), and then the call can
    never connect. When that happens, throw the attempt away and gather again, up to `attempts` times."""
    if "turn" not in os.getenv("PIPECAT_ICE_SERVERS", ""):
        return
    from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection

    original = SmallWebRTCConnection._create_answer

    async def create_answer_with_relay(self, sdp, type):
        for attempt in range(1, attempts + 1):
            await original(self, sdp, type)
            if _has_relay(self._answer):
                return
            reason = await _relay_failure_reason(self.ice_servers) if attempt == 1 else "(checked on attempt 1)"
            logger.warning(f"No relay address in the server offer (attempt {attempt}/{attempts}). Why: {reason}")
            if attempt < attempts:
                self._pc.remove_all_listeners()
                await self._close()
                self._initialize()

    SmallWebRTCConnection._create_answer = create_answer_with_relay
