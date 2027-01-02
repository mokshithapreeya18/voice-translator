"""Offline tests for seats, rooms and the hand-over of the translated voice."""
import asyncio
import time
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipecat.frames.frames import (  # noqa: E402
    EndFrame,
    LLMContextFrame,
    LLMFullResponseEndFrame,
    LLMTextFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.pipeline.pipeline import Pipeline  # noqa: E402
from pipecat.pipeline.runner import PipelineRunner  # noqa: E402
from pipecat.pipeline.task import PipelineTask  # noqa: E402
from pipecat.processors.aggregators.llm_context import LLMContext  # noqa: E402
from pipecat.processors.frame_processor import FrameProcessor  # noqa: E402

import conversation as c  # noqa: E402


def test_room_codes():
    assert c.clean_code(" ab-12cd ") == "AB12CD"
    for bad in (None, "", "abc", "toolongcode1", "பாடல்12"):
        assert c.clean_code(bad) is None


def test_two_seats_hear_each_other_and_a_third_is_refused():
    hub = c.Hub()
    a, b, third = c.Seat(lang="en"), c.Seat(lang="hi"), c.Seat(lang="te")
    hub.join("ROOM1", a)
    assert hub.blocked(a) == "alone"
    hub.join("ROOM1", b)
    assert hub.target(a) == "hi" and hub.target(b) == "en"
    assert hub.state(a)["partner_lang"] == "hi"
    with pytest.raises(c.RoomFull):
        hub.join("ROOM1", third)
    b.lang = "en"
    assert hub.blocked(a) == "same"


def test_leaving_empties_the_room_and_tells_who_is_left():
    hub = c.Hub()
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", a)
    hub.join("ROOM1", b)
    assert hub.leave(a) == [b]
    assert hub.blocked(b) == "alone"
    hub.leave(b)
    assert "ROOM1" not in hub.rooms


def test_one_device_target_is_the_chosen_language():
    hub = c.Hub()
    seat = c.Seat(lang="en", hears="te")
    assert hub.target(seat) == "te" and hub.blocked(seat) is None
    seat.hears = "en"
    assert hub.blocked(seat) == "same"


class Sink(FrameProcessor):
    def __init__(self):
        super().__init__()
        self.audio = 0

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, TTSAudioRawFrame):
            self.audio += 1
        await self.push_frame(frame, direction)


def sound():
    return TTSAudioRawFrame(b"\0\0" * 2400, 24000, 1)


async def two_pipelines(hub, a, b, script):
    """Pipeline per seat: Handoff -> injector -> sink (stands in for the speaker). `script` drives them."""
    sinks = {a: Sink(), b: Sink()}
    handoffs, tasks = {}, {}
    for s in (a, b):
        handoffs[s] = c.Handoff(s, hub)
        tasks[s] = PipelineTask(Pipeline([handoffs[s], s.injector, sinks[s]]))
    runs = [asyncio.create_task(PipelineRunner(handle_sigint=False).run(tasks[s])) for s in (a, b)]
    await asyncio.sleep(0.3)
    await script(tasks, sinks)
    await asyncio.sleep(0.3)
    for s in (a, b):
        await tasks[s].queue_frame(EndFrame())
    await asyncio.gather(*runs)
    return sinks


def test_translated_voice_goes_to_the_other_person_only():
    hub = c.Hub()
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", a)
    hub.join("ROOM1", b)

    async def script(tasks, sinks):
        await tasks[a].queue_frames([TTSStartedFrame(), sound(), sound()])

    sinks = asyncio.run(two_pipelines(hub, a, b, script))
    assert sinks[b].audio == 2 and sinks[a].audio == 0


def test_voice_is_dropped_when_nobody_is_there():
    hub = c.Hub()
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", a)  # b is not in the room

    async def script(tasks, sinks):
        await tasks[a].queue_frames([TTSStartedFrame(), sound()])

    sinks = asyncio.run(two_pipelines(hub, a, b, script))
    assert sinks[a].audio == 0 and sinks[b].audio == 0


def test_one_device_voice_comes_back_to_the_speaker():
    hub = c.Hub()
    a, b = c.Seat(lang="en", hears="hi"), c.Seat()

    async def script(tasks, sinks):
        await tasks[a].queue_frames([TTSStartedFrame(), sound()])

    sinks = asyncio.run(two_pipelines(hub, a, b, script))
    assert sinks[a].audio == 1 and sinks[b].audio == 0


def test_listener_who_starts_talking_still_hears_the_whole_sentence():
    # update IG: a translation is never cut off because the listener talks (what they say is kept and translated after it)
    hub = c.Hub()
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", a)
    hub.join("ROOM1", b)

    async def script(tasks, sinks):
        await tasks[a].queue_frames([TTSStartedFrame(), sound()])
        await asyncio.sleep(0.2)
        b.talking = True
        await tasks[a].queue_frames([sound(), sound()])  # the listener talks: it still plays
        await asyncio.sleep(0.2)
        b.talking = False
        await tasks[a].queue_frames([sound()])
        await asyncio.sleep(0.2)
        await tasks[a].queue_frames([TTSStartedFrame(), sound()])

    sinks = asyncio.run(two_pipelines(hub, a, b, script))
    assert sinks[b].audio == 5


def test_delay_runs_from_end_of_speech_to_first_translated_sound():
    hub = c.Hub()
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", a)
    hub.join("ROOM1", b)
    got = []

    async def run():
        times = iter([10.0] + [12.5] * 20)
        handoff = c.Handoff(a, hub, on_latency=lambda s: _append(got, s), clock=lambda: next(times))
        task = PipelineTask(Pipeline([handoff, a.injector]))
        task_b = PipelineTask(Pipeline([b.injector, Sink()]))
        runs = [asyncio.create_task(PipelineRunner(handle_sigint=False).run(t)) for t in (task, task_b)]
        await asyncio.sleep(0.3)
        await task.queue_frames([UserStoppedSpeakingFrame(), TTSStartedFrame(), sound(), sound()])
        await asyncio.sleep(0.3)
        for t in (task, task_b):
            await t.queue_frame(EndFrame())
        await asyncio.gather(*runs)

    asyncio.run(run())
    assert got == [pytest.approx(2.5)]  # reported once, for the first sound only


async def _append(lst, value):
    lst.append(value)


def test_pages_get_original_and_translation_with_the_right_owner():
    hub = c.Hub()
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", a)
    hub.join("ROOM1", b)
    got = {a: [], b: []}
    for s in (a, b):
        s.notify = (lambda lst: (lambda m: _append(lst, m)))(got[s])

    async def run():
        heard = c.Narrator(a, hub, "original")
        said = c.Narrator(a, hub, "translation")
        for proc in (heard, said):
            proc.push_frame = lambda *args, **kw: _noop()
        await heard.process_frame(TranscriptionFrame(text="hello", user_id="u", timestamp="t"), None)
        await said.process_frame(LLMTextFrame("नमस्ते"), None)
        await said.process_frame(LLMFullResponseEndFrame(), None)

    asyncio.run(run())
    assert got[a][0] == {"type": "original", "lang": "en", "text": "hello", "who": "me", "n": 1}  # numbered in a room
    assert got[b][0]["who"] == "peer" and got[b][1] == {"type": "translation", "lang": "hi", "text": "नमस्ते", "who": "peer", "n": 2}
    assert got[a][1]["who"] == "me"


async def _noop():
    return None


def test_gate_skips_requests_nobody_could_hear():
    hub = c.Hub()
    a = c.Seat(lang="en")
    hub.join("ROOM1", a)  # alone
    passed = []

    async def run():
        gate = c.Gate(a, hub)

        async def keep(frame, direction=None):
            passed.append(frame)

        gate.push_frame = keep
        await gate.process_frame(LLMContextFrame(LLMContext()), None)
        hub.join("ROOM1", c.Seat(lang="hi"))
        await gate.process_frame(LLMContextFrame(LLMContext()), None)

    asyncio.run(run())
    assert len([f for f in passed if isinstance(f, LLMContextFrame)]) == 1


def test_auto_direction_follows_the_language_that_was_spoken():
    hub = c.Hub()
    seat = c.Seat(lang="en", hears="hi", auto=True)
    assert hub.target(seat) == "hi"  # nothing heard yet: language 1 is assumed
    seat.heard = "en"
    assert hub.target(seat) == "hi" and hub.blocked(seat) is None
    seat.heard = "hi"
    assert hub.target(seat) == "en" and hub.blocked(seat) is None
    seat.heard = "ta"  # some other language: translated into language 1
    assert hub.target(seat) == "en"


def test_manual_direction_ignores_what_was_detected():
    hub = c.Hub()
    seat = c.Seat(lang="en", hears="hi", auto=False)
    seat.heard = "hi"
    assert hub.target(seat) == "hi"


def test_language_two_is_learned_from_the_first_other_language_speech():
    hub = c.Hub()
    seat = c.Seat(lang="en", hears=None, auto=True)
    assert hub.blocked(seat) == "unknown"  # we speak first: nothing to translate into yet

    async def run():
        heard = c.Narrator(seat, hub, "original")
        heard.push_frame = lambda *a, **k: _noop()
        await heard.process_frame(TranscriptionFrame(text="నమస్తే", user_id="u", timestamp="t", language=c.Language.TE), None)

    asyncio.run(run())
    assert seat.hears == "te" and seat.heard == "te"
    assert hub.target(seat) == "en"  # they spoke Telugu: translated for us
    seat.heard = "en"
    assert hub.target(seat) == "te"  # we speak: translated into what we learned


def test_gate_sets_the_voice_language_for_each_sentence():
    hub = c.Hub()
    seat = c.Seat(lang="en", hears="hi", auto=True)
    pushed = []

    async def run():
        gate = c.Gate(seat, hub)

        async def keep(frame, direction=None):
            pushed.append(frame)

        gate.push_frame = keep
        seat.heard = "en"
        await gate.process_frame(LLMContextFrame(LLMContext()), None)
        seat.heard = "hi"
        await gate.process_frame(LLMContextFrame(LLMContext()), None)
        await gate.process_frame(LLMContextFrame(LLMContext()), None)  # same direction again: no new voice frame

    asyncio.run(run())
    voices = [f.delta.language for f in pushed if type(f).__name__ == "TTSUpdateSettingsFrame"]
    assert voices == [c.Language.HI, c.Language.EN]
    assert seat.turn_target == "en"


def audio(seconds=0.02):
    from pipecat.frames.frames import InputAudioRawFrame

    return InputAudioRawFrame(audio=b"\x07\x07" * int(16000 * seconds), sample_rate=16000, num_channels=1)


@pytest.mark.usefixtures("no_keep")
def test_microphone_is_closed_while_the_translation_plays_and_open_with_headphones():
    seat = c.Seat(lang="en")
    now = [100.0]
    seen = []

    async def run():
        gate = c.HalfDuplex(seat, clock=lambda: now[0])

        async def keep(frame, direction=None):
            seen.append(frame)

        gate.push_frame = keep
        await gate.process_frame(audio(), None)  # nothing playing: heard as it is
        seat.playing_until = 102.0
        await gate.process_frame(audio(), None)  # playing: replaced by silence of the same length
        now[0] = 102.2
        await gate.process_frame(audio(), None)  # just after: still closed (tail)
        now[0] = 103.0
        await gate.process_frame(audio(), None)  # open again
        seat.playing_until = 200.0
        seat.headphones = True
        await gate.process_frame(audio(), None)  # headphones: never closed

    asyncio.run(run())
    silent = [set(f.audio) == {0} for f in seen]
    assert silent == [False, True, True, False, False]
    assert len({len(f.audio) for f in seen}) == 1


def test_playing_time_is_tracked_for_whoever_hears_the_voice():
    hub = c.Hub()
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", a)
    hub.join("ROOM1", b)

    async def script(tasks, sinks):
        await tasks[a].queue_frames([TTSStartedFrame(), sound()])  # 2400 samples at 24 kHz = 0.1 s

    asyncio.run(two_pipelines(hub, a, b, script))
    assert b.playing_until > 0 and a.playing_until == 0


def test_script_tells_the_language_from_the_letters():
    assert c.script_language("नमस्ते, आप कैसे हैं?") == "hi"
    assert c.script_language("నమస్తే, ఎలా ఉన్నారు?") == "te"
    assert c.script_language("Hello, how are you?") == "en"
    assert c.script_language("मैं office जा रहा हूँ") == "hi"  # Hindi with an English word
    assert c.script_language("12345 ?!") is None


def test_detection_works_when_the_speech_service_does_not_name_the_language():
    hub = c.Hub()
    seat = c.Seat(lang="en", hears="hi", auto=True)

    async def run():
        heard = c.Narrator(seat, hub, "original")
        heard.push_frame = lambda *a, **k: _noop()
        await heard.process_frame(TranscriptionFrame(text="मुझे पानी चाहिए", user_id="u", timestamp="t"), None)

    asyncio.run(run())
    assert seat.heard == "hi" and hub.target(seat) == "en"


# --- Dispatcher: sends heard sentences to translation by itself -------------------------------------------------

