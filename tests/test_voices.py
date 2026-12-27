"""Update FJ: voice choice and preview. Fakes only: no network, no real vendor call."""
import asyncio
import json
import os

import pytest

import voices


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    voices._bad.clear()
    monkeypatch.setenv("VOICE_PREVIEW_DIR", str(tmp_path / "cache"))
    for name in ("VOICE_PREVIEW", "GEMINI_PREVIEW", "GEMINI_VOICE", "SARVAM_VOICE_EN", "SARVAM_VOICE_HI", "SARVAM_VOICE_TE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", "x")
    monkeypatch.setenv("VOICE_DISCOVERY", "0")
    monkeypatch.setenv("CLONE_DIR", str(tmp_path / "clone"))
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    yield
    voices._bad.clear()


# --- the whitelist -----------------------------------------------------------------------------------------------------
def test_only_names_on_the_list_are_kept():
    got = voices.clean_standard({"hi": "shubh_hi_customer", "en": "evil; drop table", "te": "aparna_en_companion", "xx": "aparna_en_companion", 5: "x"})
    assert got == {"hi": "shubh_hi_customer"}  # a voice of another language is not accepted either
    assert voices.clean_standard("nonsense") == {} and voices.clean_standard(None) == {}
    assert voices.clean_live("Puck") == "Puck" and voices.clean_live("copy") == "copy"
    assert voices.clean_live("puck") is None and voices.clean_live("../../x") is None and voices.clean_live("") is None and voices.clean_live(None) is None


def test_defaults_are_todays_voices(monkeypatch):
    assert [voices.default_standard(x) for x in ("en", "hi", "te")] == ["aparna_en_companion", "aparna_hi_customer", "kavitha_te_conversation"]
    assert voices.default_live() == "copy"
    monkeypatch.setenv("GEMINI_VOICE", "Kore")
    assert voices.default_live() == "Kore"
    monkeypatch.setenv("SARVAM_VOICE_HI", "shubh_hi_customer")
    assert voices.default_standard("hi") == "shubh_hi_customer"


def test_every_default_is_in_the_catalog_and_the_catalog_has_no_invented_gender():
    cat = voices.catalog()
    assert set(voices.SARVAM_CODES) <= set(cat["standard"]) and set(cat["standard"]) == set(voices.STANDARD_LANGS) and len(voices.STANDARD_LANGS) == 45  # update GQ: the eleven Sarvam languages and every language Deepgram (Aura-2 or Flux) speaks
    for lang in voices.STANDARD_LANGS:
        ids = [v["id"] for v in cat["standard"][lang]]
        assert any(v["gender"] in ("female", "male") for v in cat["standard"][lang]) or lang in ("pa",)
        assert cat["standard"][lang], lang  # (some Deepgram languages have only one kind of voice)
        assert lang in voices.SAMPLES
        assert voices.default_standard(lang) in ids
        assert len(ids) == len(set(ids)) and all(i.split("_")[1] == lang for i in ids if not i.startswith(("aura-2-", "flux-")))  # name_language_style (Deepgram ids are aura-2-name-lang)
        assert sum(v["default"] for v in cat["standard"][lang]) == 1
    assert len(cat["live"]) == 31 and cat["live"][0]["id"] == "copy" and {v["gender"] for v in cat["live"][1:]} == {"female", "male"} and sum(v["default"] for v in cat["live"]) == 1
    genders = {v["id"]: v["gender"] for rows in cat["standard"].values() for v in rows}
    assert genders["sunny_en_social"] == "male" and genders["aparna_en_companion"] == "female" and genders["aparna_hi_customer"] == "female" and genders["shubh_hi_customer"] == "male"
    assert genders["harpreet_pa_narration"] == ""  # an unclear name gets no gender rather than a guess


def test_a_refused_voice_is_dropped_and_not_offered_again():
    voices.mark_bad("sarvam", "shubh_hi_customer")
    assert voices.clean_standard({"hi": "shubh_hi_customer"}, log=False) == {}
    assert "shubh_hi_customer" not in [v["id"] for v in voices.catalog()["standard"]["hi"]]
    voices.mark_bad("gemini", "Puck")
    assert voices.clean_live("Puck", log=False) is None and "Puck" not in [v["id"] for v in voices.catalog()["live"]]


