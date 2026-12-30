"""Update FK: voice copy (enrol once). Fakes only: no network, no real vendor call."""
import asyncio
import io
import json
import math
import struct
import wave

import pytest

import clone

VID = "svc-12345678-1234-1234-1234-123456789abc"
VID2 = "svc-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def make_wav(secs=13.0, rate=16000, amp=8000, channels=1, width=2):
    n = int(secs * rate)
    frames = b"".join(struct.pack("<h", int(amp * math.sin(i / 7))) for i in range(n)) if width == 2 else bytes([128 + (i % 50) for i in range(n)])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(frames * channels if channels == 1 else frames + frames)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.setenv("CLONE_DIR", str(tmp_path / "clone"))
    monkeypatch.setenv("SARVAM_API_KEY", "x")
    monkeypatch.setenv("VOICE_DISCOVERY", "0")
    for n in ("VOICE_CLONING", "CLONE_TTL_HOURS", "CLONE_DAILY_MAX", "CLONE_CALL_MAX_CHARS", "CLONE_MIN_SECS", "CLONE_MAX_SECS"):
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setattr(clone, "SERVICE", None)
    monkeypatch.setattr(clone, "_discovery_started", False)


class Vendor:
    def __init__(self, fail=None):
        self.created, self.deleted, self.spoken, self.fail = [], [], [], fail
        self.n = 0

    async def create(self, wav, name, lang):
        if self.fail:
            raise clone.VendorError(self.fail, "no")
        self.created.append((len(wav), name, lang))
        self.n += 1
        return VID if self.n == 1 else VID2

    async def delete(self, vid):
        if self.fail:
            raise clone.VendorError(self.fail, "no")
        self.deleted.append(vid)

    async def stream(self, vid, text, lang, codec="linear16", rate=24000):
        if self.fail:
            raise clone.VendorError(self.fail, "no")
        self.spoken.append((vid, text, lang, codec, rate))
        yield b"\x01\x02" * 50
        yield b"\x03"  # an odd byte: must be kept for the next chunk
        yield b"\x04" * 5


def svc(tmp_path, vendor=None, clock=None, **kw):
    v = vendor or Vendor()
    clock = clock or (lambda: 1_700_000_000.0)
    reg = clone.Registry(tmp_path / "reg", clock=clock)
    return clone.CloneService(registry=reg, create=v.create, delete=v.delete, stream=v.stream, clock=clock, **kw), v


# --- the recording -----------------------------------------------------------------------------------------------------
def test_a_good_recording_passes():
    ok, why, facts = clone.check_wav(make_wav(13))
    assert ok and why == "" and facts["secs"] == 13.0


@pytest.mark.parametrize("data,reason", [
    (make_wav(3), "too_short"),
    (make_wav(40), "too_long"),
    (make_wav(13, amp=5), "silent"),
    (make_wav(13, amp=0), "silent"),
    (make_wav(13, channels=2), "bad_audio"),
    (make_wav(13, width=1), "bad_audio"),
    (make_wav(13, rate=4000), "bad_audio"),
    (b"not a wav at all", "bad_audio"),
    (b"", "bad_audio"),
    (b"RIFF" + b"\x00" * 100, "bad_audio"),
], ids=["3s", "40s", "silent_5", "silent_0", "stereo", "8bit", "4khz", "not_a_wav", "empty", "riff_only"])  # (ids: a raw wav as the test name is longer than Windows allows in an environment variable)
def test_a_bad_recording_is_refused_before_anything_is_sent(data, reason):
    ok, why, _ = clone.check_wav(data)
    assert not ok and why == reason


def test_a_huge_file_is_refused(monkeypatch):
    monkeypatch.setenv("CLONE_MAX_BYTES", "1000")
    assert clone.check_wav(make_wav(10)) [1] == "too_big"


# --- making a copy -------------------------------------------------------------------------------------------------------
def test_consent_is_required_and_nothing_is_sent_without_it(tmp_path):
    s, v = svc(tmp_path)
    r = asyncio.run(s.create_voice(make_wav(), "hi", False))
    assert r.status == 400 and r.body["error"] == "no_consent" and v.created == []