def _dispatcher(after_stop=0.02, fallback=0.05, patience=0.0):
    seat = c.Seat(lang="en", hears="hi")
    d = c.Dispatcher(seat, after_stop=after_stop, fallback=fallback, patience=patience, settle=0.0)
    out = []

    async def capture(frame, direction=None):
        out.append(frame)

    d.push_frame = capture
    return seat, d, out


def _requests(out):
    from pipecat.frames.frames import LLMContextFrame

    return [f.context.messages[-1]["content"] for f in out if isinstance(f, LLMContextFrame)]


def test_dispatcher_translates_when_the_speaker_stops():
    from pipecat.frames.frames import UserStoppedSpeakingFrame

    seat, d, out = _dispatcher()

    async def run():
        seat.spoken.append("Hi. I'm Anna.")
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.15)

    asyncio.run(run())
    assert _requests(out) == ["Hi. I'm Anna."] and seat.spoken == []


def test_dispatcher_does_not_wait_for_a_late_voice_detector():
    seat, d, out = _dispatcher()

    async def run():
        seat.spoken.append("Nice to meet you.")
        seat.on_words()  # words arrived; the detector never says "stopped"
        await asyncio.sleep(0.2)

    asyncio.run(run())
    assert _requests(out) == ["Nice to meet you."]


def test_dispatcher_joins_pieces_and_sends_once():
    from pipecat.frames.frames import UserStoppedSpeakingFrame

    seat, d, out = _dispatcher()

    async def run():
        seat.spoken.append("Hi.")
        seat.on_words()
        seat.spoken.append("I'm Anna.")
        seat.on_words()
        await d.process_frame(UserStoppedSpeakingFrame(), None)  # both timers are armed
        await asyncio.sleep(0.25)

    asyncio.run(run())
    assert _requests(out) == ["Hi. I'm Anna."]


def test_dispatcher_ignores_the_aggregators_own_request_and_empty_turns():
    from pipecat.frames.frames import LLMContextFrame, UserStoppedSpeakingFrame
    from pipecat.processors.aggregators.llm_context import LLMContext

    seat, d, out = _dispatcher()

    async def run():
        ctx = LLMContext()
        ctx.add_message({"role": "user", "content": "from the aggregator"})
        await d.process_frame(LLMContextFrame(ctx), None)
        await d.process_frame(UserStoppedSpeakingFrame(), None)  # nothing was recognised
        await asyncio.sleep(0.15)

    asyncio.run(run())
    assert _requests(out) == []


def test_narrator_hands_recognised_words_to_the_seat():
    seat = c.Seat(lang="en", hears="hi")
    heard = c.Narrator(seat, c.Hub(), "original")
    called = []
    seat.on_words = lambda: called.append(1)

    async def push(*a, **k):
        return None

    heard.push_frame = push

    async def run():
        await heard.process_frame(TranscriptionFrame(text="Hello there", user_id="u", timestamp="t"), None)

    asyncio.run(run())
    assert seat.spoken == ["Hello there"] and called == [1]


def test_microphone_audio_stops_after_the_turn_detector():
    from pipecat.frames.frames import InputAudioRawFrame, UserStoppedSpeakingFrame

    out = []

    async def run():
        drop = c.DropAudio()

        async def capture(frame, direction=None):
            out.append(frame)

        drop.push_frame = capture
        await drop.process_frame(InputAudioRawFrame(audio=b"\x00\x00", sample_rate=16000, num_channels=1), None)
        await drop.process_frame(UserStoppedSpeakingFrame(), None)

    asyncio.run(run())
    assert [type(f).__name__ for f in out] == ["UserStoppedSpeakingFrame"]


def test_dispatcher_waits_longer_when_the_sentence_stops_in_the_middle():
    from pipecat.frames.frames import UserStoppedSpeakingFrame

    seat, d, out = _dispatcher(patience=0.3)

    async def run():
        seat.spoken.append("I would like to book a table")  # no full stop: the speaker is thinking
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.15)
        early = len(_requests(out))
        await asyncio.sleep(0.4)
        return early

    early = asyncio.run(run())
    assert early == 0 and _requests(out) == ["I would like to book a table"]


def test_dispatcher_waits_even_longer_after_a_word_a_sentence_cannot_end_on():
    from pipecat.frames.frames import UserStoppedSpeakingFrame

    seat, d, out = _dispatcher(patience=0.3)
    seat.spoken.append("I am really passionate about cybersecurity. And when")  # a full stop earlier, but ends on "when"
    assert d._ends_on_connector() and not d._finished()

    async def run():
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.9)  # past patience (0.3) but not past patience + the extra second
        early = len(_requests(out))
        await asyncio.sleep(0.9)
        return early

    assert asyncio.run(run()) == 0
    assert _requests(out) == ["I am really passionate about cybersecurity. And when"]


def test_the_wait_follows_the_speakers_own_setting_and_what_the_call_has_taught():
    seat, d, _ = _dispatcher(patience=1.0)
    seat.spoken.append("and I want to go to the station")
    d.scale = 0.7
    short = d.mid_sentence_wait()
    d.scale = 1.8
    long_ = d.mid_sentence_wait()
    assert short == pytest.approx(0.7) and long_ == pytest.approx(1.8)
    d.scale, d.learned = 1.0, 1.6
    assert d.mid_sentence_wait() == pytest.approx(2.6)
    d.learned = 99
    d.scale = 5
    assert d.mid_sentence_wait() == d.MAX_INCOMPLETE_WAIT  # never forever


def test_a_speaker_who_carries_on_right_after_a_translation_makes_the_app_wait_longer():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    seat, d, out = _dispatcher(patience=0.2)

    async def run():
        seat.spoken.append("I graduated in 2024 and I am passionate")
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.7)  # the translation of the unfinished sentence has been sent
        await d.process_frame(UserStartedSpeakingFrame(), None)  # ...and they carry on

    asyncio.run(run())
    assert d.learned == pytest.approx(0.8)


def test_dispatcher_is_quick_when_the_sentence_is_finished():
    from pipecat.frames.frames import UserStoppedSpeakingFrame

    seat, d, out = _dispatcher(patience=5.0)

    async def run():
        seat.spoken.append("I would like a table for four.")
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.15)

    asyncio.run(run())
    assert _requests(out) == ["I would like a table for four."]


def test_dispatcher_joins_the_rest_of_a_sentence_after_a_pause():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    seat, d, out = _dispatcher(patience=0.3)

    async def run():
        seat.spoken.append("I would like to book a table for")
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.1)
        await d.process_frame(UserStartedSpeakingFrame(), None)  # talking again before the wait is over
        await asyncio.sleep(0.4)
        seat.spoken.append("four people at 8 pm.")
        seat.on_words()
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.2)

    asyncio.run(run())
    assert _requests(out) == ["I would like to book a table for four people at 8 pm."]


def test_dispatcher_waits_longer_after_a_pause_for_hindi_than_for_english():
    from pipecat.frames.frames import UserStoppedSpeakingFrame

    async def waited(lang):
        seat = c.Seat(lang=lang, hears="en")
        d = c.Dispatcher(seat, after_stop=0.05, fallback=5.0, patience=0.0, extra=0.3, settle=0.0)
        out = []

        async def capture(frame, direction=None):
            out.append(frame)

        d.push_frame = capture
        seat.spoken.append("Hello there.")
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.15)
        early = [f for f in out if type(f).__name__ == "LLMContextFrame"]
        await asyncio.sleep(0.4)
        late = [f for f in out if type(f).__name__ == "LLMContextFrame"]
        return len(early), len(late)

    assert asyncio.run(waited("en")) == (1, 1)  # English: sent quickly
    assert asyncio.run(waited("hi")) == (0, 1)  # Hindi: held a little longer, then sent


def test_dispatcher_does_not_send_while_the_voice_detector_says_the_person_is_still_talking():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    seat = c.Seat(lang="hi", hears="en")
    d = c.Dispatcher(seat, after_stop=0.02, fallback=0.05, patience=0.0, max_hold=1.0, settle=0.0)
    out = []

    async def capture(frame, direction=None):
        out.append(frame)

    d.push_frame = capture

    async def run():
        await d.process_frame(UserStartedSpeakingFrame(), None)
        seat.spoken.append("मुझे p")  # recognition is behind: only the start of the sentence has arrived
        seat.on_words()
        await asyncio.sleep(0.3)  # no new words, but the person is still talking
        held = len(_requests(out))
        seat.spoken.append("something more.")
        seat.on_words()
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.2)
        return held

    held = asyncio.run(run())
    assert held == 0
    assert _requests(out) == ["मुझे p something more."]


def test_dispatcher_stops_waiting_if_the_stop_never_arrives():
    from pipecat.frames.frames import UserStartedSpeakingFrame

    seat = c.Seat(lang="hi", hears="en")
    d = c.Dispatcher(seat, after_stop=0.02, fallback=0.05, patience=0.0, max_hold=0.3, settle=0.0)
    out = []

    async def capture(frame, direction=None):
        out.append(frame)

    d.push_frame = capture

    async def run():
        await d.process_frame(UserStartedSpeakingFrame(), None)
        seat.spoken.append("Hello there.")
        seat.on_words()
        await asyncio.sleep(0.7)

    asyncio.run(run())
    assert _requests(out) == ["Hello there."]


def test_which_of_the_two_languages_was_spoken_even_when_whisper_names_a_neighbour():
    pair = ("en", "hi")
    assert c.settle_language("hi", "anything", pair) == "hi"  # the recogniser's answer wins when it fits
    assert c.settle_language("ne", "मुझे पानी चाहिए", pair) == "hi"  # Nepali is not one of the two: the letters decide
    assert c.settle_language("de", "Where is the station", pair) == "en"
    assert c.settle_language("es", "hola", ("fr", "es")) == "es"
    assert c.settle_language("pt", "olá", ("fr", "es")) is None  # two Latin languages: cannot tell from letters
    assert c.script_language("இது ஒரு சோதனை") == "ta"
    assert c.script_language("これはテストです") == "ja"
    assert c.script_language("Привет, как дела?") == "ru"


def test_one_device_passes_the_turn_only_after_the_translation_has_been_spoken_and_played():
    seat = c.Seat(lang="en", hears="hi", alternate=True)
    assert not c.pass_due(seat, 100.0)  # nothing was said yet

    async def run(frames):
        handoff = c.Handoff(seat, c.Hub())
        task = PipelineTask(Pipeline([handoff, Sink()]))
        runner = asyncio.create_task(PipelineRunner(handle_sigint=False).run(task))
        await asyncio.sleep(0.3)
        await task.queue_frames(frames)
        await asyncio.sleep(0.3)
        await task.queue_frame(EndFrame())
        await runner

    from pipecat.frames.frames import LLMFullResponseEndFrame, LLMFullResponseStartFrame

    # The text is still being written, or the voice is still making it: not yet
    asyncio.run(run([LLMFullResponseStartFrame(), TTSStartedFrame(), sound()]))
    assert seat.pass_pending is False and not c.pass_due(seat, 1e9)
    # The voice finished, but the text is not complete: still not
    asyncio.run(run([TTSStoppedFrame()]))
    assert seat.pass_pending is True and seat.llm_open and not c.pass_due(seat, 1e9)
    # Everything is finished: due only after the voice has ended and a short pause
    asyncio.run(run([LLMFullResponseEndFrame()]))
    assert not c.pass_due(seat, seat.playing_until + c.PASS_DELAY_SECS - 0.01)
    assert c.pass_due(seat, seat.playing_until + c.PASS_DELAY_SECS + 0.01)
    # A tap cancels it
    seat.pass_pending = False
    assert not c.pass_due(seat, 1e9)


def test_the_turn_is_never_passed_with_two_devices_or_when_not_asked_for():
    for seat in (c.Seat(lang="en", hears="hi"), c.Seat(lang="en", hears="hi", alternate=True, room="ROOM1")):
        seat.pass_pending = True
        assert not c.pass_due(seat, 1e9)


def test_the_turn_goes_to_whoever_the_last_translation_was_meant_for():
    seat = c.Seat(lang="en", hears="hi")
    seat.turn_target = "hi"  # English was spoken, translated into Hindi: the Hindi speaker is next
    assert c.next_speaker(seat) == ("hi", "en")
    seat = c.Seat(lang="hi", hears="en")
    seat.turn_target = "hi"  # kept speech turned out to be the English speaker carrying on: Hindi is still next
    assert c.next_speaker(seat) == ("hi", "en")
    seat = c.Seat(lang="hi", hears="en")
    seat.turn_target = "en"  # the Hindi speaker answered: English is next
    assert c.next_speaker(seat) == ("en", "hi")
    assert c.next_speaker(c.Seat(lang="en", hears="hi")) == ("hi", "en")  # nothing known: simply the other one