# --- who hears which voice ----------------------------------------------------------------------------------------------
class FakeSeat:
    def __init__(self, voices=None, live=None, room=None):
        self.voices, self.live_voice, self.room = voices or {}, live, room


class FakeHub:
    def __init__(self, partner=None):
        self._p = partner

    def partner(self, seat):
        return self._p


def test_in_a_room_the_listener_chooses_the_voice():
    speaker, listener = FakeSeat({"hi": "shubh_hi_customer"}, room="r"), FakeSeat({"hi": "shubh_hi_customer"}, live="Puck", room="r")
    hub = FakeHub(listener)
    assert voices.chosen_standard(speaker, hub, "hi") == "shubh_hi_customer"  # the other person's choice, made in the speaker's pipeline
    assert voices.chosen_live(speaker, hub) == "Puck"
    solo = FakeSeat({"hi": "shubh_hi_customer"})
    assert voices.chosen_standard(solo, FakeHub(None), "hi") == "shubh_hi_customer" and voices.chosen_standard(solo, FakeHub(None), "en") is None
    assert voices.chosen_live(solo, FakeHub(None)) == "copy"


# --- the Sarvam voice in a call -------------------------------------------------------------------------------------------
def test_the_users_voice_follows_the_language_and_beats_the_environment(monkeypatch):
    import bot
    from pipecat.services.sarvam.tts import SarvamTTSService
    from pipecat.transcriptions.language import Language

    monkeypatch.setattr(bot, "SARVAM_MODEL", "bulbul:v4-flash")
    seat = bot.Seat(lang="en", hears="hi")
    seat.voices = {"hi": "shubh_hi_customer"}
    monkeypatch.setenv("SARVAM_VOICE_TE", "tarun_te_narration")
    assert bot.sarvam_voice_for("hi", None, seat) == "shubh_hi_customer"
    assert bot.sarvam_voice_for("en", None, seat) == "aparna_en_companion"  # nothing chosen for English: default
    assert bot.sarvam_voice_for("te", None, seat) == "tarun_te_narration"  # nothing chosen: the environment still decides
    assert bot.sarvam_voice_for("hi", "bulbul:v3", seat) == "shubh"  # the old model keeps its one voice

    svc = bot.make_sarvam_voice("key", "en", Language.EN_IN, seat)
    sent = []

    async def fake_send():
        sent.append(svc._settings.voice)

    svc._send_config = fake_send
    asyncio.run(svc._update_settings(SarvamTTSService.Settings(language=Language.HI_IN)))
    assert svc._settings.voice == "shubh_hi_customer"  # the language changed: the voice follows, and it is the chosen one
    asyncio.run(svc._update_settings(SarvamTTSService.Settings(language=Language.EN_IN)))
    assert svc._settings.voice == "aparna_en_companion"
    asyncio.run(svc._update_settings(SarvamTTSService.Settings(language=Language.HI_IN)))
    assert svc._settings.voice == "shubh_hi_customer"


def test_a_voice_chosen_during_the_call_starts_with_the_next_sentence_not_inside_one(monkeypatch):
    import bot
    from pipecat.services.sarvam.tts import SarvamTTSService
    from pipecat.transcriptions.language import Language

    monkeypatch.setattr(bot, "SARVAM_MODEL", "bulbul:v4-flash")
    seat = bot.Seat(lang="en", hears="hi")
    svc = bot.make_sarvam_voice("key", "hi", Language.HI_IN, seat)
    assert svc._settings.voice == "aparna_hi_customer"
    sent = []

    async def fake_send():
        sent.append(svc._settings.voice)

    svc._send_config = fake_send

    async def parent_run(self, text, context_id):  # what the real service would do, replaced by a fake
        yield (svc._settings.voice, text, context_id)

    monkeypatch.setattr(SarvamTTSService, "run_tts", parent_run)

    async def speak(text, ctx):
        return [f async for f in svc.run_tts(text, ctx)]

    assert asyncio.run(speak("one", "c1")) == [("aparna_hi_customer", "one", "c1")]
    seat.voices = {"hi": "shubh_hi_customer"}  # the person picks a voice now
    assert asyncio.run(speak("one b", "c1")) == [("aparna_hi_customer", "one b", "c1")]  # same sentence: not changed in the middle
    assert asyncio.run(speak("two", "c2")) == [("shubh_hi_customer", "two", "c2")]  # the next sentence: changed
    assert sent == ["shubh_hi_customer"]


