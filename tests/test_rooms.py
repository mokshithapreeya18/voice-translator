"""Room mode: offline tests (no network, no API keys)."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from pipecat.frames.frames import (
    EndFrame,
    InterruptionFrame,
    LLMContextFrame,
    LLMFullResponseEndFrame,
    LLMTextFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.frame_processor import FrameProcessor
from pipecat.workers.runner import WorkerRunner

import rooms
from rooms import (
    ROOMS,
    Participant,
    PeerInjector,
    PeerTranscript,
    PeerTranslation,
    RoomFull,
    RoomGate,
    RoomLink,
    Rooms,
    normalize_code,
)


def test_room_code_rules():
    assert normalize_code(" ab3 d9 ") == "AB3D9"
    assert normalize_code("abcd") == "ABCD"
    for bad in ["", None, "abc", "toolongcode1", "ab-cd", "ab cd!"]:
        assert normalize_code(bad) is None


def test_two_people_fit_and_a_third_is_refused():
    r = Rooms()
    a, b, c = Participant(), Participant(), Participant()
    r.join("ABCD", a)
    r.join("ABCD", b)
    with pytest.raises(RoomFull):
        r.join("ABCD", c)
    assert r.peer(a) is b and r.peer(b) is a
    assert len(r) == 1


def test_leaving_frees_the_room():
    r = Rooms()
    a, b = Participant(), Participant()
    r.join("ABCD", a)
    r.join("ABCD", b)
    assert r.leave(a) is not None  # b is still there and needs to be told
    assert r.peer(b) is None
    assert r.leave(b) is None
    assert len(r) == 0
    r.leave(b)  # leaving twice is harmless


def test_languages_follow_the_other_person():
    r = Rooms()
    a, b = Participant(), Participant()
    a.lang, b.lang = "hi", "en"
    r.join("ABCD", a)
    assert r.blocked(a) == "alone"
    r.join("ABCD", b)
    assert r.blocked(a) is None and r.target_for(a) == "en" and r.target_for(b) == "hi"
    b.lang = "hi"
    assert r.blocked(a) == "same" and r.blocked(b) == "same"
    b.lang = "te"
    assert r.target_for(a) == "te"
    assert r.state_for(a) == {"type": "room-state", "room": "ABCD", "peer": True, "peer_lang": "te", "problem": None}


def test_solo_is_never_blocked():
    r = Rooms()
    assert r.blocked(Participant()) is None


def test_sync_applies_and_notifies_everyone_even_if_one_fails():
    r = Rooms()
    a, b = Participant(), Participant()
    log = []

    async def ok_apply():
        log.append("apply-a")

    async def ok_notify(m):
        log.append(("notify-a", m["peer"]))

    async def bad_apply():
        raise RuntimeError("gone")

    a.apply, a.notify = ok_apply, ok_notify
    b.apply = bad_apply
    r.join("ABCD", a)
    r.join("ABCD", b)
    asyncio.run(r.sync(a.room))
    assert ("notify-a", True) in log


class Sink(FrameProcessor):
    def __init__(self):
        super().__init__()
        self.got = []

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        self.got.append(frame)
        await self.push_frame(frame, direction)


class Pass(FrameProcessor):
    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        await self.push_frame(frame, direction)


def _audio(n=640):
    return TTSAudioRawFrame(audio=b"\x01\x00" * (n // 2), sample_rate=16000, num_channels=1)


async def _two_pipelines(rooms_obj, a, b, send_from_a, send_from_b=()):
    sink_a, sink_b = Sink(), Sink()
    a.injector, b.injector = PeerInjector(), PeerInjector()
    pa = Pipeline([Pass(), RoomLink(a, rooms_obj), a.injector, sink_a])
    pb = Pipeline([Pass(), RoomLink(b, rooms_obj), b.injector, sink_b])
    ta = PipelineWorker(pa, params=PipelineParams(allow_interruptions=True))
    tb = PipelineWorker(pb, params=PipelineParams(allow_interruptions=True))
    runner = WorkerRunner(handle_sigint=False)
    run = [asyncio.create_task(runner.run(ta)), asyncio.create_task(runner.run(tb))]
    await asyncio.sleep(0.3)
    await ta.queue_frames(list(send_from_a))
    if send_from_b:
        await tb.queue_frames(list(send_from_b))
    await asyncio.sleep(0.3)
    await ta.queue_frame(EndFrame())
    await tb.queue_frame(EndFrame())
    await asyncio.wait_for(asyncio.gather(*run), 10)
    return sink_a, sink_b


def _kinds(sink, cls):
    return [f for f in sink.got if isinstance(f, cls)]


def test_voice_goes_to_the_other_person_only():
    r = Rooms()
    a, b = Participant(), Participant()
    a.lang, b.lang = "hi", "en"
    r.join("ROOM1", a)
    r.join("ROOM1", b)
    sink_a, sink_b = asyncio.run(_two_pipelines(r, a, b, [TTSStartedFrame(), _audio(), _audio(), TTSStoppedFrame()]))
    assert len(_kinds(sink_b, TTSAudioRawFrame)) == 2
    assert _kinds(sink_b, TTSStartedFrame) and _kinds(sink_b, TTSStoppedFrame)
    assert not _kinds(sink_a, TTSAudioRawFrame), "the speaker must never hear their own translation"


def test_solo_voice_stays_with_the_speaker():
    r = Rooms()
    a, b = Participant(), Participant()  # not in any room
    sink_a, sink_b = asyncio.run(_two_pipelines(r, a, b, [TTSStartedFrame(), _audio(), TTSStoppedFrame()]))
    assert len(_kinds(sink_a, TTSAudioRawFrame)) == 1
    assert not _kinds(sink_b, TTSAudioRawFrame)


def test_voice_is_dropped_when_nobody_can_hear_it():
    r = Rooms()
    a, b = Participant(), Participant()
    r.join("ROOM1", a)  # b never joins
    sink_a, sink_b = asyncio.run(_two_pipelines(r, a, b, [_audio()]))
    assert not _kinds(sink_a, TTSAudioRawFrame) and not _kinds(sink_b, TTSAudioRawFrame)


def test_same_language_is_not_voiced():
    r = Rooms()
    a, b = Participant(), Participant()
    r.join("ROOM1", a)
    r.join("ROOM1", b)  # both "en"
    sink_a, sink_b = asyncio.run(_two_pipelines(r, a, b, [_audio()]))
    assert not _kinds(sink_b, TTSAudioRawFrame)


def test_my_interruption_stops_what_i_hear_but_not_what_the_other_hears():
    r = Rooms()
    a, b = Participant(), Participant()
    a.lang, b.lang = "hi", "en"
    r.join("ROOM1", a)
    r.join("ROOM1", b)
    sink_a, sink_b = asyncio.run(_two_pipelines(r, a, b, [], send_from_b=[InterruptionFrame()]))
    assert _kinds(sink_b, InterruptionFrame)
    assert not _kinds(sink_a, InterruptionFrame), "B talking over A's translation must not cut A's own pipeline"


def test_peer_messages_and_gate():
    r = Rooms()
    a, b = Participant(), Participant()
    a.lang, b.lang = "hi", "en"
    seen = []

    async def b_notify(m):
        seen.append(m)

    b.notify = b_notify
    r.join("ROOM1", a)
    r.join("ROOM1", b)

    async def go():
        sink = Sink()
        pipe = Pipeline([PeerTranscript(a, r), RoomGate(a, r), PeerTranslation(a, r), sink])
        task = PipelineWorker(pipe)
        runner = WorkerRunner(handle_sigint=False)
        run = asyncio.create_task(runner.run(task))
        await asyncio.sleep(0.3)
        await task.queue_frames([
            TranscriptionFrame(text="नमस्ते", user_id="u", timestamp="t"),
            LLMContextFrame(LLMContext()),
            LLMTextFrame("Hello"), LLMTextFrame(" there"), LLMFullResponseEndFrame(),
        ])
        await asyncio.sleep(0.3)
        b.lang = "hi"  # now the same language: translation requests are stopped
        await task.queue_frames([LLMContextFrame(LLMContext())])
        await asyncio.sleep(0.2)
        await task.queue_frame(EndFrame())
        await asyncio.wait_for(run, 10)
        return sink

    sink = asyncio.run(go())
    assert {"type": "peer-original", "text": "नमस्ते", "lang": "hi"} in seen
    assert {"type": "peer-translation", "text": "Hello there", "lang": "en"} in seen
    assert len(_kinds(sink, LLMContextFrame)) == 1  # the second one was stopped by the gate


def test_latency_is_measured_from_end_of_speech_to_first_voice():
    from pipecat.frames.frames import UserStoppedSpeakingFrame

    r = Rooms()
    a, b = Participant(), Participant()
    a.lang, b.lang = "hi", "en"
    r.join("ROOM1", a)
    r.join("ROOM1", b)
    times = iter([10.0, 11.5, 99.0, 99.0])
    got = []

    async def on_latency(s):
        got.append(s)

    async def go():
        a.injector, b.injector = PeerInjector(), PeerInjector()
        sink_b = Sink()
        pa = Pipeline([Pass(), RoomLink(a, r, on_latency=on_latency, clock=lambda: next(times)), a.injector, Sink()])
        pb = Pipeline([Pass(), b.injector, sink_b])
        ta, tb = PipelineWorker(pa), PipelineWorker(pb)
        runner = WorkerRunner(handle_sigint=False)
        run = [asyncio.create_task(runner.run(ta)), asyncio.create_task(runner.run(tb))]
        await asyncio.sleep(0.3)
        await ta.queue_frames([UserStoppedSpeakingFrame(), _audio(), _audio()])
        await asyncio.sleep(0.3)
        await ta.queue_frame(EndFrame())
        await tb.queue_frame(EndFrame())
        await asyncio.wait_for(asyncio.gather(*run), 10)

    asyncio.run(go())
    assert got == [1.5]  # measured once, on the first sound only