def test_the_delay_starts_when_the_voice_detector_heard_the_speech_end():
    from pipecat.frames.frames import VADUserStoppedSpeakingFrame

    hub = c.Hub()
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", a)
    hub.join("ROOM1", b)
    got = []

    async def run():
        times = iter([10.0, 10.5] + [14.0] * 20)  # voice detector at 10.0, the turn ended at 10.5, sound at 14.0
        handoff = c.Handoff(a, hub, on_latency=lambda s: _append(got, s), clock=lambda: next(times))
        task = PipelineTask(Pipeline([handoff, a.injector]))
        task_b = PipelineTask(Pipeline([b.injector, Sink()]))
        runs = [asyncio.create_task(PipelineRunner(handle_sigint=False).run(t)) for t in (task, task_b)]
        await asyncio.sleep(0.3)
        await task.queue_frames([VADUserStoppedSpeakingFrame(stop_secs=0.2), UserStoppedSpeakingFrame(), TTSStartedFrame(), sound()])
        await asyncio.sleep(0.3)
        for t in (task, task_b):
            await t.queue_frame(EndFrame())
        await asyncio.gather(*runs)

    asyncio.run(run())
    assert got == [pytest.approx(4.2)]  # 14.0 - (10.0 - 0.2): includes the wait to be sure the person had finished


# --- a full stop from the recogniser is not always the end of what the person wants to say ---------------------------
def test_a_finished_looking_sentence_waits_in_proportion_to_the_persons_setting():
    seat = c.Seat(lang="en", hears="hi")
    d = c.Dispatcher(seat, extra=0.65)  # the real defaults
    waits = {}
    for name, scale in (("short", 0.7), ("normal", 1.0), ("long", 1.8)):
        d.scale = scale
        waits[name] = d.finished_wait()
    assert waits["short"] < waits["normal"] < waits["long"]
    assert 0.05 <= waits["normal"] <= 0.6  # update FW: about 100 ms of our own waiting on top of the turn timer (the person can raise the timer)
    seat.lang = "hi"
    d.scale = 1.0
    assert d.finished_wait() > waits["normal"]  # Hindi and Telugu get a little more
    d.learned = 2.0  # a speaker who has been seen carrying on after pauses
    assert d.finished_wait() > waits["normal"] + 0.9


def test_two_halves_split_by_a_full_stop_and_a_breath_are_translated_together():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    seat = c.Seat(lang="en", hears="hi")
    d = c.Dispatcher(seat, after_stop=0.02, fallback=0.5, patience=0.5, settle=0.3)
    out = []

    async def capture(frame, direction=None):
        out.append(frame)

    d.push_frame = capture

    async def run():
        await d.process_frame(UserStartedSpeakingFrame(), None)
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        seat.spoken.append("My name is Anna and I am a graduate.")  # the recogniser ended it with a full stop
        seat.on_words()
        await asyncio.sleep(0.15)  # a breath: shorter than the wait
        assert _requests(out) == []
        await d.process_frame(UserStartedSpeakingFrame(), None)
        seat.spoken.append("I want to work in security.")
        seat.on_words()
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.6)

    asyncio.run(run())
    assert _requests(out) == ["My name is Anna and I am a graduate. I want to work in security."]


def test_a_real_gap_after_a_finished_sentence_is_still_translated_on_its_own():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    seat = c.Seat(lang="en", hears="hi")
    d = c.Dispatcher(seat, after_stop=0.02, fallback=0.5, patience=0.5, settle=0.2)
    out = []

    async def capture(frame, direction=None):
        out.append(frame)

    d.push_frame = capture

    async def run():
        await d.process_frame(UserStartedSpeakingFrame(), None)
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        seat.spoken.append("Where is the pharmacy?")
        seat.on_words()
        await asyncio.sleep(0.5)  # the person waits for the answer: it must have been sent by now
        first = _requests(out)
        await d.process_frame(UserStartedSpeakingFrame(), None)
        seat.spoken.append("Thank you.")
        seat.on_words()
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.5)
        return first

    first = asyncio.run(run())
    assert first == ["Where is the pharmacy?"] and _requests(out) == ["Where is the pharmacy?", "Thank you."]


def test_the_call_learns_from_a_speaker_who_carries_on_right_after_a_finished_looking_sentence():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    seat = c.Seat(lang="en", hears="hi")
    d = c.Dispatcher(seat, after_stop=0.02, fallback=0.5, patience=0.5, settle=0.0)

    async def capture(frame, direction=None):
        pass

    d.push_frame = capture

    async def run():
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        seat.spoken.append("I am a graduate.")
        seat.on_words()
        await asyncio.sleep(0.15)  # sent
        await d.process_frame(UserStartedSpeakingFrame(), None)  # carries on at once
        first = d.learned
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        seat.spoken.append("I like security.")
        seat.on_words()
        await asyncio.sleep(0.15)
        d._flushed_at -= 3.0  # the next start comes much later: a new sentence, nothing to learn
        await d.process_frame(UserStartedSpeakingFrame(), None)
        return first, d.learned

    first, later = asyncio.run(run())
    assert first == 0.5 and later == 0.5


def test_the_delay_is_split_into_recognition_wait_translation_and_voice():
    import time as _t

    seat = c.Seat(lang="en", hears="hi")
    hub = c.Hub()
    got = []

    async def on_latency(secs, parts=None):
        got.append((secs, parts))

    handoff = c.Handoff(seat, hub, on_latency=on_latency)  # the real clock

    async def push(frame, direction=None):
        pass

    handoff.push_frame = push

    async def run():
        await handoff.process_frame(UserStoppedSpeakingFrame(), None)
        t0 = _t.monotonic()
        await asyncio.sleep(0.1)
        seat.marks["words"] = _t.monotonic()  # the recogniser's words arrived
        await asyncio.sleep(0.2)
        seat.marks["sent"] = _t.monotonic()  # after the wait on purpose
        await asyncio.sleep(0.15)
        seat.marks["translated"] = _t.monotonic()
        await asyncio.sleep(0.1)
        await handoff.process_frame(TTSStartedFrame(), None)
        await handoff.process_frame(sound(), None)
        return t0

    asyncio.run(run())
    (secs, parts), = got
    assert abs(parts["recognise"] - 0.1) < 0.08 and abs(parts["wait"] - 0.2) < 0.08
    assert abs(parts["translate"] - 0.15) < 0.08 and abs(parts["voice"] - 0.1) < 0.08
    assert abs(sum(parts[k] for k in ("recognise", "wait", "translate", "voice")) - secs) < 0.1  # the four parts add up to the whole delay
    t = parts["t"]  # the timeline of marks for the developer panel: in order, from the end of the speech
    assert t["turn"] <= t["words"] + 0.05 and t["words"] <= t["sent"] <= t["translated"] <= t["audio"]
    assert abs(t["audio"] - secs) < 0.1
    assert seat.marks == {}  # ready for the next sentence


# --- answers must never be thrown away as "echo" --------------------------------------------------------------------------
def test_ordinary_answers_that_reuse_words_of_the_question_are_never_dropped_as_echo():
    pairs = [
        ("What is your name?", "Name is Moksha"),
        ("Is it three o'clock?", "Yes it is three o'clock"),
        ("Where is the pharmacy?", "The pharmacy is near the station"),
        ("आपका नाम क्या है", "मेरा नाम मोक्षिता है"),
        ("आपका नाम क्या है", "नाम मोक्षिता है"),
        ("I need a doctor", "I need a doctor now"),
        ("Take the second left turn", "Second left turn thank you"),
        ("Do you have a room for two nights", "Yes we have a room for two people"),
        ("It costs two hundred rupees", "Two hundred rupees is too much"),
    ]
    for played, said in pairs:
        assert c.echo_overlap(said, played) < c.ECHO_MATCH, (played, said)


def test_a_real_echo_of_the_translation_is_still_recognised():
    for played, heard in [
        ("Where is the nearest pharmacy?", "where is the nearest pharmacy"),
        ("Where is the nearest pharmacy?", "Where is the nearest"),
        ("सबसे नज़दीकी दवा की दुकान कहाँ है", "सबसे नज़दीकी दवा की दुकान कहाँ है"),
        ("I would like a glass of water please", "I would like a glass of water"),
        ("Go straight and then turn right at the corner", "straight and then turn right at the corner"),
    ]:
        assert c.echo_overlap(heard, played) >= c.ECHO_MATCH, (played, heard)


def test_words_set_aside_as_echo_are_shown_to_the_person_not_lost_silently():
    seat = c.Seat(lang="en", hears="hi", auto=True)
    hub = c.Hub()
    told = []

    async def notify(m):
        told.append(m)

    seat.notify = notify
    seat.echo_text, seat.echo_until = "Where is the nearest pharmacy", hub.clock() + 30
    n = c.Narrator(seat, hub, "original")

    async def push(*a, **k):
        pass

    n.push_frame = push

    async def run():
        await n.process_frame(TranscriptionFrame(text="where is the nearest pharmacy", user_id="u", timestamp="t"), None)
        await n.process_frame(TranscriptionFrame(text="Name is Moksha", user_id="u", timestamp="t"), None)

    asyncio.run(run())
    assert [m for m in told if m.get("type") == "dropped"] == [{"type": "dropped", "reason": "echo", "text": "where is the nearest pharmacy"}]
    assert seat.spoken == ["Name is Moksha"]  # the real answer went through


def test_kept_speech_catches_up_even_when_played_back_at_a_gentle_speed():
    from pipecat.frames.frames import InputAudioRawFrame

    async def run(rate):
        seat = c.Seat(lang="en", hears="hi", auto=True)
        seat.replay_rate = rate
        h = c.HalfDuplex(seat)
        out = []

        async def cap(f, d=None):
            out.append(f)

        async def tell(m):
            pass

        h.push_frame, h._tell = cap, tell
        for _ in range(100):  # 2 s kept
            h._saved.append(InputAudioRawFrame(audio=b"\x10\x00" * 320, sample_rate=16000, num_channels=1))
            h._saved_secs += 0.02
        h._kept_total = 2.0
        live = 0
        while h._saved and live < 1000:
            await h._replay(InputAudioRawFrame(audio=b"\x00\x00" * 320, sample_rate=16000, num_channels=1))
            live += 1
        return live, len(out)

    for rate in (1.25, 2.0):
        frames_needed, played = asyncio.run(run(rate))
        assert frames_needed < 1000 and played >= 100, (rate, frames_needed, played)  # all kept speech came out, and it caught up


def test_a_sentence_is_not_translated_when_the_microphone_audio_stopped_before_it_was_sent():
    """The case from a real test: 'Hi. My name is' was translated after the connection was cut."""
    import time

    async def run(gap, text):
        seat = c.Seat(lang="en", hears="hi", auto=True)
        seat.last_audio = time.monotonic() - gap
        sent, told = [], []

        async def notify(m):
            told.append(m)

        seat.notify = notify
        d = c.Dispatcher(seat, settle=0.0)

        async def cap(f, direction=None):
            sent.append(f)

        d.push_frame = cap
        seat.spoken.append(text)
        await d.flush()
        return seat, sent

    seat, sent = asyncio.run(run(4.0, "Hi. My name is"))
    assert sent == [] and seat.cut_text == "Hi. My name is" and seat.spoken == []  # audio stopped: kept back, remembered
    seat, sent = asyncio.run(run(0.1, "Hi. My name is"))
    assert len(sent) == 1 and seat.cut_text == ""  # audio is arriving: the speaker simply stopped, so it is translated
    seat, sent = asyncio.run(run(4.0, "Please send the file today."))
    assert sent == [] and seat.cut_text == "Please send the file today."  # one rule: not sent yet and audio stopped, so say it again


# --- a speaker who stops to think -----------------------------------------------------------------------------------
def test_sentences_cannot_end_on_words_that_leave_the_thought_open():
    seat = c.Seat(lang="en", hears="hi", auto=True)
    d = c.Dispatcher(seat, settle=0.0)
    for text in ("Hi. My name is", "I think he was", "We have not", "I will", "so um", "I want it from", "मैं राम की", "वो मेरे साथ"):
        assert d._ends_on_connector_text(text), text
    for text in ("My name is Mokshita", "I saw him", "Thank you", "Where is it", "ठीक है", "मुझे पानी चाहिए", "Yes I can.", "I do not.", "I want more."):
        assert not d._ends_on_connector_text(text), text


def test_a_piece_after_an_unfinished_one_is_translated_as_its_continuation(monkeypatch):
    monkeypatch.setattr(c, "CONTINUE_CONTEXT", True)  # the old behaviour, now only on with CONTINUE_CONTEXT=1

    async def run():
        seat = c.Seat(lang="en", hears="hi", auto=True)
        d = c.Dispatcher(seat, settle=0.0)
        sent = []

        async def cap(f, direction=None):
            sent.append(f)

        d.push_frame = cap
        await d.flush_with("Hi. My name is")
        seat.last_translation = "हाय। मेरा नाम है"  # what the first piece came out as
        await d.flush_with("Mokshita.")
        await d.flush_with("It is nice to meet you.")  # a new sentence: no history now
        return sent

    first, second, third = asyncio.run(run())
    assert [m["role"] for m in first.context.messages] == ["user"]
    assert [m["role"] for m in second.context.messages] == ["user", "assistant", "user"]
    assert second.context.messages[0]["content"] == "Hi. My name is" and second.context.messages[1]["content"] == "हाय। मेरा नाम है"
    assert [m["role"] for m in third.context.messages] == ["user"]