def test_off_and_no_key(tmp_path, monkeypatch):
    s, v = svc(tmp_path)
    monkeypatch.setenv("VOICE_CLONING", "0")
    assert asyncio.run(s.create_voice(make_wav(), "hi", True)).body["error"] == "off"
    monkeypatch.delenv("VOICE_CLONING")
    monkeypatch.delenv("SARVAM_API_KEY")
    r = asyncio.run(s.create_voice(make_wav(), "hi", True))
    assert r.status == 503 and r.body["error"] == "no_key" and v.created == []
    assert clone.info()["enabled"] is False and clone.info()["reason"] == "no_key"


def test_a_good_copy_is_made_registered_and_the_token_is_not_stored(tmp_path):
    s, v = svc(tmp_path)
    r = asyncio.run(s.create_voice(make_wav(), "hi", True, "1.1.1.1"))
    assert r.status == 200 and r.body["voice_id"] == VID and r.body["language"] == "hi" and r.body["expires_in_hours"] == 24
    assert v.created[0][2] == "hi" and v.created[0][1].startswith("tv-")  # a random name: no personal data goes to the vendor
    token = r.body["delete_token"]
    raw = (tmp_path / "reg" / "registry.json").read_text()
    assert token not in raw and VID in raw
    assert s.registry.token_ok(VID, token) and not s.registry.token_ok(VID, "wrong")


def test_an_unknown_language_and_a_bad_recording_cost_nothing(tmp_path):
    s, v = svc(tmp_path)
    assert asyncio.run(s.create_voice(make_wav(), "fr", True)).status == 400
    assert asyncio.run(s.create_voice(make_wav(2), "hi", True)).body["error"] == "too_short"
    assert v.created == [] and s._counts()["created"] == 0


def test_three_per_hour_per_person_then_it_opens_again(tmp_path):
    now = [1_700_000_000.0]
    s, v = svc(tmp_path, clock=lambda: now[0])
    for _ in range(3):
        assert asyncio.run(s.create_voice(make_wav(), "en", True, "9.9.9.9")).status == 200
    assert asyncio.run(s.create_voice(make_wav(), "en", True, "9.9.9.9")).body["error"] == "slow_down"
    assert asyncio.run(s.create_voice(make_wav(), "en", True, "8.8.8.8")).status == 200  # someone else is not blocked
    now[0] += 3601
    assert asyncio.run(s.create_voice(make_wav(), "en", True, "9.9.9.9")).status == 200


def test_the_daily_limit_is_kept_across_a_restart(tmp_path):
    s, v = svc(tmp_path, daily_max=2)
    assert asyncio.run(s.create_voice(make_wav(), "en", True, "1.1.1.1")).status == 200
    assert asyncio.run(s.create_voice(make_wav(), "en", True, "2.2.2.2")).status == 200
    s2, v2 = svc(tmp_path, daily_max=2)  # a new server process, same folder
    r = asyncio.run(s2.create_voice(make_wav(), "en", True, "3.3.3.3"))
    assert r.status == 429 and r.body["error"] == "daily_limit" and v2.created == []


def test_a_vendor_failure_is_reported_and_still_counted(tmp_path):
    s, v = svc(tmp_path, Vendor(fail=402), daily_max=2)
    r = asyncio.run(s.create_voice(make_wav(), "en", True, "1.1.1.1"))
    assert r.status == 502 and r.body["error"] == "vendor_failed" and s.registry.count() == 0
    asyncio.run(s.create_voice(make_wav(), "en", True, "2.2.2.2"))
    assert asyncio.run(s.create_voice(make_wav(), "en", True, "3.3.3.3")).status == 429  # failing calls cannot loop on a paid service


# --- deleting -------------------------------------------------------------------------------------------------------------
def test_delete_needs_the_token(tmp_path):
    s, v = svc(tmp_path)
    token = asyncio.run(s.create_voice(make_wav(), "hi", True)).body["delete_token"]
    assert asyncio.run(s.delete_voice(VID, "wrong")).status == 403 and v.deleted == []
    assert asyncio.run(s.delete_voice("../../x", token)).status == 404
    assert asyncio.run(s.delete_voice(VID2, token)).status == 404
    assert asyncio.run(s.delete_voice(VID, token)).status == 200 and v.deleted == [VID] and not s.registry.has(VID)


