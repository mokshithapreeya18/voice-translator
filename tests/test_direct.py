"""Offline tests for the direct voice engine (direct.py). A fake connection stands in for Google's live model."""
import pytest
import asyncio
import contextlib
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipecat.frames.frames import (  # noqa: E402
    InputAudioRawFrame,
    InterimTranscriptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)

import conversation as c  # noqa: E402
import direct as d  # noqa: E402


# --- the pure part ------------------------------------------------------------------------------------------------
def test_codes_and_failures():
    assert d.base_code("hi-IN") == "hi" and d.base_code("te") == "te" and d.base_code("xx") is None and d.base_code(None) is None
    assert d.gemini_code("zh") == "zh-Hans" and d.gemini_code("hi") == "hi"
    assert d.failure_reason(PermissionError("API key not valid")) == "key"
    assert d.failure_reason(RuntimeError("429 RESOURCE_EXHAUSTED quota")) == "limit"
    assert d.failure_reason(RuntimeError("404 model not found")) == "model"
    assert d.failure_reason(RuntimeError("403 FAILED_PRECONDITION: User location is not supported for the API use")) == "region"
    assert d.failure_reason(ConnectionError("reset by peer")) == "network"
    assert d.failure_reason(RuntimeError("the model heard but returned no translation twice in a row")) == "silent"


def test_segmenter_closes_after_quiet_not_while_speaking():
    s = d.Segmenter(quiet=1.0)
    s.add_input("hi", "Where is the", 0.0, lang="en")
    s.add_input("hi", " nearest pharmacy", 0.4, lang="en")
    s.add_output("hi", "सबसे नज़दीकी", 0.8)
    s.add_output("hi", " दवा की दुकान कहाँ है", 1.0)
    assert s.due(1.5) is None  # not quiet long enough
    assert s.due(3.0, speaking=True) is None  # the person is still talking: never close
    b = s.due(2.1)
    assert (b.text, b.heard, b.target) == ("Where is the nearest pharmacy", "en", "hi")
    assert b.translation == "सबसे नज़दीकी दवा की दुकान कहाँ है"
    assert not s.busy and s.due(99) is None  # reset


def test_segmenter_one_device_two_connections_only_one_answers():
    s = d.Segmenter(quiet=1.0)
    # English is spoken. The Hindi-target connection translates; the English-target one only hears it (silent).
    s.add_input("hi", "good morning", 0.0, lang="en")
    s.add_input("en", "good morning", 0.0, lang="en")
    assert s.add_audio("hi", 0.5) is True
    assert s.add_audio("en", 0.5) is False  # a second voice for the same words is dropped
    s.add_output("hi", "सुप्रभात", 0.6)
    s.add_output("en", "good morning", 0.6)  # ignored: not the owner
    b = s.due(2.0)
    assert (b.text, b.translation, b.target, b.heard) == ("good morning", "सुप्रभात", "hi", "en")


def test_segmenter_silent_connection_text_is_not_shown_when_language_is_known():
    s = d.Segmenter(quiet=1.0)
    s.add_input("en", "नमस्ते", 0.0, lang="hi")  # Hindi spoken: the English-target connection answers
    s.add_input("hi", "नमस्ते", 0.0, lang="hi")  # the Hindi-target one just heard Hindi
    s.add_audio("en", 0.3)
    s.add_output("en", "Hello", 0.4)
    b = s.due(2.0)
    assert (b.text, b.target, b.translation, b.heard) == ("नमस्ते", "en", "Hello", "hi")


def test_segmenter_turn_complete_only_counts_from_the_answering_connection():
    s = d.Segmenter(quiet=2.0)
    s.add_input("hi", "hello there", 0.0, lang="en")
    s.add_audio("hi", 0.1)
    s.add_output("hi", "नमस्ते", 0.2)
    s.turn_complete("en", 0.3)  # the silent one finished its empty turn
    assert s.due(1.0) is None
    s.turn_complete("hi", 0.5)
    assert s.due(1.2) is not None  # the owner finished: shorter wait


def test_segmenter_patience_scales_the_wait_and_no_answer_gives_no_target():
    s = d.Segmenter(quiet=1.0)
    s.scale = 2.0
    s.add_input("hi", "hmm", 0.0, lang="en")
    assert s.due(1.5) is None and s.due(2.1) is not None
    s.add_input("hi", "background talk", 0.0)
    b = s.due(2.5)
    assert b.target is None and b.translation == ""  # nothing came back: nothing is shown


def test_segmenter_live_text_uses_interim_words():
    s = d.Segmenter()
    s.add_input("hi", "Where is", 0.0, lang="en", interim=True)
    assert s.live_text() == "Where is"
    s.add_input("hi", "Where is the pharmacy", 0.3, lang="en")
    assert s.live_text() == "Where is the pharmacy"


# --- a fake model ---------------------------------------------------------------------------------------------------
class World:
    """Fake Google: remembers every connection per target, what was sent, and lets a test push messages back."""

    def __init__(self, fail=None):
        self.sessions = {}
        self.sources = []
        self.alsos = []
        self.opened = []
        self.fail = fail

    def open_session(self, target, source=None, also=None):
        world = self
        self.sources.append((target, source))
        self.alsos.append((target, tuple(also or ())))

        @contextlib.asynccontextmanager
        async def cm():
            if world.fail:
                raise world.fail
            session = FakeSession()
            world.sessions.setdefault(target, []).append(session)
            world.opened.append(target)
            try:
                yield session
            finally:
                session.closed = True

        return cm()

    def current(self, target):
        return self.sessions[target][-1]

    def sent(self, target):
        return sum(len(chunk) for s in self.sessions.get(target, []) for chunk in s.sent)


class FakeSession:
    def __init__(self):
        self.q, self.sent, self.closed = asyncio.Queue(), [], False

    async def send_realtime_input(self, audio=None, audio_stream_end=False):
        if audio_stream_end:
            if getattr(self, "refuse_end", False):
                raise ValueError("audio_stream_end is not supported")
            self.ends = getattr(self, "ends", 0) + 1
            return
        self.sent.append(audio.data)

    async def receive(self):
        while True:
            message = await self.q.get()
            if message is None:
                raise ConnectionError("closed by the server")
            yield message
            if getattr(getattr(message, "server_content", None), "turn_complete", None):
                return  # the real SDK ends one pass of receive() at every turn

    def say(self, **content):
        self.q.put_nowait(NS(server_content=NS(**content)))


def heard(text, lang=None):
    return NS(text=text, language_code=lang)


def voice(n=480):
    return NS(parts=[NS(inline_data=NS(data=b"\xd0\x07" * n))])


def pcm(ms=100, loud=True):
    n = 16 * ms
    return InputAudioRawFrame(audio=(b"\x10\x00" * n) if loud else b"\x00\x00" * n, sample_rate=16000, num_channels=1)


def build(world, seat=None, hub=None, **kwargs):
    hub = hub or c.Hub()
    seat = seat or c.Seat(lang="en", hears="hi")
    seat.engine = "direct"
    pushed, latencies, failures = [], [], []
    interp = d.DirectInterpreter(
        seat,
        hub,
        world.open_session,
        on_latency=lambda secs, basis="stop", parts=None: _later(latencies.append((secs, basis))),
        on_failed=lambda reason: _later(failures.append(reason)),
        **kwargs,
    )

    async def keep(frame, direction=None):
        pushed.append(frame)

    interp.push_frame = keep
    interp.segmenter.quiet = 0.15
    interp.hold_secs = 0.05  # the real wait is 1 s; tests do not wait that long
    interp.lead_secs = 0.0  # (and the real voice waits for 0.6 s of sound; the fake sound is 0.02 s long)
    return interp, seat, hub, pushed, latencies, failures


async def _later(value=None):
    return value


async def settle(secs=0.45):
    await asyncio.sleep(secs)


def kinds(frames):
    return [type(f).__name__ for f in frames]


# --- the pipeline step ---------------------------------------------------------------------------------------------
def test_one_device_both_languages_hear_the_speech_and_one_translation_comes_out():
    world = World()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        assert sorted(world.opened) == ["en", "hi"]  # one connection per language
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        for _ in range(5):
            await interp.process_frame(pcm(100), None)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.1)
        assert world.sent("hi") == 5 * 3200 and world.sent("en") == 5 * 3200  # update GC: both connections hear it (nobody is asked who speaks), in 100 ms chunks
        hi, en = world.current("hi"), world.current("en")
        hi.say(input_transcription=heard("Where is the pharmacy", "en"))
        en.say(input_transcription=heard("Where is the pharmacy", "en"))
        hi.say(model_turn=voice())
        en.say(model_turn=voice())  # a second voice must not be played
        hi.say(output_transcription=heard("फार्मेसी कहाँ है"))
        await settle(0.6)
        await interp.stop()
        return pushed, seat, latencies

    pushed, seat, latencies = asyncio.run(run())
    names = kinds(pushed)
    assert names.count("TTSAudioRawFrame") == 1  # exactly one voice
    assert names.index("TTSStartedFrame") < names.index("TTSAudioRawFrame") < names.index("TranscriptionFrame")
    spoken = next(f for f in pushed if isinstance(f, TranscriptionFrame))
    assert spoken.text == "Where is the pharmacy" and spoken.language.value.startswith("en")
    assert [f.text for f in pushed if isinstance(f, LLMTextFrame)] == ["फार्मेसी कहाँ है"]
    assert names.index("LLMFullResponseStartFrame") < names.index("LLMTextFrame") < names.index("LLMFullResponseEndFrame") < names.index("TTSStoppedFrame")
    assert "UserStartedSpeakingFrame" in names and "UserStoppedSpeakingFrame" in names  # drives the page's indicator
    audio = next(f for f in pushed if isinstance(f, TTSAudioRawFrame))
    assert (audio.sample_rate, audio.num_channels) == (24000, 1)
    assert seat.turn_target == "hi"
    assert len(latencies) == 1 and latencies[0][1] == "stop" and 0 <= latencies[0][0] < 2  # counted from when the person stopped, not from when they started


def test_hindi_answers_with_english_without_tapping_anything():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        hi, en = world.current("hi"), world.current("en")
        hi.say(input_transcription=heard("मुझे दवाई चाहिए", "hi"))  # the Hindi-target connection: nothing to do
        en.say(input_transcription=heard("मुझे दवाई चाहिए", "hi"))
        en.say(model_turn=voice(), output_transcription=heard("I need medicine"))
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.9)
        await interp.stop()
        return pushed, seat

    pushed, seat = asyncio.run(run())
    assert seat.turn_target == "en"
    assert next(f for f in pushed if isinstance(f, TranscriptionFrame)).text == "मुझे दवाई चाहिए"
    assert [f.text for f in pushed if isinstance(f, LLMTextFrame)] == ["I need medicine"]


def test_live_words_are_shown_while_the_person_talks():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        world.current("hi").say(interim_input_transcription=heard("Where is", "en"))
        await settle(0.1)
        await interp.stop()
        return pushed

    interims = [f for f in asyncio.run(run()) if isinstance(f, InterimTranscriptionFrame)]
    assert interims and interims[0].text == "Where is"