def test_done_mode_sends_nothing_on_a_pause_and_sends_everything_when_done_is_tapped():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    async def run():
        seat = c.Seat(lang="en", hears="hi", auto=True)
        seat.manual = True
        d = c.Dispatcher(seat, after_stop=0.01, fallback=0.01, patience=0.0, settle=0.0)
        sent = []

        async def cap(f, direction=None):
            sent.append(f)

        d.push_frame = cap
        seat.spoken.append("My name is")
        await d.process_frame(UserStartedSpeakingFrame(), None)
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.5)  # a long pause: normally it would have been sent long ago
        waited = len([f for f in sent if hasattr(f, "context")])
        seat.spoken.append("Mokshita.")
        await d.end_turn()
        return waited, [f for f in sent if hasattr(f, "context")]

    waited, sent = asyncio.run(run())
    assert waited == 0
    assert len(sent) == 1 and sent[0].context.messages[-1]["content"] == "My name is Mokshita."


def test_done_mode_still_sends_if_the_person_forgets_to_tap():
    from pipecat.frames.frames import UserStoppedSpeakingFrame

    seat = c.Seat(lang="en", hears="hi", auto=True)
    seat.manual = True
    d = c.Dispatcher(seat, settle=0.0)
    delays = []
    d._arm = lambda delay, credit=False: delays.append(delay)
    seat.spoken.append("hello")
    asyncio.run(d.process_frame(UserStoppedSpeakingFrame(), None))
    assert delays == [c.MANUAL_FALLBACK_SECS]


def test_the_report_says_when_the_safety_wait_sent_it_because_no_stop_tap_came(monkeypatch):
    from pipecat.frames.frames import UserStoppedSpeakingFrame

    monkeypatch.setattr(c, "MANUAL_FALLBACK_SECS", 0.05)

    async def run():
        seat = c.Seat(lang="en", hears="hi", auto=True)
        seat.manual = True
        d = c.Dispatcher(seat, settle=0.0)

        async def cap(f, direction=None):
            pass

        d.push_frame = cap
        seat.spoken.append("hello there")
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.3)
        return seat.marks.get("why", "")

    assert "no Stop tap came" in asyncio.run(run())


def test_the_translation_has_room_for_a_long_speech():
    import bot

    assert bot.MAX_TRANSLATION_TOKENS >= 2048  # 512 tokens is less than a minute of Telugu
    for provider in ("sarvam", "groq"):
        assert bot.llm_settings("sarvam-105b" if provider == "sarvam" else "llama-3.3-70b-versatile", provider).max_tokens == bot.MAX_TRANSLATION_TOKENS


def test_the_translation_prompt_leaves_out_fillers_and_keeps_everything_else():
    import bot

    low = bot.SYSTEM_PROMPT.lower()
    assert "fillers" in low and "leave nothing out" in low and "never write the sound of a filler" in low


def test_a_recogniser_that_never_punctuates_does_not_make_every_sentence_look_unfinished():
    async def go():
        seat = c.Seat(lang="hi")
        d = c.Dispatcher(seat, settle=0.0)
        seat.spoken.append("मुझे कल सुबह दवा की दुकान जाना है")
        seat.on_words()
        assert d._finished_text("मुझे कल सुबह दवा की दुकान जाना है")  # no danda from the recogniser: judged by the words
        assert not d._finished_text("मुझे कल सुबह दवा की दुकान में")  # ends on a word a sentence cannot end on
        assert not d._finished_text("मुझे जाना")  # too short to trust
        d._timer and d._timer.cancel()

    asyncio.run(go())


def test_a_recogniser_that_punctuates_still_waits_for_an_unpunctuated_piece():
    async def go():
        seat = c.Seat(lang="hi")
        d = c.Dispatcher(seat, settle=0.0)
        seat.spoken.append("मुझे दवा चाहिए।")
        seat.on_words()
        seat.spoken.append("और कल सुबह मैं वहाँ जाऊँगा")
        seat.on_words()
        assert not d._finished_text("और कल सुबह मैं वहाँ जाऊँगा")  # this recogniser does use full stops: a missing one means "not done"
        d._timer and d._timer.cancel()

    asyncio.run(go())


def test_one_device_the_language_of_each_sentence_decides_the_direction_not_whose_turn_it_is():
    """The English speaker talks twice in a row: both times the answer goes into Hindi, and the page is told who spoke."""
    seat = c.Seat(lang="en", hears="hi", auto=True)
    hub = c.Hub()
    told = []

    async def notify(m):
        told.append(m)

    seat.notify = notify
    n = c.Narrator(seat, hub, "original")

    async def push(*a, **k):
        pass

    n.push_frame = push
    targets = []

    async def run():
        for text in ("Where is the pharmacy", "And how far is it", "मुझे दवाई चाहिए"):
            await n.process_frame(TranscriptionFrame(text=text, user_id="u", timestamp="t"), None)
            targets.append(hub.target(seat))
            seat.spoken.clear()

    asyncio.run(run())
    assert targets == ["hi", "hi", "en"]
    assert [m["lang"] for m in told if m.get("type") == "speaker"] == ["en", "en", "hi"]


def test_a_hindi_sentence_with_a_few_english_words_is_hindi_even_if_the_recogniser_said_english():
    pair = ("en", "hi")
    assert c.settle_language("en", "मुझे ek glass पानी चाहिए please", pair) == "hi"
    assert c.settle_language("hi", "Where is the pharmacy", pair) == "hi"  # Latin letters: the recogniser's word stands (romanised Hindi)
    assert c.settle_language(None, "Where is the pharmacy", pair) == "en"
    assert c.settle_language("te", "మీ పేరు ఏమిటి", ("en", "te")) == "te"




def test_stop_waits_a_moment_for_the_last_recognised_words_instead_of_sending_nothing():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    async def run():
        seat = c.Seat(lang="en", hears="hi")
        seat.manual = True
        d = c.Dispatcher(seat, after_stop=0.01, fallback=0.01, patience=0.0, settle=0.0)
        sent = []

        async def cap(f, direction=None):
            sent.append(f)

        d.push_frame = cap
        await d.process_frame(UserStartedSpeakingFrame(), None)
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        late = asyncio.get_running_loop().call_later(0.4, seat.spoken.append, "Where is the pharmacy")  # the recogniser is behind
        await d.end_turn()  # Stop: no words yet
        late.cancel()
        return [f for f in sent if hasattr(f, "context")]

    sent = asyncio.run(run())
    assert len(sent) == 1 and sent[0].context.messages[-1]["content"] == "Where is the pharmacy"


def test_stop_waits_for_a_second_piece_that_is_still_being_recognised():
    """Two pieces in one breath: the first has arrived, the voice went on, the second is still with the recogniser when Stop is tapped."""
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    async def run():
        seat = c.Seat(lang="en", hears="hi")
        seat.manual = True
        d = c.Dispatcher(seat, after_stop=0.01, fallback=0.01, patience=0.0, settle=0.0)
        sent = []

        async def cap(f, direction=None):
            sent.append(f)

        d.push_frame = cap
        await d.process_frame(UserStartedSpeakingFrame(), None)
        seat.spoken.append("Where is the pharmacy")
        d._on_words()
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await d.process_frame(UserStartedSpeakingFrame(), None)  # the person went on talking
        await d.process_frame(UserStoppedSpeakingFrame(), None)

        def second():
            seat.spoken.append("near the station")
            d._on_words()

        late = asyncio.get_running_loop().call_later(0.6, second)
        await d.end_turn()
        late.cancel()
        return [f for f in sent if hasattr(f, "context")]

    sent = asyncio.run(run())
    assert len(sent) == 1 and sent[0].context.messages[-1]["content"] == "Where is the pharmacy near the station"


def test_stop_does_not_wait_when_the_words_are_all_here():
    import time

    async def run():
        seat = c.Seat(lang="en", hears="hi")
        seat.manual = True
        d = c.Dispatcher(seat, after_stop=0.01, fallback=0.01, patience=0.0, settle=0.0)
        d.push_frame = lambda f, direction=None: asyncio.sleep(0)
        seat.spoken.append("Where is the pharmacy")
        d._on_words()
        await asyncio.sleep(0.4)  # the words arrived a while ago and nothing is pending
        t = time.monotonic()
        await d.end_turn()
        return time.monotonic() - t

    assert asyncio.run(run()) < 0.3


def test_stop_without_having_spoken_does_not_wait():
    import time

    async def run():
        seat = c.Seat(lang="en", hears="hi")
        seat.manual = True
        d = c.Dispatcher(seat, settle=0.0)
        t = time.monotonic()
        await d.end_turn()
        return time.monotonic() - t

    assert asyncio.run(run()) < 0.5


def _clean(pieces):
    """Run the words a model produced (as separate pieces) through CleanTranslation and return what came out."""
    from pipecat.frames.frames import LLMFullResponseStartFrame

    async def run():
        proc = c.CleanTranslation()
        out = []

        async def keep(frame, direction=None):
            out.append(frame)

        proc.push_frame = keep
        await proc.process_frame(LLMFullResponseStartFrame(), None)
        for piece in pieces:
            await proc.process_frame(LLMTextFrame(piece), None)
        await proc.process_frame(LLMFullResponseEndFrame(), None)
        return "".join(f.text for f in out if isinstance(f, LLMTextFrame)), out

    return asyncio.run(run())


def test_an_echoed_instruction_line_is_dropped_before_the_page_and_the_voice_see_it():
    text, out = _clean(["Translate into తెలుగు (తెలుగు లిపిలో):\n", "నమస్తే, ", "నా పేరు మోక్షిత."])
    assert text == "నమస్తే, నా పేరు మోక్షిత."
    assert isinstance(out[-1], LLMFullResponseEndFrame)


def test_an_echo_split_into_many_small_pieces_is_still_dropped():
    pieces = ["Trans", "late in", "to Telugu", " (Telugu script):", "\nనమస్తే", "."]
    text, _ = _clean(pieces)
    assert text == "నమస్తే."


def test_a_normal_translation_passes_through_unchanged_even_when_it_starts_like_the_instruction():
    assert _clean(["Hello, ", "how are you?"])[0] == "Hello, how are you?"
    assert _clean(["Tran"])[0] == "Tran"  # a very short answer that was held is still released at the end
    assert _clean(["Translate into the new office, please."])[0] == "Translate into the new office, please."  # no line break: a real sentence


def test_the_wait_after_a_pause_counts_the_time_the_recogniser_was_already_working():
    """The silence after the voice stopped is what is being waited for. If the words arrive 0.5 s after the stop, that 0.5 s was silence."""
    import time
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    async def run(words_after):
        seat = c.Seat(lang="en", hears="hi")
        d = c.Dispatcher(seat, after_stop=0.2, fallback=5.0, patience=0.0, settle=0.4)  # a finished sentence waits 0.6 s after the stop
        sent_at = []

        async def cap(f, direction=None):
            if hasattr(f, "context"):
                sent_at.append(time.monotonic())

        d.push_frame = cap
        await d.process_frame(UserStartedSpeakingFrame(), None)
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        stop = time.monotonic()
        await asyncio.sleep(words_after)
        seat.spoken.append("Where is the pharmacy.")
        d._on_words()
        await asyncio.sleep(1.2)
        return sent_at[0] - stop if sent_at else None

    early = asyncio.run(run(0.0))
    late = asyncio.run(run(0.45))
    assert early is not None and late is not None
    assert 0.5 <= early <= 0.9  # 0.2 + 0.4 after the stop
    assert late <= 0.75  # not 0.45 + 0.6: the 0.45 s counted


def test_the_learned_extra_wait_fades_after_clean_turns():
    from pipecat.frames.frames import UserStartedSpeakingFrame

    async def run():
        seat = c.Seat(lang="en", hears="hi")
        d = c.Dispatcher(seat, settle=0.0)
        d.push_frame = lambda f, direction=None: asyncio.sleep(0)
        d.learned = 1.0
        d._flushed_at = asyncio.get_running_loop().time() - 10.0  # the last sentence was sent long ago and nobody carried on
        await d.process_frame(UserStartedSpeakingFrame(), None)
        return d.learned

    assert abs(asyncio.run(run()) - 0.7) < 1e-9


