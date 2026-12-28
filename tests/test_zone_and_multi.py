"""Update GQ: Deepgram voices, the zone switch and the any-language mode."""
import importlib
import os

import pytest

import voices


def test_deepgram_voices_are_listed_with_a_recommended_woman_and_man():
    cat = voices.catalog()["standard"]
    for lang in ("en", "es", "nl", "fr", "de", "it", "ja"):
        dg = [v for v in cat[lang] if v["provider"] == "deepgram"]
        assert dg and all(v["id"].startswith("aura-2-") and v["id"].endswith("-" + lang) for v in dg)
        rec = {v["gender"] for v in dg if v["recommended"]}
        assert rec == {"female", "male"}, lang
    assert {v["provider"] for v in cat["en"]} == {"sarvam", "deepgram"}  # English India (Sarvam) and English US (Deepgram)
    assert {v["provider"] for v in cat["hi"]} == {"sarvam"}  # India zone: Sarvam speaks what it has
    assert all(v["provider"] == "sarvam" for v in cat["ml"]) and all(v["provider"] == "deepgram" and v["id"].startswith("flux-") for v in cat["ru"])  # Malayalam: Sarvam only; Russian: Deepgram (Flux) only


def test_a_deepgram_voice_is_accepted_only_for_its_own_language():
    assert voices.valid_standard("es", "aura-2-carina-es")
    assert not voices.valid_standard("en", "aura-2-carina-es")
    assert not voices.valid_standard("hi", "aura-2-thalia-en")
    assert voices.clean_standard({"es": "aura-2-carina-es", "en": "evil"}) == {"es": "aura-2-carina-es"}


def test_zone_changes_the_deepgram_host_and_the_english_default(monkeypatch):
    monkeypatch.delenv("DEEPGRAM_HOST", raising=False)
    monkeypatch.setattr(voices, "DEFAULT_ZONE", "india")
    assert voices.deepgram_host() == "api.in.deepgram.com" and voices.default_standard("en") == voices.STANDARD_DEFAULTS["en"]
    monkeypatch.setattr(voices, "DEFAULT_ZONE", "us")
    assert voices.deepgram_host() == "api.us.deepgram.com" and voices.default_standard("en") == "aura-2-thalia-en"
    assert voices.default_standard("hi").startswith("flux-") and voices.default_standard("ml") == voices.STANDARD_DEFAULTS["ml"]  # US zone: Deepgram wherever it has the language; Sarvam where it has not
    monkeypatch.setenv("DEEPGRAM_HOST", "example.test")
    assert voices.deepgram_host() == "example.test"


def test_the_voice_chain_puts_deepgram_first_for_spanish_and_for_a_chosen_english_us_voice(monkeypatch):
    import bot

    monkeypatch.setenv("DEEPGRAM_API_KEY", "x")
    monkeypatch.setenv("SARVAM_API_KEY", "y")
    names = lambda svc: [type(s).__name__ for s in svc.services]  # noqa: E731
    assert names(bot.build_tts("es"))[0] == "MultiVoiceDeepgramTTSService"
    assert names(bot.build_tts("hi"))[0] == "MultiVoiceSarvamTTSService"
    assert names(bot.build_tts("en"))[0] == "MultiVoiceSarvamTTSService"

    class Seat:  # only what the chooser reads
        room = None
        voices = {"en": "aura-2-thalia-en"}

    assert names(bot.build_tts("en", Seat()))[0] == "MultiVoiceDeepgramTTSService"
    assert bot.sarvam_voice_for("en", "bulbul:v4-flash", Seat()) != "aura-2-thalia-en"  # never sent to Sarvam


def test_us_zone_hears_indian_languages_with_deepgram_and_one_device_is_heard_like_two(monkeypatch):
    import bot

    monkeypatch.setenv("DEEPGRAM_API_KEY", "x")
    monkeypatch.setattr(bot.voice_catalog, "DEFAULT_ZONE", "us")
    assert bot._provider_for_language("hi", "room") == "deepgram"
    assert bot._provider_for_language("pa", "room") == "deepgram"  # update GV: Deepgram's Nova-3 list names Punjabi and Odia, so the US zone gives them to Deepgram
    monkeypatch.setattr(bot.voice_catalog, "DEFAULT_ZONE", "india")
    monkeypatch.setattr(bot, "SARVAM_KEY", "y")
    monkeypatch.setattr(bot, "STT_TELUGU_PROVIDER", "sarvam")
    assert bot._provider_for_language("te", "room") == "sarvam"  # India zone: Sarvam hears Telugu