def test_a_voice_the_service_refuses_falls_back_to_the_default_and_never_to_silence(monkeypatch):
    import bot
    from pipecat.services.sarvam.tts import SarvamTTSService
    from pipecat.transcriptions.language import Language

    monkeypatch.setattr(bot, "SARVAM_MODEL", "bulbul:v4-flash")
    seat = bot.Seat(lang="en", hears="hi")
    seat.voices = {"hi": "shubh_hi_customer"}
    svc = bot.make_sarvam_voice("key", "hi", Language.HI_IN, seat)
    assert svc._settings.voice == "shubh_hi_customer"
    pushed = []

    async def fake_super_push(self, error_msg, *a, **k):
        pushed.append(error_msg)

    monkeypatch.setattr(SarvamTTSService, "push_error", fake_super_push)
    asyncio.run(svc.push_error("TTS Error: Invalid speaker 'shubh_hi_customer'. Valid speakers are: ..."))
    assert pushed  # the error still travels on, so the backup voice speaks this sentence
    assert voices.is_bad("sarvam", "shubh_hi_customer")
    assert bot.sarvam_voice_for("hi", None, seat) == "aparna_hi_customer"  # and the default voice is used from now on
    assert asyncio.run(_chosen(seat)) == {}  # the choice is not accepted any more either


async def _chosen(seat):
    return voices.clean_standard(seat.voices, log=False)


def test_an_unrelated_error_does_not_blame_the_voice(monkeypatch):
    import bot
    from pipecat.services.sarvam.tts import SarvamTTSService
    from pipecat.transcriptions.language import Language

    seat = bot.Seat(lang="en", hears="hi")
    svc = bot.make_sarvam_voice("key", "hi", Language.HI_IN, seat)

    async def fake_super_push(self, error_msg, *a, **k):
        return None

    monkeypatch.setattr(SarvamTTSService, "push_error", fake_super_push)
    asyncio.run(svc.push_error("TTS Error: rate limit reached"))
    assert not voices._bad


# --- Live voice -----------------------------------------------------------------------------------------------------------
def test_live_voice_is_read_at_every_new_connection(monkeypatch):
    import direct
    from google import genai

    seen = []

    class Conn:
        async def __aenter__(self):
            return "session"

        async def __aexit__(self, *a):
            return False

    class Client:
        def __init__(self, **k):
            class L:
                def connect(self2, model, config):
                    seen.append(config.speech_config.voice_config.prebuilt_voice_config.voice_name if config.speech_config else None)
                    return Conn()

            class A:
                live = L()

            self.aio = A()

    monkeypatch.setattr(genai, "Client", Client)
    current = {"v": "copy"}
    open_session = direct.google_sessions("k", "gemini-4-live-translate", lambda: current["v"], False)

    async def go():
        for v in ("copy", "Kore", "copy", None):
            current["v"] = v
            async with open_session("hi"):
                pass

    asyncio.run(go())
    assert seen == [None, "Kore", None, None]  # read when each connection opens: a choice made in between is used by the next one