def test_silence_from_the_closed_microphone_and_quiet_room_noise_are_not_sent():
    world = World()

    async def run():
        interp, *_ = build(world)
        await interp.refresh()
        await settle(0.1)
        for _ in range(10):
            await interp.process_frame(pcm(100, loud=False), None)  # exact zeros: the microphone gate is closed
        await interp.process_frame(pcm(100), None)  # sound but no speech detected yet: only kept as a pre-roll
        await settle(0.1)
        sent = world.sent("hi") + world.sent("en")
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)  # now the pre-roll goes out
        await settle(0.1)
        await interp.stop()
        return sent, world.sent("hi")

    before, after = asyncio.run(run())
    assert before == 0
    assert after == 3200  # the 100 ms of pre-roll fills exactly one chunk; the zero frames were never sent


def test_a_connection_closed_by_the_model_is_reopened_and_no_audio_is_lost():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        await interp.refresh()
        await settle(0.1)
        assert world.opened.count("hi") == 1
        world.current("hi").q.put_nowait(None)  # the server hangs up (for example after 120 s of silence)
        world.current("en").q.put_nowait(None)
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        for _ in range(3):
            await interp.process_frame(pcm(100), None)
        await settle(0.2)
        await interp.stop()
        return world

    w = asyncio.run(run())
    assert w.opened.count("hi") == 2 and w.opened.count("en") == 2
    assert w.sent("hi") >= 3 * 3200 - 3200  # what was said while it reopened was kept and then sent


def test_go_away_replaces_the_connection_before_the_next_audio():
    world = World()

    async def run():
        interp, *_ = build(world)
        await interp.refresh()
        await settle(0.1)
        world.current("hi").q.put_nowait(NS(go_away=NS(time_left="50s"), server_content=None))
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        await settle(0.2)
        await interp.stop()
        return world

    w = asyncio.run(run())
    assert w.opened.count("hi") == 2


def test_refused_key_is_reported_once_and_nothing_else_is_tried():
    world = World(fail=PermissionError("API key not valid. Please pass a valid API key. 403"))

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        await interp.refresh()
        await settle(0.2)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await settle(0.1)
        await interp.stop()
        return failures, world.opened

    failures, opened = asyncio.run(run())
    assert failures == ["key"] and opened == []


def test_two_devices_one_connection_into_the_partners_language():
    world = World()
    hub = c.Hub()
    mine, theirs = c.Seat(lang="en", hears=None), c.Seat(lang="hi", hears=None)
    hub.join("ROOM1", mine)
    interp, *_ = build(world, seat=mine, hub=hub)
    assert interp.targets() == []  # alone: nobody to translate for

    async def run():
        hub.join("ROOM1", theirs)
        assert interp.targets() == ["hi"]
        await interp.refresh()
        await settle(0.1)
        theirs.lang = "te"
        await interp.refresh()  # the other person changed language: the old connection is closed, a new one opened
        await settle(0.1)
        await interp.stop()

    asyncio.run(run())
    assert world.opened == ["hi", "te"]
    assert world.sessions["hi"][0].closed


def test_same_language_on_both_devices_translates_nothing():
    hub = c.Hub()
    mine, theirs = c.Seat(lang="en"), c.Seat(lang="en")
    hub.join("ROOM1", mine)
    hub.join("ROOM1", theirs)
    interp, *_ = build(World(), seat=mine, hub=hub)
    assert interp.targets() == []


def test_a_sentence_that_is_the_translation_just_played_here_is_dropped():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        seat.echo_text, seat.echo_until = "सबसे नज़दीकी दवा की दुकान कहाँ है", hub.clock() + 30
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        hi = world.current("hi")
        hi.say(input_transcription=heard("सबसे नज़दीकी दवा की दुकान कहाँ है", "hi"), model_turn=voice())
        hi.say(output_transcription=heard("Where is the nearest pharmacy"))
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.9)
        await interp.stop()
        return pushed

    pushed = asyncio.run(run())
    assert not any(isinstance(f, (TranscriptionFrame, LLMTextFrame)) for f in pushed)  # no bubble for an echo


def test_the_page_gets_the_original_and_the_translation_through_the_same_narrators():
    """The frames this step makes are exactly what the existing narrators turn into page messages."""
    world = World()
    hub = c.Hub()
    seat = c.Seat(lang="en", hears="hi", auto=True)
    seen = []
    seat.notify = lambda m: _later(seen.append(m))

    async def run():
        interp, _, _, pushed, *_ = build(world, seat=seat, hub=hub)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        hi = world.current("hi")
        hi.say(input_transcription=heard("Thank you very much", "en"), model_turn=voice(), output_transcription=heard("बहुत धन्यवाद"))
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.9)
        await interp.stop()
        heard_by, said_by = c.Narrator(seat, hub, "original"), c.Narrator(seat, hub, "translation")
        for proc in (heard_by, said_by):
            async def keep(frame, direction=None):
                return None

            proc.push_frame = keep
        for f in pushed:
            await heard_by.process_frame(f, None)
            await said_by.process_frame(f, None)

    asyncio.run(run())
    shown = [m for m in seen if m["type"] in ("original", "translation")]
    assert shown[0] == {"type": "original", "lang": "en", "text": "Thank you very much", "who": "me"}
    assert {k: v for k, v in shown[1].items() if k != "voice"} == {"type": "translation", "lang": "hi", "text": "बहुत धन्यवाद", "who": "me"}


def test_the_floor_is_claimed_while_talking_in_a_room():
    world = World()
    hub = c.Hub()
    mine, theirs = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", mine)
    hub.join("ROOM1", theirs)

    async def run():
        interp, *_ = build(world, seat=mine, hub=hub)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        assert mine.talking and hub.floor(mine).holder is mine
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        assert not mine.talking
        await interp.stop()

    asyncio.run(run())


# --- inside real Pipecat pipelines (start, end, hand-over between two people) -----------------------------------------
from pipecat.frames.frames import EndFrame  # noqa: E402
from pipecat.pipeline.pipeline import Pipeline  # noqa: E402
from pipecat.pipeline.runner import PipelineRunner  # noqa: E402
from pipecat.pipeline.task import PipelineTask  # noqa: E402
from pipecat.processors.frame_processor import FrameProcessor  # noqa: E402


class Speaker(FrameProcessor):
    def __init__(self):
        super().__init__()
        self.audio = 0

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, TTSAudioRawFrame):
            self.audio += 1
        await self.push_frame(frame, direction)


def test_two_people_in_a_room_through_real_pipelines():
    """A (English) speaks; B (Hindi) hears the voice and sees both texts; A hears nothing back. Closing the call
    closes the connection to the model."""
    world = World()
    hub = c.Hub()
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    a.engine = b.engine = "direct"
    hub.join("ROOM1", a)
    hub.join("ROOM1", b)
    pages = {a: [], b: []}
    for s in (a, b):
        s.notify = (lambda lst: (lambda m: _later(lst.append(m))))(pages[s])
    speakers = {a: Speaker(), b: Speaker()}
    interps, tasks = {}, {}
    for s in (a, b):
        interps[s] = d.DirectInterpreter(s, hub, world.open_session)
        interps[s].segmenter.quiet = 0.15
        interps[s].hold_secs = 0.05
        interps[s].lead_secs = 0.0
        tasks[s] = PipelineTask(
            Pipeline(
                [
                    interps[s],
                    c.Narrator(s, hub, "original"),
                    c.Narrator(s, hub, "translation"),
                    c.Handoff(s, hub),
                    s.injector,
                    speakers[s],
                ]
            )
        )

    async def run():
        runs = [asyncio.create_task(PipelineRunner(handle_sigint=False).run(tasks[s])) for s in (a, b)]
        await asyncio.sleep(0.4)
        assert world.opened.count("hi") == 1 and world.opened.count("en") == 1  # A -> Hindi, B -> English
        await tasks[a].queue_frames([VADUserStartedSpeakingFrame(start_secs=0.2)] + [pcm(100) for _ in range(3)])
        await asyncio.sleep(0.2)
        session = world.current("hi")  # A's words are translated into Hindi
        session.say(input_transcription=heard("Good evening", "en"), model_turn=voice(), output_transcription=heard("शुभ संध्या"))
        await tasks[a].queue_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2))
        await asyncio.sleep(0.9)
        for s in (a, b):
            await tasks[s].queue_frame(EndFrame())
        await asyncio.gather(*runs)

    asyncio.run(run())
    assert speakers[b].audio == 1 and speakers[a].audio == 0
    for s, who in ((a, "me"), (b, "peer")):
        texts = [(m["type"], m["text"], m["who"]) for m in pages[s] if m["type"] in ("original", "translation")]
        assert texts == [("original", "Good evening", who), ("translation", "शुभ संध्या", who)]
    assert all(sess.closed for sessions in world.sessions.values() for sess in sessions)  # nothing left open


# --- corner cases found in the audit ---------------------------------------------------------------------------------
def test_a_connection_that_never_opens_is_given_up_and_reported(monkeypatch):
    monkeypatch.setattr(d, "CONNECT_TIMEOUT", 0.2)

    class Hang:
        def open_session(self, target, source=None, also=None):
            @contextlib.asynccontextmanager
            async def cm():
                await asyncio.sleep(30)  # Google never answers
                yield None

            return cm()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(Hang())
        await interp.refresh()
        await settle(0.6)
        await interp.stop()
        return failures

    assert asyncio.run(run()) == ["network"]  # the page can then offer the standard engine


def test_after_a_final_failure_speech_does_not_try_to_reconnect():
    world = World(fail=PermissionError("API key not valid 403"))

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        await interp.refresh()
        await settle(0.2)
        for _ in range(3):
            await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
            await interp.process_frame(pcm(100), None)
            await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.2)
        await interp.stop()
        return failures, world.opened

    failures, opened = asyncio.run(run())
    assert failures == ["key"] and opened == []


def test_a_translation_without_original_words_is_still_shown():
    world = World()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.1)
        hi = world.current("hi")
        hi.say(model_turn=voice())
        hi.say(output_transcription=heard("नमस्ते"))
        await settle(1.0)  # (one device: a first voice with no words yet waits a moment, see VERDICT_MAX_SECS)
        await interp.stop()
        return pushed

    pushed = asyncio.run(run())
    texts = [f.text for f in pushed if isinstance(f, TranscriptionFrame)]
    assert texts == ["\u2026"] and [f.text for f in pushed if isinstance(f, LLMTextFrame)] == ["नमस्ते"]


def test_a_delay_is_measured_from_the_latest_speech_not_from_an_unanswered_one(monkeypatch):
    monkeypatch.setattr(d, "UNANSWERED_SECS", 0.3)
    world = World()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        # first speech: nothing comes back (noise, or the model had nothing to translate)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.5)
        # second speech, answered: the delay must be small, not "since the first one"
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.1)
        world.current("hi").say(input_transcription=heard("hello", None))  # the words come with the voice, as they do
        world.current("hi").say(model_turn=voice())
        await settle(0.4)
        await interp.stop()
        return latencies

    latencies = asyncio.run(run())
    assert len(latencies) == 1 and latencies[0][0] < 0.45


