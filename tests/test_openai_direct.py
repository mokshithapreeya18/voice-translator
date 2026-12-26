"""OpenAI speech to speech (update FN): the adapter turns OpenAI's translation events into the messages direct.py reads."""
import asyncio
import base64
import json
from types import SimpleNamespace as NS

import numpy as np

import bot
import openai_direct as od


class FakeWS:
    def __init__(self, events):
        self.events, self.sent, self.closed = list(events), [], False

    async def send(self, raw):
        self.sent.append(json.loads(raw))

    async def recv(self):
        if not self.events:
            await asyncio.sleep(3600)
        item = self.events.pop(0)
        return item if isinstance(item, (str, bytes)) else json.dumps(item)

    async def close(self):
        self.closed = True


def run(coro):
    return asyncio.run(coro)


async def collect(session, n):
    out = []
    async for m in session.receive():
        out.append(m)
        if len(out) >= n:
            break
    return out


def test_resample_gives_one_and_a_half_times_the_samples():
    pcm = (np.sin(np.arange(1600) / 20) * 8000).astype("<i2").tobytes()
    out = od.resample_16k_to_24k(pcm)
    assert len(out) == 2400 * 2
    assert od.resample_16k_to_24k(b"") == b""


def test_audio_is_sent_as_base64_24k_and_session_is_configured():
    ws = FakeWS([])
    s = od.OpenAITranslateSession(ws, "hi", "en")
    run(s.configure())
    upd = ws.sent[0]
    assert upd["type"] == "session.update" and upd["session"]["audio"]["output"]["language"] == "hi"
    assert upd["session"]["audio"] == {"output": {"language": "hi"}}  # update GC: only what OpenAI documents; no wrong-direction language hint
    run(s.send_realtime_input(audio=NS(data=b"\x01\x00" * 1600)))
    run(s.send_realtime_input(audio_stream_end=True))  # nothing is sent for the end marker
    assert len(ws.sent) == 2 and ws.sent[1]["type"] == "session.input_audio_buffer.append"
    assert len(base64.b64decode(ws.sent[1]["audio"])) == 4800


def test_events_become_google_shaped_messages():
    pcm = b"\x02\x00" * 100
    ws = FakeWS([
        {"type": "session.created", "session": {"expires_at": 4102444800}},
        {"type": "session.input_transcript.delta", "delta": "నమస్కారం"},
        {"type": "session.output_transcript.delta", "delta": "Hello"},
        {"type": "session.output_audio.delta", "delta": base64.b64encode(pcm).decode()},
    ])
    s = od.OpenAITranslateSession(ws, "en", "te")
    got = run(collect(s, 3))
    c0, c1, c2 = (m.server_content for m in got)
    assert c0.input_transcription.text == "నమస్కారం" and c0.input_transcription.language_code == "te"
    assert c1.output_transcription.text == "Hello"
    assert c2.model_turn.parts[0].inline_data.data == pcm
    assert getattr(got[0], "go_away", None) is None


def test_a_connection_does_not_repeat_speech_that_is_already_in_its_own_language():
    ws = FakeWS([
        {"type": "session.input_transcript.delta", "delta": "नमस्ते"},   # Hindi heard
        {"type": "session.output_transcript.delta", "delta": "नमस्ते"},  # the Hindi connection would echo it
        {"type": "session.output_audio.delta", "delta": base64.b64encode(b"\x01\x00" * 10).decode()},
        {"type": "session.input_transcript.delta", "delta": "x"},
    ])
    s = od.OpenAITranslateSession(ws, "hi", None)
    got = run(collect(s, 2))
    assert len(got) == 2 and got[0].server_content.input_transcription is not None
    assert all(getattr(m.server_content, "output_transcription", None) is None and getattr(m.server_content, "model_turn", None) is None for m in got)


def test_an_expiring_session_is_announced_as_about_to_end(monkeypatch):
    ws = FakeWS([{"type": "session.created", "session": {"expires_at": 1}}])  # long past
    s = od.OpenAITranslateSession(ws, "en", None)
    got = run(collect(s, 1))
    assert got[0].go_away


def test_closed_event_ends_the_connection():
    ws = FakeWS([{"type": "session.closed"}])
    s = od.OpenAITranslateSession(ws, "en", None)
    try:
        run(collect(s, 1))
        assert False, "should have raised"
    except ConnectionError:
        pass