def test_done_mode_never_sends_in_the_middle_of_a_long_sentence_however_the_words_arrive():
    """One device, tap-to-speak. The recogniser returns pieces with gaps, and its words can lag far behind the voice. None of that may start a
    translation while the person is still recording: a long sentence was cut in the middle (the translation played, the microphone was closed
    for it, and the rest of what was said was lost)."""
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    async def run():
        seat = c.Seat(lang="en", hears="te")
        seat.manual = True
        d = c.Dispatcher(seat, after_stop=0.01, fallback=0.02, patience=0.0, max_hold=0.05, settle=0.0)
        sent = []

        async def cap(f, direction=None):
            sent.append(f)

        d.push_frame = cap
        await d.process_frame(UserStartedSpeakingFrame(), None)
        seat.spoken.append("Now let me test if this is very speedily translating or not.")  # a finished-looking piece arrives while the voice goes on
        d._on_words()
        await asyncio.sleep(0.3)  # no more words for far longer than every normal wait, the voice detector still says speaking
        while_speaking = [f for f in sent if hasattr(f, "context")]
        await d.process_frame(UserStoppedSpeakingFrame(), None)  # a short breath
        seat.spoken.append("So hey, myself Mokshita.")
        d._on_words()  # the second piece arrives after the breath, looks finished
        await asyncio.sleep(0.3)
        after_breath = [f for f in sent if hasattr(f, "context")]
        await d.process_frame(UserStartedSpeakingFrame(), None)  # and the person carries on
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await d.end_turn()  # Stop
        return while_speaking, after_breath, [f for f in sent if hasattr(f, "context")]

    while_speaking, after_breath, final = asyncio.run(run())
    assert while_speaking == [] and after_breath == []
    assert len(final) == 1 and "Now let me test" in final[0].context.messages[-1]["content"] and "myself Mokshita" in final[0].context.messages[-1]["content"]


def test_every_setting_scales_the_dispatcher_wait_the_same_in_english_and_in_hindi():
    """Update FW: the wait is scale x (short wait after the stop + FINISHED_WAIT, plus the extra wait for Hindi and Telugu); defaults are about 0.1 s."""
    F = c.Dispatcher.FINISHED_WAIT

    def wait(lang, scale):
        d = c.Dispatcher(c.Seat(lang=lang, hears="hi" if lang == "en" else "en"), after_stop=0.1, extra=0.05)
        d.scale = scale
        return d.finished_wait()

    assert F <= 0.15  # the Dispatcher's own wait is about 100 ms
    for scale in (0.5, 1.0, 2.5):  # below the slow settings (turn timer 1 s or more keep a minimum wait, see SLOW_MIN_FINISHED)
        assert abs(wait("en", scale) - scale * (0.1 + F)) < 1e-9
        assert abs(wait("hi", scale) - scale * (0.1 + F + 0.05)) < 1e-9
        assert abs(wait("te", scale) - wait("hi", scale)) < 1e-9


def test_one_device_automatic_mode_sends_by_itself_after_a_pause_and_the_next_speech_is_a_new_sentence():
    """Update DD: with the mic on and no Stop tap, a pause sends the sentence (the same Dispatcher as two devices), and the person's next
    sentence after the translation is translated too, in the same direction."""
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    async def run():
        seat = c.Seat(lang="en", hears="hi", auto=False)
        assert seat.room is None and seat.manual is False
        d = c.Dispatcher(seat, after_stop=0.01, fallback=0.01, patience=0.0, settle=0.0)
        d.FINISHED_WAIT = 0.0
        sent = []

        async def cap(f, direction=None):
            sent.append(f)

        d.push_frame = cap
        out = []
        for text in ("My name is Mokshita.", "Where is the pharmacy?"):
            seat.spoken.append(text)
            await d.process_frame(UserStartedSpeakingFrame(), None)
            await d.process_frame(UserStoppedSpeakingFrame(), None)
            await asyncio.sleep(1.0)  # a pause, no Stop tap
            out.append([f.context.messages[-1]["content"] for f in sent if hasattr(f, "context")][-1:])
        return out

    first, second = asyncio.run(run())
    assert first == [["My name is Mokshita."]] or "My name is Mokshita." in str(first)
    assert "Where is the pharmacy?" in str(second)


def test_one_device_manual_the_delay_counts_from_the_stop_tap_not_from_when_the_voice_stopped():
    import time as _t

    seat = c.Seat(lang="en", hears="hi")
    seat.manual = True
    hub = c.Hub()
    got = []

    async def on_latency(secs, parts=None):
        got.append((secs, parts))

    handoff = c.Handoff(seat, hub, on_latency=on_latency)  # the real clock

    async def push(frame, direction=None):
        pass

    handoff.push_frame = push

    async def run():
        await handoff.process_frame(UserStoppedSpeakingFrame(), None)  # the voice stopped
        seat.marks["words"] = _t.monotonic()  # the words had arrived long before
        await asyncio.sleep(0.5)  # the person thinks for a while
        seat.marks["tap"] = _t.monotonic()  # ... then taps Stop
        await asyncio.sleep(0.1)
        seat.marks["sent"] = _t.monotonic()
        await asyncio.sleep(0.1)
        seat.marks["translated"] = _t.monotonic()
        await asyncio.sleep(0.1)
        await handoff.process_frame(TTSStartedFrame(), None)
        await handoff.process_frame(sound(), None)

    asyncio.run(run())
    (secs, parts), = got
    assert 0.25 < secs < 0.5  # the 0.5 s of thinking is not in it
    assert 0.4 < parts["tap_gap"] < 0.75  # but it is reported, as the person's own time
    assert abs(parts["t"]["audio"] - secs) < 0.1


def test_two_devices_and_automatic_are_still_counted_from_the_end_of_the_speech():
    import time as _t

    seat = c.Seat(lang="en", hears="hi")
    seat.manual = False
    seat.marks["tap"] = _t.monotonic() + 5  # a stale mark must not move the start
    hub = c.Hub()
    got = []

    async def on_latency(secs, parts=None):
        got.append((secs, parts))

    handoff = c.Handoff(seat, hub, on_latency=on_latency)

    async def push(frame, direction=None):
        pass

    handoff.push_frame = push

    async def run():
        await handoff.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.3)
        seat.marks["sent"] = seat.marks["tap"] - 4.8
        seat.marks["translated"] = seat.marks["sent"]
        await handoff.process_frame(TTSStartedFrame(), None)
        await handoff.process_frame(sound(), None)

    asyncio.run(run())
    (secs, parts), = got
    assert secs >= 0.3 and (parts is None or "tap_gap" not in parts)


def test_a_copy_of_the_speech_in_speech_tags_before_the_translation_is_dropped():
    """Seen with English to Telugu: the model wrote the speech between <speech> tags in Telugu letters, then the translation."""
    pieces = ["<speech>", "సో హౌ ఆర్ యూ", " డూయింగ్ టుడే?", "</speech>", " ఈరోజు మీరు", " ఎలా ఉన్నారు?"]
    assert _clean(pieces)[0] == "ఈరోజు మీరు ఎలా ఉన్నారు?"
    assert _clean(["<speech>సో హౌ ఆర్ యూ?</speech> ఈరోజు మీరు ఎలా ఉన్నారు?"])[0] == "ఈరోజు మీరు ఎలా ఉన్నారు?"


def test_tags_split_into_tiny_pieces_and_tags_in_the_middle_or_the_end_never_reach_the_page_or_the_voice():
    assert _clean(["<", "speech", ">", "నమస్తే", "</", "speech", ">"])[0] == "నమస్తే"  # tags around the whole answer: keep what is inside
    assert _clean(["నమస్తే. ", "మీరు ఎలా", " ఉన్నారు?", "</", "spe", "ech>"])[0] == "నమస్తే. మీరు ఎలా ఉన్నారు?"
    assert _clean(["నమస్తే. <speech>", "ఎలా ఉన్నారు?"])[0] == "నమస్తే. ఎలా ఉన్నారు?"
    assert _clean(["<translation>", "Hello there.", "</translation>"])[0] == "Hello there."
    assert _clean(["<speech>नमस्ते</speech>"])[0] == "नमस्ते"  # nothing follows the tags: it was the translation


def test_a_label_before_the_translation_is_dropped_but_real_text_with_angle_brackets_or_labels_is_kept():
    assert _clean(["Translation: ", "नमस्ते"])[0] == "नमस्ते"
    assert _clean(["2 < 3 and 5 > 4"])[0] == "2 < 3 and 5 > 4"
    assert _clean(["I like the output of this machine."])[0] == "I like the output of this machine."
    assert _clean(["Output"])[0] == "Output"
    assert _clean(["a <b"])[0] == "a <b"  # a lone "<" that never becomes a tag is released at the end


def test_the_cleaner_starts_the_voice_without_waiting_for_the_whole_answer_when_nothing_is_wrapped():
    text, out = _clean(["Hello, ", "how are you?"])
    assert [f.text for f in out if isinstance(f, LLMTextFrame)] == ["Hello, ", "how are you?"]  # still streamed piece by piece


# --- update DL: the pause wait is counted from the voice detector's stop, not from the end of Pipecat's turn timer ----------

def _timed_dispatcher(after_stop=0.3, fallback=5.0):
    seat = c.Seat(lang="en", hears="hi")
    d = c.Dispatcher(seat, after_stop=after_stop, fallback=fallback, patience=0.0, settle=0.0)
    d.finished_wait = lambda: after_stop  # the wait this test cares about, without the other add-ons
    out = []

    async def capture(frame, direction=None):
        out.append(frame)

    d.push_frame = capture
    return seat, d, out


def test_the_pause_wait_is_counted_from_the_voice_detector_stop_not_from_the_later_turn_end():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame, VADUserStoppedSpeakingFrame

    seat, d, out = _timed_dispatcher(after_stop=0.3)
    sent_at = {}

    async def run():
        loop = asyncio.get_running_loop()
        await d.process_frame(UserStartedSpeakingFrame(), None)
        seat.spoken.append("I would like some water.")
        await d.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2, timestamp=0.0), None)
        t0 = loop.time()
        await asyncio.sleep(0.2)  # Pipecat's turn timer is still counting
        seat.on_words()
        await d.process_frame(UserStoppedSpeakingFrame(), None)  # the turn ends 0.2 s after the detector's stop
        while not _requests(out) and loop.time() - t0 < 1.0:
            await asyncio.sleep(0.01)
        sent_at["secs"] = loop.time() - t0

    asyncio.run(run())
    assert _requests(out) == ["I would like some water."]
    # sent about 0.3 s after the detector's stop (0.2 s of it already passed), not 0.2 + 0.3 = 0.5 s
    assert sent_at["secs"] < 0.42


def test_without_a_voice_detector_stop_the_turn_end_is_still_the_clock():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    seat, d, out = _timed_dispatcher(after_stop=0.2)

    async def run():
        await d.process_frame(UserStartedSpeakingFrame(), None)
        seat.spoken.append("Good morning.")
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.4)

    asyncio.run(run())
    assert _requests(out) == ["Good morning."]


def test_speaking_again_clears_the_old_voice_detector_stop():
    from pipecat.frames.frames import UserStartedSpeakingFrame, VADUserStoppedSpeakingFrame

    seat, d, out = _timed_dispatcher()

    async def run():
        await d.process_frame(UserStartedSpeakingFrame(), None)
        await d.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2, timestamp=0.0), None)
        assert d._vad_stop_loop is not None
        await d.process_frame(UserStartedSpeakingFrame(), None)
        assert d._vad_stop_loop is None  # a stop from the earlier part must never shorten the wait after the next one

    asyncio.run(run())


def test_one_device_tap_mode_ignores_the_voice_detector_clock():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame, VADUserStoppedSpeakingFrame

    seat = c.Seat(lang="en", hears="hi")
    seat.manual = True
    d = c.Dispatcher(seat, after_stop=0.05, fallback=0.05, patience=0.0, settle=0.0)
    out = []

    async def capture(frame, direction=None):
        out.append(frame)

    d.push_frame = capture

    async def run():
        await d.process_frame(UserStartedSpeakingFrame(), None)
        seat.spoken.append("Please wait.")
        await d.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2, timestamp=0.0), None)
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.3)

    asyncio.run(run())
    assert _requests(out) == []  # tap mode only sends on the tap (or the long safety wait)


def test_a_carry_on_after_an_unfinished_sentence_is_counted_as_a_likely_cut_and_reported():
    from pipecat.frames.frames import UserStartedSpeakingFrame

    seat, d, out = _timed_dispatcher()
    sent = []

    class FakeHub:
        def floor(self, seat_):
            return None

        async def publish(self, seat_, message):
            sent.append(message)

    d.hub = FakeHub()

    async def run():
        d._flushed_at = asyncio.get_running_loop().time()
        d._flushed_unfinished = True
        d._flushed_open = True
        await d.process_frame(UserStartedSpeakingFrame(), None)

    asyncio.run(run())
    assert d.cuts == {"likely": 1, "maybe": 0}
    assert sent and sent[0]["type"] == "cut" and sent[0]["kind"] == "likely" and sent[0]["likely"] == 1


def test_a_quick_next_sentence_after_a_finished_one_is_only_a_maybe_and_tap_mode_counts_nothing():
    from pipecat.frames.frames import UserStartedSpeakingFrame

    seat, d, out = _timed_dispatcher()

    async def run():
        d._flushed_at = asyncio.get_running_loop().time()
        d._flushed_unfinished = False
        d._flushed_open = True
        await d.process_frame(UserStartedSpeakingFrame(), None)

    asyncio.run(run())
    assert d.cuts == {"likely": 0, "maybe": 1}

    seat2, d2, out2 = _timed_dispatcher()
    seat2.manual = True

    async def run2():
        d2._flushed_at = asyncio.get_running_loop().time()
        d2._flushed_unfinished = True
        d2._flushed_open = True
        await d2.process_frame(UserStartedSpeakingFrame(), None)

    asyncio.run(run2())
    assert d2.cuts == {"likely": 0, "maybe": 0}