# --- attack tests: hostile or broken input ------------------------------------------------------------------------------
def test_garbage_messages_from_the_model_never_break_the_call():
    world = World()
    garbage = [
        NS(server_content=NS(input_transcription=NS(text=123, language_code=5))),
        NS(server_content=NS(input_transcription=NS(text=None, language_code=None))),
        NS(server_content=NS(output_transcription=NS(text=["not", "text"]))),
        NS(server_content=NS(model_turn=NS(parts=[NS(inline_data=NS(data=None))]))),
        NS(server_content=NS(model_turn=NS(parts=None))),
        NS(server_content=NS(model_turn=NS(parts=[NS(inline_data=NS(data=b"\x01"))]))),  # one byte: half a sample
        NS(server_content=None),
        NS(),
        NS(go_away=NS(time_left="50s")),
    ]

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        for message in garbage:
            world.current("hi").q.put_nowait(message)
        await settle(0.3)
        # the call still works afterwards
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        await settle(0.2)
        s = world.current("hi")
        s.say(input_transcription=heard("Where is the pharmacy", "en"), model_turn=voice())
        s.say(output_transcription=heard("फार्मेसी कहाँ है"))
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.8)
        await interp.stop()
        return pushed

    pushed = asyncio.run(run())
    assert [f.text for f in pushed if isinstance(f, LLMTextFrame)][-1:] == ["फार्मेसी कहाँ है"]
    for f in pushed:
        if isinstance(f, TTSAudioRawFrame):
            assert len(f.audio) % 2 == 0  # never half a sample, which would break the speaker's encoder


def test_stopping_the_call_while_a_connection_is_still_opening_does_not_hang():
    class Slow:
        def open_session(self, target, source=None, also=None):
            @contextlib.asynccontextmanager
            async def cm():
                await asyncio.sleep(30)
                yield None

            return cm()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(Slow())
        await interp.refresh()
        await asyncio.sleep(0.1)
        await asyncio.wait_for(interp.stop(), 2)  # must return promptly

    asyncio.run(run())


def test_a_crashing_latency_callback_does_not_kill_the_voice():
    world = World()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)

        async def boom(*a, **k):
            raise RuntimeError("page gone")

        interp.on_latency = boom
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        await settle(0.1)
        s = world.current("hi")
        s.say(input_transcription=heard("Hello there", "en"), model_turn=voice())
        s.say(output_transcription=heard("नमस्ते"))
        s.say(model_turn=voice())
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.8)
        await interp.stop()
        return pushed

    pushed = asyncio.run(run())
    assert sum(isinstance(f, TTSAudioRawFrame) for f in pushed) >= 1
    assert [f.text for f in pushed if isinstance(f, LLMTextFrame)] == ["नमस्ते"]


def test_the_partner_leaving_in_the_middle_closes_the_connection_and_drops_the_voice():
    world = World()

    async def run():
        hub = c.Hub()
        a, b = c.Seat(lang="en"), c.Seat(lang="hi")
        hub.join("ROOM1", a)
        hub.join("ROOM1", b)
        interp, seat, hub, pushed, latencies, failures = build(world, seat=a, hub=hub)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        assert world.opened == ["hi"]
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        await settle(0.1)
        hub.leave(b)  # the other person closes their tab
        await interp.refresh()
        await settle(0.1)
        audio_before = sum(isinstance(f, TTSAudioRawFrame) for f in pushed)
        await interp.process_frame(pcm(100), None)  # still talking into an empty room
        await settle(0.2)
        await interp.stop()
        return world, audio_before

    world, _ = asyncio.run(run())
    assert world.current("hi").closed  # nothing is sent to Google for a room with nobody in it
    assert world.sent("hi") == 3200  # only what was said while the partner was still there


def test_changing_language_in_the_middle_of_a_call_moves_the_connections():
    world = World()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        await interp.refresh()
        await settle(0.1)
        seat.hears = "te"  # the person picks Telugu instead of Hindi
        await interp.refresh()
        await settle(0.1)
        opened = sorted(world.opened)
        closed_hi = world.current("hi").closed
        await interp.stop()
        return opened, closed_hi

    opened, closed_hi = asyncio.run(run())
    assert opened == ["en", "en", "hi", "te"] and closed_hi  # the English connection is opened again: its speaker language is now Telugu
    assert ("te", "en") in world.sources and ("en", "te") in world.sources


def test_direct_parts_only_use_marks_that_were_seen():
    import direct

    d = direct.DirectInterpreter.__new__(direct.DirectInterpreter)
    d._m = {"first_input": 11.0, "stopped": 12.0}
    parts = d._direct_parts(10.0, 13.5)
    assert parts == {"hears_first_words": 1.0, "first_sound": 3.5, "you_talked": 2.0, "after_you_stopped": 1.5}
    d._m = {}
    assert d._direct_parts(10.0, 11.0) == {"first_sound": 1.0}


def test_segmenter_finish_now_closes_the_bubble_sooner_than_the_long_pause():
    s = d.Segmenter(quiet=1.6)
    s.add_input("hi", "Where is the pharmacy", 0.0, lang="en")
    s.add_output("hi", "फार्मेसी कहाँ है", 0.2)
    assert s.due(1.0) is None  # the normal pause has not passed
    s.finish_now()
    assert s.due(0.5) is None  # still a moment after the last words from the model
    bubble = s.due(0.2 + d.Segmenter.AFTER_TURN)
    assert bubble is not None and bubble.translation == "फार्मेसी कहाँ है"


def test_stop_ends_the_turn_at_once_but_the_stream_to_the_model_goes_on_in_real_time_until_it_has_finished():
    """The model is a few seconds behind the speaker. Cutting its input at Stop has been seen to make it stop speaking in the middle
    of the translation, so after Stop silence keeps flowing (real time, never a burst) while the model is still answering."""
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp.segmenter.quiet = 0.5
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        for _ in range(3):
            await interp.process_frame(pcm(100), None)
        hi = world.current("hi")
        hi.say(input_transcription=heard("Where is the pharmacy", "en"))
        hi.say(model_turn=voice())
        hi.say(output_transcription=heard("फार्मेसी कहाँ है"))
        await settle(0.1)
        await interp.end_turn()  # the person tapped Stop while the voice detector still said "speaking"
        sent_before = world.sent("hi")
        await settle(0.6)
        sent_after = world.sent("hi")
        await interp.stop()
        return pushed, world, sent_before, sent_after

    pushed, world, sent_before, sent_after = asyncio.run(run())
    assert sent_after > sent_before  # silence went on (and only silence: nothing but the tail)
    assert getattr(world.current("hi"), "ends", 0) == 0  # no "end of audio" signal: that is not what the model needs
    assert [f.text for f in pushed if isinstance(f, LLMTextFrame)] == ["फार्मेसी कहाँ है"]


def test_one_device_manual_nothing_is_played_or_closed_at_a_pause_only_at_stop():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        seat.manual = True
        interp.hold_secs = 0.0
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        hi = world.current("hi")
        hi.say(input_transcription=heard("Where is", "en"), model_turn=voice(), output_transcription=heard("कहाँ है"))
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)  # a pause in the middle
        await settle(2.4)  # longer than the model quiet time
        during = (sum(isinstance(f, TTSAudioRawFrame) for f in pushed), sum(isinstance(f, LLMTextFrame) for f in pushed))
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)  # carries on
        hi.say(input_transcription=heard(" the pharmacy", "en"), model_turn=voice(), output_transcription=heard(" फार्मेसी"))
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await interp.end_turn()  # Stop
        await settle(1.5)
        await interp.stop()
        return pushed, during

    pushed, during = asyncio.run(run())
    assert during == (0, 0)  # the pause did not end the sentence, and nothing was played
    assert [f.text for f in pushed if isinstance(f, LLMTextFrame)] == ["कहाँ है फार्मेसी"]  # ONE translation, after Stop
    assert sum(isinstance(f, TTSAudioRawFrame) for f in pushed) == 2


def test_a_translation_is_not_given_up_as_empty_while_the_model_is_still_working_on_it():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp.segmenter.quiet = 0.3
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        hi = world.current("hi")
        hi.say(input_transcription=heard("Where is the pharmacy", "en"))  # the words are known, the translation is not here yet
        await settle(1.0)  # much longer than the quiet time
        early = [f.text for f in pushed if isinstance(f, LLMTextFrame)]
        hi.say(model_turn=voice(), output_transcription=heard("फार्मेसी कहाँ है"))
        await settle(1.5)
        await interp.stop()
        return early, [f.text for f in pushed if isinstance(f, LLMTextFrame)]

    early, final = asyncio.run(run())
    assert early == []  # not closed as "nothing came back"
    assert final == ["फार्मेसी कहाँ है"]  # the late translation still belongs to the words that were heard


def test_the_voice_waits_while_the_person_is_still_talking_and_nothing_after_the_first_word_is_lost():
    """"Hi," is translated by the model at once. The voice must not play (it would close the microphone and the rest of the
    sentence would be lost): it plays after the person has paused, as ONE translation."""
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp.hold_secs = 0.4
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        hi = world.current("hi")
        hi.say(input_transcription=heard("Hi,", "en"), model_turn=voice(), output_transcription=heard("नमस्ते,"))
        await settle(0.3)
        played_early = sum(isinstance(f, TTSAudioRawFrame) for f in pushed)
        for _ in range(4):  # the person carries on, nothing is gated, everything is sent
            await interp.process_frame(pcm(100), None)
        hi.say(input_transcription=heard(" where is the pharmacy", "en"), model_turn=voice(), output_transcription=heard(" फार्मेसी कहाँ है"))
        await settle(0.1)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.2)
        played_in_pause = sum(isinstance(f, TTSAudioRawFrame) for f in pushed)
        await settle(1.2)
        await interp.stop()
        return pushed, played_early, played_in_pause, world.sent("hi")

    pushed, early, in_pause, sent = asyncio.run(run())
    assert early == 0  # nothing played while the person was talking
    assert in_pause == 0  # nor during the first part of the pause
    assert sent >= 5 * 3200  # all of the sentence reached the model (and then silence in real time, while the model answers)
    assert sum(isinstance(f, TTSAudioRawFrame) for f in pushed) == 2  # both parts, in order, after the pause
    assert [f.text for f in pushed if isinstance(f, LLMTextFrame)] == ["नमस्ते, फार्मेसी कहाँ है"]
    names = kinds(pushed)
    assert names.index("TTSStartedFrame") < names.index("TTSAudioRawFrame") and names.count("TTSStartedFrame") == 1


