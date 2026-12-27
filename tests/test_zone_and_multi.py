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
    assert bot._provider_for_language("pa", "room") != "deepgram"  # Punjabi is not trusted on Deepgram: Sarvam keeps it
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