# --- update DQ: the complete audit of the Standard engine ------------------------------------------------------------
def test_an_error_while_sending_a_sentence_is_reported_and_releases_the_floor_instead_of_dying_silently():
    from pipecat.frames.frames import UserStoppedSpeakingFrame

    seat, d, out = _dispatcher()
    told = []

    async def notify(message):
        told.append(message)

    seat.notify = notify
    seat.sealed = True
    calls = {"n": 0}

    async def broken(frame, direction=None):
        if type(frame).__name__ == "LLMContextFrame":
            calls["n"] += 1
            raise RuntimeError("something further down the line broke")

    d.push_frame = broken

    async def run():
        seat.spoken.append("Where is the station.")
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.3)

    asyncio.run(run())
    assert calls["n"] >= 1
    assert seat.sealed is False and not seat.stage
    assert any(m.get("type") == "dropped" and m.get("reason") == "no_translation" and "station" in m.get("text", "") for m in told)


def test_a_translation_that_ends_with_no_words_tells_the_person_after_a_moment(monkeypatch):
    from pipecat.frames.frames import LLMFullResponseEndFrame, LLMFullResponseStartFrame

    monkeypatch.setattr(c, "EMPTY_ANSWER_WAIT", 0.1)
    seat = c.Seat(lang="en", hears="hi")
    hub = c.Hub()
    told = []

    async def notify(message):
        told.append(message)

    seat.notify = notify
    seat.last_source, seat.last_translation, seat.last_sent_at = "Where is the station", "", 123.0
    c.set_stage(seat, "translating", hub.clock())
    n = c.Narrator(seat, hub, "translation")

    async def push(*a, **k):
        return None

    n.push_frame = push

    async def run():
        await n.process_frame(LLMFullResponseStartFrame(), None)
        await n.process_frame(LLMFullResponseEndFrame(), None)
        await asyncio.sleep(0.4)

    asyncio.run(run())
    assert [m for m in told if m.get("reason") == "no_translation"][0]["text"] == "Where is the station"
    assert not seat.stage


def test_an_empty_answer_that_is_followed_by_a_real_one_gives_no_notice(monkeypatch):
    from pipecat.frames.frames import LLMFullResponseEndFrame, LLMFullResponseStartFrame, LLMTextFrame

    monkeypatch.setattr(c, "EMPTY_ANSWER_WAIT", 0.3)
    seat = c.Seat(lang="en", hears="hi")
    hub = c.Hub()
    told = []

    async def notify(message):
        told.append(message)

    seat.notify = notify
    seat.last_source, seat.last_translation, seat.last_sent_at = "Where is the station", "", 123.0
    n = c.Narrator(seat, hub, "translation")

    async def push(*a, **k):
        return None

    n.push_frame = push

    async def run():
        await n.process_frame(LLMFullResponseStartFrame(), None)
        await n.process_frame(LLMFullResponseEndFrame(), None)  # the first try failed
        await asyncio.sleep(0.1)
        await n.process_frame(LLMFullResponseStartFrame(), None)
        await n.process_frame(LLMTextFrame(text="स्टेशन कहाँ है"), None)  # the repeat on the backup answers
        await n.process_frame(LLMFullResponseEndFrame(), None)
        await asyncio.sleep(0.5)

    asyncio.run(run())
    assert not [m for m in told if m.get("reason") == "no_translation"]


def test_flags_left_open_by_a_voice_or_translator_that_died_are_cleared_after_their_safety_time():
    seat = c.Seat(lang="en", hears="hi")
    seat.alternate = True
    seat.tts_open, seat.llm_open, seat.hold_until = True, True, 100.0
    c.set_stage(seat, "speaking", 100.0)
    assert not c.clear_stuck_flags(seat, 104.0)  # still inside the safety time (a long translation is playing)
    assert not c.clear_stuck_flags(seat, 105.5 - 1.0)
    assert c.clear_stuck_flags(seat, 106.0)
    assert not seat.tts_open and not seat.llm_open and not seat.stage
    assert not seat.pass_pending  # the turn is not passed: the sentence never played
    assert not c.clear_stuck_flags(seat, 200.0)  # nothing left to clear


# --- update DR: interruption handling -----------------------------------------------------------------------------------
def test_resend_translates_the_words_again_after_a_reconnect_and_refuses_when_there_is_nothing_to_send():
    seat, d, out = _dispatcher()

    async def run():
        sent = await d.resend("Where is the station")
        nothing = await d.resend("   ")
        seat.spoken.append("something new being said")
        busy = await d.resend("Where is the station")
        return sent, nothing, busy

    sent, nothing, busy = asyncio.run(run())
    assert sent is True and nothing is False and busy is False  # the person already talks again: they are asked to repeat instead
    assert _requests(out) == ["Where is the station"]
    assert seat.stage == "translating"


def test_resend_in_a_room_seals_the_sentence_like_any_other():
    hub = c.Hub()
    seat = c.Seat(lang="en", hears="hi")
    seat.client_id = "A"
    hub.join("ROOM1", seat)
    d = c.Dispatcher(seat, hub=hub, settle=0.0)
    out = []

    async def capture(frame, direction=None):
        out.append(frame)

    d.push_frame = capture

    async def run():
        return await d.resend("Good evening")

    assert asyncio.run(run()) is True
    assert seat.sealed is True and _requests(out) == ["Good evening"]


def test_a_service_problem_is_reported_once_in_a_while_with_the_stage():
    import bot

    told = []

    async def tell(stage, backup):
        told.append((stage, backup))

    latest = bot.LatestOnly(c.Seat(lang="en", hears="hi"))
    latest.on_problem = tell

    class Svc:
        pass

    class TTSService:
        pass

    async def run():
        from pipecat.frames.frames import ErrorFrame

        a = ErrorFrame(error="boom")
        a.processor = Svc()
        await latest._report_problem(a, False)
        await latest._report_problem(a, False)  # within 15 s: not again
        latest._problem_at = -1e9
        b = ErrorFrame(error="voice failed")
        b.processor = TTSService()
        await latest._report_problem(b, True)

    asyncio.run(run())
    assert told == [("translation", False), ("voice", True)]


def test_the_whole_thought_is_remembered_when_it_was_said_in_pieces_and_resend_translates_it_as_one(monkeypatch):
    monkeypatch.setattr(c, "CONTINUE_CONTEXT", True)  # only with CONTINUE_CONTEXT=1; by default each piece is its own sentence

    async def run():
        seat = c.Seat(lang="en", hears="hi", auto=True)
        d = c.Dispatcher(seat, settle=0.0)
        sent = []

        async def cap(f, direction=None):
            sent.append(f)

        d.push_frame = cap
        await d.flush_with("Hi. My name is")
        first = seat.last_thought
        seat.last_translation = "हाय। मेरा नाम है"
        await d.flush_with("Mokshita.")
        whole = seat.last_thought
        await d.flush_with("It is nice to meet you.")  # a new sentence: a new thought
        fresh = seat.last_thought
        return first, whole, fresh

    first, whole, fresh = asyncio.run(run())
    assert first == "Hi. My name is" and whole == "Hi. My name is Mokshita." and fresh == "It is nice to meet you."


def test_the_not_heard_notice_needs_steady_sound_and_is_not_repeated_quickly():
    assert c.MISSED_MIN_SECS >= 0.5 and c.MISSED_EVERY_SECS >= 10


def test_a_switched_off_microphone_is_not_a_weak_connection():
    import asyncio
    hub = c.Hub()
    seat = c.Seat(lang="en")
    seat.last_audio = 100.0
    seat.mic_off = True
    asyncio.run(hub.check_link(seat, 100.0 + c.LINK_BAD_SECS + 30))
    assert seat.link != "bad"
    seat.mic_off = False
    asyncio.run(hub.check_link(seat, 100.0 + c.LINK_BAD_SECS + 30 + c.LINK_BAD_SECS + 1))
    assert seat.link == "bad"  # a microphone that is on and silent for that long is a real problem


def test_by_default_a_new_piece_is_a_new_sentence_never_added_to_one_already_sent():
    async def run():
        seat = c.Seat(lang="en", hears="hi", auto=True)
        d = c.Dispatcher(seat, settle=0.0)
        sent = []

        async def cap(f, direction=None):
            sent.append(f)

        d.push_frame = cap
        await d.flush_with("Hi. My name is")
        seat.last_translation = "x"
        await d.flush_with("Mokshita.")
        return sent

    first, second = asyncio.run(run())
    assert c.CONTINUE_CONTEXT is False
    assert [m["role"] for m in second.context.messages] == ["user"]
    assert second.context.messages[0]["content"] == "Mokshita."


def test_the_speed_setting_scales_every_wait_of_the_dispatcher():
    seat = c.Seat(lang="en", hears="hi", auto=True)
    d = c.Dispatcher(seat, after_stop=0.2, fallback=0.9, patience=1.5, settle=0.8)
    d.scale = 1.0
    normal = d.finished_wait()
    d.scale = 0.7
    fast = d.finished_wait()
    assert fast < normal
    assert abs(fast - (0.2 * 0.7 + 0.8 * 0.7)) < 1e-9 and abs(normal - 1.0) < 1e-9
    assert d.mid_sentence_wait() == 1.5 * 0.7


def test_translation_bubble_keeps_the_language_it_was_asked_for_even_if_next_sentence_is_gated():
    """One device, no merging: sentence 2 passes the Gate (turn_target changes) before sentence 1's answer has ended.
    Sentence 1's bubble must still say the language sentence 1 was translated into."""
    hub = c.Hub()
    seat = c.Seat(lang="en", hears="hi")
    got = []
    seat.notify = lambda m: _append(got, m)

    async def run():
        said = c.Narrator(seat, hub, "translation")
        said.push_frame = lambda *args, **kw: _noop()
        seat.targets[:] = ["hi", "te"]  # what LatestOnly queued for two sentences
        seat.turn_target = "te"  # the Gate has already moved on to sentence 2
        await said.process_frame(LLMTextFrame("नमस्ते"), None)
        await said.process_frame(LLMFullResponseEndFrame(), None)
        await said.process_frame(LLMTextFrame("నమస్తే"), None)
        await said.process_frame(LLMFullResponseEndFrame(), None)

    asyncio.run(run())
    labels = [m["lang"] for m in got if m.get("type") == "translation"]
    assert labels == ["hi", "te"]


def test_script_mismatch_is_only_flagged_for_a_clear_wrong_script():
    assert c.script_mismatch("This is plainly English words only", "hi") is True
    assert c.script_mismatch("यह एक हिंदी वाक्य है जो ठीक है", "hi") is False
    assert c.script_mismatch("यह एक हिंदी वाक्य है जो ठीक है", "en") is True
    assert c.script_mismatch("హలో ఇది తెలుగు వాక్యం", "te") is False
    assert c.script_mismatch("ok", "hi") is False  # too short to judge
    assert c.script_mismatch("anything at all here", None) is False


def test_a_wrong_script_translation_is_counted_and_flagged_but_still_shown():
    hub = c.Hub()
    seat = c.Seat(lang="en", hears="hi")
    got = []
    seat.notify = lambda m: _append(got, m)

    async def run():
        said = c.Narrator(seat, hub, "translation")
        said.push_frame = lambda *args, **kw: _noop()
        seat.targets[:] = ["hi"]
        await said.process_frame(LLMTextFrame("this stayed in English text"), None)
        await said.process_frame(LLMFullResponseEndFrame(), None)

    asyncio.run(run())
    msg = [m for m in got if m.get("type") == "translation"][0]
    assert msg["text"] == "this stayed in English text" and msg["script_mismatch"] is True and seat.mismatches == 1


def test_original_bubble_is_labelled_with_the_language_it_is_written_in():
    hub = c.Hub()
    seat = c.Seat(lang="hi", hears="en")  # the Hindi card is chosen, but English words came out
    got = []
    seat.notify = lambda m: _append(got, m)

    async def run():
        heard = c.Narrator(seat, hub, "original")
        heard.push_frame = lambda *args, **kw: _noop()
        await heard.process_frame(TranscriptionFrame(text="please say this in English", user_id="u", timestamp="t"), None)
        await heard.process_frame(TranscriptionFrame(text="यह हिंदी में बोला गया वाक्य है", user_id="u", timestamp="t"), None)

    asyncio.run(run())
    originals = [m for m in got if m.get("type") == "original"]
    assert originals[0]["lang"] == "en" and originals[0]["script_mismatch"] is True
    assert originals[1]["lang"] == "hi" and "script_mismatch" not in originals[1]
    assert seat.mismatches == 1


def test_the_slow_settings_keep_a_minimum_wait_and_the_fast_ones_do_not():
    d = c.Dispatcher(c.Seat(lang="en", hears="hi"), after_stop=0.1, extra=0.05)
    d.scale = 2.5  # turn timer 0.5 s
    assert d.finished_wait() < 1.0
    d.scale = 5.0  # turn timer 1 s
    assert d.finished_wait() >= d.SLOW_MIN_FINISHED