def test_a_muted_microphone_in_the_middle_of_a_sentence_does_not_hold_the_voice_for_ever(monkeypatch):
    monkeypatch.setattr(d, "MIC_GONE_SECS", 0.3)
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        world.current("hi").say(input_transcription=heard("Hi", "en"), model_turn=voice(), output_transcription=heard("नमस्ते"))
        await settle(1.2)  # no more sound, and the voice detector never says "stopped" (the page muted the microphone)
        await interp.stop()
        return pushed

    pushed = asyncio.run(run())
    assert any(isinstance(f, TTSAudioRawFrame) for f in pushed)


def test_send_now_plays_the_held_voice_at_once():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp.hold_secs = 5.0
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        world.current("hi").say(input_transcription=heard("Hi", "en"), model_turn=voice(), output_transcription=heard("नमस्ते"))
        await settle(0.3)
        before = sum(isinstance(f, TTSAudioRawFrame) for f in pushed)
        await interp.end_turn()
        await settle(0.3)
        after = sum(isinstance(f, TTSAudioRawFrame) for f in pushed)
        await interp.stop()
        return before, after

    before, after = asyncio.run(run())
    assert before == 0 and after == 1


def test_each_connection_is_told_which_language_is_spoken_into_it():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        await interp.refresh()
        await settle(0.1)
        await interp.stop()

    asyncio.run(run())
    assert sorted(world.sources) == [("en", "hi"), ("hi", "en")]  # into English: Hindi is spoken; into Hindi: English is spoken


def test_switching_the_languages_round_opens_nothing_new_and_both_connections_always_hear_everything():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        opened_before = list(world.opened)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        for _ in range(3):
            await interp.process_frame(pcm(100), None)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.1)
        seat.lang, seat.hears = "hi", "en"  # the other card is tapped: Hindi is spoken now
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        for _ in range(2):
            await interp.process_frame(pcm(100), None)
        await settle(0.1)
        await interp.stop()
        return opened_before, list(world.opened), world.sent("hi"), world.sent("en")

    before, after, to_hindi, to_english = asyncio.run(run())
    assert before == after  # both connections were already open and stay so
    assert to_hindi == 5 * 3200 and to_english == 5 * 3200  # update GC: nothing is routed by who was tapped: the connection into the spoken language stays quiet by itself


def test_a_server_that_refuses_the_language_hint_is_connected_to_without_it_and_not_asked_again():
    calls = []

    class Refuses:
        def __init__(self, hinted):
            self.hinted = hinted

        async def __aenter__(self):
            calls.append(self.hinted)
            if self.hinted:
                raise ValueError("400 INVALID_ARGUMENT: Unknown name \"language_codes\"")
            return "session"

        async def __aexit__(self, *exc):
            return False

    state = {}

    async def run():
        out = []
        for _ in range(2):
            async with d.HintedConnect(lambda hinted: Refuses(hinted), True, state) as session:
                out.append(session)
        return out

    assert asyncio.run(run()) == ["session", "session"]
    assert calls == [True, False, False]  # the second connection did not even try the hint


def test_a_refusal_that_is_not_about_the_hint_is_not_hidden():
    class Down:
        def __init__(self, hinted):
            pass

        async def __aenter__(self):
            raise ConnectionError("network is down")

        async def __aexit__(self, *exc):
            return False

    async def run():
        async with d.HintedConnect(lambda hinted: Down(hinted), True, {}):
            pass

    try:
        asyncio.run(run())
    except ConnectionError:
        return
    raise AssertionError("the error must reach the caller")


def test_a_short_piece_of_voice_waits_for_a_little_more_before_playing_so_it_does_not_break_up():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp.lead_secs = 0.6
        interp.hold_secs = 0.0
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        hi = world.current("hi")
        hi.say(input_transcription=heard("Hi", "en"), model_turn=voice(480), output_transcription=heard("नमस्ते"))  # 0.02 s of sound
        await settle(0.3)
        early = sum(isinstance(f, TTSAudioRawFrame) for f in pushed)
        hi.say(model_turn=voice(24000))  # one more second arrives
        await settle(0.3)
        later = sum(isinstance(f, TTSAudioRawFrame) for f in pushed)
        await interp.stop()
        return early, later

    early, later = asyncio.run(run())
    assert early == 0 and later == 2  # both pieces were played together once 0.6 s was there


def test_the_report_says_how_the_voice_arrived_and_whether_it_broke_up():
    interp = d.DirectInterpreter.__new__(d.DirectInterpreter)
    interp._v = {}
    assert interp._voice_summary() is None
    interp._v = {"chunks": 3, "secs": 1.5, "first_at": 10.0, "last_at": 11.0, "gaps": 1, "gap_secs": 0.4}
    assert interp._voice_summary() == {"pieces": 3, "sound": 1.5, "breaks": 1, "break_secs": 0.4, "pace": 1.5}


def test_a_piece_of_voice_that_ends_in_the_middle_of_a_sample_does_not_shift_the_rest():
    got = []

    async def run():
        async def on_event(target, kind, **info):
            if kind == "audio":
                got.append(info["data"])

        link = d.GeminiLink("hi", lambda *a, **k: None, on_event, asyncio.get_event_loop().time)

        def message(data):
            blob = NS(data=data)
            return NS(go_away=None, server_content=NS(model_turn=NS(parts=[NS(inline_data=blob)]), turn_complete=False))

        await link._read(message(b"\x01\x02\x03"))  # 1.5 samples
        await link._read(message(b"\x04\x05\x06"))  # 3 bytes more: the half sample is finished first

    asyncio.run(run())
    assert b"".join(got) == b"\x01\x02\x03\x04\x05\x06" and all(len(x) % 2 == 0 for x in got)


def test_a_refused_preset_voice_is_dropped_and_the_hint_is_kept():
    calls = []

    class Refuses:
        def __init__(self, hinted, voiced):
            self.hinted, self.voiced = hinted, voiced

        async def __aenter__(self):
            calls.append((self.hinted, self.voiced))
            if self.voiced:
                raise ValueError("400 INVALID_ARGUMENT: voice_name Kore is not available for this model")
            return "session"

        async def __aexit__(self, *exc):
            return False

    state = {}

    async def run():
        out = []
        for _ in range(2):
            async with d.HintedConnect(lambda hinted, voiced: Refuses(hinted, voiced), True, state, voiced=True) as session:
                out.append(session)
        return out

    assert asyncio.run(run()) == ["session", "session"]
    assert calls == [(True, True), (True, False), (True, False)]  # the voice is not asked for again, the hint still is


def voice_pcm(ms=100):
    return InputAudioRawFrame(audio=b"\xd0\x07" * (16 * ms), sample_rate=16000, num_channels=1)  # amplitude 2000: real speech, not a closed microphone


def test_one_device_the_tap_starts_the_speech_and_the_last_sound_after_stop_does_not_start_another():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        seat.manual = True
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(voice_pcm(100), None)  # first sound after the tap, no voice detector involved
        started = interp._speaking
        await interp.end_turn()  # Stop
        await interp.process_frame(voice_pcm(100), None)  # the microphone had not closed yet: the tail of the last word
        tail_started_new = interp._speaking
        await interp.process_frame(pcm(100, loud=False), None)  # microphone closed
        await interp.process_frame(voice_pcm(100), None)  # tapped again
        second = interp._speaking
        await interp.stop()
        return started, tail_started_new, second

    started, tail_started_new, second = asyncio.run(run())
    assert started and not tail_started_new and second


def test_one_device_a_closed_microphone_that_is_not_exactly_silent_does_not_start_speech():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        seat.manual = True
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        hiss = InputAudioRawFrame(audio=b"\x03\x00\xfd\xff" * 800, sample_rate=16000, num_channels=1)  # +-3: a codec's noise floor
        for _ in range(5):
            await interp.process_frame(hiss, None)
        idle = interp._speaking
        await interp.process_frame(voice_pcm(100), None)
        spoke = interp._speaking
        await interp.stop()
        return idle, spoke

    idle, spoke = asyncio.run(run())
    assert not idle and spoke


def test_a_connection_that_hears_but_never_translates_is_replaced_and_after_two_in_a_row_the_page_is_told(monkeypatch):
    """Reported fault of Google's live translation: the connection opens healthy, writes down what it heard, and returns nothing."""
    monkeypatch.setattr(d, "WAIT_MODEL_SECS", 0.2)
    world = World()

    async def one_sentence(interp):
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        for _ in range(12):
            await interp.process_frame(pcm(100), None)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.1)
        world.current("hi").say(input_transcription=heard("Where is the pharmacy", "en"))  # heard, never translated
        await settle(0.8)

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await one_sentence(interp)
        first = (list(failures), len(world.sessions["hi"]))
        await one_sentence(interp)
        await interp.stop()
        return first, failures, seat.marks.get("why", "")

    first, failures, why = asyncio.run(run())
    assert first[0] == []  # one mute sentence only replaces the connection
    assert failures == ["silent"]  # the second one tells the page (it offers the standard engine)
    assert "no translation" in why


def test_a_sentence_that_was_translated_resets_the_mute_count(monkeypatch):
    monkeypatch.setattr(d, "WAIT_MODEL_SECS", 0.2)
    world = World()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        for ok in (False, True, False):
            await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
            for _ in range(12):
                await interp.process_frame(pcm(100), None)
            await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
            await settle(0.1)
            hi = world.current("hi")
            hi.say(input_transcription=heard("Where is the pharmacy", "en"))
            if ok:
                hi.say(model_turn=voice(), output_transcription=heard("फार्मेसी कहाँ है"))
            await settle(0.9)
        await interp.stop()
        return failures

    assert asyncio.run(run()) == []  # mute, fine, mute: never two in a row


@pytest.mark.parametrize("voice,hint", [(None, False), (None, True), ("Kore", False), ("Kore", True)])
def test_the_real_google_session_opener_connects_with_and_without_a_preset_voice_or_hint(monkeypatch, voice, hint):
    """The opener that talks to Google was never run by the other tests (they use a fake opener). Run it with Google's client replaced."""
    import google.genai as genai

    seen = {}

    class Live:
        def connect(self, model, config):
            seen["model"], seen["config"] = model, config

            @contextlib.asynccontextmanager
            async def cm():
                yield "session"

            return cm()

    class FakeClient:
        def __init__(self, **kwargs):
            self.aio = NS(live=Live())

    monkeypatch.setattr(genai, "Client", FakeClient)
    open_session = d.google_sessions("key", "some-model", voice, hint)

    async def run():
        async with open_session("hi", "en") as session:
            return session

    assert asyncio.run(run()) == "session"
    config = seen["config"]
    assert (config.speech_config is not None) == bool(voice)  # a preset voice only when asked for
    assert (config.input_audio_transcription.language_codes is not None) == hint  # the language hint only when asked for
    assert config.translation_config.target_language_code == "hi"


def test_after_stop_the_bubble_closes_sooner_than_in_the_normal_case():
    def closes_at(closing):
        s = d.Segmenter()
        s.add_input("hi", "Where is the pharmacy", 0.0, lang="en")
        s.add_output("hi", "फार्मेसी कहाँ है", 0.1)
        s.add_audio("hi", 0.2)
        if closing:
            s.close_soon()
        t = 0.2
        while s.due(t) is None:
            t = round(t + 0.05, 2)
            assert t < 5
        return t

    assert closes_at(False) >= 1.7  # 1.6 s of quiet
    assert 0.6 <= closes_at(True) <= 0.75  # 0.45 s of quiet after the last sound at 0.2 s


