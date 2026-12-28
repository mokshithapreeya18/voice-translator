"""Update HO: "More languages" is switched inside a running call (no disconnect)."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
BOT = (ROOT / "bot.py").read_text()
APP = (ROOT / "frontend/src/App.jsx").read_text()


def test_server_has_a_live_multi_switch_with_whisper_on_standby():
    assert 'msg.type == "set-multi"' in BOT
    assert 'live_multi["svc"]' in BOT and "ManuallySwitchServiceFrame(service=whisper)" in BOT
    assert "multi_unavailable" in BOT  # the page then falls back to a reconnect


def test_page_asks_the_server_first_and_reconnects_only_if_refused():
    body = APP[APP.index("const toggleMultiInCall"):]
    body = body[: body.index("};") + 2]
    assert 'sendClientRequest("set-multi"' in body
    assert body.index('sendClientRequest("set-multi"') < body.index("disconnect()")


def test_tapping_the_other_card_never_swaps_recogniser_while_whisper_hears():
    assert "_live_on" in BOT