def test_the_page_sends_multi_and_one_way():
    from pathlib import Path

    app = (Path(__file__).resolve().parents[1] / "frontend" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "multi: multiRef.current" in app and '"multi_off"' in app
    assert 'mode: modeRef.current === "room" ? "room" : "solo"' in app


def test_us_zone_offers_deepgram_where_it_has_the_language_and_sarvam_where_it_has_not(monkeypatch):
    monkeypatch.setattr(voices, "DEFAULT_ZONE", "us")
    cat = voices.catalog()["standard"]
    assert {v["provider"] for v in cat["hi"]} == {"deepgram"} and any(v["id"].startswith("flux-") for v in cat["hi"])
    assert {v["provider"] for v in cat["ml"]} == {"sarvam"} and {v["provider"] for v in cat["en"]} == {"sarvam", "deepgram"}
    assert voices.valid_standard("hi", "flux-anjali-hi") and not voices.valid_standard("hi", "aparna_hi_customer")
    monkeypatch.setattr(voices, "DEFAULT_ZONE", "india")
    assert voices.valid_standard("hi", "aparna_hi_customer") and not voices.valid_standard("hi", "flux-anjali-hi")


def test_a_language_deepgram_refuses_is_not_offered_and_a_network_error_changes_nothing(monkeypatch):
    import asyncio

    monkeypatch.setenv("DEEPGRAM_API_KEY", "x")
    monkeypatch.setattr(voices, "DEFAULT_ZONE", "us")

    class Resp:
        def __init__(self, status, body=b"x" * 3000):
            self.status, self._b = status, body

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def read(self):
            return self._b

    class Session:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        def post(self, url, **k):
            assert "api.us.deepgram.com" in url  # only the zone's own endpoint
            if "-ta" in url:
                return Resp(403)
            if "-te" in url:
                raise OSError("down")
            return Resp(200)

    import aiohttp

    monkeypatch.setattr(aiohttp, "ClientSession", Session)
    try:
        res = asyncio.run(voices.deepgram_check())
        assert res["ta"] == 403 and res["hi"] == 200 and res["te"] == "OSError"
        cat = voices.catalog()["standard"]
        assert {v["provider"] for v in cat["ta"]} == {"sarvam"}        # refused: Sarvam speaks Tamil instead
        assert {v["provider"] for v in cat["te"]} == {"deepgram"}      # a network error is not a refusal
        assert not voices.deepgram_ok("ta") and voices.deepgram_ok("te")
    finally:
        [s.clear() for s in voices._dg_failed.values()]


def test_us_zone_speaks_english_with_deepgram_by_default_and_hindi_too(monkeypatch):
    import bot

    monkeypatch.setenv("DEEPGRAM_API_KEY", "x")
    monkeypatch.setenv("SARVAM_API_KEY", "y")
    monkeypatch.setattr(voices, "DEFAULT_ZONE", "us")
    first = lambda lang, seat=None: type(bot.build_tts(lang, seat).services[0]).__name__  # noqa: E731
    assert first("en") == "MultiVoiceDeepgramTTSService" and first("hi") == "MultiVoiceDeepgramTTSService"
    assert first("ml") == "MultiVoiceSarvamTTSService"  # Deepgram has no Malayalam: Sarvam speaks it

    class Seat:
        room = None
        voices = {"en": "aparna_en_companion"}

    assert first("en", Seat()) == "MultiVoiceSarvamTTSService"  # English India chosen in the US zone
    monkeypatch.setattr(voices, "DEFAULT_ZONE", "india")
    assert first("hi") == "MultiVoiceSarvamTTSService" and first("ru") == "MultiVoiceDeepgramTTSService" and first("en") == "MultiVoiceSarvamTTSService"


def test_the_zone_of_one_call_never_leaks_into_another():
    import asyncio

    async def call(z):
        voices.set_zone(z)
        await asyncio.sleep(0)
        return voices.zone(), voices.deepgram_host(), {v["provider"] for v in voices.catalog()["standard"]["hi"]}

    async def both():
        return await asyncio.gather(asyncio.create_task(call("us")), asyncio.create_task(call("india")), asyncio.create_task(call("nonsense")))

    us, india, junk = asyncio.run(both())
    assert us == ("us", "api.us.deepgram.com", {"deepgram"})
    assert india == ("india", "api.in.deepgram.com", {"sarvam"})
    assert junk[0] == voices.DEFAULT_ZONE  # an unknown value is ignored


def test_deepgram_check_page_without_a_key_says_so(monkeypatch):
    import asyncio

    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    voices._probe_cache.clear()
    out = asyncio.run(voices.deepgram_probe("us"))
    assert out["key_on_server"] is False and out["verdict"].startswith("NO KEY") and out["host"] == "api.us.deepgram.com"


def test_deepgram_check_route_answers_json(monkeypatch):
    import asyncio, json as _json

    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    voices._probe_cache.clear()
    sent = []

    async def send(m):
        sent.append(m)

    async def app(scope, receive, send):
        raise AssertionError("must not pass on")

    scope = {"type": "http", "method": "GET", "path": "/deepgram-check", "query_string": b"zone=india", "headers": []}
    asyncio.run(voices.VoiceRoutes(app)(scope, None, send))
    assert sent[0]["status"] == 200
    assert _json.loads(sent[1]["body"])["zone"] == "india"


def _chain(lang, zone, monkeypatch):
    import asyncio
    import bot

    monkeypatch.delenv("TTS_ORDER", raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", "FAKE-TEST-VALUE")
    monkeypatch.setenv("DEEPGRAM_API_KEY", "FAKE-TEST-VALUE")
    voices.set_zone(zone)

    async def build():
        v = bot.build_tts(lang)
        return [type(x).__name__ for x in getattr(v, "services", [v])]

    return asyncio.run(build())


def test_voice_chain_follows_the_zone_and_ends_with_edge_for_every_language(monkeypatch):
    import languages

    for code in languages.LANGUAGES:
        for z in ("india", "us"):
            chain = _chain(code, z, monkeypatch)
            assert chain[-1] == "EdgeTTSService" and len(chain) == 2 and not any("Piper" in n for n in chain), (code, z, chain)
    assert "Sarvam" in _chain("te", "india", monkeypatch)[0] and "Deepgram" in _chain("te", "us", monkeypatch)[0]
    assert "Deepgram" in _chain("fr", "india", monkeypatch)[0] and "Deepgram" in _chain("fr", "us", monkeypatch)[0]
    assert "Sarvam" in _chain("ml", "us", monkeypatch)[0] and "Sarvam" in _chain("pa", "us", monkeypatch)[0]
    assert "Deepgram" in _chain("ur", "india", monkeypatch)[0]


def test_who_hears_and_speaks_each_language_matches_the_official_lists(monkeypatch):
    """Update GU. Lists read from the vendors' own pages on 28 Dec 2026: Sarvam Bulbul speaks 10 Indian languages + English; Deepgram Flux TTS
    and Aura-2 speak the languages below; Nova-3 hears all of the app's languages. Rule: India = Sarvam where it has the language, else Deepgram; US = the reverse."""
    import bot
    import languages

    monkeypatch.setenv("SARVAM_API_KEY", "FAKE-TEST-VALUE")
    monkeypatch.setenv("DEEPGRAM_API_KEY", "FAKE-TEST-VALUE")
    sarvam_speaks = set("hi bn ta te kn ml mr gu pa or en".split())
    deepgram_speaks = set("en es nl fr de it ja bn bg ca zh hr cs da et fi el gu hi hu id kn ko lv lt ms mr no pl pt ro ru sk sl sv tl ta te tr uk ur vi".split())
    for code in languages.LANGUAGES:
        voices.set_zone("india")
        india = voices.zone_providers(code)[0] if code != "en" else "sarvam"
        assert india == ("sarvam" if code in sarvam_speaks else "deepgram"), code
        voices.set_zone("us")
        us = voices.zone_providers(code)[0] if code != "en" else "deepgram"
        assert us == ("deepgram" if code in deepgram_speaks else "sarvam"), code
        assert bot.provider_for_language(code, "room") == "deepgram", code  # every language of the app is in Deepgram's Nova-3 list
    assert set(voices.catalog()["standard"]) == set(languages.LANGUAGES)  # the same languages are offered in both zones
    voices.set_zone("india")
    assert set(voices.catalog()["standard"]) == set(languages.LANGUAGES)


def test_more_languages_is_heard_by_whisper_that_names_each_language():  # update HE
    import re
    src = open("bot.py").read()
    assert 'MULTI_WHISPER = os.getenv("MULTI_WHISPER", "1").lower()' in src
    assert re.search(r'elif multi and use_whisper and os.getenv\("GROQ_API_KEY"\):\s*#.*\n\s*provider = "groq"', src)
    assert re.search(r'if multi and not use_whisper and os.getenv\("DEEPGRAM_API_KEY"\).*\n(?:\s*#.*\n)*\s*provider = "deepgram"', src)
    assert "stt.fixed = None if (body_mode == \"pair\" or multi)" in src
    assert "keep_detecting" in src


def test_more_languages_gate_translates_everything_into_the_right_card_but_not_itself_or_unknown_languages():  # update HF
    from conversation import Hub, Seat
    hub = Hub()
    seat = Seat(lang="en", hears="hi", auto=False)
    seat.multi = True
    assert hub.blocked(seat, "te") is None  # Telugu spoken: goes into Hindi
    assert hub.blocked(seat, "ko") is None  # Korean is a language we have: goes into Hindi
    assert hub.blocked(seat, "hi") == "same" and hub.target(seat, "hi") == "hi"  # one way: Hindi spoken while Hindi is the right card is already Hindi: nothing to translate, never turned back into English
    assert hub.blocked(seat, "sw") == "other_language"  # Swahili: we have no voice or listener: the "sorry" alert
    seat.multi = False
    assert hub.blocked(seat, "sw") is None  # the switch off: unchanged behaviour


def test_deepgram_multi_check_without_a_key_says_so_and_never_shows_a_key(monkeypatch):  # update HG
    import asyncio
    import voices
    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    voices._multi_cache.clear()
    out = asyncio.run(voices.deepgram_multi_probe("india"))
    assert out["key_on_server"] is False and out["verdict"].startswith("NO KEY")


def test_groq_whisper_warms_its_connection_when_the_call_starts():  # update HK
    src = open("bot.py").read()
    assert "async def warm(self)" in src and "asyncio.create_task(stt.warm())" in src


def test_warm_up_never_raises_when_groq_is_unreachable():
    import asyncio

    import bot

    stt = bot.AutoLanguageGroqSTT.__new__(bot.AutoLanguageGroqSTT)

    async def boom(audio, language):
        raise RuntimeError("no network")

    stt._call = boom
    asyncio.run(stt.warm())


def test_multi_whisper_keeps_the_name_of_a_language_we_do_not_have():  # update HL
    import asyncio
    from types import SimpleNamespace

    import bot

    stt = bot.AutoLanguageGroqSTT.__new__(bot.AutoLanguageGroqSTT)
    stt.fixed, stt.force, stt.pair, stt.multi = None, None, ("en", "hi"), True

    async def fake(audio, language):
        return SimpleNamespace(text="สวัสดี", language="thai", segments=[])

    stt._call = fake
    asyncio.run(stt._transcribe(b"x"))
    assert stt.detected == "thai"
    stt.multi = False
    asyncio.run(stt._transcribe(b"x"))
    assert stt.detected is None


def test_a_language_we_do_not_have_is_refused_with_the_alert_not_translated():
    from conversation import Hub, Seat

    hub = Hub()
    seat = Seat()
    seat.room, seat.multi, seat.auto, seat.lang, seat.hears = None, True, False, "en", "hi"
    assert hub.blocked(seat, "thai") == "other_language"
    assert hub.blocked(seat, "ko") is None


def test_english_accent_voices_exist_on_the_server_and_carry_their_accent():  # update HM
    import re

    import voices

    en = {r[0]: r for r in voices._DEEPGRAM["en"]}
    js = open("frontend/src/languages.js").read()
    ids = set(re.findall(r'"(aura-2-[a-z]+-en)"', js))
    assert {"aura-2-thalia-en", "aura-2-pandora-en", "aura-2-draco-en", "aura-2-theia-en", "aura-2-hyperion-en", "aura-2-amalthea-en", "aura-2-apollo-en"} <= ids
    for vid in ids:
        assert vid in en, f"{vid} is offered by the page but not by the server"
    assert en["aura-2-pandora-en"][2] == "British" and en["aura-2-theia-en"][2] == "Australian" and en["aura-2-amalthea-en"][2] == "Filipino"
    assert en["aura-2-thalia-en"][2] == "American"
    assert voices.DEEPGRAM_DEFAULTS["en"]["f"] == "aura-2-thalia-en"  # the recommended voice is still the same


def test_noise_filter_is_off_by_default_and_applied_quickly():  # update HM
    src = open("frontend/src/App.jsx").read()
    assert 'localStorage.getItem("micFilter3") === "1"' in src
    assert "setTimeout(apply, 300)" in src
