"""Turn-taking with two devices: who may speak, and what happens to the person who may not."""
import array
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipecat.frames.frames import (  # noqa: E402
    InputAudioRawFrame,
    InterimTranscriptionFrame,
    LLMContextFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.processors.aggregators.llm_context import LLMContext  # noqa: E402

import conversation as c  # noqa: E402

LOUD = array.array("h", [9000, -9000] * 160).tobytes()  # 20 ms of loud sound
QUIET = array.array("h", [20, -20] * 160).tobytes()


def frame(loud=True):
    return InputAudioRawFrame(audio=LOUD if loud else QUIET, sample_rate=16000, num_channels=1)


class Clock:
    def __init__(self, t=100.0):
        self.t = t

    def __call__(self):
        return self.t

    def tick(self, secs=0.02):
        self.t += secs


def make_room(clock=None):
    clock = clock or Clock()
    hub = c.Hub(clock=clock)
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", a)
    hub.join("ROOM1", b)
    return clock, hub, a, b


def gate_for(seat, hub, clock):
    g = c.HalfDuplex(seat, clock=clock, hub=hub)
    out = []

    async def keep(f, direction=None):
        out.append(f)

    g.push_frame = keep
    g.out = out
    return g


def passed(gate):
    """How many of the frames that went through were real sound (not silence)."""
    return sum(1 for f in gate.out if set(f.audio) != {0})


async def speak(gate, clock, frames=10, loud=True):
    for _ in range(frames):
        await gate.process_frame(frame(loud), None)
        clock.tick()


# --- the pieces ------------------------------------------------------------------------------------------------
def test_floor_goes_to_the_first_and_expires():
    f = c.Floor()
    a, b = object(), object()
    assert f.claim(a, 10.0, 1.0)
    assert not f.claim(b, 10.5, 1.0) and f.allows(a, 10.5) and not f.allows(b, 10.5)
    assert f.claim(a, 10.5, 1.0)  # the holder keeps it
    assert f.allows(b, 11.6)  # expired: anyone may speak again


def test_floor_holder_can_say_when_it_is_done_and_can_let_go():
    f = c.Floor()
    a, b = object(), object()
    f.claim(a, 10.0, 6.0)
    f.settle(a, 12.0)  # the translation finishes playing sooner than expected
    assert f.allows(b, 12.1)
    f.claim(a, 20.0, 5.0)
    f.settle(b, 21.0)  # someone who does not hold it cannot change it
    assert not f.allows(b, 22.0)
    f.release(a)
    assert f.allows(b, 20.1)


def test_speech_detector_ignores_clicks_and_follows_noise():
    d = c.SpeechDetector()
    t = 0.0
    for _ in range(3):  # a click: too short
        t += 0.02
        assert not d.update(9000, t)
    t += 0.02
    d.update(100, t)
    for _ in range(5):
        t += 0.02
        speaking = d.update(9000, t)
    assert speaking  # five loud chunks in a row
    for _ in range(40):  # silence for 0.8 s: no longer speaking
        t += 0.02
        speaking = d.update(50, t)
    assert not speaking


def test_frame_peak():
    assert c.frame_peak(LOUD) == 9000 and c.frame_peak(QUIET) == 20 and c.frame_peak(b"") == 0


# --- the microphone gate ---------------------------------------------------------------------------------------
def test_the_first_to_speak_gets_the_floor_and_the_other_microphone_closes():
    async def run():
        clock, hub, a, b = make_room()
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        await speak(ga, clock, 10)  # A starts
        for _ in range(60):  # B talks over A for 1.2 s: heard by nobody
            await gb.process_frame(frame(), None)
            await ga.process_frame(frame(), None)
            clock.tick()
        return hub, clock, a, b, ga, gb

    hub, clock, a, b, ga, gb = asyncio.run(run())
    assert hub.floor_view(a, clock()) == "you" and hub.floor_view(b, clock()) == "them"
    assert passed(ga) == 70  # A is heard all the time
    assert passed(gb) == 0  # B is never heard
    assert len(gb.out) <= 6  # and sends almost nothing, only now and then a silent frame to stay connected


def test_two_people_starting_together_do_not_both_get_through():
    async def run():
        clock, hub, a, b = make_room()
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        for _ in range(30):  # both loud from the same moment
            await ga.process_frame(frame(), None)
            await gb.process_frame(frame(), None)
            clock.tick()
        return hub, clock, a, b, ga, gb

    hub, clock, a, b, ga, gb = asyncio.run(run())
    views = {hub.floor_view(a, clock()), hub.floor_view(b, clock())}
    assert views == {"you", "them"}  # exactly one of them has it
    assert passed(ga) == 30  # the winner is heard all the time
    assert passed(gb) < c.SpeechDetector.RUN  # the loser leaks only the few chunks before anyone could tell (under 0.1 s)


def test_the_loser_loses_what_was_recognised_so_far_and_late_words():
    async def run():
        clock, hub, a, b = make_room()
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        dispatch_b = c.Dispatcher(b, hub=hub)
        b.spoken.append("half a sentence")  # recognised just before B lost the floor
        await speak(ga, clock, 10)
        await gb.process_frame(frame(), None)  # B is closed from now on
        return hub, clock, b, ga, gb, dispatch_b

    hub, clock, b, ga, gb, dispatch_b = asyncio.run(run())
    assert b.spoken == []  # dropped
    assert not hub.may_speak(b, clock())  # and words that arrive late for it are ignored


def test_the_floor_lasts_until_the_translation_has_finished_playing():
    async def run():
        clock, hub, a, b = make_room()
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        await speak(ga, clock, 10)
        a.talking = False
        d = c.Dispatcher(a, hub=hub)
        d.push_frame = lambda *args, **kw: asyncio.sleep(0)
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await d.flush_with("hello")
        clock.tick(5.0)  # the sentence is being translated
        before_voice = hub.floor_view(b, clock())
        hub.floor(a).settle(a, clock() + 3.0)  # Handoff: the voice plays for 3 more seconds
        clock.tick(2.0)
        during_voice = hub.floor_view(b, clock())
        clock.tick(1.5)
        after_voice = hub.floor_view(b, clock())
        return before_voice, during_voice, after_voice

    before, during, after = asyncio.run(run())
    assert (before, during, after) == ("them", "them", "free")


def test_microphones_close_while_a_translation_plays_on_the_other_device():
    async def run():
        clock, hub, a, b = make_room()
        ga = gate_for(a, hub, clock)
        b.playing_until = clock() + 3.0  # A's translation is playing at B (maybe right beside A)
        await speak(ga, clock, 20)
        closed_hear = passed(ga)
        clock.tick(3.0)
        await speak(ga, clock, 10)
        return closed_hear, passed(ga), hub, clock, a

    closed_hear, reopened, hub, clock, a = asyncio.run(run())
    assert closed_hear == 0 and reopened > 0


def test_noise_that_is_not_speech_cannot_hold_the_floor_for_ever():
    async def run():
        clock, hub, a, b = make_room()
        ga = gate_for(a, hub, clock)
        # A's microphone is loud for 6 s, but the voice detector never says "speaking" (a fan, music)
        await speak(ga, clock, 300)
        return hub, clock, a, b

    hub, clock, a, b = asyncio.run(run())
    assert a.noisy_until > 0  # treated as noise
    assert hub.may_speak(b, clock())  # B can speak


def test_real_speech_confirmed_by_the_voice_detector_keeps_the_floor():
    async def run():
        clock, hub, a, b = make_room()
        ga = gate_for(a, hub, clock)
        a.talking = True  # Handoff saw UserStartedSpeakingFrame
        await speak(ga, clock, 300)  # 6 s of speech
        return hub, clock, a, b

    hub, clock, a, b = asyncio.run(run())
    assert a.noisy_until == 0 and hub.floor_view(b, clock()) == "them"


def test_one_device_is_not_affected():
    async def run():
        clock = Clock()
        hub = c.Hub(clock=clock)
        solo = c.Seat(lang="en")
        g = gate_for(solo, hub, clock)
        await speak(g, clock, 20)
        return g

    g = asyncio.run(run())
    assert passed(g) == 20 and len(g.out) == 20


def test_the_pages_are_told_once_per_change():
    async def run():
        clock, hub, a, b = make_room()
        told = {a: [], b: []}
        for s in (a, b):
            s.notify = (lambda lst: (lambda m: _append(lst, m)))(told[s])
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        await ga.process_frame(frame(False), None)  # both are free to speak
        clock.tick(0.2)
        await speak(ga, clock, 10)
        clock.tick(0.2)
        await ga.process_frame(frame(), None)
        clock.tick(0.2)
        await ga.process_frame(frame(), None)
        clock.tick(10.0)  # it all runs out
        await gb.process_frame(frame(False), None)
        return told, a, b

    told, a, b = asyncio.run(run())
    assert [m["state"] for m in told[a]] == ["free", "you", "free"]
    assert [m["state"] for m in told[b]] == ["free", "them", "free"]


async def _append(lst, value):
    lst.append(value)


# --- what the rest of the pipeline does with the floor ---------------------------------------------------------
def test_words_heard_while_the_other_person_has_the_floor_are_ignored():
    async def run():
        clock, hub, a, b = make_room()
        hub.floor(a).claim(a, clock(), 5.0)
        heard = c.Narrator(b, hub, "original")
        pushed = []

        async def keep(f, direction=None):
            pushed.append(f)

        heard.push_frame = keep
        await heard.process_frame(TranscriptionFrame("hello", "u", "t"), None)
        await heard.process_frame(InterimTranscriptionFrame("hel", "u", "t"), None)
        return b.spoken, pushed

    spoken, pushed = asyncio.run(run())
    assert spoken == [] and pushed == []


def test_words_are_kept_when_nobody_else_has_the_floor():
    async def run():
        clock, hub, a, b = make_room()
        heard = c.Narrator(b, hub, "original")

        async def keep(f, direction=None):
            pass

        heard.push_frame = keep
        await heard.process_frame(TranscriptionFrame("hello", "u", "t"), None)
        return b.spoken

    assert asyncio.run(run()) == ["hello"]


def test_a_translation_nobody_could_hear_gives_the_floor_back():
    async def run():
        clock, hub, a, b = make_room()
        hub.leave(b)  # A is alone: nobody to hear it
        hub.floor(a).claim(a, clock(), 6.0)
        gate = c.Gate(a, hub)

        async def keep(f, direction=None):
            pass

        gate.push_frame = keep
        await gate.process_frame(LLMContextFrame(LLMContext()), None)
        return hub.floor(a).allows(object(), clock())

    assert asyncio.run(run())


def test_leaving_gives_the_floor_back_and_cleans_up():
    clock, hub, a, b = make_room()
    hub.floor(a).claim(a, clock(), 6.0)
    hub.leave(a)
    assert hub.floor(b).allows(b, clock())
    hub.leave(b)
    assert hub.floors == {} and hub.rooms == {}


def test_handoff_keeps_the_floor_until_the_voice_has_played():
    async def run():
        clock, hub, a, b = make_room()
        handoff = c.Handoff(a, hub, clock=clock)
        b.injector.started = True

        async def keep(f, direction=None):
            pass

        b.injector.push_frame = keep
        hub.floor(a).claim(a, clock(), c.FLOOR_WAIT_VOICE)
        pcm = array.array("h", [1000] * 16000).tobytes()  # one second of voice at 16 kHz
        await handoff.process_frame(TTSStartedFrame(), None)
        await handoff.process_frame(TTSAudioRawFrame(audio=pcm, sample_rate=16000, num_channels=1), None)
        return hub, clock, a, b

    hub, clock, a, b = asyncio.run(run())
    assert hub.floor_view(b, clock() + 1.0) == "them"  # still playing
    assert hub.floor_view(b, clock() + 1.0 + c.ECHO_TAIL_SECS + 0.1) == "free"  # done, with the echo tail


def test_the_dispatcher_keeps_the_floor_while_words_and_translation_are_pending():
    async def run():
        clock, hub, a, b = make_room()
        d = c.Dispatcher(a, hub=hub, after_stop=0.01, fallback=0.02, patience=0.0)
        out = []

        async def keep(f, direction=None):
            out.append(f)

        d.push_frame = keep
        await d.process_frame(UserStartedSpeakingFrame(), None)
        started = hub.floor_view(b, clock())
        a.spoken.append("Hello.")
        a.on_words()
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(0.15)
        return started, hub.floor_view(b, clock()), [f for f in out if isinstance(f, LLMContextFrame)]

    started, later, requests = asyncio.run(run())
    assert started == "them" and later == "them" and len(requests) == 1


# --- the small helpers -----------------------------------------------------------------------------------------
def test_what_a_visitor_with_a_code_would_find():
    hub = c.Hub()
    assert hub.info("ab")["state"] == "invalid"
    assert hub.info("abcd23") == {"state": "open", "partner_lang": None}
    a, b, third = c.Seat(lang="te"), c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ABCD23", a)
    assert hub.info("abcd23") == {"state": "waiting", "partner_lang": "te"}
    hub.join("ABCD23", b)
    assert hub.info(" abcd-23 ")["state"] == "full"
    hub.leave(b)
    assert hub.info("ABCD23")["state"] == "waiting"
    del third