def test_a_failed_delete_keeps_the_copy_on_the_list(tmp_path):
    s, v = svc(tmp_path)
    token = asyncio.run(s.create_voice(make_wav(), "hi", True)).body["delete_token"]
    v.fail = 500
    assert asyncio.run(s.delete_voice(VID, token)).status == 502 and s.registry.has(VID)


def test_old_copies_are_deleted_after_the_time_limit(tmp_path, monkeypatch):
    now = [1_700_000_000.0]
    s, v = svc(tmp_path, clock=lambda: now[0])
    asyncio.run(s.create_voice(make_wav(), "hi", True))
    assert asyncio.run(s.cleanup()) == 0
    now[0] += 24 * 3600 + 5
    assert asyncio.run(s.cleanup()) == 1 and v.deleted == [VID] and s.registry.count() == 0


def test_a_failing_cleanup_is_retried_then_given_up(tmp_path):
    now = [1_700_000_000.0]
    s, v = svc(tmp_path, clock=lambda: now[0])
    asyncio.run(s.create_voice(make_wav(), "hi", True))
    now[0] += 30 * 3600
    v.fail = 500
    for _ in range(4):
        assert asyncio.run(s.cleanup()) == 0 and s.registry.has(VID)
    asyncio.run(s.cleanup())
    assert not s.registry.has(VID)  # five tries, then it stops (and the log says to delete it by hand)


def test_ttl_follows_the_setting(monkeypatch):
    monkeypatch.setenv("CLONE_TTL_HOURS", "2")
    assert clone.info()["ttl_hours"] == 2 and "2 hours" in clone.info()["consent"]["en"]


# --- the page's fields ----------------------------------------------------------------------------------------------------
def test_only_copies_this_server_made_are_accepted(tmp_path):
    s, v = svc(tmp_path)
    asyncio.run(s.create_voice(make_wav(), "hi", True))
    assert clone.clean_clones({"hi": VID, "en": VID2, "te": "svc-bad", "fr": VID, "xx": None, "hi2": 5}, registry=s.registry, log=False) == {"hi": VID}
    assert clone.clean_clones("x", registry=s.registry) == {} and clone.clean_clones(None, registry=s.registry) == {}


def test_clones_are_ignored_when_cloning_is_off(tmp_path, monkeypatch):
    s, v = svc(tmp_path)
    asyncio.run(s.create_voice(make_wav(), "hi", True))
    monkeypatch.setenv("VOICE_CLONING", "0")
    assert clone.clean_clones({"hi": VID}, registry=s.registry) == {}


class FakeSeat:
    def __init__(self, lang="en", hears="hi", clones=None):
        self.lang, self.hears, self.clones = lang, hears, clones or {}


def test_set_voice_clone_switches_on_and_off(tmp_path, monkeypatch):
    s, v = svc(tmp_path)
    monkeypatch.setattr(clone, "SERVICE", s)
    asyncio.run(s.create_voice(make_wav(), "hi", True))
    seat = FakeSeat()
    ok, ans = clone.apply_clone(seat, {"engine": "standard", "clone": {"lang": "hi", "voice_id": VID}})
    assert ok and seat.clones == {"hi": VID} and ans["applies"] == "next_sentence"
    assert clone.apply_clone(seat, {"engine": "standard", "clone": {"lang": "hi", "voice_id": VID2}}) == (False, "unknown_voice")
    assert clone.apply_clone(seat, {"engine": "standard", "clone": {"lang": "zz", "voice_id": VID}}) == (False, "unknown_voice")
    assert clone.apply_clone(seat, {"engine": "live", "clone": {"lang": "hi", "voice_id": VID}}) == (False, "unknown_voice")
    ok, ans = clone.apply_clone(seat, {"engine": "standard", "clone": {"lang": "hi", "voice_id": None}})
    assert ok and seat.clones == {} and ans["clone"] is None


# --- who speaks with which copy -------------------------------------------------------------------------------------------
def test_the_copy_of_the_person_who_spoke_is_used_for_the_other_language():
    seat = FakeSeat("en", "hi", {"en": VID, "hi": VID2})
    assert clone.clone_for(seat, "hi") == (VID, "en")  # English was spoken: the English speaker's copy reads out the Hindi
    assert clone.clone_for(seat, "en") == (VID2, "hi")  # Hindi was spoken: the Hindi speaker's copy reads out the English
    assert clone.clone_for(FakeSeat("en", "hi", {"en": VID}), "en") is None  # only English has a copy and English is the target: the normal voice
    assert clone.clone_for(FakeSeat("en", "hi", {"te": VID}), "hi") is None  # a copy of a language that is not in the pair does nothing
    assert clone.clone_for(FakeSeat("en", "hi", {}), "hi") is None
    assert clone.clone_for(FakeSeat("en", None, {"en": VID}), "hi") == (VID, "en")  # two devices: the page's own language


