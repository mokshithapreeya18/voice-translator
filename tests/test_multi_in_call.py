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
    assert "_live_on" in BOT and '_live_on = getattr(seat, "multi", False) and seat.provider == "groq"' in BOT  # also when More languages was on from the start: changing a language in a two-device call must not reconnect


# ---- update HR: "More languages" and Indian speakers ----
import asyncio
from types import SimpleNamespace as NS

import bot
import conversation


def _stt():
    s = bot.AutoLanguageGroqSTT(api_key="x", settings=bot.AutoLanguageGroqSTT.Settings(model="m", language=None))
    s.multi, s.pair = True, ("en", "hi")
    return s


def _resp(text, lang, lp):
    return NS(text=text, language=lang, segments=[{"avg_logprob": lp, "no_speech_prob": 0.01}])


def test_romanised_hindi_is_recognised_but_plain_english_is_not():
    f = bot.AutoLanguageGroqSTT.looks_like_roman_hindi
    assert f("Namaste, mera naam Akshita hai. Aap sab milke khushi.")
    assert f("namaste")
    assert not f("Hello, my name is Akshita and I am happy to meet you all.")
    assert not f("नमस्ते मेरा नाम")


def test_hindi_written_in_latin_letters_and_called_english_is_asked_again_as_hindi():
    s = _stt()
    calls = []

    async def fake(audio, language):
        calls.append(language)
        return _resp("नमस्ते, मेरा नाम अक्षिता है।", "hindi", -0.2)
    s._call = fake
    r, code = asyncio.run(s._second_opinion(b"", _resp("Namaste, mera naam Akshita hai.", "english", -0.3), "en"))
    assert code == "hi" and calls == ["hi"] and r.text.startswith("नमस्ते")


def test_a_language_nobody_spoke_with_low_confidence_is_checked_against_the_two_languages():
    s = _stt()

    async def fake(audio, language):
        return _resp("नमस्ते", "hindi", -0.25) if language == "hi" else _resp("noise", "english", -1.2)
    s._call = fake
    r, code = asyncio.run(s._second_opinion(b"", _resp("vědomo mladši tahá", "czech", -0.9), None))
    assert code == "hi"


def test_a_confident_other_language_is_left_alone_for_the_alert():
    s = _stt()

    async def fake(audio, language):
        raise AssertionError("no second opinion when Whisper is confident")
    s._call = fake
    r, code = asyncio.run(s._second_opinion(b"", _resp("สวัสดีครับ", "thai", -0.15), None))
    assert code is None


def test_more_languages_is_one_way_hindi_spoken_with_hindi_on_the_right_is_not_turned_into_english():  # (the output stays Hindi)
    hub = conversation.Hub() if hasattr(conversation, "Hub") else None
    seat = conversation.Seat(lang="en", hears="hi", auto=False)
    seat.multi, seat.heard = True, "hi"
    assert hub.target(seat) == "hi" and hub.blocked(seat) is None  # the output stays Hindi
    seat.heard = "en"
    assert hub.target(seat) == "hi" and hub.blocked(seat) is None  # the main language still goes to the right card
    seat.heard = "fr"
    assert hub.target(seat) == "hi"



def test_the_output_is_always_the_right_card_language_even_when_that_language_was_spoken():
    from conversation import Hub, Seat
    hub, seat = Hub(), Seat(lang="en", hears="hi", auto=False)
    seat.multi = True
    for spoken in ("en", "hi", "te", "ko", "fr"):
        assert hub.target(seat, spoken) == "hi" and hub.blocked(seat, spoken) is None
    assert hub.blocked(seat, "sw") == "other_language"  # a language we cannot translate still gets the alert
    assert "repeat it unchanged" in (ROOT / "bot.py").read_text()  # the interpreter prompt repeats text that is already in the target language


def test_two_devices_with_more_languages_each_person_always_hears_their_own_chosen_language():
    from conversation import Hub, Seat
    hub = Hub()
    me, they = Seat(lang="en", hears=None, auto=False), Seat(lang="hi", hears=None, auto=False)
    me.multi = they.multi = True
    hub.join("ROOM1", me)
    hub.join("ROOM1", they)
    for spoken in ("en", "hi", "te", "ko", "fr", "sw", None):
        assert hub.target(me, spoken) == "hi" and hub.blocked(me, spoken) is None   # whatever I say arrives in the language they chose
        assert hub.target(they, spoken) == "en" and hub.blocked(they, spoken) is None  # whatever they say arrives in mine


def test_more_languages_in_call_is_a_box_with_a_sliding_switch_and_home_listener_is_kept_ready():
    import pathlib
    app = pathlib.Path("frontend/src/App.jsx").read_text()
    assert 'className="multi-switch"' in app and 'menu === "langs"' in app and "<Toggle" in app
    assert 'className="region-row"' not in app
    bot = pathlib.Path("bot.py").read_text()
    assert "home_provider" in bot and 'live_multi["home"] = ' in bot