def test_one_pause_a_finished_looking_sentence_adds_no_wait_of_its_own_in_any_language_even_after_cuts():
    """Update FY: a real call showed "Hi." waiting 0.5 s in the Dispatcher because of what was 'learned' from an earlier cut sentence."""
    for lang in ("en", "hi", "te"):
        d = c.Dispatcher(c.Seat(lang=lang, hears="en" if lang != "en" else "hi"), after_stop=0.1, extra=0.05, one_pause=True)
        d.learned = 2.0  # a speaker who carried on after pauses before
        for scale in (0.5, 1.0, 2.5):
            d.scale = scale
            assert d.finished_wait() == 0.0
    d.scale = 5.0
    assert d.finished_wait() == 0.0  # update JK: the slow settings add nothing either: the pause the person chose is the whole wait
    d.scale = 1.0
    assert d.mid_sentence_wait() > 0  # an unfinished sentence still waits


@pytest.fixture
def no_keep(monkeypatch):
    """The behaviour before update GA (KEEP_SPEECH=0): what is said while the voice plays is not kept and the person is told."""
    monkeypatch.setattr(c, "KEEP_SPEECH", False)



def _amp(level, secs=0.02):
    from pipecat.frames.frames import InputAudioRawFrame
    import struct

    return InputAudioRawFrame(audio=struct.pack("<h", level) * int(16000 * secs), sample_rate=16000, num_channels=1)


def _run_gate(levels, headphones=False, step=0.02, gate_on=True):
    c.ECHO_GATE = gate_on
    seat = c.Seat(lang="en")
    seat.engine, seat.headphones = "standard", headphones
    now = [100.0]
    seen = []

    async def run():
        gate = c.HalfDuplex(seat, clock=lambda: now[0])

        async def keep(frame, direction=None):
            seen.append(frame)

        gate.push_frame = keep
        seat.playing_until = 100.0 + len(levels) * step + 5
        for level in levels:
            await gate.process_frame(_amp(level), None)
            now[0] += step

    asyncio.run(run())
    return [set(f.audio) != {0} for f in seen]


def test_parallel_listen_speakers_echo_alone_never_passes_and_loud_speech_does():
    echo = [600] * 60  # 1.2 s of steady echo (calibration, then follow)
    person = [9000] * 25  # clearly louder than the echo: the person
    passed = _run_gate(echo + person + [600] * 10)
    assert not any(passed[:60]), "echo alone must be silenced"
    assert all(passed[60:85]), "speech clearly above the echo must go through whole"
    assert passed[85:95] == [True] * 10  # held open for the gaps between words (1 s hang)


def test_parallel_listen_speakers_louder_echo_words_do_not_open_the_gate_after_measuring():
    echo = [600] * 30 + [680] * 30 + [640] * 20  # the voice gets a little louder for a moment
    assert not any(_run_gate(echo))


def test_parallel_listen_headphones_pass_everything_untouched():
    assert all(_run_gate([600] * 40 + [9000] * 5, headphones=True))


def test_parallel_listen_normal_speech_over_a_moderate_echo_goes_through():
    # update HZ: speech only 1.4x the echo used to be thrown away (needed 1.8x); a person talking over the translation must be heard
    passed = _run_gate([1000] * 40 + [1400] * 20)
    assert all(passed[40:60])


def test_parallel_listen_second_voice_has_no_blind_start():
    # update IF: after the first translated voice the echo level is known, so a person who talks right when the next voice begins is heard from the start
    echo = [900] * 50  # first voice: measured (silenced)
    gap = [0] * 40  # the voice ended, a pause
    start = [900] * 3 + [2500] * 20  # next voice begins; the person talks over it from its very first moments
    passed = _run_gate(echo + gap + start)
    assert all(passed[-20:]), "speech over the first moments of a later voice must go through"


def test_parallel_listen_default_nothing_the_microphone_hears_is_thrown_away_while_a_translation_plays():
    # update IH: a soft voice during a translation was silenced by the echo gate ("nothing happened"); by default everything now goes on
    try:
        passed = _run_gate([900] * 40 + [1000] * 30, gate_on=False)
        assert all(passed)
    finally:
        c.ECHO_GATE = False


def test_one_device_a_new_sentence_waits_for_the_playing_translation():
    # update IH: it is put in line behind the translation that is playing, never run at the same time
    seat = c.Seat(lang="en")
    seat.voice_open = True

    async def run():
        d = c.Dispatcher.__new__(c.Dispatcher)
        d.seat, d.hub = seat, None
        t0 = asyncio.get_running_loop().time()

        async def end_voice():
            await asyncio.sleep(0.35)
            seat.voice_open = False

        asyncio.get_running_loop().create_task(end_voice())
        await d._wait_for_playback(limit=5)
        return asyncio.get_running_loop().time() - t0

    waited = asyncio.run(run())
    assert 0.3 <= waited < 1.5


def _wait_with_voice_ending_in(secs, early):
    seat = c.Seat(lang="en")
    loop_now = time.monotonic
    seat.playing_until = loop_now() + secs
    seat.own_lead = 0.5
    old = c.EARLY_RELEASE
    c.EARLY_RELEASE = early

    async def run():
        d = c.Dispatcher.__new__(c.Dispatcher)
        d.seat, d.hub = seat, None
        d._now = loop_now
        t0 = asyncio.get_running_loop().time()
        await d._wait_for_playback(limit=5)
        return asyncio.get_running_loop().time() - t0

    try:
        return asyncio.run(run())
    finally:
        c.EARLY_RELEASE = old


def test_update_kt_next_sentence_is_sent_one_own_delay_before_the_voice_ends():
    # update KT: without it the new voice starts one full translation delay AFTER the old one ended (the gap that made sentences 2 s late)
    early = _wait_with_voice_ending_in(1.0, True)
    late = _wait_with_voice_ending_in(1.0, False)
    assert 0.35 <= early <= 0.75, early
    assert late >= 0.9, late


def test_update_kt_learns_the_sentences_own_delay_from_what_was_measured():
    seat = c.Seat(lang="en")
    assert 0.25 <= seat.own_lead <= 1.0


def test_text_invented_out_of_silence_is_ignored_but_real_short_words_are_kept():
    assert c.invented_text("Thanks for watching!") and c.invented_text("Subtitles by the Amara.org community") and c.invented_text("a")
    assert not c.invented_text("Thank you.") and not c.invented_text("Okay") and not c.invented_text("నమస్తే")


def test_speech_ledger_logs_a_voice_stretch_that_got_no_words_and_stays_quiet_when_words_came():
    """Update JC: evidence for "it did not catch something": one log line per voice stretch with no words back, none when words came."""
    from loguru import logger

    lines = []
    sink = logger.add(lambda m: lines.append(str(m)), level="WARNING")

    async def run(with_words):
        seat, d, out = _dispatcher()
        d.LEDGER_WAIT, d.LEDGER_MIN = 0.1, 0.0
        await d.process_frame(UserStartedSpeakingFrame(), None)
        await asyncio.sleep(0.02)
        if with_words:
            seat.spoken.append("Hello there.")
            d._on_words()
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.3)

    try:
        asyncio.run(run(False))
        asyncio.run(run(True))
    finally:
        logger.remove(sink)
    ledger = [x for x in lines if "SPEECH LEDGER" in x]
    assert len(ledger) == 1 and "NO words came back" in ledger[0] and "1 of 1 voice stretches" in ledger[0]


def test_a_result_made_only_of_a_given_name_is_not_speech():
    """Update JE: keyterm biasing makes recognisers write the listed name out of noise. Name alone: dropped. Name inside a sentence: kept."""
    assert c.terms_only("Mokshitha.", ["Mokshitha"])
    assert c.terms_only("Mokshita", ["Mokshitha"])
    assert not c.terms_only("Hello Mokshitha, how are you", ["Mokshitha"])
    assert not c.terms_only("Yes", ["Mokshitha"])
    assert not c.terms_only("Mokshitha", [])


def test_low_confidence_result_is_not_translated_and_the_person_is_asked_again():
    """Update JE: a far voice, a TV or a second speaker gives a guess; Deepgram's own confidence below the limit means "say it again", not a translation."""
    from pipecat.frames.frames import TranscriptionFrame

    def frame(conf, text="सात ग्रुप बहुत महत्वपूर्ण हैं"):
        return TranscriptionFrame(text, "u", "t", None, result={"channel": {"alternatives": [{"confidence": conf}]}})

    assert c.stt_confidence(frame(0.31)) == 0.31
    assert c.stt_confidence(TranscriptionFrame("hi", "u", "t", None)) is None

    async def run(conf):
        seat = c.Seat(lang="hi")
        sent, passed = [], []

        async def notify(m):
            sent.append(m)

        seat.notify = notify
        n = c.Narrator(seat, c.Hub(), "original")

        async def keep(f, direction=None):
            passed.append(f)

        n.push_frame = keep
        await n.process_frame(frame(conf), None)
        return sent, passed

    sent, passed = asyncio.run(run(0.31))
    assert sent == [{"type": "unclear"}] and not [f for f in passed if isinstance(f, TranscriptionFrame)]
    sent, passed = asyncio.run(run(0.93))
    assert not [m for m in sent if m.get("type") == "unclear"] and [f for f in passed if isinstance(f, TranscriptionFrame)]


def test_a_single_word_with_middling_confidence_is_still_translated():
    from pipecat.frames.frames import TranscriptionFrame

    async def run(text, conf):
        seat = c.Seat(lang="en")
        passed = []
        n = c.Narrator(seat, c.Hub(), "original")

        async def keep(f, direction=None):
            passed.append(f)

        n.push_frame = keep
        await n.process_frame(TranscriptionFrame(text, "u", "t", None, result={"channel": {"alternatives": [{"confidence": conf}]}}), None)
        return [f for f in passed if isinstance(f, TranscriptionFrame)]

    assert asyncio.run(run("Yes", 0.45))  # one word, 0.45: kept
    assert not asyncio.run(run("yes I want to go to the station", 0.45))  # a sentence at 0.45: asked again


def test_one_pause_a_sentence_that_plainly_stops_mid_thought_is_recognised_but_a_whole_one_is_not():
    """Only these sentences get the small extra wait; every other sentence keeps exactly the pause the person chose."""
    d = c.Dispatcher(c.Seat(lang="en", hears="hi"), one_pause=True)
    for open_text in ("Can you tell me?", "Please let me know", "I went to the market and", "क्या आप बता सकते हैं?"):
        assert d._ends_open_text(open_text), open_text
    for whole in ("Can you tell me the time?", "Where is the station?", "Hello, how are you?", "मैं ठीक हूँ।"):
        assert not d._ends_open_text(whole), whole


def test_one_pause_an_open_sentence_waits_a_little_more_and_a_whole_one_does_not():
    async def run(words):
        seat = c.Seat(lang="en", hears="hi")
        d = c.Dispatcher(seat, one_pause=True)
        d.OPEN_EXTRA_SECS = 0.3
        seat.spoken = words.split()
        sent = []

        async def fake_flush():
            sent.append(asyncio.get_running_loop().time())

        d.flush = fake_flush
        t0 = asyncio.get_running_loop().time()
        await d._flush_after(0.0)
        return sent[0] - t0

    assert asyncio.run(run("Can you tell me")) >= 0.3
    assert asyncio.run(run("Where is the station")) < 0.1


# ---- update KA: a model that translates the earlier sentences again in front of the new one -------------------------------------------------------

def _clean_with(seat, text, size=6):
    from pipecat.frames.frames import LLMFullResponseStartFrame

    async def run():
        proc = c.CleanTranslation(seat)
        out = []

        async def keep(frame, direction=None):
            out.append(frame)

        proc.push_frame = keep
        await proc.process_frame(LLMFullResponseStartFrame(), None)
        for i in range(0, len(text), size):
            await proc.process_frame(LLMTextFrame(text[i:i + size]), None)
        await proc.process_frame(LLMFullResponseEndFrame(), None)
        return "".join(f.text for f in out if isinstance(f, LLMTextFrame))

    return asyncio.run(run())


_PAST = [("నా పేరు మోక్షిత ప్రియ", "Hello, my name is Mokshita Priya."), ("యు ఆర్ డూయింగ్ రియల్లీ గ్రేట్", "You are doing really great.")]


def test_earlier_translations_the_model_repeats_in_front_of_the_new_one_are_dropped_before_the_voice():
    seat = types.SimpleNamespace(past=list(_PAST), last_source="ఇక్కడ మళ్ళీ మిస్టేక్ తీసుకోండి.")
    said = "Hello, my name is Mokshita Priya. You are doing really great. Take this mistake again here."
    assert _clean_with(seat, said) == "Take this mistake again here."
    assert _clean_with(seat, said, size=1) == "Take this mistake again here."  # word by word or letter by letter: the same


def test_a_new_sentence_is_not_held_back_when_it_does_not_start_like_an_earlier_one():
    seat = types.SimpleNamespace(past=list(_PAST), last_source="ఇక్కడ మళ్ళీ")
    assert _clean_with(seat, "Take this mistake again here.") == "Take this mistake again here."