def test_a_live_voice_google_refuses_is_dropped_for_the_default():
    import direct

    voices.clean_live("Puck")  # on the list
    attempts = []

    class Boom:
        async def __aenter__(self):
            raise RuntimeError("400 INVALID_ARGUMENT: unknown voice name")

        async def __aexit__(self, *a):
            return False

    class Fine:
        async def __aenter__(self):
            return "session"

        async def __aexit__(self, *a):
            return False

    chosen = {"v": "Puck"}
    state = {}

    def make(hinted, voiced=False):
        name = chosen["v"] if voiced and not voices.is_bad("gemini", chosen["v"]) else None
        state["last_voice"] = name
        attempts.append(name)
        return Boom() if name == "Puck" else Fine()

    async def go():
        cm = direct.HintedConnect(make, False, state, voiced=True)
        return await cm.__aenter__()

    assert asyncio.run(go()) == "session"
    assert attempts == ["Puck", None]  # refused once, then the connection opened without that voice
    assert voices.is_bad("gemini", "Puck") and state.get("voice", True) is not False  # the default voice is not blamed for the person's choice


# --- previews ---------------------------------------------------------------------------------------------------------------
class Counter:
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    async def sarvam(self, voice, lang, text):
        self.calls.append(("sarvam", voice, lang, text))
        if self.fail:
            raise voices.PreviewError(self.fail, "x")
        return b"ID3-fake-mp3", "audio/mpeg"

    async def gemini(self, voice, lang, text):
        self.calls.append(("gemini", voice, lang, text))
        return b"RIFFfake", "audio/wav"


def make_previewer(tmp_path, counter, **kw):
    clock = kw.pop("clock", None) or (lambda: 1_800_000_000.0)
    return voices.Previewer(cache_dir=tmp_path / "pv", sarvam=counter.sarvam, gemini=counter.gemini, clock=clock, **kw)


def test_a_preview_is_made_once_and_then_served_from_disk(tmp_path):
    c = Counter()
    p = make_previewer(tmp_path, c)
    first = asyncio.run(p.get("standard", "hi", "shubh_hi_customer", "1.1.1.1"))
    second = asyncio.run(p.get("standard", "hi", "shubh_hi_customer", "2.2.2.2"))
    assert first.status == second.status == 200 and first.body == second.body == b"ID3-fake-mp3"
    assert len(c.calls) == 1  # the second play cost nothing
    assert c.calls[0][3] == voices.SAMPLES["hi"] and len(voices.SAMPLES["en"]) < 60
    again = make_previewer(tmp_path, c)  # a new Previewer (a restart) finds the file on disk
    assert asyncio.run(again.get("standard", "hi", "shubh_hi_customer", "3.3.3.3")).status == 200 and len(c.calls) == 1


def test_two_people_pressing_the_same_preview_at_once_make_it_once(tmp_path):
    c = Counter()
    p = make_previewer(tmp_path, c, per_ip_per_min=50)

    async def both():
        return await asyncio.gather(*[p.get("standard", "te", "kavitha_te_conversation", f"ip{i}") for i in range(4)])

    assert [r.status for r in asyncio.run(both())] == [200] * 4 and len(c.calls) == 1


def test_a_name_not_on_the_list_never_reaches_a_vendor(tmp_path):
    c = Counter()
    p = make_previewer(tmp_path, c)
    for engine, lang, voice in (("standard", "hi", "shubh"), ("standard", "hi", "aparna_en_companion"), ("standard", "xx", "shubh_hi_customer"), ("live", "en", "copy"), ("live", "en", "nope"), ("other", "en", "Puck")):
        r = asyncio.run(p.get(engine, lang, voice, "ip"))
        assert r.status == 400, (engine, lang, voice)
    assert c.calls == []