def test_two_devices_use_each_pages_own_copy():
    mine = FakeSeat("en", "hi", {"en": VID})  # the speaker's pipeline makes the sound with the speaker's own copy
    assert clone.clone_for(mine, "hi") == (VID, "en")


def test_after_two_failures_or_the_character_cap_the_normal_voice_speaks(monkeypatch):
    seat = FakeSeat("en", "hi", {"en": VID})
    seat.clone_failures = 2
    assert clone.clone_for(seat, "hi") is None
    seat.clone_failures, seat.clone_chars = 0, 3000
    assert clone.clone_for(seat, "hi") is None
    monkeypatch.setenv("CLONE_CALL_MAX_CHARS", "5000")
    assert clone.clone_for(seat, "hi") == (VID, "en")


def test_long_text_is_cut_at_a_sentence_end_under_the_limit():
    text = ("Hello there. " * 120).strip()
    parts = clone.split_text(text, 1000)
    assert all(len(p) <= 1000 for p in parts) and len(parts) == 2 and parts[0].endswith(".")
    assert " ".join(parts).replace("  ", " ") == text
    assert clone.split_text("short") == ["short"] and clone.split_text("") == []
    assert all(len(p) <= 1000 for p in clone.split_text("x" * 2500))


# --- speaking ---------------------------------------------------------------------------------------------------------------
def test_run_tts_uses_the_copy_then_the_normal_voice_when_it_fails(monkeypatch, tmp_path):
    import bot
    from pipecat.frames.frames import TTSAudioRawFrame, TTSStoppedFrame
    from pipecat.services.sarvam.tts import SarvamTTSService
    from pipecat.transcriptions.language import Language

    monkeypatch.setattr(bot, "SARVAM_MODEL", "bulbul:v4-flash")
    s, v = svc(tmp_path)
    monkeypatch.setattr(clone, "SERVICE", s)
    seat = bot.Seat(lang="en", hears="hi")
    seat.clones = {"en": VID}
    tts = bot.make_sarvam_voice("key", "hi", Language.HI_IN, seat)
    tts._send_config = lambda: asyncio.sleep(0)
    frames, removed, ctx = [], [], set()

    async def append(cid, frame):
        frames.append(frame)

    async def remove(cid):
        removed.append(cid)

    tts.append_to_audio_context = append
    tts.remove_audio_context = remove
    tts.audio_context_available = lambda cid: True
    normal = []

    async def parent_run(self, text, context_id):
        normal.append(text)
        yield None

    monkeypatch.setattr(SarvamTTSService, "run_tts", parent_run)

    async def run(text):
        return [f async for f in tts.run_tts(text, "c1")]

    assert asyncio.run(run("नमस्ते")) == [None]
    assert normal == [] and v.spoken[0][:3] == (VID, "नमस्ते", "hi") and v.spoken[0][3] == "linear16"
    audio = [f for f in frames if isinstance(f, TTSAudioRawFrame)]
    assert sum(len(f.audio) for f in audio) == 100 + 1 + 5 and all(len(f.audio) % 2 == 0 for f in audio)  # whole 16-bit samples only
    assert any(isinstance(f, TTSStoppedFrame) for f in frames) and removed == ["c1"]
    assert seat.clone_used == 1 and seat.clone_chars == len("नमस्ते")
    # the service fails before any audio: the normal voice speaks, once, and nothing is repeated
    v.fail = 503
    frames.clear()
    assert asyncio.run(run("दूसरा")) == [None] and normal == ["दूसरा"] and v.spoken[-1][1] == "नमस्ते" and seat.clone_fallbacks == 1
    asyncio.run(run("तीसरा"))
    assert seat.clone_fallbacks == 2
    asyncio.run(run("चौथा"))
    assert normal == ["दूसरा", "तीसरा", "चौथा"] and seat.clone_fallbacks == 2  # two failures in a row: the copy is left alone for the rest of the call