def test_the_model_a_call_uses_follows_the_keys(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert bot.live_provider_for("openai") is None
    monkeypatch.setenv("GEMINI_API_KEY", "FAKE-TEST-VALUE")
    assert bot.live_provider_for("openai") == "gemini"  # asked for OpenAI, only Gemini has a key
    monkeypatch.setenv("OPENAI_API_KEY", "FAKE-TEST-VALUE")
    assert bot.live_providers() == ["gemini"] and bot.live_provider_for("openai") == "gemini"  # update GJ: OpenAI stays off unless ENABLE_OPENAI=1
    monkeypatch.setenv("ENABLE_OPENAI", "1")
    assert bot.live_provider_for("openai") == "openai" and bot.live_provider_for("gemini") == "gemini"
    assert bot.live_provider_for(None) == "gemini" and bot.live_providers() == ["gemini", "openai"]
    monkeypatch.delenv("GEMINI_API_KEY")
    assert bot.live_provider_for("gemini") == "openai"


def test_edge_voice_follows_the_script_of_the_words_when_the_setting_is_stale():
    import edge_tts_service as e
    from pipecat.transcriptions.language import Language

    svc = e.EdgeTTSService(settings=e.EdgeTTSService.Settings(language=Language.EN))
    assert svc._voice_for_current_language("Hello there").startswith("en-")
    assert svc._voice_for_current_language("నమస్కారం ఎలా ఉన్నారు").startswith("te-")
    assert svc._voice_for_current_language("Γειά σου").startswith("el-")
    assert svc._voice_for_current_language("").startswith("en-")


def test_the_existing_link_runs_on_the_openai_session():
    """GeminiLink (direct.py) sends audio to an OpenAI session and hands what comes back to its callback, unchanged."""
    import direct

    pcm = b"\x03\x00" * 50
    ws = FakeWS([
        {"type": "session.created", "session": {"expires_at": 4102444800}},
        {"type": "session.input_transcript.delta", "delta": "hello"},
        {"type": "session.output_transcript.delta", "delta": "नमस्ते"},
        {"type": "session.output_audio.delta", "delta": base64.b64encode(pcm).decode()},
    ])

    class CM:
        async def __aenter__(self):
            s = od.OpenAITranslateSession(ws, "hi", "en")
            await s.configure()
            return s

        async def __aexit__(self, *exc):
            return False

    events = []

    async def on_event(target, kind, **data):
        events.append((kind, data))

    async def go():
        link = direct.GeminiLink("hi", lambda target, source=None: CM(), on_event, source="en")
        await link.feed(b"\x00\x01" * direct.CHUNK_BYTES)  # a little more than one chunk
        for _ in range(100):
            await asyncio.sleep(0.02)
            if any(k == "audio" for k, _ in events):
                break
        await link.close()

    run(go())
    kinds = [k for k, _ in events]
    assert "input" in kinds and "output" in kinds and "audio" in kinds
    assert [d for k, d in events if k == "audio"][0]["data"] == pcm
    assert any(m["type"] == "session.input_audio_buffer.append" for m in ws.sent)


def test_the_other_speech_model_is_the_backup():
    from openai_direct import FailoverSessions

    class CM:
        def __init__(self, ok, tag):
            self.ok, self.tag = ok, tag

        async def __aenter__(self):
            if not self.ok:
                raise PermissionError("key refused")
            return self.tag

        async def __aexit__(self, *exc):
            return False

    state = {"gemini": False, "openai": True}
    now = [0.0]
    switched = []
    models = [(n, (lambda n: (lambda target, source=None: CM(state[n], n)))(n)) for n in ("gemini", "openai")]
    f = FailoverSessions(models, clock=lambda: now[0], on_switch=switched.append)

    async def open_one():
        cm = f("hi", "en")
        return await cm.__aenter__()

    assert run(open_one()) == "openai" and switched == ["openai"]  # gemini refused at connect: openai answers
    state["gemini"] = True
    assert run(open_one()) == "openai"  # sticky for a while: no flapping back and forth
    now[0] = 700.0
    assert run(open_one()) == "gemini"  # later the main model is tried first again
    # refused after it had connected (limit used up): the other one takes over; if that failed just as recently there is no backup
    assert f.mark_failed("limit") is True and f.current == "openai"
    assert f.mark_failed("limit") is False
    only = FailoverSessions([("gemini", models[0][1])])
    assert only.mark_failed("key") is False
    state["gemini"] = state["openai"] = False
    try:
        now[0] = 5000.0
        run(open_one())
        assert False
    except PermissionError:
        pass  # both refused: the error goes up, the call falls back to the standard engine


def test_a_refused_recogniser_is_replaced_by_the_other_one_for_a_while(monkeypatch):
    monkeypatch.setattr(bot, "SARVAM_KEY", True)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "FAKE-TEST-VALUE")
    monkeypatch.setattr(bot, "STT_BAD", {})
    monkeypatch.setattr(bot, "STT_ERRORS", {})
    monkeypatch.setattr(bot, "_provider_for_language", lambda s, m: "deepgram")
    assert bot.provider_for_language("en", "room") == "deepgram"
    assert bot.note_stt_error("deepgram", "HTTP 402 payment required") is True
    assert bot.provider_for_language("en", "room") == "deepgram"  # Deepgram has no backup
    assert bot.provider_for_language("fr", "room") == "deepgram"
    monkeypatch.setattr(bot, "STT_BAD_SECS", 0.0)  # the time is over: the main one is tried again
    assert bot.provider_for_language("en", "room") == "deepgram"
    monkeypatch.setattr(bot, "STT_BAD_SECS", 1800.0)
    monkeypatch.setattr(bot, "STT_BAD", {})
    assert [bot.note_stt_error("sarvam", "timeout") for _ in range(3)] == [False, False, True]  # three failures in a row are not a blip