def test_a_real_repeat_is_kept_when_the_person_said_the_earlier_sentence_again():
    seat = types.SimpleNamespace(past=list(_PAST), last_source="యు ఆర్ డూయింగ్ రియల్లీ గ్రేట్ and then more")
    said = "You are doing really great. And then more."
    assert _clean_with(seat, said) == said  # its own sentence is inside what was said now: nothing is dropped


def test_an_answer_that_is_only_a_repeat_is_left_as_it_is():
    seat = types.SimpleNamespace(past=list(_PAST), last_source="something else entirely")
    assert _clean_with(seat, "You are doing really great.") == "You are doing really great."


@pytest.mark.parametrize("first,second,new_source", [
    ("\u3053\u3093\u306b\u3061\u306f\u3001\u79c1\u306e\u540d\u524d\u306f\u30e2\u30af\u30b7\u30bf\u3067\u3059\u3002", "\u3068\u3066\u3082\u826f\u3044\u3067\u3059\u3002", "Take this again."),  # Japanese: no spaces between words
    ("\u4f60\u597d\uff0c\u6211\u7684\u540d\u5b57\u662f\u83ab\u5e0c\u5854\u3002", "\u4f60\u505a\u5f97\u5f88\u597d\u3002", "Take this again."),  # Chinese
    ("\u0645\u0631\u062d\u0628\u0627\u060c \u0627\u0633\u0645\u064a \u0645\u0648\u0643\u0634\u064a\u062a\u0627.", "\u0623\u0646\u062a \u062a\u0642\u0648\u0645 \u0628\u0639\u0645\u0644 \u0631\u0627\u0626\u0639.", "Take this again."),  # Arabic
    ("\u041f\u0440\u0438\u0432\u0435\u0442, \u043c\u0435\u043d\u044f \u0437\u043e\u0432\u0443\u0442 \u041c\u043e\u043a\u0448\u0438\u0442\u0430.", "\u0422\u044b \u0431\u043e\u043b\u044c\u0448\u043e\u0439 \u043c\u043e\u043b\u043e\u0434\u0435\u0446.", "Take this again."),  # Russian
    ("\u0928\u092e\u0938\u094d\u0924\u0947, \u092e\u0947\u0930\u093e \u0928\u093e\u092e \u092e\u094b\u0915\u094d\u0937\u093f\u0924\u093e \u0939\u0948\u0964", "\u0906\u092a \u092c\u0939\u0941\u0924 \u0905\u091a\u094d\u091b\u093e \u0915\u0930 \u0930\u0939\u0947 \u0939\u0948\u0902\u0964", "Take this again."),  # Hindi
    ("Hola, me llamo Mokshita.", "Lo est\u00e1s haciendo muy bien.", "Take this again."),  # Spanish
])
def test_repeated_earlier_translations_are_dropped_in_every_kind_of_script(first, second, new_source):
    seat = types.SimpleNamespace(past=[("my name is Mokshita", first), ("you are doing great", second)], last_source=new_source)
    said = first + " " + second + " Take this again here."
    for size in (1, 4, 9):
        assert _clean_with(seat, said, size=size).strip() == "Take this again here.", (first[:6], size)


# ---- update KH: merged earlier sentences, found in a real Telugu call (the log the owner pasted on 1 Jan 2027) -----------------------------------

_DAUGHTER = [("\u0c2e\u0c3e \u0c2a\u0c3e\u0c2a \u0c1a\u0c3e\u0c32\u0c3e \u0c2c\u0c3e\u0c17\u0c3e \u0c1a\u0c47\u0c38\u0c3f\u0c02\u0c26\u0c28\u0c3f \u0c28\u0c3e \u0c05\u0c2d\u0c3f\u0c2a\u0c4d\u0c30\u0c3e\u0c2f\u0c02", "In my opinion, my daughter did very well."),
             ("\u0c07\u0c26\u0c3f \u0c28\u0c3e \u0c2a\u0c3e\u0c2a \u0c05\u0c02\u0c1f\u0c47 \u0c2a\u0c3e\u0c2a \u0c15\u0c3e\u0c26\u0c41 \u0c2e\u0c3e \u0c2a\u0c3e\u0c2a \u0c32\u0c3e\u0c02\u0c1f\u0c3f\u0c26\u0c3f", "This is my daughter, I mean, not my daughter, like my daughter.")]
_NEW_SRC = "\u0c2e\u0c3e \u0c05\u0c15\u0c4d\u0c15 \u0c35\u0c3e\u0c33\u0c4d\u0c33 \u0c2a\u0c3e\u0c2a \u0c28\u0c3e \u0c2a\u0c3e\u0c2a \u0c32\u0c3e\u0c02\u0c1f\u0c3f\u0c26\u0c47"


def _seat_with(past, source):
    return types.SimpleNamespace(past=list(past), last_source=source)


def test_reworded_earlier_sentences_in_front_of_the_new_one_are_dropped_from_the_log_the_owner_pasted():
    merged = ("I feel like my daughter did very well. This is my daughter\u2014well, not my daughter, but like my daughter. "
              "My older sister's daughter is just like my daughter.")
    out = _clean_with(_seat_with(_DAUGHTER, _NEW_SRC), merged)
    assert out.strip() == "My older sister's daughter is just like my daughter."


def test_a_new_sentence_that_only_sounds_a_little_like_an_earlier_one_is_kept_whole():
    out = _clean_with(_seat_with(_DAUGHTER, "\u0c2e\u0c3e \u0c2a\u0c3e\u0c2a \u0c38\u0c4d\u0c15\u0c42\u0c32\u0c4d\u0c32\u0c4b \u0c1a\u0c3e\u0c32\u0c3e \u0c2c\u0c3e\u0c17\u0c3e \u0c1a\u0c26\u0c41\u0c35\u0c41\u0c24\u0c41\u0c02\u0c26\u0c3f \u0c15\u0c42\u0c21\u0c3e \u0c2e\u0c4a\u0c26\u0c1f\u0c3f \u0c1a\u0c26\u0c41\u0c35\u0c41\u0c24\u0c41\u0c02\u0c26\u0c3f"), "My daughter did very well at school. She was first in class.")
    assert out == "My daughter did very well at school. She was first in class."


def test_a_single_sentence_answer_that_repeats_an_earlier_meaning_is_left_alone():
    assert _clean_with(_seat_with(_DAUGHTER, "\u0c2e\u0c3e \u0c2a\u0c3e\u0c2a \u0c2c\u0c3e\u0c17\u0c3e \u0c1a\u0c47\u0c38\u0c3f\u0c02\u0c26\u0c3f"), "My daughter did very well.") == "My daughter did very well."


def test_an_answer_of_only_reworded_earlier_sentences_is_left_as_it_is():
    said = "I think my daughter did very well. Honestly this is my daughter, well, not my daughter, just like my daughter."
    out = _clean_with(_seat_with(_DAUGHTER, "x"), said)
    assert out == said


def test_a_first_translation_with_no_earlier_sentences_streams_as_before():
    assert _clean_with(_seat_with([], "hola"), "Hello there. How are you today?") == "Hello there. How are you today?"


def test_reworded_repeats_are_dropped_in_other_languages_too():
    past = [("Mi hija lo hizo muy bien en la escuela", "Mi hija lo hizo muy bien en la escuela."), ("\u6211\u5973\u513f\u505a\u5f97\u5f88\u597d\u800c\u4e14\u5f88\u7528\u529f", "\u6211\u7684\u5973\u513f\u505a\u5f97\u5f88\u597d\u3002")]
    out = _clean_with(_seat_with(past[:1], "La estaci\u00f3n de tren esta cerca de aqui ahora"), "Mi hija lo hizo muy bien en la escuela. La estaci\u00f3n de tren est\u00e1 cerca de aqu\u00ed. Gracias por preguntar.")
    assert out.startswith("La estaci\u00f3n de tren")


def test_the_models_own_thoughts_after_the_translation_are_cut_whatever_the_chunk_size():
    said = "You're too energetic. <extra>The user wants me to translate the speech into English. The context is in Telugu but I should only translate the speech."
    for size in (1, 2, 3, 5, 7, 40):
        assert _clean_with(_seat_with([], "x"), said, size).strip() == "You're too energetic.", size
    assert _clean_with(_seat_with([], "x"), "Ten is <b>less</b> than 5 < 7 so fine.", 4) == "Ten is <b>less</b> than 5 < 7 so fine."
    assert _clean_with(_seat_with([], "x"), "<think>hmm</think>Good morning.", 5) == ""   # the answer started with its thoughts: nothing is spoken from them


def test_a_less_than_sign_at_the_very_end_is_not_lost():
    assert _clean_with(_seat_with([], "x"), "Five is less than <", 4) == "Five is less than <"


def test_telugu_and_hindi_sentences_are_measured_in_real_words_not_in_vowel_fragments():
    assert c._size("\u0c07\u0c26\u0c3f \u0c28\u0c3e \u0c2a\u0c3e\u0c2a \u0c05\u0c02\u0c1f\u0c47 \u0c2a\u0c3e\u0c2a \u0c15\u0c3e\u0c26\u0c41") == 6.0
    assert c._size("\u6211\u7684\u5973\u513f\u505a\u5f97\u5f88\u597d\u800c\u4e14\u5f88\u7528\u529f") > 3


def test_update_kt_voice_speaks_faster_only_after_standing_in_line_and_never_over_the_cap():
    assert c.catch_up_pace(0.0) == 1.0 and c.catch_up_pace(c.CATCH_UP_FROM - 0.01) == 1.0
    assert 1.0 < c.catch_up_pace(1.0) <= c.CATCH_UP_MAX
    assert c.catch_up_pace(30.0) == c.CATCH_UP_MAX <= 1.5
    up = c.catch_up_pace(1.0)
    assert 1.0 < c.catch_up_pace(0.0, up) < up  # it does not fall straight back to normal
    assert c.catch_up_pace(0.0, 1.0) == 1.0
    assert c.catch_up_pace(0.0, 1.0, 10) == 1.0 and 1.0 < c.catch_up_pace(0.0, 1.0, 36) <= 1.2  # a long sentence starts a little faster


def test_update_ku_tempo_shortens_audio_and_keeps_the_pitch():
    import numpy as np
    from tempo import Tempo

    sr = 24000
    t = np.arange(sr * 3) / sr
    x = (8000 * np.sin(2 * np.pi * 200 * t)).astype(np.int16).tobytes()
    for speed in (1.2, 1.4):
        tp, out = Tempo(speed, sr), b""
        for i in range(0, len(x), 4800):
            out += tp.push(x[i : i + 4800])
        out += tp.flush()
        assert abs(len(x) / len(out) - speed) < 0.05
        y = np.frombuffer(out, np.int16).astype(float)
        peak = np.fft.rfftfreq(len(y), 1 / sr)[np.abs(np.fft.rfft(y * np.hanning(len(y)))).argmax()]
        assert abs(peak - 200) < 10


def test_update_ku_handoff_speeds_up_a_sentence_that_stood_in_line_for_any_voice():
    from pipecat.frames.frames import TTSAudioRawFrame, TTSStartedFrame, TTSStoppedFrame

    seat = c.Seat(lang="hi")
    seat.marks["queued"], seat.src_words = 1.2, 10
    h = c.Handoff(seat, c.Hub())
    sent = []

    async def push(frame, direction=None):
        sent.append(frame)

    h.push_frame = push
    h.process_frame_base = None
    sr, audio = 24000, bytes(2 * 24000)  # one second of silence

    async def run():
        for f in (TTSStartedFrame(), *[TTSAudioRawFrame(audio[: 9600], sr, 1) for _ in range(5)], TTSStoppedFrame()):
            try:
                await h.process_frame(f, None)
            except Exception:
                pass

    asyncio.run(run())
    secs = sum(len(f.audio) for f in sent if isinstance(f, TTSAudioRawFrame)) / (2 * sr)
    assert seat.pace_level > 1.0 and secs < 0.92 * (5 * 9600 / (2 * sr))


def test_update_kz2_english_written_in_telugu_letters_is_corrected_on_the_page_in_the_background():
    hub = c.Hub()
    seat = c.Seat(lang="en", hears="te", auto=False)
    seat.multi = True
    sent = []

    async def notify(m):
        sent.append(m)

    async def fix(text):
        return "Please leave Mahesh alone."

    seat.notify, seat.fix_original = notify, fix

    async def run():
        heard = c.Narrator(seat, hub, "original")
        heard.push_frame = lambda *a, **k: _noop()
        await heard.process_frame(TranscriptionFrame(text="ప్లీజ్ లీవ్ మహేష్ అలోన్", user_id="u", timestamp="t", language=c.Language.TE), None)
        await asyncio.sleep(0.05)

    asyncio.run(run())
    kinds = [m["type"] for m in sent]
    assert kinds.index("original") < kinds.index("original_fix")  # the sentence is shown and sent first; the correction comes after
    fix_msg = next(m for m in sent if m["type"] == "original_fix")
    assert fix_msg["old"] == "ప్లీజ్ లీవ్ మహేష్ అలోన్" and fix_msg["text"] == "Please leave Mahesh alone." and fix_msg["lang"] == "en"