def test_one_device_the_page_is_released_when_the_voice_has_played_not_when_the_late_text_has_arrived():
    """The model's written translation can arrive a good while after its voice. The microphones must not wait for it."""
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        seat.manual = True
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        for _ in range(5):
            await interp.process_frame(voice_pcm(100), None)
        await interp.end_turn()
        hi = world.current("hi")
        hi.say(input_transcription=heard("Where is the pharmacy", "en"))
        hi.say(model_turn=voice())
        hi.say(turn_complete=True)  # the model says it has finished
        await settle(0.5)
        early = kinds(pushed)
        hi.say(output_transcription=heard("फार्मेसी कहाँ है"))  # the written translation comes late
        await settle(1.4)
        await interp.stop()
        return early, [f.text for f in pushed if isinstance(f, LLMTextFrame)], kinds(pushed)

    early, texts, names = asyncio.run(run())
    assert "TTSStoppedFrame" in early and "LLMTextFrame" not in early  # released before the text
    assert texts == ["फार्मेसी कहाँ है"]  # and the late text still reached its bubble
    assert names.count("TTSStoppedFrame") == 1  # the page is not told twice


def _padding(n=480):
    return NS(parts=[NS(inline_data=NS(data=b"\x00\x00" * n))])  # silence, as a model may pad its voice


def test_silent_padding_after_the_voice_does_not_hold_the_page_back():
    """Real model voice can be followed by quiet pieces (and the "finished" signal can be late). They are not voice: the page is released
    right after the last audible sound, and the padding never goes to the speaker."""
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        seat.manual = True
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        for _ in range(5):
            await interp.process_frame(voice_pcm(100), None)
        await interp.end_turn()
        hi = world.current("hi")
        hi.say(input_transcription=heard("Where is the pharmacy", "en"))
        hi.say(model_turn=voice())
        for _ in range(30):  # 1.8 s of silent pieces after the voice, one every 60 ms, and no "finished" at all
            hi.say(model_turn=_padding())
            await settle(0.06)
        stopped_at = [i for i, k in enumerate(kinds(pushed)) if k == "TTSStoppedFrame"]
        sizes = [len(f.audio) for f in pushed if isinstance(f, TTSAudioRawFrame)]
        await interp.stop()
        return stopped_at, sizes

    stopped_at, sizes = asyncio.run(run())
    assert stopped_at, "the page was not released while only padding kept arriving"
    assert sizes == [960]  # only the real voice was played


def test_a_pause_inside_the_voice_is_kept_but_padding_at_the_end_is_not():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        seat.manual = True
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        for _ in range(5):
            await interp.process_frame(voice_pcm(100), None)
        await interp.end_turn()
        hi = world.current("hi")
        hi.say(input_transcription=heard("Where is the pharmacy", "en"))
        hi.say(model_turn=voice())
        hi.say(model_turn=_padding())
        hi.say(model_turn=_padding())  # a pause between two words
        hi.say(model_turn=voice())
        hi.say(model_turn=_padding())  # padding at the end
        hi.say(turn_complete=True)
        await settle(0.6)
        sizes = [len(f.audio) for f in pushed if isinstance(f, TTSAudioRawFrame)]
        await interp.stop()
        return sizes

    assert asyncio.run(run()) == [960, 960, 960, 960]  # voice, the pause (2 pieces), voice; the last padding is gone


def test_one_device_a_new_tap_closes_the_old_bubble_first_so_the_two_are_not_mixed():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        seat.manual = True
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        for _ in range(5):
            await interp.process_frame(voice_pcm(100), None)
        await interp.end_turn()
        hi = world.current("hi")
        hi.say(input_transcription=heard("Where is the pharmacy", "en"))
        hi.say(model_turn=voice(), output_transcription=heard("फार्मेसी कहाँ है"))
        await settle(0.15)  # not closed yet
        await interp.process_frame(pcm(100, loud=False), None)  # the microphone had closed
        await interp.process_frame(voice_pcm(100), None)  # tapped again at once
        old = [f.text for f in pushed if isinstance(f, LLMTextFrame)]
        await interp.stop()
        return old

    assert asyncio.run(run()) == ["फार्मेसी कहाँ है"]


def test_speaking_the_target_language_is_not_counted_as_a_mute_connection(monkeypatch):
    """Tapped the wrong mic, or spoke the language it translates into: the model says nothing, and that is correct."""
    monkeypatch.setattr(d, "WAIT_MODEL_SECS", 0.2)
    world = World()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        for _ in range(3):
            await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
            for _ in range(12):
                await interp.process_frame(pcm(100), None)
            await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
            await settle(0.1)
            world.current("hi").say(input_transcription=heard("सबसे नज़दीकी दवा की दुकान कहाँ है", None))  # Hindi into the Hindi connection
            await settle(0.9)
        await interp.stop()
        return failures, interp._mute_count

    failures, count = asyncio.run(run())
    assert failures == [] and count == 0


def test_two_devices_the_sentence_is_closed_soon_after_the_voice_so_the_other_person_can_answer():
    world = World()
    hub = c.Hub()
    mine, theirs = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", mine)
    hub.join("ROOM1", theirs)

    async def run():
        interp, seat, hub_, pushed, *_ = build(world, seat=mine, hub=hub)
        interp.segmenter.quiet = 1.6  # the real value (the helper shortens it)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        for _ in range(5):
            await interp.process_frame(pcm(100), None)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        hi = world.current("hi")
        hi.say(input_transcription=heard("Where is the pharmacy", "en"))
        hi.say(model_turn=voice(), output_transcription=heard("फार्मेसी कहाँ है"))
        hi.say(turn_complete=True)
        await settle(0.7)
        texts = [f.text for f in pushed if isinstance(f, LLMTextFrame)]
        await interp.stop()
        return texts

    assert asyncio.run(run()) == ["फार्मेसी कहाँ है"]  # long before the normal 1.6 s of quiet


def test_two_devices_a_long_unbroken_speech_is_played_in_parts_not_all_at_the_end(monkeypatch):
    """The other person must not wait for the whole speech: after HOLD_MAX_ROOM_SECS the voice plays while the speaker is still talking, and
    the rest follows, with nothing lost."""
    monkeypatch.setattr(d, "HOLD_MAX_ROOM_SECS", 0.5)
    world = World()
    hub = c.Hub()
    mine, theirs = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", mine)
    hub.join("ROOM1", theirs)

    async def run():
        interp, seat, hub_, pushed, *_ = build(world, seat=mine, hub=hub)
        interp.hold_secs = 1.0  # the real wait (the helper shortens it)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        hi = world.current("hi")
        first_voice_at, began = None, asyncio.get_running_loop().time()
        for i in range(60):  # 1.8 s of unbroken speech, the model translating as it goes
            await interp.process_frame(pcm(30), None)
            if i % 6 == 0:
                hi.say(model_turn=voice())
            await settle(0.03)
            if first_voice_at is None and any(isinstance(f, TTSAudioRawFrame) for f in pushed):
                first_voice_at = asyncio.get_running_loop().time() - began
        still_talking = interp._speaking
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        hi.say(turn_complete=True)
        await settle(1.5)
        pieces = sum(1 for f in pushed if isinstance(f, TTSAudioRawFrame))
        await interp.stop()
        return first_voice_at, still_talking, pieces

    first, still_talking, pieces = asyncio.run(run())
    assert still_talking and first is not None and first < 1.2  # the voice started while the speaker was still talking
    assert pieces == 10  # and every piece the model sent was played


def test_a_leftover_close_soon_does_not_hurry_the_next_sentence():
    """Stop was tapped when nothing had come back yet (close_soon with no bubble open). The next speech must not inherit it: it would close in
    0.45 s of quiet, while the person is only pausing."""
    world = World()

    async def run():
        interp, seat, hub_, pushed, *_ = build(world)
        interp.segmenter.close_soon()  # a Stop tap that found no bubble
        assert interp.segmenter.closing
        await interp._speech_started()
        flag = interp.segmenter.closing
        await interp.stop()
        return flag

    assert asyncio.run(run()) is False


def test_telugu_written_in_kannada_script_is_put_back_into_telugu():
    from languages import fix_sibling_script

    telugu = "ఫార్మసీ ఎక్కడ ఉంది"
    kannada = "".join(chr(ord(c) + 0x80) if 0x0C00 <= ord(c) <= 0x0C7F else c for c in telugu)
    assert kannada != telugu
    assert fix_sibling_script(kannada, "te") == telugu
    assert fix_sibling_script(telugu, "te") == telugu  # already right: unchanged
    assert fix_sibling_script("Where is the pharmacy", "te") == "Where is the pharmacy"  # other scripts are not touched
    assert fix_sibling_script("फार्मेसी कहाँ है", "te") == "फार्मेसी कहाँ है"
    assert fix_sibling_script(kannada, "hi") == kannada  # only Telugu/Kannada mix-ups are repaired
    assert fix_sibling_script(kannada, None) == kannada


def test_the_speech_to_speech_transcript_shows_telugu_even_when_the_model_writes_kannada():
    world = World()
    telugu = "ఫార్మసీ ఎక్కడ ఉంది"
    kannada = "".join(chr(ord(c) + 0x80) if 0x0C00 <= ord(c) <= 0x0C7F else c for c in telugu)

    async def run():
        interp, seat, hub, pushed, *_ = build(world, seat=c.Seat(lang="en", hears="te"))
        # the connection that translates into English hears the Telugu speaker; the model wrote what it heard in Kannada script
        await interp._on_event("en", "input", text=kannada, lang="kn", interim=False)
        return interp.segmenter.live_text(), interp.segmenter.langs.get("en")

    shown, lang = asyncio.run(run())
    assert shown == telugu
    assert lang == "te"  # and the language is no longer "unknown"


def test_the_language_hint_is_on_by_default():
    import importlib
    import bot

    assert bot.GEMINI_HINT is True  # (GEMINI_HINT=0 in the environment turns it off)


def test_one_device_automatic_mode_translates_after_a_pause_without_stop_and_again_for_the_next_sentence():
    """Update DD: a one-device seat that is not manual behaves like two devices: the pause ends the sentence, no Stop tap needed."""
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        assert seat.room is None and seat.manual is False
        interp.hold_secs = 0.0
        interp.segmenter.quiet = 0.3
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        results = []
        for words, spoken in (("Where is the pharmacy", "फार्मेसी कहाँ है"), ("I need medicine", "मुझे दवा चाहिए")):
            await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
            await interp.process_frame(pcm(100), None)
            world.current("hi").say(input_transcription=heard(words, "en"), model_turn=voice(), output_transcription=heard(spoken))
            await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
            await settle(2.2)  # a pause and nothing else: nobody taps Stop
            results.append([f.text for f in pushed if isinstance(f, LLMTextFrame)])
        await interp.stop()
        return results

    first, second = asyncio.run(run())
    assert first == ["फार्मेसी कहाँ है"]
    assert second == ["फार्मेसी कहाँ है", "मुझे दवा चाहिए"]