def test_a_per_address_limit(tmp_path):
    c = Counter()
    p = make_previewer(tmp_path, c, per_ip_per_min=3, daily_max=100)
    codes = [asyncio.run(p.get("standard", "en", "aparna_en_companion", "9.9.9.9")).status for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    assert asyncio.run(p.get("standard", "en", "aparna_en_companion", "8.8.8.8")).status == 200  # another address is not affected
    assert len(c.calls) == 1


def test_the_daily_cap_counts_new_previews_only_and_survives_a_restart(tmp_path):
    c = Counter()
    now = {"t": 1_800_000_000.0}
    p = make_previewer(tmp_path, c, daily_max=2, per_ip_per_min=100, clock=lambda: now["t"])
    assert asyncio.run(p.get("standard", "en", "aparna_en_companion", "a")).status == 200
    assert asyncio.run(p.get("standard", "en", "sunny_en_social", "a")).status == 200
    r = asyncio.run(p.get("standard", "hi", "shubh_hi_customer", "a"))
    assert r.status == 429 and json.loads(r.body)["error"] == "daily_limit"
    assert asyncio.run(p.get("standard", "en", "aparna_en_companion", "a")).status == 200  # already stored: still free
    restarted = make_previewer(tmp_path, c, daily_max=2, per_ip_per_min=100, clock=lambda: now["t"])
    assert asyncio.run(restarted.get("standard", "hi", "shubh_hi_customer", "a")).status == 429  # the restart did not reset the count
    now["t"] += 86400
    assert asyncio.run(restarted.get("standard", "hi", "shubh_hi_customer", "a")).status == 200  # the next day
    assert len(c.calls) == 3


def test_previews_can_be_switched_off_and_need_a_key(tmp_path, monkeypatch):
    c = Counter()
    p = make_previewer(tmp_path, c)
    monkeypatch.setenv("VOICE_PREVIEW", "0")
    r = asyncio.run(p.get("standard", "en", "aparna_en_companion", "a"))
    assert r.status == 503 and json.loads(r.body)["error"] == "preview_off"
    assert voices.catalog()["preview"] == {"standard": False, "live": False}
    monkeypatch.delenv("VOICE_PREVIEW")
    monkeypatch.delenv("SARVAM_API_KEY")
    assert asyncio.run(p.get("standard", "en", "aparna_en_companion", "a")).status == 503
    assert asyncio.run(p.get("live", "en", "Puck", "a")).status == 200  # Gemini has its own key
    monkeypatch.setenv("GEMINI_PREVIEW", "0")
    assert asyncio.run(p.get("live", "en", "Kore", "a")).status == 503
    assert c.calls == [("gemini", "Puck", "en", voices.SAMPLES["en"])]


def test_a_voice_the_vendor_refuses_is_remembered_and_not_stored(tmp_path):
    c = Counter(fail=400)
    p = make_previewer(tmp_path, c, per_ip_per_min=100)
    r = asyncio.run(p.get("standard", "hi", "shubh_hi_customer", "a"))
    assert r.status == 502 and json.loads(r.body)["error"] == "voice_refused"
    assert voices.is_bad("sarvam", "shubh_hi_customer")
    assert asyncio.run(p.get("standard", "hi", "shubh_hi_customer", "a")).status == 400  # no second try, no second charge
    assert len(c.calls) == 1 and not list((tmp_path / "pv").glob("*.audio"))


def test_payment_and_network_errors_do_not_blame_the_voice_or_repeat_forever(tmp_path):
    c = Counter(fail=402)
    p = make_previewer(tmp_path, c, per_ip_per_min=100, daily_max=2)
    assert asyncio.run(p.get("standard", "en", "aparna_en_companion", "a")).status == 503
    assert not voices.is_bad("sarvam", "aparna_en_companion")
    asyncio.run(p.get("standard", "en", "aparna_en_companion", "a"))
    assert asyncio.run(p.get("standard", "en", "aparna_en_companion", "a")).status == 429  # failing calls count too: it cannot loop on a failing paid service


def test_the_http_routes(tmp_path):
    c = Counter()
    sent = []

    async def app(scope, receive, send):
        sent.append(("passed", scope["path"]))

    mw = voices.VoiceRoutes(app, previewer=make_previewer(tmp_path, c))

    async def call(path, query=b"", method="GET", headers=()):
        out = []

        async def send(msg):
            out.append(msg)

        await mw({"type": "http", "method": method, "path": path, "query_string": query, "headers": list(headers), "client": ("5.5.5.5", 1)}, None, send)
        return out

    out = asyncio.run(call("/voices"))
    assert out[0]["status"] == 200 and json.loads(out[1]["body"])["standard"]["hi"]
    out = asyncio.run(call("/voice-preview", b"engine=standard&lang=hi&voice=shubh_hi_customer"))
    assert out[0]["status"] == 200 and out[1]["body"] == b"ID3-fake-mp3" and dict(out[0]["headers"])[b"content-type"] == b"audio/mpeg"
    out = asyncio.run(call("/voice-preview", b"engine=standard&lang=hi&voice=bad%20name"))
    assert out[0]["status"] == 400 and dict(out[0]["headers"])[b"cache-control"] == b"no-store"
    asyncio.run(call("/health"))
    assert sent == [("passed", "/health")]
    out = asyncio.run(call("/voices", method="POST"))
    assert sent[-1] == ("passed", "/voices")  # only GET and HEAD are answered here


def test_no_key_is_ever_in_an_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "gsk_secretsecret")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSecretSecret")
    body = json.dumps(voices.catalog())
    assert "secret" not in body.lower() and "gsk_" not in body and "AIza" not in body