def test_run_tts_without_a_copy_is_unchanged(monkeypatch):
    import bot
    from pipecat.services.sarvam.tts import SarvamTTSService
    from pipecat.transcriptions.language import Language

    seat = bot.Seat(lang="en", hears="hi")
    tts = bot.make_sarvam_voice("key", "hi", Language.HI_IN, seat)
    tts._send_config = lambda: asyncio.sleep(0)
    called = []

    async def parent_run(self, text, context_id):
        called.append(text)
        yield None

    monkeypatch.setattr(SarvamTTSService, "run_tts", parent_run)
    assert asyncio.run(_collect(tts.run_tts("hello", "c"))) == [None] and called == ["hello"]


async def _collect(gen):
    return [x async for x in gen]


# --- preview -----------------------------------------------------------------------------------------------------------------
def test_a_preview_is_made_once_and_counts_in_the_daily_cap(tmp_path):
    import voices

    pv = voices.Previewer(cache_dir=tmp_path / "pv", daily_max=2)
    s, v = svc(tmp_path, previewer=pv)
    asyncio.run(s.create_voice(make_wav(), "hi", True))
    r = asyncio.run(s.preview(VID, "en", "1.1.1.1"))
    assert r.status == 200 and r.kind == "audio/mpeg" and len(v.spoken) == 1 and v.spoken[0][3] == "mp3"
    asyncio.run(s.preview(VID, "en", "1.1.1.1"))
    assert len(v.spoken) == 1  # the second play is free
    assert pv._counts()["standard"] == 1
    asyncio.run(s.preview(VID, "hi", "1.1.1.1"))
    assert asyncio.run(s.preview(VID, "te", "1.1.1.1")).body["error"] == "daily_limit" and len(v.spoken) == 2
    assert asyncio.run(s.preview(VID2, "en")).status == 404


def test_a_preview_failure_is_reported(tmp_path):
    s, v = svc(tmp_path)
    asyncio.run(s.create_voice(make_wav(), "hi", True))
    v.fail = 500
    assert asyncio.run(s.preview(VID, "en")).body["error"] == "preview_failed"


# --- finding the real voice names ---------------------------------------------------------------------------------------------------
def test_discovery_reads_the_list_in_the_400_answer_and_never_raises(monkeypatch, tmp_path):
    monkeypatch.setenv("VOICE_DISCOVERY", "1")
    answer = json.dumps({"error": {"message": "Invalid speaker 'zz'. Valid speakers: aparna_hi_customer, shubh_hi_customer, kavitha_te_conversation, tarun_te_narration, pooja_te_conversation, sunny_en_social"}})

    async def post(body):
        assert body["text"] == "a" and len(body["text"]) == 1
        return 400, answer

    got = asyncio.run(clone.discover(post))
    assert got["te"] == ["kavitha_te_conversation", "tarun_te_narration", "pooja_te_conversation"] and got["hi"][0] == "aparna_hi_customer"
    assert clone.discovered()["te"][1] == "tarun_te_narration"

    async def boom(body):
        raise RuntimeError("network")

    (tmp_path / "clone" / "speakers.json").unlink()
    assert asyncio.run(clone.discover(boom)) == {}

    async def ok(body):
        return 200, "audio"

    assert asyncio.run(clone.discover(ok)) == {}
    assert clone.parse_speakers(None) == {} and clone.parse_speakers("nothing here") == {}


def test_discovery_is_off_with_its_switch_and_without_a_key(monkeypatch):
    calls = []

    async def post(body):
        calls.append(1)
        return 400, "aparna_hi_customer"

    assert asyncio.run(clone.discover(post)) == {}  # VOICE_DISCOVERY=0 in the fixture
    monkeypatch.setenv("VOICE_DISCOVERY", "1")
    monkeypatch.delenv("SARVAM_API_KEY")
    assert asyncio.run(clone.discover(post)) == {} and calls == []