def test_the_delay_is_counted_from_the_real_end_of_the_speech_not_from_the_start_and_not_from_the_detectors_late_answer():
    import direct

    d = direct.DirectInterpreter.__new__(direct.DirectInterpreter)
    d._clock = lambda: 12.2
    d._m = {}
    d.seat = type("S", (), {"talking": True})()
    d.hub = type("H", (), {"floor": lambda self, seat: None})()
    d.segmenter = type("G", (), {"__getattr__": lambda s, n: (lambda *a, **k: None)})()
    d.hold_secs, d.scale, d._release_at, d._speaking, d._sending_until, d._stopped_at = 0.0, 1.0, 0, True, 0, 0
    d._began = 10.0
    d._speech_stopped(0.2)  # the detector says "stopped" 0.2 s after the speech really ended
    assert abs(d._m["stopped"] - 12.0) < 1e-9
    d._clock = lambda: 10.1  # a very short speech: the real end is never put before the start
    d._speech_stopped(0.2)
    assert d._m["stopped"] == 10.0
    d._m["stopped"] = 12.0
    parts = d._direct_parts(10.0, 13.5)
    assert parts["after_you_stopped"] == 1.5 and parts["you_talked"] == 2.0  # the delay is the 1.5 s, not the 3.5 s since the start
    assert d._m["stopped"] <= 13.5


def test_without_an_end_of_speech_the_delay_falls_back_to_the_start_and_says_so():
    import direct

    d = direct.DirectInterpreter.__new__(direct.DirectInterpreter)
    d._m = {"first_input": 11.0}  # a long speech played in parts: no end of speech was seen before the first sound
    parts = d._direct_parts(10.0, 13.5)
    assert "after_you_stopped" not in parts and parts["first_sound"] == 3.5


def test_the_wait_after_you_stopped_is_split_into_the_models_own_time_and_our_hold():
    import direct

    d = direct.DirectInterpreter.__new__(direct.DirectInterpreter)
    d._m = {"first_input": 11.0, "stopped": 12.0}
    d._v = {"first_at": 12.4}  # Gemini's first voice arrived 0.4 s after the person stopped
    parts = d._direct_parts(10.0, 13.5)
    assert parts["after_you_stopped"] == 1.5 and parts["model_wait"] == 0.4 and parts["held"] == 1.1  # 1.1 s of it was our hold
    d._v = {"first_at": 11.5}  # the voice had already arrived while they were still talking
    parts = d._direct_parts(10.0, 13.5)
    assert parts["model_wait"] == 0.0 and parts["held"] == 1.5


def test_the_connection_set_up_is_reported_only_when_it_had_to_be_opened_for_this_sentence():
    import direct

    d = direct.DirectInterpreter.__new__(direct.DirectInterpreter)
    d.links = {"hi": type("L", (), {"opened_at": 10.9})()}
    d._m = {"stopped": 12.0, "cold_since": 10.2, "cold_targets": ["hi"]}
    parts = d._direct_parts(10.0, 13.0)
    assert parts["connection_set_up"] == 0.7 and parts["connection_after_stop"] == 0.0  # it opened while the person was still talking
    d._m = {"stopped": 12.0}
    assert "connection_set_up" not in d._direct_parts(10.0, 13.0)


# --- update DP: the person is told what is happening (live translation, nothing came back) ---------------------------
async def _speak(interp, loud_ms=100, count=1, stop=True):
    await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
    for _ in range(count):
        await interp.process_frame(pcm(loud_ms), None)
    if stop:
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)


def _collect(seat):
    got = []

    async def notify(message):
        got.append(message)

    seat.notify = notify
    return got


def test_the_translation_so_far_is_shown_while_the_person_is_still_talking_and_given_way_when_the_bubble_closes():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        got = _collect(seat)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await _speak(interp, stop=False)
        hi = world.current("hi")
        hi.say(input_transcription=heard("Where is the", "en"))
        hi.say(output_transcription=heard("फार्मेसी"))
        await settle(0.5)
        first = [m["text"] for m in got if m["type"] == "live_translation"]
        talking = interp._speaking
        hi.say(output_transcription=heard(" कहाँ है"))
        await settle(0.5)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(1.2)
        await interp.stop()
        return first, talking, [m for m in got if m["type"] == "live_translation"]

    first, talking, live = asyncio.run(run())
    assert talking and first == ["फार्मेसी"]  # shown before the person stopped talking
    assert [m["text"] for m in live] == ["फार्मेसी", "फार्मेसी कहाँ है", ""]  # grows, then is cleared for the finished bubble
    assert live[0]["lang"] == "hi"


def test_two_devices_the_other_person_reads_the_translation_as_it_comes():
    world = World()
    hub = c.Hub()
    mine, theirs = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", mine)
    hub.join("ROOM1", theirs)
    mine_got, their_got = _collect(mine), _collect(theirs)

    async def run():
        interp, seat, hub_, pushed, *_ = build(world, seat=mine, hub=hub)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await _speak(interp, stop=False)
        world.current("hi").say(input_transcription=heard("Good morning", "en"), output_transcription=heard("सुप्रभात"))
        await settle(0.5)
        await interp.stop()

    asyncio.run(run())
    assert [m["text"] for m in their_got if m["type"] == "live_translation"] == ["सुप्रभात"]  # the listener, in their own language
    assert [m["text"] for m in mine_got if m["type"] == "live_translation"] == ["सुप्रभात"]


def test_no_live_line_while_the_other_person_has_the_floor():
    world = World()
    hub = c.Hub()
    mine, theirs = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", mine)
    hub.join("ROOM1", theirs)
    got = _collect(theirs)
    hub.may_speak = lambda seat, now: False

    async def run():
        interp, *_ = build(world, seat=mine, hub=hub)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await _speak(interp, stop=False)
        world.current("hi").say(output_transcription=heard("सुप्रभात"))
        await settle(0.5)
        await interp.stop()

    asyncio.run(run())
    assert not [m for m in got if m["type"] == "live_translation"]


def test_words_heard_but_not_translated_are_reported_to_the_page_instead_of_vanishing(monkeypatch):
    monkeypatch.setattr(d, "WAIT_MODEL_SECS", 0.2)
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        got = _collect(seat)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await _speak(interp, count=12)
        world.current("hi").say(input_transcription=heard("Where is the pharmacy", "en"))  # heard, never translated
        await settle(1.2)
        await interp.stop()
        return got, pushed

    got, pushed = asyncio.run(run())
    notes = [m for m in got if m["type"] == "dropped"]
    assert notes and notes[0]["reason"] == "no_translation" and notes[0]["text"] == "Where is the pharmacy"
    assert not any(isinstance(f, LLMTextFrame) for f in pushed)


def test_nothing_at_all_coming_back_is_reported_and_the_connection_is_replaced(monkeypatch):
    monkeypatch.setattr(d, "WAIT_MODEL_SECS", 0.2)
    world = World()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        got = _collect(seat)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await _speak(interp, count=20)  # two seconds of speech, and the model says nothing
        await settle(1.0)
        first_closed = world.sessions["hi"][0].closed
        await interp.stop()
        return got, first_closed, failures

    got, closed, failures = asyncio.run(run())
    notes = [m for m in got if m["type"] == "dropped" and m["reason"] == "no_translation"]
    assert len(notes) == 1 and notes[0]["text"] == ""
    assert closed  # a new connection is a new draw
    assert failures == []  # once is not a verdict


def test_a_cough_or_room_noise_is_not_reported(monkeypatch):
    monkeypatch.setattr(d, "WAIT_MODEL_SECS", 0.2)
    world = World()

    async def run():
        interp, seat, *_ = build(world)
        got = _collect(seat)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await _speak(interp, count=3)  # 0.3 s
        await settle(1.0)
        await interp.stop()
        return got

    assert not [m for m in asyncio.run(run()) if m["type"] == "dropped"]


def test_three_silent_sentences_in_a_row_make_the_page_offer_the_standard_engine(monkeypatch):
    monkeypatch.setattr(d, "WAIT_MODEL_SECS", 0.2)
    world = World()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        for _ in range(3):
            await _speak(interp, count=20)
            await settle(0.9)
        await interp.stop()
        return failures

    assert asyncio.run(run()) == ["silent"]


def test_a_voice_that_came_without_its_text_still_gives_a_bubble():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await _speak(interp, stop=False)
        hi = world.current("hi")
        hi.say(input_transcription=heard("Where is the pharmacy", "en"))
        hi.say(model_turn=voice())  # the voice arrives; its text never does
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(1.0)
        await interp.stop()
        return pushed

    pushed = asyncio.run(run())
    assert [f.text for f in pushed if isinstance(f, LLMTextFrame)] == ["\u2026"]
    assert next(f for f in pushed if isinstance(f, TranscriptionFrame)).text == "Where is the pharmacy"


# --- update DQ: the complete audit of Live voice ---------------------------------------------------------------------
def test_error_texts_are_classified_by_whole_words():
    assert d.failure_reason(RuntimeError("could not generate audio, please try again")) == "network"  # "generate" is not "rate"
    assert d.failure_reason(RuntimeError("connection reset at port 14031")) == "network"  # digits inside a number are not "401"
    assert d.failure_reason(RuntimeError("HTTP 429 too many requests")) == "limit"
    assert d.failure_reason(RuntimeError("rate limit exceeded")) == "limit"
    assert d.failure_reason(RuntimeError("models/x not found, 404")) == "model"
    assert d.failure_reason(PermissionError("API key not valid 403")) == "key"
    assert d.failure_reason(RuntimeError("User location is not supported for the API use")) == "region"


def test_one_failed_first_connection_for_a_network_reason_does_not_switch_the_engine_off():
    world = World(fail=ConnectionError("network is unreachable"))

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        await interp.refresh()
        await settle(0.3)
        one = list(failures)
        world.fail = None  # the network is back
        for link in interp.links.values():
            link._retry_at = 0.0
        await _speak(interp, count=3)
        await settle(0.5)
        opened = list(world.opened)
        await interp.stop()
        return one, failures, opened

    one, failures, opened = asyncio.run(run())
    assert one == [] and failures == []  # still available
    assert opened  # and it connected the next time


def test_three_failed_connections_in_a_row_for_a_network_reason_do_offer_the_standard_engine():
    world = World(fail=ConnectionError("network is unreachable"))

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        for _ in range(4):
            await interp.refresh()
            for link in interp.links.values():
                link._retry_at = 0.0
                link.start()
            await settle(0.2)
        await interp.stop()
        return failures

    assert asyncio.run(run()) == ["network"]


