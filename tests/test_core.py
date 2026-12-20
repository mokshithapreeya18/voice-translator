"""Offline unit tests (no network, no API keys): python -m pytest -q"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest

import bot
import edge_tts_service
import turn


def test_validate_accepts_supported_pairs():
    assert bot.validate_languages({"source": "hi", "target": "en"}) == ("hi", "en", "unspecified")
    assert bot.validate_languages({"source": "te", "target": "hi", "gender": "female"}) == ("te", "hi", "female")


@pytest.mark.parametrize(
    "data",
    [None, {}, {"source": "en", "target": "en"}, {"source": "xx", "target": "en"}, {"source": "en", "target": "fr"}],
)
def test_validate_rejects_bad_input(data):
    with pytest.raises(ValueError):
        bot.validate_languages(data)


def test_unknown_gender_is_ignored():
    assert bot.validate_languages({"source": "en", "target": "hi", "gender": "robot"})[2] == "unspecified"


def test_prompt_names_languages_and_gender():
    p = bot.build_prompt("en", "te", "female")
    assert "English" in p and "Telugu" in p and "female" in p
    assert "female" not in bot.build_prompt("en", "te")


def test_language_frames_cover_stt_llm_tts():
    kinds = [type(f).__name__ for f in bot.language_frames("hi", "te")]
    assert kinds == ["STTUpdateSettingsFrame", "LLMUpdateSettingsFrame", "TTSUpdateSettingsFrame"]


def test_voice_follows_language():
    svc = edge_tts_service.EdgeTTSService()
    for code, voice in [("te-IN", "te-IN-ShrutiNeural"), ("hi-IN", "hi-IN-SwaraNeural"), ("en-US", "en-US-AvaNeural")]:
        asyncio.run(svc._update_settings(edge_tts_service.EdgeTTSService.Settings(language=code)))
        assert svc._voice_for_current_language() == voice


def test_translation_is_stateless(monkeypatch):
    from pipecat.frames.frames import LLMContextFrame
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.frame_processor import FrameProcessor

    async def noop(self, frame, direction):
        return None

    monkeypatch.setattr(FrameProcessor, "process_frame", noop)

    ctx = LLMContext()
    ctx.set_messages(
        [{"role": "user", "content": "a."}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}]
    )
    proc = bot.KeepOnlyLatestMessage()
    pushed = []

    async def fake_push(frame, direction=None):
        pushed.append(frame)

    monkeypatch.setattr(proc, "push_frame", fake_push)
    asyncio.run(proc.process_frame(LLMContextFrame(context=ctx), None))
    assert [m["content"] for m in ctx.messages] == ["c"]
    assert len(pushed) == 1


def test_turn_credentials_are_normalised():
    cf = {"iceServers": [
        {"urls": ["stun:stun.cloudflare.com:3478"]},
        {"urls": "turn:turn.cloudflare.com:3478", "username": "u", "credential": "c"},
    ]}
    out = turn.normalize(cf)
    assert out[0] == {"urls": ["stun:stun.cloudflare.com:3478"]}
    assert out[1] == {"urls": ["turn:turn.cloudflare.com:3478"], "username": "u", "credential": "c"}
    assert turn.normalize({"iceServers": {"urls": "turn:x", "username": "u", "credential": "c"}})[0]["urls"] == ["turn:x"]


def test_turn_prefers_udp_first_and_tls_when_asked(monkeypatch):
    import turn
    payload = {"iceServers": {"urls": ["stun:s:3478", "turns:t:5349?transport=tcp", "turn:t:3478?transport=tcp", "turn:t:3478?transport=udp"],
                              "username": "u", "credential": "c"}}
    monkeypatch.delenv("TURN_FIRST", raising=False)
    assert turn.normalize(payload)[0]["urls"][0] == "turn:t:3478?transport=udp"
    assert turn.normalize(payload)[0]["urls"][-1].startswith("stun:")
    monkeypatch.setenv("TURN_FIRST", "tls")
    assert turn.normalize(payload)[0]["urls"][0].startswith("turns:")


def test_prefer_working_puts_working_turn_first(monkeypatch):
    import asyncio
    import turn

    async def fake_probe(uri, username, credential):
        return (uri == "turn:t:80?transport=tcp"), 0.1

    monkeypatch.setattr(turn, "_probe", fake_probe)
    servers = [{"urls": ["stun:s:3478", "turns:t:5349?transport=tcp", "turn:t:3478?transport=udp", "turn:t:80?transport=tcp"],
                "username": "u", "credential": "c"}]
    out = asyncio.run(turn.prefer_working(servers))
    assert out[0]["urls"][0] == "turn:t:80?transport=tcp"
    assert out[0]["username"] == "u"


def test_relay_retry_puts_working_address_first(monkeypatch):
    """No relay on the first try -> test all addresses, put a working one first, gather again."""
    import asyncio
    import turn
    from aiortc import RTCIceServer
    from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection

    monkeypatch.setenv("PIPECAT_ICE_SERVERS", '[{"urls":"turn:x"}]')
    monkeypatch.setattr(SmallWebRTCConnection, "_create_answer", SmallWebRTCConnection._create_answer)

    async def fake_probe(uri, username, credential):
        return uri == "turn:t:80?transport=tcp", 0.2

    monkeypatch.setattr(turn, "_probe", fake_probe)

    class Desc:  # what _has_relay reads
        def __init__(self, sdp): self.sdp = sdp

    class Pc:
        def remove_all_listeners(self): pass

    class Fake:
        ice_servers = [RTCIceServer(urls=["turns:t:5349?transport=tcp", "turn:t:80?transport=tcp"], username="u", credential="c")]
        _pc = Pc()
        calls = 0
        async def _close(self): pass
        def _initialize(self): pass

    async def fake_original(self, sdp, type):
        self.calls += 1
        first_is_80 = self.ice_servers[0].urls[0] == "turn:t:80?transport=tcp"
        self._answer = Desc("a=candidate:1 1 udp 1 1.2.3.4 5 typ relay" if first_is_80 else "a=candidate:1 1 udp 1 1.2.3.4 5 typ host")

    monkeypatch.setattr(SmallWebRTCConnection, "_create_answer", fake_original)
    turn.install_relay_retry()
    fake = Fake()
    asyncio.run(SmallWebRTCConnection._create_answer(fake, "sdp", "offer"))
    assert fake.calls == 2
    assert turn._has_relay(fake._answer)
    assert fake.ice_servers[0].urls[0] == "turn:t:80?transport=tcp"


def test_relay_retry_gives_up_fast_when_nothing_answers(monkeypatch):
    import asyncio
    import turn
    from aiortc import RTCIceServer
    from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection

    monkeypatch.setenv("PIPECAT_ICE_SERVERS", '[{"urls":"turn:x"}]')

    async def fake_probe(uri, username, credential):
        return False, 2.0

    monkeypatch.setattr(turn, "_probe", fake_probe)

    class Desc:
        sdp = "a=candidate:1 1 udp 1 1.2.3.4 5 typ host"

    class Fake:
        ice_servers = [RTCIceServer(urls=["turn:t:80?transport=tcp"], username="u", credential="c")]
        calls = 0

    async def fake_original(self, sdp, type):
        self.calls += 1
        self._answer = Desc()

    monkeypatch.setattr(SmallWebRTCConnection, "_create_answer", fake_original)
    turn.install_relay_retry()
    fake = Fake()
    asyncio.run(SmallWebRTCConnection._create_answer(fake, "sdp", "offer"))
    assert fake.calls == 1  # no point gathering again when no relay answers


def test_fresh_relay_passwords_reach_browser_list_and_server_handler(monkeypatch):
    import turn
    calls = {}

    class H:
        def update_ice_servers(self, servers):
            calls["servers"] = servers

    old = [{"urls": ["turn:b", "turn:a"], "username": "old", "credential": "old"}]
    monkeypatch.setattr(turn, "_ice_dict_lists", [old])
    monkeypatch.setattr(turn, "_handlers", [H()])
    new = [{"urls": ["turn:a", "turn:b"], "username": "new", "credential": "new"}]
    turn._apply_fresh(new)
    assert old[0]["username"] == "new"            # the list the browser is given
    assert old[0]["urls"][0] == "turn:b"          # the address that was first stays first
    assert calls["servers"][0].username == "new"  # what new server-side calls use
    assert turn.credential_age_minutes() < 1


def test_cut_off_sentences_are_translated_with_the_next_one():
    from bot import unanswered_source_text
    # first part was translated and heard, second part was interrupted before any audio, third is new
    msgs = [
        {"role": "user", "content": "Hello everyone."},
        {"role": "assistant", "content": "Namaste sabko."},
        {"role": "user", "content": "I am interested in the role."},
        {"role": "user", "content": "I wrote a report for each case."},
        {"role": "user", "content": "I'm reaching out about it."},
    ]
    assert unanswered_source_text(msgs) == "I am interested in the role. I wrote a report for each case. I'm reaching out about it."
    # nothing pending after a heard reply -> only the newest
    assert unanswered_source_text(msgs[:2] + [{"role": "user", "content": "Thanks."}]) == "Thanks."
    # list-style content, and odd messages fall back safely
    assert unanswered_source_text([{"role": "user", "content": [{"type": "text", "text": "Hi"}]}]) == "Hi"
    assert unanswered_source_text(["not a dict"]) is None
    assert len(unanswered_source_text([{"role": "user", "content": "x" * 5000}])) == 3000


def test_sentence_end_ends_the_turn_early_but_a_mid_sentence_pause_waits():
    import asyncio
    import time
    from pipecat.frames.frames import TranscriptionFrame, VADUserStartedSpeakingFrame, VADUserStoppedSpeakingFrame
    from sentence_turn import SentenceAwareStopStrategy, ends_sentence

    assert ends_sentence("I wrote a report.") and ends_sentence('He said "yes."') and ends_sentence("ధన్యవాదాలు।")
    assert not ends_sentence("I wrote a report, um") and not ends_sentence("")
    paces = {"normal": dict(mid=0.6, floor=0.3, cap=1.0, end=0.1)}

    class TM:
        def create_task(self, coro, name):
            return asyncio.ensure_future(coro)

        async def cancel_task(self, task):
            task.cancel()

    async def run(text, wait):
        s = SentenceAwareStopStrategy(paces=paces)
        s._task_manager = TM()
        stopped = []

        async def report():
            stopped.append(time.monotonic())

        s.report_user_turn_stopped = report
        await s.process_frame(VADUserStartedSpeakingFrame())
        await s.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2))
        await s.process_frame(TranscriptionFrame(text=text, user_id="u", timestamp="t", finalized=True))
        await asyncio.sleep(wait)
        return bool(stopped)

    # 0.3 s after the pause: a finished sentence has ended the turn, a mid-sentence pause has not
    assert asyncio.run(run("I wrote a report for each case.", 0.3)) is True
    assert asyncio.run(run("I wrote a report for each case", 0.3)) is False
    assert asyncio.run(run("I wrote a report for each case", 0.8)) is True  # but it ends after the long wait


def test_wait_adapts_to_the_speaker_and_the_pace_setting():
    from sentence_turn import PACES, SentenceAwareStopStrategy

    s = SentenceAwareStopStrategy()
    assert s.mid_wait() == PACES["normal"]["mid"]            # nothing learned yet
    s._gaps.append(1.0)                                      # cut off once after a 1 s pause -> wait rises at once
    assert s.mid_wait() >= 1.25
    s._gaps.clear()
    s._gaps.append(0.2)                                      # one quick pause is not enough to lower the wait
    assert s.mid_wait() == PACES["normal"]["mid"]
    s._gaps.clear()
    s._gaps.extend([0.2, 0.25, 0.3, 0.3])                    # quick speaker -> shorter wait, never below the floor
    assert PACES["normal"]["floor"] <= s.mid_wait() < PACES["normal"]["mid"]
    s._gaps.clear(); s._gaps.extend([1.2, 1.3, 1.1, 1.4])    # hesitant speaker -> longer wait, never above the cap
    assert PACES["normal"]["mid"] < s.mid_wait() <= PACES["normal"]["cap"]
    s.set_pace("patient")
    assert s._user_speech_timeout >= PACES["patient"]["floor"]
    s.set_pace("nonsense")                                   # unknown value -> normal
    assert s._pace_name == "normal"


def test_pace_is_validated():
    import bot
    assert bot.validate_pace({"pace": "fast"}) == "fast"
    assert bot.validate_pace({"pace": "turbo"}) == "normal"
    assert bot.validate_pace(None) == "normal"


def test_dockerfile_ships_every_python_file():
    """A new .py file next to bot.py must reach the container (a missing one crashed the live server once)."""
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    copy_lines = [l for l in (root / "Dockerfile").read_text().splitlines() if l.startswith("COPY") and ".py" in l]
    assert copy_lines
    line = copy_lines[0]
    for f in root.glob("*.py"):
        assert "*.py" in line or f.name in line, f"{f.name} is not copied into the container"


def test_perfmon_line_reports_cpu_and_lag():
    import perfmon

    line = perfmon.format_line(42.0, [1.0, 250.0, 3.0], (2, 80.0))
    assert "cpu=42%" in line and "worst=250ms" in line and "over 100ms=1" in line and "throttled 2x" in line
    assert "PERF" in perfmon.format_line(10.0, [], None)


def test_talkover_is_validated():
    import bot

    assert bot.validate_talkover({"talkover": "queue"}) == "queue"
    assert bot.validate_talkover({"talkover": "stop"}) == "stop"
    assert bot.validate_talkover({"talkover": "weird"}) == "stop"
    assert bot.validate_talkover(None) == "stop"


def test_talkover_switches_barge_in_on_the_running_strategies():
    import bot
    from pipecat.turns.user_turn_strategies import default_user_turn_start_strategies

    strategies = default_user_turn_start_strategies()
    assert all(s._enable_interruptions for s in strategies)
    bot.apply_talkover(strategies, "queue")
    assert not any(s._enable_interruptions for s in strategies)
    bot.apply_talkover(strategies, "stop")
    assert all(s._enable_interruptions for s in strategies)


def test_queue_mode_does_not_translate_earlier_words_twice():
    import asyncio

    import bot
    from pipecat.frames.frames import LLMContextFrame
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.frame_processor import FrameDirection

    pushed = []

    async def run(merge):
        p = bot.KeepOnlyLatestMessage(merge_unanswered=lambda: merge)

        async def fake_push(frame, direction=FrameDirection.DOWNSTREAM):
            pushed.append(frame)

        p.push_frame = fake_push
        ctx = LLMContext()
        ctx.set_messages([{"role": "user", "content": "first part."}, {"role": "user", "content": "second part."}])
        await p.process_frame(LLMContextFrame(ctx), FrameDirection.DOWNSTREAM)
        return pushed[-1].context.messages[0]["content"]

    # barge-in mode merges what was cut off; queue mode sends only the newest sentence
    assert asyncio.run(run(False)) == "second part."


def test_unfinished_endings_are_recognised():
    from sentence_turn import ends_unfinished

    assert ends_unfinished("I wrote the report and")
    assert ends_unfinished("I wrote the report,")
    assert ends_unfinished("I want to go to the")
    assert ends_unfinished("\u092e\u0948\u0902 \u0918\u0930 \u0917\u092f\u093e \u0914\u0930")  # Hindi: ... and
    assert ends_unfinished("\u0c28\u0c47\u0c28\u0c41 \u0c35\u0c1a\u0c4d\u0c1a\u0c3e\u0c28\u0c41 \u0c2e\u0c30\u0c3f\u0c2f\u0c41")  # Telugu: ... and
    assert not ends_unfinished("I wrote the report.")
    assert not ends_unfinished("I wrote the report")  # no joining word, no comma: ordinary wait
    assert not ends_unfinished("")


def test_hold_open_extends_the_wait_after_a_joining_word():
    import asyncio
    import time

    from sentence_turn import SentenceAwareStopStrategy

    async def run():
        s = SentenceAwareStopStrategy(pace="normal", learn=False)
        started = []

        class TM:
            def create_task(self, coro, name):
                started.append(coro)
                return coro

            async def cancel_task(self, task):
                task.close()

        s._task_manager = TM()
        s._vad_stop_at = time.monotonic()
        s._vad_stopped = True
        s._text = "I wrote the report and"
        await s._hold_open()
        for c in started:
            c.close()
        return len(started)

    assert asyncio.run(run()) == 1  # a longer timer was started
    # fast pace: hold (1.4) is still longer than its mid wait (0.55), patient is longest
    from sentence_turn import PACES

    assert PACES["fast"]["hold"] > PACES["fast"]["mid"]
    assert PACES["patient"]["hold"] > PACES["normal"]["hold"] > PACES["fast"]["hold"]
    assert PACES["patient"]["cap"] >= 3.0


def test_translate_now_ends_the_turn_only_when_there_are_words():
    import asyncio

    from sentence_turn import SentenceAwareStopStrategy

    async def run(text):
        s = SentenceAwareStopStrategy()
        reported = []

        async def fake_report(*a, **k):
            reported.append(1)

        s.report_user_turn_stopped = fake_report
        s._text = text
        ok = await s.translate_now()
        return ok, len(reported)

    assert asyncio.run(run("hello there")) == (True, 1)
    assert asyncio.run(run("  ")) == (False, 0)


def test_continuation_context_only_when_previous_sentence_was_unfinished():
    import bot

    unfinished = [
        {"role": "user", "content": "I want to go"},
        {"role": "assistant", "content": "translated one"},
        {"role": "user", "content": "to the market"},
    ]
    out = bot.continuation_input(unfinished, "to the market")
    assert "EARLIER" in out and "I want to go" in out and "translated one" in out and out.endswith("to the market")
    finished = [dict(unfinished[0], content="I want to go."), unfinished[1], unfinished[2]]
    assert bot.continuation_input(finished, "to the market") == "to the market"
    assert bot.continuation_input([unfinished[2]], "to the market") == "to the market"


def test_tempo_scales_the_wait_for_slow_and_fast_speakers():
    from sentence_turn import SentenceAwareStopStrategy, speech_chars

    def with_tempo(rate):
        s = SentenceAwareStopStrategy(pace="normal")
        s._tempo = rate
        return s

    normal = with_tempo(None).mid_wait()
    slow = with_tempo(6.0).mid_wait()
    fast = with_tempo(25.0).mid_wait()
    assert fast <= normal < slow <= 1.5  # inside the pace limits
    assert with_tempo(None).tempo_factor() == 1.0
    assert with_tempo(1.0).tempo_factor() == 3.0  # very slow is capped
    assert speech_chars("hello, world") == 10
    assert speech_chars("\u0c28\u0c47\u0c28\u0c41 \u0c35\u0c1a\u0c4d\u0c1a\u0c3e\u0c28\u0c41") > 8  # Telugu vowel signs count


def test_tempo_is_learned_from_a_whole_turn():
    import asyncio

    from sentence_turn import SentenceAwareStopStrategy

    s = SentenceAwareStopStrategy()
    s._span_start, s._span_last_stop = 100.0, 110.0  # 10 s of speech
    s._record_tempo("x" * 70)  # 7 letters per second: slow
    assert 6.9 < s._tempo < 7.1 and s.tempo_factor() > 1.5
    s._span_start, s._span_last_stop = 200.0, 202.0
    s._record_tempo("hi")  # too short to judge
    assert 6.9 < s._tempo < 7.1


def test_speech_support_pace_is_the_most_patient_and_changes_the_prompt():
    import bot
    from sentence_turn import PACES

    assert bot.validate_pace({"pace": "support"}) == "support"
    p, q = PACES["support"], PACES["patient"]
    assert p["mid"] > q["mid"] and p["cap"] > q["cap"] and p["end"] > q["end"] and p["hold"] > q["hold"]
    plain = bot.build_prompt("en", "te")
    support = bot.build_prompt("en", "te", support=True)
    assert "stutter" in support and "stutter" not in plain


# ---- backend hardening -------------------------------------------------------

def test_heard_description_never_contains_the_words():
    line = bot.describe_heard("my card number is 1234 today.")
    assert "1234" not in line and "card" not in line
    assert "6 words" in line and "sentence end" in line
    assert "no sentence end" in bot.describe_heard("and then we")
    assert "।" in bot.describe_heard("मुझे टेबल चाहिए।")
    assert "0 words" in bot.describe_heard("   ")


def _gate_app(busy_flag):
    from fastapi import FastAPI, Request
    from fastapi.testclient import TestClient
    from gate import SessionGate

    app = FastAPI()

    @app.post("/start")
    async def start():
        return {"ok": True}

    @app.post("/api/offer")
    async def offer(request: Request):
        return await request.json()

    @app.get("/health")
    async def health():
        return {"ok": True}

    app.add_middleware(SessionGate, busy=lambda: busy_flag["v"])
    return TestClient(app)


def test_gate_turns_new_calls_away_only_when_full():
    flag = {"v": True}
    c = _gate_app(flag)
    assert c.post("/start", json={}).status_code == 503
    assert c.post("/start", json={}).json() == {"detail": "server_busy"}
    assert c.post("/api/offer", json={"sdp": "x", "type": "offer"}).status_code == 503
    assert c.get("/health").status_code == 200
    flag["v"] = False
    assert c.post("/start", json={}).status_code == 200
    assert c.post("/api/offer", json={"sdp": "x"}).json() == {"sdp": "x"}


def test_gate_lets_a_running_call_renegotiate_when_full():
    c = _gate_app({"v": True})
    r = c.post("/api/offer", json={"sdp": "x", "pc_id": "abc"})
    assert r.status_code == 200 and r.json()["pc_id"] == "abc"  # the body still reaches the route intact


def test_gate_ignores_garbage_bodies_safely():
    c = _gate_app({"v": True})
    assert c.post("/api/offer", content=b"not json").status_code == 503


def test_tts_retries_once_then_gives_up(monkeypatch):
    calls = {"n": 0}

    class Flaky:
        def __init__(self, text, voice):
            calls["n"] += 1
            self.ok = calls["n"] >= 2

        async def stream(self):
            if not self.ok:
                raise RuntimeError("socket closed")
            yield {"type": "audio", "data": b"abc"}

    monkeypatch.setattr(edge_tts_service.edge_tts, "Communicate", Flaky)
    svc = edge_tts_service.EdgeTTSService()
    assert asyncio.run(svc._fetch_mp3("hi", "v")) == b"abc"
    assert calls["n"] == 2

    class Dead(Flaky):
        async def stream(self):
            raise RuntimeError("blocked")
            yield

    monkeypatch.setattr(edge_tts_service.edge_tts, "Communicate", Dead)
    with pytest.raises(RuntimeError):
        asyncio.run(svc._fetch_mp3("hi", "v"))


def test_dockerfile_still_ships_gate():
    root = os.path.dirname(os.path.dirname(__file__))
    assert os.path.exists(os.path.join(root, "gate.py"))
    assert "*.py" in open(os.path.join(root, "Dockerfile")).read()


# ---- streaming voice -----------------------------------------------------------

def _make_mp3(tmp_path):
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg is needed to make a test MP3")
    path = tmp_path / "tone.mp3"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=300:duration=2",
         "-ar", "24000", "-ac", "1", "-b:a", "48k", str(path)],
        check=True,
    )
    return path.read_bytes()


def test_streaming_decode_starts_before_the_download_ends(tmp_path):
    import time

    mp3 = _make_mp3(tmp_path)
    size, delay = 1200, 0.04

    async def slow():
        for i in range(0, len(mp3), size):
            await asyncio.sleep(delay)
            yield mp3[i : i + size]

    async def run():
        start = time.monotonic()
        first, total_bytes = None, 0
        async for pcm in edge_tts_service.decode_mp3_stream(slow()):
            if first is None:
                first = time.monotonic() - start
            total_bytes += len(pcm)
        return first, time.monotonic() - start, total_bytes

    first, total, total_bytes = asyncio.run(run())
    download = (len(mp3) / size) * delay
    assert first < download * 0.7, "audio should start well before the download is finished"
    assert total_bytes >= 2 * 24000 * 2 * 0.95  # about 2 seconds of 16-bit audio


def test_streaming_decode_reports_a_download_that_breaks_half_way(tmp_path):
    mp3 = _make_mp3(tmp_path)

    async def broken():
        yield mp3[:3000]
        raise ConnectionError("socket closed")

    async def run():
        return [p async for p in edge_tts_service.decode_mp3_stream(broken())]

    with pytest.raises(ConnectionError):
        asyncio.run(run())


def test_streaming_voice_retries_once_before_any_sound(monkeypatch, tmp_path):
    mp3 = _make_mp3(tmp_path)
    calls = {"n": 0}

    class Flaky:
        def __init__(self, text, voice):
            calls["n"] += 1
            self.ok = calls["n"] >= 2

        async def stream(self):
            if not self.ok:
                raise RuntimeError("blocked")
            for i in range(0, len(mp3), 2000):
                yield {"type": "audio", "data": mp3[i : i + 2000]}

    monkeypatch.setattr(edge_tts_service.edge_tts, "Communicate", Flaky)
    svc = edge_tts_service.EdgeTTSService()

    async def run():
        return [p async for p in svc._stream_pcm("hi", "voice")]

    assert sum(len(p) for p in asyncio.run(run())) > 0
    assert calls["n"] == 2


def test_health_verdict_words():
    import perfmon

    assert perfmon.verdict(20, 0, 5000) == "healthy"
    assert perfmon.verdict(150, 0, 5000) == "strained"
    assert perfmon.verdict(40, 600, 5000) == "strained"
    assert perfmon.verdict(400, 0, 5000) == "struggling"
    assert perfmon.verdict(40, 2000, 5000) == "struggling"


def test_monitor_hands_numbers_to_the_page(monkeypatch):
    import perfmon

    monkeypatch.setattr(perfmon, "WINDOW_SECS", 0.3)
    got = []

    async def report(numbers):
        got.append(numbers)

    async def run():
        task = asyncio.create_task(perfmon.monitor(report))
        await asyncio.sleep(0.8)
        task.cancel()

    asyncio.run(run())
    assert got and got[0]["type"] == "server-health"
    assert {"cpu", "worst_delay_ms", "throttled_ms", "window_ms", "verdict"} <= set(got[0])


def test_a_failing_report_never_stops_the_meter(monkeypatch):
    import perfmon

    monkeypatch.setattr(perfmon, "WINDOW_SECS", 0.2)
    calls = []

    async def report(numbers):
        calls.append(1)
        raise RuntimeError("client gone")

    async def run():
        task = asyncio.create_task(perfmon.monitor(report))
        await asyncio.sleep(0.7)
        task.cancel()

    asyncio.run(run())
    assert len(calls) >= 2
