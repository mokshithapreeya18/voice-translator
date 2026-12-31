"""Start the bot server (with a free TURN relay when HF_TOKEN is set).

    python serve.py                      # local: http://localhost:7860
    python serve.py --host 0.0.0.0       # what the Docker image runs

Accepts the same options as the Pipecat development runner.
"""
import os
import sys

from dotenv import load_dotenv
from loguru import logger

load_dotenv()

# QA (update IS): with no PIPECAT_ALLOWED_ORIGINS the runner answers ANY website's browser with credentials allowed. Default to this computer's own
# pages only (local development); a deployed server sets its real page address in the environment as before.
os.environ.setdefault(
    "PIPECAT_ALLOWED_ORIGINS",
    "http://localhost:5173,http://localhost:5199,http://127.0.0.1:5173,http://127.0.0.1:5199,http://localhost:7860,http://127.0.0.1:7860",
)

# update JA: say which zone this server is (India or US) the moment it starts
import voices as _voices  # noqa: E402

logger.info(f"SERVER ZONE: {_voices.DEFAULT_ZONE} (every call here uses it; Deepgram host {_voices.deepgram_host(_voices.DEFAULT_ZONE)})")

# The Pipecat runner logs at DEBUG (long candidate lists, every frame). Formatting all of that costs CPU,
# which matters on small free servers. Default to INFO; set LOG_LEVEL=DEBUG when you need the detail.
_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
_original_add = logger.add


def _add_with_level(sink, *args, **kwargs):
    if sink is sys.stderr and "level" in kwargs and _LEVEL != "DEBUG":
        kwargs["level"] = _LEVEL
    return _original_add(sink, *args, **kwargs)


logger.add = _add_with_level

from redact import install as _hide_secrets  # noqa: E402

_hide_secrets(logger)

from turn import install_credential_refresh, install_relay_retry, setup_ice  # noqa: E402

setup_ice()
install_relay_retry()
install_credential_refresh()

import bot as bot_module  # noqa: E402
from bot import bot  # noqa: E402,F401  (the runner looks for bot() in this module)
from gate import SessionGate  # noqa: E402
from landing import Landing  # noqa: E402
from pipecat.runner.run import app, main  # noqa: E402

# Added now, so the runner's CORS layer (added later, therefore outside this one) also covers the 503.
app.add_middleware(
    SessionGate,
    busy=lambda: bot_module.ACTIVE_SESSIONS >= bot_module.MAX_SESSIONS,
    max_per_hour=int(os.getenv("MAX_STARTS_PER_HOUR", "60")),
    max_lookups_per_min=int(os.getenv("MAX_ROOM_LOOKUPS_PER_MIN", "60")),  # one network address cannot use up the free allowances
    trust_cloudflare=os.getenv("TRUST_CLOUDFLARE_IP", "0") == "1",
)
from voices import VoiceRoutes  # noqa: E402

app.add_middleware(VoiceRoutes, trust_cloudflare=os.getenv("TRUST_CLOUDFLARE_IP", "0") == "1")  # GET /voices and /voice-preview (update FJ)
from clone import CloneRoutes  # noqa: E402

app.add_middleware(CloneRoutes, trust_cloudflare=os.getenv("TRUST_CLOUDFLARE_IP", "0") == "1")  # POST /voice-clone/create, DELETE /voice-clone/<id>, POST /voice-clone/preview (update FK)
import turn as _turn  # noqa: E402

# /health keeps answering 200 (the Docker check needs that) but also says whether the relay is ready: "relay": false means calls from other networks will fail
app.add_middleware(Landing, room_info=bot_module.HUB.info, health_details=lambda: {"relay": _turn.credential_age_minutes() >= 0})  # the server address shows a short page that links to the app, not Pipecat's test page

if __name__ == "__main__":
    main()