def test_a_failed_connection_is_not_retried_for_every_piece_of_audio():
    world = World(fail=ConnectionError("network is unreachable"))

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        await interp.refresh()
        await settle(0.2)
        before = len(world.sources)
        for _ in range(30):
            await _speak(interp, count=1)
        await settle(0.2)
        after = len(world.sources)
        await interp.stop()
        return before, after

    before, after = asyncio.run(run())
    assert after - before <= 2  # waits for the retry time instead of one attempt per piece


def test_the_clock_survives_an_error_in_one_step(monkeypatch):
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        calls = {"n": 0}
        real = interp._show_live_translation

        async def broken(now):
            calls["n"] += 1
            if calls["n"] <= 3:
                raise RuntimeError("an unexpected error")
            return await real(now)

        interp._show_live_translation = broken
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await _speak(interp, stop=False)
        hi = world.current("hi")
        hi.say(input_transcription=heard("Where is the pharmacy", "en"), output_transcription=heard("फार्मेसी कहाँ है"), model_turn=voice())
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(2.5)
        alive = not interp._ticker.done()
        await interp.stop()
        return alive, calls["n"], [type(f).__name__ for f in pushed]

    alive, n, names = asyncio.run(run())
    assert alive and n > 3  # it went on after the three errors
    assert "TTSAudioRawFrame" in names or any("Audio" in x or "Text" in x for x in names)


def test_a_connection_that_returns_nothing_again_and_again_is_treated_as_lost_not_spun_on():
    class Empty:
        async def receive(self):
            return
            yield  # an async generator that ends at once

    # a session whose receive() returns at once: it must end as lost within seconds instead of spinning
    events = []

    async def on_event(target, kind, **data):
        events.append(kind)

    async def go():
        import contextlib as cl

        @cl.asynccontextmanager
        async def opening():
            yield Empty()

        link = d.GeminiLink("hi", lambda target, source=None: opening(), on_event)
        link.start()
        await asyncio.sleep(0.2)
        state_early = link.state
        await asyncio.sleep(4.0)
        state_late = link.state
        await link.close()
        return state_early, state_late

    early, late = asyncio.run(go())
    assert late == "closed" and "closed" in events


def test_queued_audio_of_a_connection_that_never_opened_still_gives_the_say_it_again_notice(monkeypatch):
    monkeypatch.setattr(d, "WAIT_MODEL_SECS", 0.2)

    class Never:
        def open_session(self, target, source=None, also=None):
            @contextlib.asynccontextmanager
            async def cm():
                await asyncio.sleep(30)
                yield None

            return cm()

    async def run():
        interp, seat, hub, pushed, *_ = build(Never())
        got = _collect(seat)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await _speak(interp, count=20)
        await settle(0.9)
        await interp.stop()
        return got

    got = asyncio.run(run())
    assert any(m.get("type") == "dropped" and m.get("reason") == "no_translation" for m in got)


def test_a_language_change_does_not_close_a_connection_that_is_in_the_middle_of_a_sentence():
    world = World()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        await interp.refresh()
        await settle(0.1)
        hi = world.current("hi")
        interp._speaking = True  # a sentence is being said
        seat.hears = "te"
        await interp.refresh()
        await settle(0.1)
        kept_open = not hi.closed  # not cut under the sentence
        interp._speaking = False
        await settle(0.6)  # the sentence is over: the connection is moved now
        moved = hi.closed
        await interp.stop()
        return kept_open, moved

    kept_open, moved = asyncio.run(run())
    assert kept_open and moved


def test_a_missing_full_stop_between_two_sentences_is_put_in_after_a_pause():
    from direct import Segmenter

    seg = Segmenter()
    seg.add_output("en", "Hello, my name is", 0.0)
    seg.add_output("en", " Mokshita", 0.3)
    seg.add_output("en", " It's nice to meet you", 2.0)  # a pause, then a capital: a new sentence
    assert seg.live_translation()[0] == "Hello, my name is Mokshita. It's nice to meet you"
    seg2 = Segmenter()
    seg2.add_output("en", "My name is", 0.0)
    seg2.add_output("en", " Mokshita", 0.3)  # a capital letter without a pause: a name, nothing is added
    seg2.add_output("en", " and I", 0.5)
    assert seg2.live_translation()[0] == "My name is Mokshita and I"
    seg3 = Segmenter()
    seg3.add_output("en", "Hello.", 0.0)
    seg3.add_output("en", " It was nice", 3.0)  # already has its stop: not doubled
    assert seg3.live_translation()[0] == "Hello. It was nice"


def test_debug_voice_files_are_written_when_switched_on(tmp_path, monkeypatch):
    import wave as _wave
    import direct as d

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(d, "DEBUG_VOICE_SECS", 1)

    class Fake:
        _dump = {"raw": bytearray(), "played": bytearray()}

    real_open = _wave.open
    paths = []

    def fake_open(path, mode):
        paths.append(path)
        return real_open(str(tmp_path / path.split("/")[-1]), mode)

    monkeypatch.setattr(d.wave, "open", fake_open)
    f = Fake()
    d.DirectInterpreter._save_debug(f, "raw", b"\x01\x00" * 24000 * 2)  # 2 s: only the last 1 s is kept
    assert paths == ["/tmp/last_voice_raw.wav"]
    with real_open(str(tmp_path / "last_voice_raw.wav"), "rb") as w:
        assert w.getframerate() == 24000 and w.getnframes() == 24000


# --- update GC: the second language was never understood on one device ---------------------------------------------------
def test_spoken_in_reads_the_language_from_the_code_or_the_letters():
    assert d.spoken_in(("en", "te"), "నమస్కారం", None) == "te"
    assert d.spoken_in(("en", "te"), "Hello there", None) == "en"
    assert d.spoken_in(("en", "te"), "नमस्कार", None) is None  # Devanagari is neither of the two: no verdict
    assert d.spoken_in(("hi", "mr"), "नमस्कार", None) is None  # two languages in one script: the letters cannot tell
    assert d.spoken_in(("hi", "mr"), "नमस्कार", "mr-IN") == "mr"  # but the code the model gave can
    assert d.spoken_in(("en", "es"), "Hello", None) is None  # two Latin languages
    assert d.spoken_in(None, "Hello", None) is None and d.spoken_in(("en",), "Hello", None) is None


def test_the_connection_into_the_spoken_language_never_answers_even_when_it_answers_first():
    s = d.Segmenter(quiet=1.0)
    s.pair = ("en", "hi")
    s.add_audio("hi", 0.0)  # Hindi was spoken; the Hindi-target connection repeats it, before anyone has written a word
    s.add_output("hi", "नमस्ते मेरा नाम", 0.1)
    s.add_input("en", "नमस्ते मेरा नाम", 0.2)  # the English-target connection writes down Hindi: Hindi was spoken
    assert s.spoken == "hi" and s.owner == "en"  # the other connection is the one that answers; the repeat is never shown or played
    assert s.add_audio("hi", 0.3) is False
    assert s.add_audio("en", 0.3) is True
    s.add_output("en", "Hello, my name", 0.4)
    b = s.due(3.0)
    assert (b.target, b.translation, b.heard) == ("en", "Hello, my name", None) or b.target == "en"


def test_one_device_speaking_the_second_language_is_answered_by_the_other_connection():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)  # English first, Hindi second
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        assert sorted(world.alsos) == [("en", ("en",)), ("hi", ("hi",))]  # each connection is told both languages may be spoken into it
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        hi, en = world.current("hi"), world.current("en")
        assert world.sent("hi") > 0 and world.sent("en") > 0
        hi.say(model_turn=voice(), output_transcription=heard("मुझे दवाई चाहिए"))  # the Hindi-target connection repeats the Hindi, first
        hi.say(input_transcription=heard("मुझे दवाई चाहिए", None))
        en.say(input_transcription=heard("मुझे दवाई चाहिए", "hi"))
        en.say(model_turn=voice(), output_transcription=heard("I need medicine"))
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.9)
        await interp.stop()
        return pushed, seat

    pushed, seat = asyncio.run(run())
    assert seat.turn_target == "en"
    assert next(f for f in pushed if isinstance(f, TranscriptionFrame)).text == "मुझे दवाई चाहिए"
    assert [f.text for f in pushed if isinstance(f, LLMTextFrame)] == ["I need medicine"]


def test_the_quiet_connection_is_not_reported_as_a_model_that_heard_but_did_not_translate():
    """Update GC: on one device both connections hear everything. The one into the spoken language writes the words and says nothing, as it should."""
    world = World()

    async def run():
        interp, seat, hub, pushed, latencies, failures = build(world)
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        for n in range(3):
            await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
            for _ in range(12):
                await interp.process_frame(pcm(100), None)
            hi, en = world.current("hi"), world.current("en")
            hi.say(input_transcription=heard("Where is the pharmacy", None))
            en.say(input_transcription=heard("Where is the pharmacy", None))  # no language code from the model: only the letters say English
            hi.say(model_turn=voice(), output_transcription=heard("फार्मेसी कहाँ है"))
            await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
            await settle(0.9)
        await interp.stop()
        return interp, failures

    interp, failures = asyncio.run(run())
    assert interp._mute_count == 0 and failures == []


# --- update GE: the pause setting is the real wait in Live voice, and a repeated sentence never plays ---------------------
def test_live_voice_waits_exactly_the_pause_the_person_chose():
    assert d.HOLD_SECS == 0.2  # "Normally" is 0.2 s; it used to be 1.0 s, five times what the setting said
    world = World()

    async def run():
        interp, *_ = build(world)
        out = {}
        interp.hold_secs = d.HOLD_SECS  # (the helper shortens it for the other tests)
        for scale, secs in ((0.5, 0.1), (1.0, 0.2), (2.5, 0.5), (5.0, 1.0), (10.0, 2.0)):  # the page's list: 0.1, 0.2, 0.5, 1 and 2 s
            interp.scale = scale
            interp._clock = lambda: 100.0
            interp._speech_stopped()
            out[secs] = round(interp._release_at - 100.0, 3)
        return out

    assert asyncio.run(run()) == {0.1: 0.1, 0.2: 0.2, 0.5: 0.5, 1.0: 1.0, 2.0: 2.0}


def test_a_repeated_sentence_held_back_is_thrown_away_when_the_words_show_it_was_a_repeat():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)  # English first, Hindi second
        interp.hold_secs = 0.0
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        hi, en = world.current("hi"), world.current("en")
        hi.say(model_turn=voice(4800), output_transcription=heard("मुझे दवाई चाहिए"))  # Hindi was spoken; the Hindi connection repeats it before any words are written
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(0.2)
        early = [f for f in pushed if isinstance(f, TTSAudioRawFrame)]
        hi.say(input_transcription=heard("मुझे दवाई चाहिए", None))
        en.say(input_transcription=heard("मुझे दवाई चाहिए", "hi"))
        en.say(model_turn=voice(2400), output_transcription=heard("I need medicine"))
        await settle(1.2)
        await interp.stop()
        return early, [f for f in pushed if isinstance(f, TTSAudioRawFrame)]

    early, played = asyncio.run(run())
    assert early == []  # nobody knew yet which connection translates: nothing was played
    assert sum(len(f.audio) for f in played) == 2400 * 2  # only the translation, never the repeated Hindi


