"""Free TURN relay credentials (Hugging Face + Cloudflare, 1 GB/month, no card).

WebRTC between a browser and a server on different networks usually needs a TURN relay.
The credentials are fetched once at startup and handed to the browser by the Pipecat runner.
"""
import json
import os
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
        os.environ["PIPECAT_ICE_SERVERS"] = json.dumps(servers)
        logger.info(f"TURN relay ready ({len(servers)} ICE server entries, valid {TTL_SECS // 3600} h)")
    except Exception as e:
        logger.error(f"Could not get TURN credentials: {e}. Continuing without a relay.")