def test_sarvam_refused_is_replaced_by_deepgram_for_the_languages_deepgram_streams(monkeypatch):
    monkeypatch.setattr(bot, "SARVAM_KEY", True)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "FAKE-TEST-VALUE")
    monkeypatch.setattr(bot, "STT_BAD", {})
    monkeypatch.setattr(bot, "STT_ERRORS", {})
    monkeypatch.setattr(bot, "STT_PROVIDER", "deepgram")
    monkeypatch.setattr(bot, "STT_TELUGU_PROVIDER", "sarvam")
    assert bot.provider_for_language("hi", "room") == "sarvam"
    assert bot.note_stt_error("sarvam", "HTTP 402 insufficient credit") is True
    assert bot.provider_for_language("hi", "room") == "deepgram"
    assert bot.provider_for_language("te", "room") == "deepgram"


def test_a_model_chosen_during_the_call_is_put_first_and_stays_first():
    from openai_direct import FailoverSessions

    seen = []
    sessions = FailoverSessions([("gemini", lambda t, s: None), ("openai", lambda t, s: None)], on_switch=seen.append)
    assert sessions.prefer("openai") and sessions.current == "openai" and sessions._ordered() == [1, 0] and seen == ["openai"]
    assert sessions.prefer("gemini") and sessions._ordered() == [0, 1]
    assert sessions.prefer("nothing") is False


def test_live_language_lists_say_which_model_can_take_a_pair():
    import languages as L

    assert L.live_pair_ok("gemini", "te", "hi") and not L.live_pair_ok("gemini", "or", "en")  # Odia is not on Gemini's list
    assert L.live_pair_ok("openai", "te", "en") and not L.live_pair_ok("openai", "en", "te")  # OpenAI listens to Telugu but cannot speak it
    assert L.live_pair_ok("gemini", "eu", "ha")  # languages added in update FY


def test_the_old_transcription_block_comes_back_with_openai_transcribe(monkeypatch):
    monkeypatch.setenv("OPENAI_TRANSCRIBE", "1")
    ws = FakeWS([])
    run(od.OpenAITranslateSession(ws, "hi", "en").configure())
    assert ws.sent[0]["session"]["audio"]["input"]["transcription"] == {"model": "gpt-realtime-whisper", "language": "en"}


def test_one_device_gives_openai_no_single_language_hint():
    cm = od.openai_sessions("FAKE-TEST-VALUE")("hi", "en", also=("hi",))
    assert cm.source is None  # both languages may be spoken: the model detects
    assert od.openai_sessions("FAKE-TEST-VALUE")("hi", "en").source == "en"