def test_without_any_words_the_first_voice_still_plays_after_a_short_wait():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp.hold_secs = 0.0
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        world.current("hi").say(model_turn=voice(14400), output_transcription=heard("hello"))  # 0.6 s of voice and no input words at all
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(1.3)
        await interp.stop()
        return [f for f in pushed if isinstance(f, TTSAudioRawFrame)]

    assert sum(len(f.audio) for f in asyncio.run(run())) == 14400 * 2


def test_the_bubble_shows_the_words_in_the_script_of_the_language_that_was_spoken():
    s = d.Segmenter(quiet=1.0)
    s.pair = ("en", "te")
    s.add_input("en", "नमस्कारम मेरा नाम सरन्या है", 0.1, "hi")  # the English-target connection wrote Telugu speech in Hindi letters
    s.add_input("te", "నమస్కారం, నా పేరు శరణ్య", 0.1, "te")  # the Telugu-target connection wrote it in Telugu letters: that is what was said
    s.add_output("en", "Hello, my name is Sharanya", 0.2)
    assert s.spoken == "te" and s.live_text() == "నమస్కారం, నా పేరు శరణ్య"
    b = s.due(5.0)
    assert (b.text, b.heard, b.target, b.translation) == ("నమస్కారం, నా పేరు శరణ్య", "te", "en", "Hello, my name is Sharanya")


# --- update GF: language change in Live voice, romanised speech ------------------------------------------------------------
def test_speech_written_in_latin_letters_by_one_connection_and_in_devanagari_by_the_other_is_hindi():
    s = d.Segmenter(quiet=1.0)
    s.pair = ("en", "hi")
    s.add_input("en", "Uste mera naam Radha hai", 0.1, None)  # romanised Hindi: Latin letters say "English" ...
    s.add_input("hi", "मेरा नाम राधा है", 0.1, None)  # ... but letters of another script cannot come from English speech
    assert s.verdicts == {"en": "en", "hi": "hi"} and s.spoken == "hi"
    assert s.live_text() == "मेरा नाम राधा है"
    assert s.add_audio("hi", 0.2) is False and s.add_audio("en", 0.2) is True


def test_a_language_change_after_the_sentence_is_said_is_not_met_with_say_it_again():
    import inspect

    import bot

    src = inspect.getsource(bot)
    assert "interpreter._speaking)  # update GF" in src and "interpreter._mid_sentence())  # Live voice has no repeat" not in src


def test_the_next_sentence_after_a_language_change_is_heard_by_connections_for_the_new_languages():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)  # English first, Hindi second
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        old = sorted(world.sessions)
        seat.hears = "te"  # the person changes Hindi to Telugu right after speaking
        await interp.refresh()  # (the page's set-languages): the connections are in the middle of the old sentence, so they stay for now
        assert interp._stale()
        await settle(0.3)
        interp._sending_until = 0.0  # the sentence is over, the voice has played
        interp.segmenter._reset()
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)  # the next sentence: Telugu is the other language now
        await interp.process_frame(pcm(100), None)
        await settle(0.2)
        wanted = sorted(interp.links)
        stale = interp._stale()
        sent_te = world.sent("te")
        await interp.stop()
        return old, wanted, stale, sent_te

    old, wanted, stale, sent_te = asyncio.run(run())
    assert wanted == ["en", "te"] and stale is False and sent_te > 0


def _roman_telugu_case(first):
    """The case from the screenshot: Telugu speech, English and Telugu connections. The model writes the speech in LATIN letters (romanised Telugu)
    and the Telugu connection answers with the same speech in Telugu letters (it repeats, it does not translate)."""
    s = d.Segmenter(quiet=1.0)
    s.pair = ("en", "te")
    heard_latin = "Namaskaram, na peru Saren. Nimmalni kaladodam kuda naku chala santosham"
    if first == "te":
        s.add_audio("te", 0.1)
        s.add_output("te", "నమస్కారం, నా పేరు సరెన్. మిమ్మల్ని కలవడం కూడా నాకు చాలా సంతోషంగా ఉంది", 0.1)
    s.add_input("en", heard_latin, 0.2)  # Latin letters alone would say English
    s.add_input("te", heard_latin, 0.2)
    s.add_audio("en", 0.3)
    s.add_output("en", "Hello, my name is Saren. I am also very happy to meet you", 0.3)
    if first != "te":
        s.add_audio("te", 0.35)
        s.add_output("te", "నమస్కారం, నా పేరు సరెన్. మిమ్మల్ని కలవడం కూడా నాకు చాలా సంతోషంగా ఉంది", 0.35)
    return s


def test_romanised_telugu_is_still_telugu_because_the_english_answer_is_a_translation_not_a_repeat():
    for first in ("te", "en"):
        s = _roman_telugu_case(first)
        assert s.spoken == "te" and s.owner == "en"
        b = s.due(9.0)
        assert b.target == "en" and b.translation == "Hello, my name is Saren. I am also very happy to meet you"


def test_english_speech_is_english_because_the_english_connection_repeats_it():
    s = d.Segmenter(quiet=1.0)
    s.pair = ("en", "te")
    s.add_input("en", "Hi, my name is Mokshita Pasona, nice to meet you", 0.1)
    s.add_audio("en", 0.2)
    s.add_output("en", "Hi, my name is Mokshita Pasona, nice to meet you", 0.2)  # the English connection repeats
    s.add_output("te", "హాయ్, నా పేరు మోక్షిత పసోనా, మిమ్మల్ని కలవడం సంతోషంగా ఉంది", 0.3)
    assert s.spoken == "en" and s.owner == "te"
    assert s.due(9.0).translation.startswith("హాయ్")


def test_the_voice_of_the_right_connection_is_played_even_when_the_wrong_one_spoke_first():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        seat.hears = "te"
        interp.hold_secs = 0.0
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        te, en = world.current("te"), world.current("en")
        latin = "Namaskaram na peru Saren Nimmalni kaladodam kuda naku chala santosham"
        te.say(model_turn=voice(4800), output_transcription=heard("నమస్కారం, నా పేరు సరెన్. మిమ్మల్ని కలవడం కూడా నాకు చాలా సంతోషంగా ఉంది"))  # the repeat, first
        en.say(input_transcription=heard(latin, None))
        te.say(input_transcription=heard(latin, None))
        en.say(model_turn=voice(2400), output_transcription=heard("Hello, my name is Saren. I am also very happy to meet you"))
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(1.2)
        await interp.stop()
        return [f for f in pushed if isinstance(f, TTSAudioRawFrame)], [f.text for f in pushed if isinstance(f, LLMTextFrame)]

    played, texts = asyncio.run(run())
    assert sum(len(f.audio) for f in played) == 2400 * 2  # only the English translation; the Telugu repeat is not played, the English voice was not lost
    assert texts and texts[0].startswith("Hello")


def test_the_translation_guidance_is_short_and_only_about_translating():
    text = d.guide_text("Telugu", ["English"], ["Radhika"])
    assert "into Telugu" in text and "English" in text and "meaning" in text and "Radhika" in text
    assert "word by word" in text and len(text) < 1100  # Google: only translation guidance, and keep it focused
    assert "Radhika" not in d.guide_text("Hindi", [], None) and "The speakers talk in" not in d.guide_text("Hindi", [], None)


def test_the_guidance_is_sent_when_asked_and_dropped_if_the_service_refuses_it(monkeypatch):
    import asyncio
    from google import genai

    seen = []

    class Live:
        def connect(self, model, config):
            seen.append(config)

            class cm:
                async def __aenter__(s):
                    if len(seen) == 1 and config.system_instruction:
                        raise RuntimeError("400 INVALID_ARGUMENT: system_instruction is not supported")
                    return "session"

                async def __aexit__(s, *a):
                    return False

            return cm()

    class NS:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class FakeClient:
        def __init__(self, **kwargs):
            self.aio = NS(live=Live())

    monkeypatch.setattr(genai, "Client", FakeClient)
    open_session = d.google_sessions("key", "some-model", None, False, lambda target, heard: f"guide for {target}")

    async def run():
        async with open_session("hi", "en") as session:
            return session

    assert asyncio.run(run()) == "session"
    assert seen[0].system_instruction == "guide for hi"  # first try carries the guidance
    assert len(seen) == 2 and not seen[1].system_instruction  # refused: opened again without it
    seen.clear()
    assert asyncio.run(run()) == "session" and len(seen) == 1 and not seen[0].system_instruction  # and not tried again


def test_speaking_while_the_earlier_translation_plays_starts_a_new_line_instead_of_joining_the_old_one():
    world = World()

    async def run():
        interp, seat, hub, pushed, *_ = build(world)
        interp.hold_secs = 0.1
        interp._ticker = asyncio.create_task(interp._tick())
        await interp.refresh()
        await settle(0.1)
        hi = world.current("hi")
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        hi.say(input_transcription=heard("Where is the pharmacy", "en"), model_turn=voice(), output_transcription=heard("फार्मेसी कहाँ है"))
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        for _ in range(60):  # until the translation starts playing (the line is still open then)
            await settle(0.05)
            if interp._tts_open:
                break
        assert interp._tts_open
        await interp.process_frame(VADUserStartedSpeakingFrame(start_secs=0.2), None)
        await interp.process_frame(pcm(100), None)
        hi.say(input_transcription=heard("How much is it", "en"), model_turn=voice(), output_transcription=heard("यह कितने का है"))
        await interp.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2), None)
        await settle(3.5)
        await interp.stop()
        return pushed

    pushed = asyncio.run(run())
    assert [f.text for f in pushed if isinstance(f, LLMTextFrame)] == ["फार्मेसी कहाँ है", "यह कितने का है"]
    assert [f.text for f in pushed if isinstance(f, TranscriptionFrame)] == ["Where is the pharmacy", "How much is it"]


def test_a_translation_whose_voice_broke_up_waits_longer_to_start_next_time_and_a_smooth_one_lowers_it_again():
    world = World()

    async def run():
        interp, *_ = build(world)
        interp._lead_boost = 0.0
        interp._tts_open = True
        interp._v = {"gaps": 2, "chunks": 5, "secs": 1.0, "gap_secs": 0.3, "first_at": 0.0, "last_at": 1.0}
        await interp._emit(d.Bubble(silent_input=False, text="a", translation="b", heard="en", target="hi"), 1.0)
        first = interp._lead_boost
        interp._tts_open = True
        interp._v = {"chunks": 5, "secs": 1.0, "first_at": 0.0, "last_at": 1.0}
        await interp._emit(d.Bubble(silent_input=False, text="a", translation="b", heard="en", target="hi"), 2.0)
        return first, interp._lead_boost

    first, second = asyncio.run(run())
    assert first == 0.3 and 0.19 < second < 0.21


def test_the_live_translation_guide_tells_the_model_to_repair_a_misheard_word_only_when_the_sentence_points_to_it():
    text = d.guide_text("Hindi", ["English"], None)
    assert "misheard" in text and "most likely meant" in text and "clearly points to it" in text