# --- HTTP ---------------------------------------------------------------------------------------------------------------------
def test_the_http_routes(tmp_path, monkeypatch):
    s, v = svc(tmp_path)
    passed = []

    async def app(scope, receive, send):
        passed.append(scope["path"])

    mw = clone.CloneRoutes(app, svc=s)

    async def call(method, path, body=b"", query=b"", headers=()):
        out = []
        chunks = [{"type": "http.request", "body": body[i:i + 1000], "more_body": i + 1000 < len(body)} for i in range(0, max(len(body), 1), 1000)]

        async def receive():
            return chunks.pop(0)

        async def send(m):
            out.append(m)

        await mw({"type": "http", "method": method, "path": path, "query_string": query, "headers": list(headers), "client": ("4.4.4.4", 1)}, receive, send)
        return out

    out = asyncio.run(call("POST", "/voice-clone/create", make_wav(), b"language=hi&consent=yes"))
    reply = json.loads(out[1]["body"])
    assert out[0]["status"] == 200 and reply["voice_id"] == VID and dict(out[0]["headers"])[b"cache-control"] == b"no-store"
    out = asyncio.run(call("POST", "/voice-clone/create", make_wav(), b"language=hi"))
    assert out[0]["status"] == 400 and json.loads(out[1]["body"])["error"] == "no_consent"
    out = asyncio.run(call("DELETE", "/voice-clone/" + VID, headers=[(b"x-delete-token", b"nope")]))
    assert out[0]["status"] == 403
    out = asyncio.run(call("DELETE", "/voice-clone/" + VID, headers=[(b"x-delete-token", reply["delete_token"].encode())]))
    assert out[0]["status"] == 200 and v.deleted == [VID]
    out = asyncio.run(call("POST", "/voice-clone/preview", json.dumps({"voice_id": VID2}).encode()))
    assert out[0]["status"] == 404
    monkeypatch.setenv("CLONE_MAX_BYTES", "500")
    out = asyncio.run(call("POST", "/voice-clone/create", make_wav(), b"language=hi&consent=yes"))
    assert out[0]["status"] == 400 and json.loads(out[1]["body"])["error"] == "too_big"
    asyncio.run(call("GET", "/health"))
    asyncio.run(call("GET", "/voice-clone/create"))
    assert passed == ["/health", "/voice-clone/create"]  # other paths and methods are not touched


def test_the_voices_answer_carries_the_cloning_info(tmp_path, monkeypatch):
    import voices

    monkeypatch.setenv("VOICE_PREVIEW_DIR", str(tmp_path / "pv"))
    mw = voices.VoiceRoutes(lambda *a: None)

    async def call(query=b""):
        out = []

        async def send(m):
            out.append(m)

        await mw({"type": "http", "method": "GET", "path": "/voices", "query_string": query, "headers": [], "client": ("5.5.5.5", 1)}, None, send)
        return out

    data = json.loads(asyncio.run(call())[1]["body"])
    c = data["cloning"]
    assert c["enabled"] and c["min_secs"] == 12 and c["max_secs"] == 30 and set(c["passage"]) == {"en", "hi", "te"} and set(c["consent"]) == {"en", "hi", "te"}
    assert "discovered" not in data
    assert "discovered" in json.loads(asyncio.run(call(b"all=1"))[1]["body"])


def test_no_key_is_in_any_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_secretsecret")
    assert "secret" not in json.dumps(clone.info()).lower()


def test_one_voice_for_every_language_the_all_key_expands_and_a_clip_in_any_language_is_accepted(tmp_path, monkeypatch):
    import types

    reg = clone.Registry(tmp_path / "reg")
    vid = "svc-12345678-1234-1234-1234-123456789abc"
    reg.add(vid, "h", "en")
    monkeypatch.setattr(clone, "status", lambda: (True, ""))
    monkeypatch.setattr(clone, "service", lambda: types.SimpleNamespace(registry=reg))
    out = clone.clean_clones({"all": vid}, log=False, registry=reg)
    assert set(out) == set(clone.BCP47) and len(clone.BCP47) == 11 and set(out.values()) == {vid}
    assert clone.clean_clones({"all": "svc-nope"}, log=False, registry=reg) == {}
    seat = types.SimpleNamespace(clones={})
    ok, _ = clone.apply_clone(seat, {"engine": "standard", "clone": {"lang": "all", "voice_id": vid}})
    assert ok and set(seat.clones) == set(clone.BCP47)
    ok, _ = clone.apply_clone(seat, {"engine": "standard", "clone": {"lang": "all", "voice_id": None}})
    assert ok and seat.clones == {}