def test_wav_header_is_valid():
    wav = voices.wav_from_pcm(b"\x00\x01" * 100, 24000)
    assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE" and len(wav) == 44 + 200


# --- the page's messages ----------------------------------------------------------------------------------------------------
def test_body_choices_are_cleaned_and_reported_in_the_developer_info(monkeypatch):
    import bot

    seat = bot.Seat(lang="en", hears="hi")
    seat.voices = voices.clean_standard({"hi": "shubh_hi_customer", "te": "nonsense"}, log=False)
    info = bot.pipeline_info(seat, "deepgram", False, None, "m")
    assert info["voices"]["standard"]["hi"] == "shubh_hi_customer" and info["voices"]["standard"]["en"] == "aparna_en_companion"
    assert info["voices"]["chosen"] == ["hi"]
    seat.live_voice = "Puck"
    live = bot.pipeline_info(seat, "gemini", True, None, "m")
    assert live["voices"] == {"live": "Puck", "chosen": True}
    seat.live_voice = None
    assert bot.pipeline_info(seat, "gemini", True, None, "m")["voices"] == {"live": "copy", "chosen": False}


def test_set_voice_message_rules():
    seat = FakeSeat()
    assert voices.apply_set_voice(seat, False, {"engine": "standard", "lang": "hi", "voice": "shubh_hi_customer"}) == (True, {"ok": True, "applies": "next_sentence", "lang": "hi", "voice": "shubh_hi_customer"})
    assert seat.voices == {"hi": "shubh_hi_customer"}
    ok, _ = voices.apply_set_voice(seat, False, {"engine": "standard", "lang": "en", "voice": "sunny_en_social"})
    assert ok and seat.voices == {"hi": "shubh_hi_customer", "en": "sunny_en_social"}  # one choice per language, the others stay
    assert voices.apply_set_voice(seat, False, {"engine": "standard", "lang": "hi", "voice": "shubh"}) == (False, "unknown_voice")
    assert voices.apply_set_voice(seat, False, {"engine": "standard", "lang": "te", "voice": "shubh_hi_customer"}) == (False, "unknown_voice")
    assert voices.apply_set_voice(seat, False, {"engine": "live", "voice": "Puck"}) == (False, "wrong_engine")  # a Standard call cannot take a Live voice
    assert voices.apply_set_voice(seat, True, {"engine": "standard", "lang": "hi", "voice": "shubh_hi_customer"}) == (False, "wrong_engine")
    assert voices.apply_set_voice(seat, True, {"engine": "live", "voice": "Puck"}) == (True, {"ok": True, "applies": "next_sentence", "voice": "Puck"})
    assert seat.live_voice == "Puck"
    assert voices.apply_set_voice(seat, True, {"engine": "live", "voice": "Nobody"}) == (False, "unknown_voice") and seat.live_voice == "Puck"
    assert voices.apply_set_voice(seat, True, {"engine": "live", "voice": "copy"})[0] and seat.live_voice == "copy"
    assert voices.apply_set_voice(seat, False, "garbage") == (False, "wrong_engine") and voices.apply_set_voice(seat, False, None) == (False, "wrong_engine")
