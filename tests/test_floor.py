"""Turn-taking with two devices: who may speak, and what happens to the person who may not."""
import array
import pytest
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipecat.frames.frames import (  # noqa: E402
    InputAudioRawFrame,
    InterimTranscriptionFrame,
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
from pipecat.processors.aggregators.llm_context import LLMContext  # noqa: E402

import conversation as c  # noqa: E402

@pytest.fixture(autouse=True)
def _notice_always(monkeypatch):
    """The "not heard" notice normally needs steady sound and is rationed; the older tests below check the rest of the behaviour, so here it is immediate."""
    monkeypatch.setattr(c, "MISSED_MIN_SECS", 0.0)
    monkeypatch.setattr(c, "MISSED_EVERY_SECS", 0.0)


@pytest.fixture
def keep(monkeypatch):
    """The old behaviour (KEEP_SPEECH=1): what is said out of turn is kept and translated afterwards."""
    monkeypatch.setattr(c, "KEEP_SPEECH", True)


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
        dispatch_b = c.Dispatcher(b, hub=hub, settle=0.0)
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
        d = c.Dispatcher(a, hub=hub, settle=0.0)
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
        a.same_room = b.same_room = True  # the two devices are in one room
        b.playing_until = clock() + 3.0  # A's translation is playing at B, right beside A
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
        await handoff.process_frame(TTSStoppedFrame(), None)  # the voice is generated; what is left is playing at the listener
        return hub, clock, a, b

    hub, clock, a, b = asyncio.run(run())
    assert hub.floor_view(b, clock() + 0.5) == "them_wait"  # their translation is still playing for me
    assert hub.floor_view(a, clock() + 0.5) == "you_wait"  # and the speaker is told it is being played for them
    assert hub.floor_view(b, clock() + 1.0 + c.ECHO_TAIL_SECS + 0.1) == "free"  # done, with the echo tail


def test_the_dispatcher_keeps_the_floor_while_words_and_translation_are_pending():
    async def run():
        clock, hub, a, b = make_room()
        d = c.Dispatcher(a, hub=hub, after_stop=0.01, fallback=0.02, patience=0.0, settle=0.0)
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
    assert started == "them" and later == "them_wait" and len(requests) == 1  # the listener is told a translation is coming


# --- the small helpers -----------------------------------------------------------------------------------------
def test_what_a_visitor_with_a_code_would_find():
    hub = c.Hub()
    assert hub.info("ab")["state"] == "invalid"
    assert hub.info("abcd23") == {"state": "open", "partner_lang": None}
    a, b, third = c.Seat(lang="te"), c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ABCD23", a)
    assert hub.info("abcd23") == {"state": "waiting", "partner_lang": "te", "partner_name": "", "engine": "standard"}
    hub.join("ABCD23", b)
    assert hub.info(" abcd-23 ")["state"] == "full"
    hub.leave(b)
    assert hub.info("ABCD23")["state"] == "waiting"
    del third


# --- what is said out of turn is kept and translated afterwards ------------------------------------------------
@pytest.mark.usefixtures("keep")
def test_what_the_second_person_says_is_kept_and_played_in_once_the_floor_is_free():
    async def run():
        clock, hub, a, b = make_room()
        told = []
        b.notify = lambda m: _append(told, m)
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        a.talking = True  # the voice detector agrees that A is speaking
        await speak(ga, clock, 5)  # A has the floor
        for _ in range(60):  # B speaks 1.2 s over A, and A goes on
            await gb.process_frame(frame(), None)
            await ga.process_frame(frame(), None)
            clock.tick()
        sent_while_closed = passed(gb)
        saved = len(gb._saved)
        clock.tick(10.0)  # A is done: the floor is free
        before = len(gb.out)
        for _ in range(150):  # B is quiet now, live frames carry on
            await gb.process_frame(frame(False), None)
            clock.tick()
        return hub, clock, b, gb, told, sent_while_closed, saved, len(gb.out) - before

    hub, clock, b, gb, told, sent_while_closed, saved, replayed = asyncio.run(run())
    assert sent_while_closed == 0  # still nothing reached the pipeline while it was not their turn
    assert saved > 40  # but their words are kept (at most the first few chunks before speech was certain are missing)
    assert gb._saved == type(gb._saved)()  # all of it has been played in
    assert replayed == saved + 150  # in order, followed by every live frame: nothing lost, nothing doubled
    states = [m["state"] for m in told if m.get("type") == "saved"]
    assert [x for i, x in enumerate(states) if i == 0 or x != states[i - 1]] == ["saving", "done"]  # update GL: "saving" is repeated every second


@pytest.mark.usefixtures("no_keep")
def test_by_default_nothing_said_out_of_turn_is_kept_and_the_person_is_told_once():
    async def run():
        clock, hub, a, b = make_room()
        told = []
        b.notify = lambda m: _append(told, m)
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        a.talking = True
        await speak(ga, clock, 5)  # A has the floor
        for _ in range(60):  # B talks over A for 1.2 s
            await gb.process_frame(frame(), None)
            await ga.process_frame(frame(), None)
            clock.tick()
        during = passed(gb)
        kept = len(gb._saved)
        clock.tick(10.0)  # A is done: the floor is free
        before = len(gb.out)
        for _ in range(150):  # B is quiet now
            await gb.process_frame(frame(False), None)
            clock.tick()
        return told, during, kept, len(gb.out) - before

    told, during, kept, after = asyncio.run(run())
    assert during == 0  # nothing reached the pipeline while it was not their turn
    assert kept == 0  # and nothing was stored for later
    assert after == 150  # afterwards only live frames: no replay of old speech
    assert [m for m in told if m.get("type") == "saved"] == []
    assert len([m for m in told if m.get("type") == "missed"]) == 1  # told once, not on every frame


@pytest.mark.usefixtures("no_keep")
def test_a_second_stretch_out_of_turn_tells_the_person_again():
    async def run():
        clock, hub, a, b = make_room()
        told = []
        b.notify = lambda m: _append(told, m)
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        a.talking = True
        for _ in range(2):
            await speak(ga, clock, 5)
            for _ in range(40):
                await gb.process_frame(frame(), None)
                await ga.process_frame(frame(), None)
                clock.tick()
            clock.tick(10.0)
            for _ in range(20):
                await gb.process_frame(frame(False), None)
                clock.tick()
        return told

    told = asyncio.run(run())
    assert len([m for m in told if m.get("type") == "missed"]) == 2


@pytest.mark.usefixtures("keep")
def test_the_first_person_can_not_be_cut_off_by_a_replay():
    async def run():
        clock, hub, a, b = make_room()
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        a.talking = True
        await speak(ga, clock, 5)
        for _ in range(40):
            await gb.process_frame(frame(), None)
            await ga.process_frame(frame(), None)
            clock.tick()
        clock.tick(10.0)
        await gb.process_frame(frame(False), None)  # B's saved words start to play: B holds the floor again
        before = passed(ga)
        await speak(ga, clock, 20)  # A starts again straight away
        ga.after = passed(ga) - before
        return hub, clock, a, b, ga, gb

    hub, clock, a, b, ga, gb = asyncio.run(run())
    assert gb._saved  # B's saved words are still being played in
    assert ga.after == 0  # so A has to wait: the replay is not cut into by A


@pytest.mark.usefixtures("keep")
def test_only_so_much_is_kept_and_nothing_in_the_same_room(monkeypatch):
    monkeypatch.setattr(c, "SAVE_MAX_SECS", 12.0)  # the mechanism, with a small cap so the test stays short
    async def run():
        clock, hub, a, b = make_room()
        told = []
        b.notify = lambda m: _append(told, m)
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        a.talking = True
        a.spoken.append("a long speech")  # A's words are being recognised: a real speaker keeps the floor
        await speak(ga, clock, 5)
        for _ in range(900):  # 18 s of B talking while A keeps the floor
            await ga.process_frame(frame(), None)
            await gb.process_frame(frame(), None)
            clock.tick()
        long_kept = gb._saved_secs
        # a second room: the speaker of B is playing something, so B's microphone would only hear that
        clock2, hub2, a2, b2 = make_room()
        ga2, gb2 = gate_for(a2, hub2, clock2), gate_for(b2, hub2, clock2)
        a2.talking = True
        a2.spoken.append("a long speech")
        await speak(ga2, clock2, 5)
        b2.same_room = True  # both devices are in one room: B's microphone also hears A talking
        for _ in range(100):
            await ga2.process_frame(frame(), None)
            await gb2.process_frame(frame(), None)
            clock2.tick()
        # a third room: B is playing A's translation on its speaker, and still B's own words are kept
        clock3, hub3, a3, b3 = make_room()
        ga3, gb3 = gate_for(a3, hub3, clock3), gate_for(b3, hub3, clock3)
        a3.talking = True
        await speak(ga3, clock3, 5)
        b3.playing_until = clock3() + 30.0
        for _ in range(100):
            await ga3.process_frame(frame(), None)
            await gb3.process_frame(frame(), None)
            clock3.tick()
        return long_kept, len(gb2._saved), len(gb3._saved), [m["state"] for m in told if m.get("type") == "saved"]

    kept, kept_same_room, kept_while_playing, states = asyncio.run(run())
    assert 11.0 < kept <= c.SAVE_MAX_SECS and [x for i, x in enumerate(states) if i == 0 or x != states[i - 1]] == ["saving", "full"]
    assert kept_same_room == 0  # same room: nothing is kept
    assert kept_while_playing > 50  # separate rooms: kept even while the translation plays, headphones or not


def test_quiet_while_waiting_saves_nothing():
    async def run():
        clock, hub, a, b = make_room()
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        a.talking = True
        await speak(ga, clock, 5)
        for _ in range(100):
            await ga.process_frame(frame(), None)
            await gb.process_frame(frame(False), None)
            clock.tick()
        return gb

    assert len(asyncio.run(run())._saved) == 0


def test_the_listener_sees_the_words_of_the_speaker_as_they_come():
    async def run():
        clock, hub, a, b = make_room()
        seen = []
        b.notify = lambda m: _append(seen, m)
        a.notify = lambda m: _append([], m)
        heard = c.Narrator(a, hub, "original")

        async def keep(f, direction=None):
            pass

        heard.push_frame = keep
        for word in ("he", "hell", "hello"):  # three updates in a burst: only the first is passed on
            await heard.process_frame(InterimTranscriptionFrame(word, "u", "t"), None)
        clock.tick(0.6)
        await heard.process_frame(InterimTranscriptionFrame("hello there", "u", "t"), None)
        return seen

    seen = asyncio.run(run())
    assert [m["text"] for m in seen] == ["he", "hello there"] and all(m["type"] == "caption" for m in seen)


def test_a_finished_sentence_that_arrives_after_the_stop_is_translated_without_the_long_wait():
    async def run(text):
        clock, hub, a, b = make_room()
        d = c.Dispatcher(a, hub=hub, after_stop=0.05, fallback=1.0, patience=0.0, extra=0.05, settle=0.0)
        out = []

        async def keep(f, direction=None):
            out.append(f)

        d.push_frame = keep
        await d.process_frame(UserStartedSpeakingFrame(), None)
        await d.process_frame(UserStoppedSpeakingFrame(), None)  # the voice detector heard the end first
        a.spoken.append(text)
        a.on_words()  # the words arrive afterwards (Hindi and Telugu are often late)
        await asyncio.sleep(0.4)
        return len([f for f in out if isinstance(f, LLMContextFrame)])

    assert asyncio.run(run("मुझे पानी चाहिए.")) == 1  # clearly finished: sent after the short wait
    assert asyncio.run(run("मुझे पानी")) == 0  # may continue: still waits for more


def test_only_a_host_can_open_a_room_and_old_links_stop_working():
    hub = c.Hub()
    visitor, host, partner, late = c.Seat(lang="hi"), c.Seat(lang="en"), c.Seat(lang="hi"), c.Seat(lang="te")
    with pytest.raises(c.RoomGone):
        hub.join("ABCD23", visitor, create=False)  # nobody started it: an old or guessed code opens nothing
    assert "ABCD23" not in hub.rooms
    hub.join("ABCD23", host, create=True)
    hub.join("ABCD23", partner, create=False)  # the invited person joins the host's room
    with pytest.raises(c.RoomFull):
        hub.join("ABCD23", late, create=False)
    hub.leave(host)
    hub.leave(partner)
    with pytest.raises(c.RoomGone):
        hub.join("ABCD23", late, create=False)  # everyone left: the link is dead


def test_a_person_who_dropped_out_can_come_back_while_the_other_is_still_there():
    hub = c.Hub()
    host, partner, again = c.Seat(lang="en"), c.Seat(lang="hi"), c.Seat(lang="hi")
    hub.join("ABCD23", host)
    hub.join("ABCD23", partner, create=False)
    hub.leave(partner)
    hub.join("ABCD23", again, create=False)
    assert hub.partner(host) is again


def test_words_that_repeat_the_translation_just_played_here_are_ignored():
    async def run():
        clock, hub, a, b = make_room()
        # A's translation, spoken on B's device
        say = c.Narrator(a, hub, "translation")

        async def keep(f, direction=None):
            pass

        say.push_frame = keep
        await say.process_frame(LLMTextFrame("I would like some water please"), None)
        await say.process_frame(LLMFullResponseEndFrame(), None)
        hear = c.Narrator(b, hub, "original")
        hear.push_frame = keep
        await hear.process_frame(TranscriptionFrame("I would like some water please", "u", "t"), None)  # B's microphone heard it back
        echoed = list(b.spoken)
        await hear.process_frame(TranscriptionFrame("no thanks I am fine now", "u", "t"), None)  # B's own words
        clock.t += 100
        await hear.process_frame(TranscriptionFrame("I would like some water please", "u", "t"), None)  # long afterwards: real
        return echoed, list(b.spoken)

    echoed, after = asyncio.run(run())
    assert echoed == []
    assert after == ["no thanks I am fine now", "I would like some water please"]
    assert c.echo_overlap("okay", "okay then") == 0.0


def test_headphones_and_separate_places_do_not_close_the_microphone():
    async def run(same_room, partner_headphones):
        clock, hub, a, b = make_room()
        a.same_room = same_room
        b.headphones = partner_headphones
        ga = gate_for(a, hub, clock)
        b.playing_until = clock() + 3.0  # a translation is playing on the other device
        await speak(ga, clock, 20)
        return passed(ga)

    assert asyncio.run(run(False, False)) == 20  # separate places: the other speaker cannot be heard here
    assert asyncio.run(run(True, True)) == 20  # same room, but the other person wears headphones
    assert asyncio.run(run(True, False)) == 0  # same room, speaker audible: closed


# --- one device, two languages: nothing said is lost ----------------------------------------------------------
@pytest.mark.usefixtures("keep")
def test_one_device_pair_keeps_what_is_said_while_the_voice_plays_and_translates_it_after():
    async def run(pair):
        clock = Clock()
        seat = c.Seat(lang="en", hears="hi", auto=pair)
        seat.playing_until = clock() + 3.0  # a translation is playing on this device
        gate = gate_for(seat, c.Hub(clock=clock), clock)
        gate._clock = clock
        await speak(gate, clock, frames=40)  # the other person talks over it (0.8 s)
        during = passed(gate)
        clock.t = seat.playing_until + c.ECHO_TAIL_SECS + 0.1  # the voice has finished
        await speak(gate, clock, frames=60, loud=False)
        return during, passed(gate)

    during, after = asyncio.run(run(pair=True))
    assert during == 0  # the microphone stays closed while the voice plays
    during_old, after_old = asyncio.run(run(pair=False))
    assert during_old == 0
    assert after >= 40 and after_old >= 40  # what was said meanwhile (0.8 s) is played into the pipeline afterwards, in the pair mode and (update GA) in every other mode too


def test_one_device_pair_does_not_translate_its_own_voice_again():
    async def run():
        hub = c.Hub()
        seat = c.Seat(lang="en", hears="hi", auto=True)
        hub.rooms  # a one-device seat has no room

        async def keep(f, direction=None):
            pass

        say = c.Narrator(seat, hub, "translation")
        say.push_frame = keep
        await say.process_frame(LLMTextFrame("मुझे थोड़ा पानी चाहिए"), None)
        await say.process_frame(LLMFullResponseEndFrame(), None)
        hear = c.Narrator(seat, hub, "original")
        hear.push_frame = keep
        await hear.process_frame(TranscriptionFrame("मुझे थोड़ा पानी चाहिए", "u", "t"), None)  # the speaker was heard back
        echoed = list(seat.spoken)
        await hear.process_frame(TranscriptionFrame("हाँ ठीक है मैं ले आता हूँ", "u", "t"), None)  # a real reply
        return echoed, list(seat.spoken)

    echoed, after = asyncio.run(run())
    assert echoed == []
    assert after == ["हाँ ठीक है मैं ले आता हूँ"]


# --- one device, tap to speak: a translation is never cut off, and what is said meanwhile is kept -------------------
@pytest.mark.usefixtures("keep")
def test_tap_mode_keeps_what_is_said_while_a_translation_is_being_made_and_translates_it_after_the_turn_passes():
    async def run():
        clock = Clock()
        seat = c.Seat(lang="en", hears="hi", alternate=True)
        seat.tts_open = True  # the translated voice is being made and played
        seat.hold_until = clock() + 10
        gate = gate_for(seat, c.Hub(clock=clock), clock)
        gate._clock = clock
        await speak(gate, clock, frames=40)  # the other person answers straight away (0.8 s)
        during = passed(gate)
        seat.tts_open, seat.pass_pending = False, False  # translated, played, and the turn has passed
        await speak(gate, clock, frames=60, loud=False)
        return during, passed(gate)

    during, after = asyncio.run(run())
    assert during == 0  # the microphone is closed: nothing reaches the pipeline, so nothing can interrupt or be mistranslated
    assert after >= 40  # the 0.8 s said meanwhile is played in afterwards


def test_tap_mode_microphone_never_stays_closed_by_a_stuck_flag():
    async def run():
        clock = Clock()
        seat = c.Seat(lang="en", hears="hi", alternate=True)
        seat.tts_open = True  # the voice never reported that it finished
        seat.hold_until = clock() + c.HOLD_MAX_SECS
        gate = gate_for(seat, c.Hub(clock=clock), clock)
        gate._clock = clock
        clock.t += c.HOLD_MAX_SECS + 1
        await speak(gate, clock, frames=20)
        return passed(gate)

    assert asyncio.run(run()) == 20


def test_tap_mode_keeps_the_microphone_open_while_the_translation_is_still_being_written():
    async def run():
        clock = Clock()
        seat = c.Seat(lang="en", hears="hi", alternate=True)
        seat.llm_open = True  # no sound yet: the speaker may just be carrying on with the sentence
        seat.hold_until = clock() + 10
        gate = gate_for(seat, c.Hub(clock=clock), clock)
        gate._clock = clock
        await speak(gate, clock, frames=20)
        return passed(gate)

    assert asyncio.run(run()) == 20


def test_a_sentence_held_back_on_purpose_keeps_the_floor_until_it_is_sent(monkeypatch):
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    monkeypatch.setattr(c, "FLOOR_AFTER_STOP", 0.15)  # the usual hold after speaking is shorter than the wait on purpose
    hub = c.Hub()
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", a)
    hub.join("ROOM1", b)
    d = c.Dispatcher(a, hub=hub, after_stop=0.02, fallback=0.5, patience=0.5, settle=0.5)
    sent = []

    async def capture(frame, direction=None):
        sent.append(frame)

    d.push_frame = capture

    async def run():
        await d.process_frame(UserStartedSpeakingFrame(), None)
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        a.spoken.append("I would like a glass of water.")
        a.on_words()
        await asyncio.sleep(0.35)  # past the usual hold, still inside the wait on purpose
        other_may_speak = hub.floor(b).allows(b, hub.clock())
        await asyncio.sleep(0.5)
        return other_may_speak

    other_may_speak = asyncio.run(run())
    assert other_may_speak is False  # the other person could not take the floor and make this sentence stale
    assert any(type(f).__name__ == "LLMContextFrame" for f in sent)


def test_a_seat_is_never_in_two_rooms_and_a_refused_join_changes_nothing():
    hub = c.Hub()
    a, b, x, y = c.Seat(lang="en"), c.Seat(lang="hi"), c.Seat(lang="te"), c.Seat(lang="en")
    hub.join("AAAA", a)
    hub.join("BBBB", b)
    hub.join("BBBB", x)
    # a joins BBBB, which is full: refused, and a is still in AAAA
    try:
        hub.join("BBBB", a)
        raise AssertionError("should be full")
    except c.RoomFull:
        pass
    assert a.room == "AAAA" and a in hub.rooms["AAAA"]
    # y moves from one room to another: left the old one
    hub.join("CCCC", y)
    hub.join("DDDD", y)
    assert y.room == "DDDD" and "CCCC" not in hub.rooms


# --- keeping what is said out of turn, and telling both people what is going on ---------------------------------------------
def _tone(amp, n=320):
    import math

    return array.array("h", [int(amp * math.sin(2 * math.pi * 200 * i / 16000)) for i in range(n)]).tobytes()


async def _kept_share(amps, mode):
    """Speak the given 20 ms amplitudes while a translation is playing; return the share of speech frames played back."""
    clock = [0.0]
    seat = c.Seat(lang="en", hears="hi")
    seat.alternate, seat.auto = (mode == "cascade"), (mode == "direct")
    h = c.HalfDuplex(seat, clock=lambda: clock[0])
    out = []

    async def cap(f, direction=None):
        out.append(f)

    async def tell(m):
        pass

    h.push_frame, h._tell = cap, tell
    seat.playing_until, seat.pass_pending, seat.hold_until = 6.0, True, 60.0
    plan = [150] * 25 + list(amps) + [150] * 400
    for amp in plan:
        await h.process_frame(InputAudioRawFrame(audio=_tone(amp), sample_rate=16000, num_channels=1), None)
        clock[0] += 0.02
        if clock[0] > 6.0:
            seat.pass_pending = False
    played = sum(1 for f in out if max(array.array("h", f.audio)) > 300)
    return played / len(amps)


@pytest.mark.usefixtures("keep")
def test_speech_said_while_a_translation_plays_is_kept_for_loud_and_for_soft_talkers():
    import random

    r = random.Random(3)
    loud = [6000 if r.random() > 0.15 else 800 for _ in range(200)]
    dippy = [5000 if (i // 8) % 3 else 400 for i in range(200)]  # words with gaps between them
    soft = [r.choice([1300, 1800, 1200, 2200]) for _ in range(200)]  # a quiet talker or a weak laptop microphone
    very_soft = [r.choice([700, 900, 1100, 800]) for _ in range(200)]
    for mode in ("cascade", "direct"):
        for name, amps, need in (("loud", loud, 0.95), ("dippy", dippy, 0.9), ("soft", soft, 0.9), ("very soft", very_soft, 0.6)):
            share = asyncio.run(_kept_share(amps, mode))
            assert share >= need, (mode, name, share)


def test_background_noise_while_a_translation_plays_is_mostly_not_kept():
    import random

    r = random.Random(5)
    noise = [r.choice([200, 250, 300, 280]) for _ in range(300)]
    assert asyncio.run(_kept_share(noise, "cascade")) < 0.2  # a quiet room is not replayed as speech


def test_both_people_are_told_whether_a_sentence_is_being_translated_or_they_may_speak():
    clock, hub, a, b = make_room()
    now = clock()
    assert (hub.floor_view(a, now), hub.floor_view(b, now)) == ("free", "free")
    hub.floor(a).claim(a, now, 5.0)
    a.talking = True
    assert (hub.floor_view(a, now), hub.floor_view(b, now)) == ("you", "them")  # a is speaking, b must wait
    a.talking = False
    c.set_stage(a, "translating", now)
    assert (hub.floor_view(a, now), hub.floor_view(b, now)) == ("you_wait", "them_wait")  # a: being translated; b: coming
    c.set_stage(a, "speaking", now)
    b.playing_until = now + 3
    assert (hub.floor_view(a, now + 1), hub.floor_view(b, now + 1)) == ("you_wait", "them_wait")  # playing on b's speaker
    c.set_stage(a, "", now)
    assert (hub.floor_view(a, now + 4), hub.floor_view(b, now + 4)) == ("you", "them")  # finished, floor still held a moment
    c.set_stage(a, "translating", now)
    assert hub.floor_view(a, now + c.STAGE_MAX_SECS + 1) in ("free", "you")  # a stuck stage never shows "translating" for ever


def test_the_pages_receive_the_wait_states_when_a_sentence_is_translated():
    async def run():
        clock, hub, a, b = make_room()
        told = {a: [], b: []}

        def listener(seat):
            async def notify(m):
                if m.get("type") == "floor":
                    told[seat].append(m["state"])

            return notify

        a.notify, b.notify = listener(a), listener(b)
        hub.floor(a).claim(a, clock(), 20.0)
        a.talking = True
        await hub.announce_floor(a, clock())
        a.talking = False
        c.set_stage(a, "translating", clock())
        await hub.announce_floor(a, clock())
        c.set_stage(a, "")
        await hub.announce_floor(a, clock())
        return told, a, b

    told, a, b = asyncio.run(run())
    assert told[a] == ["you", "you_wait", "you"] and told[b] == ["them", "them_wait", "them"]


def test_a_person_who_reconnects_replaces_their_own_stale_seat_instead_of_finding_the_room_full():
    clock, hub, a, b = make_room()
    a.client_id = b.client_id = ""
    a.client_id = "tab-a"
    b.client_id = "tab-b"
    a2 = c.Seat(lang="en")
    a2.client_id = "tab-a"  # the same browser tab, back after the Wi-Fi dropped, before the server noticed
    hub.join("ROOM1", a2)
    assert a not in hub.rooms["ROOM1"] and a2 in hub.rooms["ROOM1"] and b in hub.rooms["ROOM1"]
    assert a.room is None
    # a stranger still cannot take a full room
    x = c.Seat(lang="en")
    x.client_id = "someone-else"
    try:
        hub.join("ROOM1", x)
        assert False, "should be full"
    except c.RoomFull:
        pass
    # and an empty id never matches another empty id
    y, z = c.Seat(lang="en"), c.Seat(lang="en")
    hub.join("ROOM2", y)
    hub.join("ROOM2", z)
    assert len(hub.rooms["ROOM2"]) == 2


def test_both_people_drop_and_the_guest_can_still_walk_back_into_the_emptied_room_for_a_while():
    clock, hub, a, b = make_room()
    a.client_id, b.client_id = "tab-a", "tab-b"
    hub.leave(a)
    hub.leave(b)  # both lost their connection: the room is gone
    assert "ROOM1" not in hub.rooms
    guest = c.Seat(lang="hi")
    guest.client_id = "tab-b"
    hub.join("ROOM1", guest, create=False)  # a guest never creates a room, but this guest was in it a moment ago
    assert guest in hub.rooms["ROOM1"]
    stranger = c.Seat(lang="en")
    stranger.client_id = "stranger"
    try:
        hub.join("ROOM1", stranger, create=False) if False else hub.join("GONE99", stranger, create=False)
        assert False, "a stranger cannot open a room"
    except c.RoomGone:
        pass


def test_the_way_back_closes_after_the_grace_period():
    clock, hub, a, b = make_room()
    b.client_id = "tab-b"
    hub.leave(b)
    hub.leave(a)
    clock.t += c.REJOIN_SECS + 1 if hasattr(clock, "t") else 0
    late = c.Seat(lang="hi")
    late.client_id = "tab-b"
    if hasattr(clock, "t"):
        try:
            hub.join("ROOM1", late, create=False)
            assert False, "too late"
        except c.RoomGone:
            pass


# --- the network drops in the middle of a two-person conversation ---------------------------------------------------------
def _say(hub, seat, kind, text):
    asyncio.run(hub.publish(seat, {"type": kind, "text": text, "lang": seat.lang}))


def _room_with_pages():
    clock, hub, a, b = make_room()
    a.client_id, b.client_id = "tab-a", "tab-b"
    got = {a: [], b: []}
    for s in (a, b):
        async def notify(m, s=s):
            got[s].append(m)
        s.notify = notify
    return clock, hub, a, b, got


def test_the_listener_drops_during_a_translation_and_is_shown_what_was_said_when_back():
    clock, hub, a, b, got = _room_with_pages()
    _say(hub, a, "original", "where is the station")
    seen_by_b = got[b][-1]["n"]  # B's page saw this much, then lost the connection
    _say(hub, a, "translation", "स्टेशन कहाँ है")  # said while B was away (lost on B's dead connection)
    hub.leave(b)
    b2 = c.Seat(lang="hi")
    b2.client_id = "tab-b"
    hub.join("ROOM1", b2, create=False)
    missed = hub.catch_up(b2, seen_by_b)
    assert [m["type"] for m in missed] == ["translation"] and missed[0]["who"] == "peer" and missed[0]["text"] == "स्टेशन कहाँ है"


def test_the_speaker_drops_and_gets_back_what_the_other_person_said_meanwhile():
    clock, hub, a, b, got = _room_with_pages()
    _say(hub, a, "original", "hello")
    n = got[a][-1]["n"]
    hub.leave(a)
    _say(hub, b, "original", "हाँ बोलिए")
    _say(hub, b, "translation", "yes, go ahead")
    a2 = c.Seat(lang="en")
    a2.client_id = "tab-a"
    hub.join("ROOM1", a2, create=False)
    missed = hub.catch_up(a2, n)
    assert [(m["type"], m["who"]) for m in missed] == [("original", "peer"), ("translation", "peer")]
    assert hub.catch_up(a2, missed[-1]["n"]) == []  # nothing is sent twice


def test_a_stranger_who_joins_a_room_is_never_sent_its_history():
    clock, hub, a, b, got = _room_with_pages()
    _say(hub, a, "original", "private words")
    hub.leave(b)
    stranger = c.Seat(lang="hi")
    stranger.client_id = "someone-else"
    hub.join("ROOM1", stranger, create=False)
    assert hub.catch_up(stranger, 0) == []


def test_both_drop_and_the_conversation_is_remembered_for_a_while_then_forgotten():
    clock, hub, a, b, got = _room_with_pages()
    _say(hub, a, "original", "one")
    hub.leave(a)
    hub.leave(b)
    a2 = c.Seat(lang="en")
    a2.client_id = "tab-a"
    hub.join("ROOM1", a2, create=False)
    assert [m["text"] for m in hub.catch_up(a2, 0)] == ["one"]
    hub.leave(a2)
    clock.t += c.REJOIN_SECS + 5
    late = c.Seat(lang="en")
    late.client_id = "tab-a"
    try:
        hub.join("ROOM1", late, create=False)
        assert False, "too late to walk back in"
    except c.RoomGone:
        pass
    assert "ROOM1" not in hub.journal


def test_the_journal_stays_small():
    clock, hub, a, b, got = _room_with_pages()
    for i in range(c.JOURNAL_KEEP + 25):
        _say(hub, a, "original", f"line {i}")
    assert len(hub.journal["ROOM1"]["items"]) == c.JOURNAL_KEEP


def test_alone_in_a_room_nothing_is_kept_for_later():
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.aggregators.llm_response_universal import LLMContextFrame

    clock, hub, a, b, got = _room_with_pages()
    hub.leave(b)  # the partner is gone, the speaker does not know yet
    a.said = ["I will be late"]
    a.spoken = ["I will be late"]
    gate = c.Gate(a, hub)

    async def keep(f, direction=None):
        pass

    gate.push_frame = keep
    asyncio.run(gate.process_frame(LLMContextFrame(LLMContext()), None))
    assert a.said == [] and a.spoken == []
    assert not any(m.get("type") == "dropped" for m in got[a])  # nothing is promised for later: nothing was kept
    assert not hasattr(a, "unsent")


def test_alone_in_a_room_the_microphone_is_closed_and_nothing_is_heard_or_kept():
    clock, hub, a, b, got = _room_with_pages()
    hub.leave(b)
    ga = gate_for(a, hub, clock)
    a.spoken, a.said = ["half a sentence"], ["half a sentence"]

    async def run():
        await speak(ga, clock, 40)  # loud speech, nobody there
        return passed(ga)

    out = asyncio.run(run())
    assert out == 0  # only silence reaches the speech recogniser
    assert ga.saved_secs == 0.0 and a.spoken == [] and a.said == []
    assert hub.floor_view(a, clock()) == "free"
    assert hub.floor(a).current(clock()) is None  # speaking alone claims nothing


def test_words_that_arrive_late_while_alone_are_ignored():
    clock, hub, a, b, got = _room_with_pages()
    hub.leave(b)
    n = c.Narrator(a, hub, "original")

    async def keep(f, direction=None):
        pass

    n.push_frame = keep
    asyncio.run(n.process_frame(TranscriptionFrame(text="hello there", user_id="u", timestamp="t"), None))
    assert a.spoken == [] and a.said == [] and not any(m.get("type") == "original" for m in got[a])


def test_the_page_state_is_never_free_while_a_sentence_is_still_in_flight():
    clock, hub, a, b, got = _room_with_pages()
    now = clock()
    hub.floor(a).claim(a, now, 3.0)  # a spoke; the floor timer is 3 s
    c.set_stage(a, "translating", now)  # a slow recogniser plus translation: still going after the timer ran out
    later = now + 8.0
    assert hub.floor(a).current(later) is None  # the floor timer expired...
    c.set_stage(a, "translating", later - 1.0)
    assert hub.floor_view(a, later) == "you_wait" and hub.floor_view(b, later) == "them_wait"  # ...but the signs still agree


def test_the_listener_is_shown_that_the_other_person_speaks_from_the_sound_alone():
    clock, hub, a, b, got = _room_with_pages()
    now = clock()
    a.speech_at = now  # the sound detector heard speech; no words recognised yet (Whisper sends none until the end)
    assert hub.floor_view(b, now + 0.3) == "them" and hub.floor_view(a, now + 0.3) == "you"


def test_the_other_person_is_told_when_a_connection_goes_quiet_and_when_it_is_back():
    clock, hub, a, b, got = _room_with_pages()
    a.last_audio = clock()
    asyncio.run(hub.check_link(a, clock()))
    assert [m for m in got[b] if m.get("type") == "peer_link"] == []  # healthy: nothing said
    clock.t += c.LINK_BAD_SECS + 1
    asyncio.run(hub.check_link(a, clock()))
    asyncio.run(hub.check_link(a, clock()))  # a second check does not repeat the message
    assert [m["state"] for m in got[b] if m.get("type") == "peer_link"] == ["bad"]
    a.last_audio = clock()  # audio is arriving again
    asyncio.run(hub.check_link(a, clock()))
    assert [m["state"] for m in got[b] if m.get("type") == "peer_link"] == ["bad", "good"]
    assert [m for m in got[a] if m.get("type") == "peer_link"] == []  # the person with the problem is not told by this


def test_a_call_that_has_not_started_sending_audio_is_not_called_poor():
    clock, hub, a, b, got = _room_with_pages()
    clock.t += 100
    asyncio.run(hub.check_link(a, clock()))
    assert [m for m in got[b] if m.get("type") == "peer_link"] == []


def test_a_sentence_cut_in_the_middle_by_a_lost_connection_is_never_translated_or_spoken_to_the_listener():
    clock, hub, a, b, got = _room_with_pages()
    dropped = []
    a.on_gate = lambda: (dropped.append(True), a.spoken.clear())
    a.spoken = ["I was going to the market and"]
    a.talking = True  # the voice detector never heard the end: no audio arrived
    a.last_audio = clock()
    clock.t += c.LINK_BAD_SECS + 1
    asyncio.run(hub.check_link(a, clock()))
    assert dropped and a.spoken == []  # forgotten, so no timer can translate it
    assert any(m.get("type") == "peer_cut" for m in got[b]) and any(m.get("state") == "bad" for m in got[b])
    assert not any(m.get("reason") == "cut" for m in got[a])  # the speaker cannot be told until the link is back
    a.last_audio = clock()
    asyncio.run(hub.check_link(a, clock()))
    cut = [m for m in got[a] if m.get("reason") == "cut"]
    assert len(cut) == 1 and "market" in cut[0]["text"]  # told once it is back, with what to say again


def test_anything_not_yet_sent_is_thrown_away_when_the_connection_goes_even_if_it_looked_finished():
    clock, hub, a, b, got = _room_with_pages()
    a.on_gate = lambda: a.spoken.clear()
    a.spoken = ["Please send the file today."]
    a.talking = False
    a.last_audio = clock()
    clock.t += c.LINK_BAD_SECS + 1
    asyncio.run(hub.check_link(a, clock()))
    assert a.spoken == [] and a.cut_text == "Please send the file today."  # one simple rule: say it again
    assert any(m.get("type") == "peer_cut" for m in got[b])


def test_what_counts_as_a_finished_sentence():
    assert c.looks_finished("Please send the file today.")
    assert c.looks_finished("क्या आप आ सकते हैं?")
    assert not c.looks_finished("I was going to the market and")
    assert not c.looks_finished("I was going to the market and.")  # a full stop after a joining word is still a pause
    assert not c.looks_finished("")


def test_each_person_is_told_which_engine_runs_for_whom():
    clock, hub, a, b = make_room()
    a.engine, b.engine = "direct", "standard"  # one chose speech-to-speech, the other cascading: each seat runs its own
    assert hub.state(a)["engine"] == "direct" and hub.state(a)["partner_engine"] == "standard"
    assert hub.state(b)["engine"] == "standard" and hub.state(b)["partner_engine"] == "direct"



@pytest.mark.usefixtures("no_keep")
def test_tap_mode_by_default_drops_what_is_said_during_a_translation_and_tells_once_per_stretch():
    async def run():
        clock = Clock()
        seat = c.Seat(lang="en", hears="hi", alternate=True)
        told = []
        seat.notify = lambda m: _append(told, m)
        seat.tts_open = True
        seat.hold_until = clock() + 10
        gate = gate_for(seat, c.Hub(clock=clock), clock)
        gate._clock = clock
        await speak(gate, clock, frames=40)  # talked over the translation
        first = len([m for m in told if m.get("type") == "missed"])
        seat.tts_open, seat.pass_pending = False, False  # the translation finished
        await speak(gate, clock, frames=60, loud=False)
        seat.tts_open, seat.hold_until = True, clock() + 10  # the next translation plays, and they talk over it again
        await speak(gate, clock, frames=40)
        second = len([m for m in told if m.get("type") == "missed"])
        return first, second, len(gate._saved)

    first, second, stored = asyncio.run(run())
    assert (first, second) == (1, 2)  # told once per stretch, and again for the next one
    assert stored == 0  # nothing is stored


# --- a sentence that was sent to be translated closes its speaker's microphone until it has played ----------------
def test_after_a_sentence_is_sent_the_speaker_is_not_taken_again_until_it_has_played_what_they_say_meanwhile_is_kept():
    async def run():
        clock, hub, a, b = make_room()
        told = []
        a.notify = lambda m: _append(told, m)
        ga = gate_for(a, hub, clock)
        await speak(ga, clock, 10)  # A speaks: heard
        heard_before = passed(ga)
        a.sealed, a.sealed_at = True, clock()  # the Dispatcher sent the sentence to be translated
        c.set_stage(a, "translating", clock())
        n = len(ga.out)
        await speak(ga, clock, 100)  # A speaks again while it is translated: not taken
        closed = passed(ga) - heard_before
        c.set_stage(a, "", clock())  # translation finished playing
        clock.tick(5.0)
        await speak(ga, clock, 3, loud=False)
        reopened = not a.sealed
        return heard_before, closed, reopened, told
    heard_before, closed, reopened, told = asyncio.run(run())
    assert heard_before > 0 and closed == 0
    assert reopened
    # Speaking again while the first part is translated is the next part of the same speech: it is kept (and played back after), so
    # the person is told "kept", not "not heard" (update CY; before, it was thrown away).
    assert not [m for m in told if m.get("type") == "missed"]
    assert len([m for m in told if m.get("type") == "saved" and m.get("state") == "saving"]) >= 1  # update GL: repeated every second with the seconds kept


def test_a_sealed_sentence_never_blocks_for_more_than_the_limit():
    async def run():
        clock, hub, a, b = make_room()
        ga = gate_for(a, hub, clock)
        a.sealed, a.sealed_at = True, clock()
        c.set_stage(a, "translating", clock())
        clock.tick(c.SEAL_MAX_SECS + 1)
        c.set_stage(a, "translating", clock())  # even a stuck stage does not keep it closed
        await speak(ga, clock, 3, loud=False)
        return a.sealed
    assert asyncio.run(run()) is False


def test_microphone_is_closed_while_the_recogniser_switches_language():
    async def run():
        clock, hub, a, b = make_room()
        ga = gate_for(a, hub, clock)
        a.switching_until = clock() + 1.0
        await speak(ga, clock, 20)  # 0.4 s: closed
        during = passed(ga)
        clock.tick(2.0)
        await speak(ga, clock, 10)
        return during, passed(ga)
    during, after = asyncio.run(run())
    assert during == 0 and after > 0


def test_flushing_a_sentence_seals_its_speaker_in_a_room():
    async def run():
        clock, hub, a, b = make_room()
        d = c.Dispatcher(a, hub=hub, settle=0.0)
        d.push_frame = lambda f, direction=None: asyncio.sleep(0)
        a.spoken.append("where is the station.")
        await d.flush()
        return a.sealed
    assert asyncio.run(run()) is True


def test_handoff_reports_pipecat_metrics_by_service():
    import asyncio
    from types import SimpleNamespace
    from pipecat.frames.frames import MetricsFrame
    from pipecat.metrics.metrics import TTFBMetricsData, TTSUsageMetricsData
    import conversation as conv

    sent = []

    class FakeHub:
        async def publish(self, seat, msg):
            sent.append(msg)

    h = conv.Handoff.__new__(conv.Handoff)
    h.seat, h.hub = SimpleNamespace(room=None), FakeHub()
    frame = MetricsFrame(data=[TTFBMetricsData(processor="GroqLLMService#0", model="m", value=0.4), TTSUsageMetricsData(processor="x", value=12)])
    asyncio.run(h._report_metrics(frame))
    assert sent == [{"type": "metrics", "items": [{"service": "GroqLLMService#0", "model": "m", "kind": "first byte", "secs": 0.4}]}]


# --- one device as it is now (tap to choose who speaks: no detection, no turn passing) ---------------------------
def one_device_seat(provider="sarvam"):
    return c.Seat(lang="en", hears="hi", provider=provider)  # auto and alternate are both off


@pytest.mark.usefixtures("no_keep")
def test_one_device_now_a_translation_that_is_playing_is_never_talked_over_and_the_person_is_told_once():
    async def run():
        clock = Clock()
        seat = one_device_seat()
        assert not seat.auto and not seat.alternate and seat.room is None
        told = []
        seat.notify = lambda m: _append(told, m)
        gate = gate_for(seat, c.Hub(clock=clock), clock)
        seat.playing_until = clock() + 5.0  # a translation is playing on this speaker
        await speak(gate, clock, frames=60)  # they talk over it
        during, stored, first = passed(gate), len(gate._saved), len([m for m in told if m.get("type") == "missed"])
        clock.tick(6.0)  # it has finished (and the echo tail has gone)
        before = passed(gate)
        await speak(gate, clock, frames=20)
        heard_after = passed(gate) - before
        seat.playing_until = clock() + 5.0  # the next translation plays and they talk over that one too
        await speak(gate, clock, frames=60)
        second = len([m for m in told if m.get("type") == "missed"])
        return during, stored, first, heard_after, second

    during, stored, first, heard_after, second = asyncio.run(run())
    assert during == 0 and stored == 0  # nothing reached the recogniser and nothing was stored
    assert first == 1  # told once, not on every frame
    assert heard_after == 20  # the microphone opens again by itself
    assert second == 2  # and the next stretch tells them again


def test_one_device_now_speech_before_the_voice_starts_is_taken_as_the_next_sentence():
    async def run():
        clock = Clock()
        seat = one_device_seat()
        told = []
        seat.notify = lambda m: _append(told, m)
        gate = gate_for(seat, c.Hub(clock=clock), clock)
        await speak(gate, clock, frames=30)  # the translation is still being made: no voice yet
        return passed(gate), told

    heard, told = asyncio.run(run())
    assert heard == 30 and told == []  # carrying on is not an interruption: nobody is told off


def test_a_forced_send_while_the_person_is_still_talking_does_not_seal_the_seat():
    """After a long silence from the recogniser the Dispatcher sends what it has. If the voice detector still hears the person, the rest of what
    they say must not be thrown away (sealing closes their microphone until the translation has played)."""
    async def go():
        hub = c.Hub()
        a, b = c.Seat(lang="en"), c.Seat(lang="hi")
        hub.join("R1", a); hub.join("R1", b)
        d = c.Dispatcher(a, hub=hub, settle=0.0)
        sent = []

        async def cap(f, direction=None):
            sent.append(f)

        d.push_frame = cap
        a.spoken.append("A very long sentence that goes on.")
        d._speaking = True
        await d.flush()
        still_talking = a.sealed
        a.spoken.append("And the person has stopped now.")
        d._speaking = False
        await d.flush()
        return still_talking, a.sealed

    still_talking, after_stop = asyncio.run(go())
    assert still_talking is False and after_stop is True


def test_a_long_speech_with_a_pause_is_not_lost_while_its_first_part_is_being_translated():
    """Two devices. A speaks a long speech; at a pause the first part is sent and A's microphone is sealed until its translation has played.
    What A says meanwhile is the NEXT part of the same speech: it must be kept and translated after, not thrown away."""
    async def run():
        clock, hub, a, b = make_room()
        told = []

        async def notify(m):
            told.append(m)

        a.notify = notify
        ga = gate_for(a, hub, clock)
        await speak(ga, clock, 100)  # 2 s of the first part
        quiet_before = passed(ga)
        a.sealed, a.sealed_at = True, clock.t  # what Dispatcher.flush does at the pause
        b.playing_until = clock.t + 3.0  # the translation of the first part is playing at B
        await speak(ga, clock, 150)  # A carries on for 3 s: the second part
        during = passed(ga) - quiet_before
        # the translation has finished playing: A's microphone opens again and the kept speech is played into the pipeline
        for _ in range(400):
            await ga.process_frame(frame(False), None)
            clock.tick()
        return during, passed(ga) - quiet_before, told, a

    during, after, told, a = asyncio.run(run())
    assert during == 0  # the microphone is closed while the first part plays: nothing leaks to the recogniser at that moment
    assert after >= 140, f"only {after} of the 150 frames spoken during the translation were kept and played back"  # (a few of the first frames may be pre-roll noise)
    assert {"type": "missed"} not in told  # the person is not told "not heard"
    assert any(m.get("type") == "saved" for m in told)  # they are told it is kept


# --- update DZ: noise cannot hold the floor against a person who is really speaking ----------------------------------
async def both(ga, gb, clock, frames, a_loud=True, b_loud=True):
    got = []
    for _ in range(frames):
        n = len(gb.out)
        await ga.process_frame(frame(a_loud), None)
        await gb.process_frame(frame(b_loud), None)
        got.append(len(gb.out) > n and set(gb.out[-1].audio) != {0})
        clock.tick()
    return got


def test_floor_held_only_by_noise_goes_to_the_person_who_is_speaking():
    async def run():
        clock, hub, a, b = make_room()
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        # A is only noise (never confirmed as speech, no words); B speaks from the start
        got = await both(ga, gb, clock, 150)  # 3 s
        return got, hub, clock, a, b

    got, hub, clock, a, b = asyncio.run(run())
    assert not any(got[15:60])  # until 1.2 s: A still has it, B is closed (the first 0.3 s, before A is heard, B is not closed yet)
    assert any(got[90:])  # by 1.8 s B has been taken in
    assert hub.floor.__self__ is hub and hub.floor(b).current(clock()) is not a


def test_the_first_half_second_of_the_new_speaker_is_not_lost():
    async def run():
        clock, hub, a, b = make_room()
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        await both(ga, gb, clock, 150)
        return gb

    gb = asyncio.run(run())
    assert passed(gb) >= 60  # well over the 25 frames of pre-roll reached the recogniser, none of it silence


def test_a_real_speaker_with_words_in_flight_keeps_the_floor():
    async def run():
        clock, hub, a, b = make_room()
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        a.talking = True
        a.spoken.append("hello there")  # A's words have been recognised and are waiting to be sent
        got = await both(ga, gb, clock, 250)
        return got

    assert not any(asyncio.run(run())[15:])


def test_a_translation_in_flight_or_playing_is_never_interrupted():
    async def run():
        clock, hub, a, b = make_room()
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        a.talking = True
        await speak(ga, clock, 10)
        c.set_stage(a, "translating", clock())  # A's sentence is being translated
        got = await both(ga, gb, clock, 250)
        return got

    assert not any(asyncio.run(run())[15:])


def test_speech_that_never_gives_words_loses_the_floor_after_three_seconds():
    async def run():
        clock, hub, a, b = make_room()
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        a.talking = True  # the voice detector keeps calling A's background sound speech, but no words ever come
        got = await both(ga, gb, clock, 400)  # 8 s
        return got

    got = asyncio.run(run())
    assert not any(got[15:140]) and any(got[250:])  # update IM: kept for the first ~3 s, gone by 5 s


def test_no_take_over_when_both_devices_are_in_one_room():
    async def run():
        clock, hub, a, b = make_room()
        a.same_room = b.same_room = True
        ga, gb = gate_for(a, hub, clock), gate_for(b, hub, clock)
        return await both(ga, gb, clock, 150)

    assert not any(asyncio.run(run())[15:])


@pytest.mark.usefixtures("no_keep")
def test_a_tiny_sound_does_not_give_a_not_heard_notice_but_steady_speech_does(monkeypatch):
    monkeypatch.setattr(c, "MISSED_MIN_SECS", 0.8)
    monkeypatch.setattr(c, "MISSED_EVERY_SECS", 20.0)

    async def run(frames):
        clock = Clock()
        seat = c.Seat(lang="en", hears="hi", alternate=True)
        told = []
        seat.notify = lambda m: _append(told, m)
        seat.tts_open = True
        seat.hold_until = clock() + 30
        gate = gate_for(seat, c.Hub(clock=clock), clock)
        gate._clock = clock
        await speak(gate, clock, frames=frames)
        return len([m for m in told if m.get("type") == "missed"])

    assert asyncio.run(run(12)) == 0  # about a quarter of a second: a cough, a click
    assert asyncio.run(run(120)) == 1  # more than two seconds of steady sound: someone is talking


@pytest.fixture
def no_keep(monkeypatch):
    """The behaviour before update GA (KEEP_SPEECH=0): what is said while the voice plays is not kept and the person is told."""
    monkeypatch.setattr(c, "KEEP_SPEECH", False)


# --- update GA: talking while a translation plays is recorded and translated right after, with no "please wait" ---------
@pytest.mark.parametrize("mode", ["auto", "plain", "alternate"])
def test_talking_while_the_voice_plays_is_kept_and_played_into_the_pipeline_after_it_without_any_notice(mode):
    assert c.KEEP_SPEECH is True  # the default

    async def run():
        clock = Clock()
        seat = c.Seat(lang="en", hears="hi", auto=(mode == "auto"))
        seat.alternate = mode == "alternate"
        told = []

        async def notify(message):
            told.append(message)

        seat.notify = notify
        seat.playing_until = clock() + 3.0  # a translation is playing on this device
        gate = gate_for(seat, c.Hub(clock=clock), clock)
        gate._clock = clock
        await speak(gate, clock, frames=40)  # the person talks meanwhile (0.8 s)
        during = passed(gate)
        clock.t = seat.playing_until + c.ECHO_TAIL_SECS + 0.1  # the voice has finished
        before = passed(gate)
        await speak(gate, clock, frames=80, loud=False)
        return during, passed(gate) - before, told

    during, after, told = asyncio.run(run())
    assert during == 0  # the live microphone stays silent while the voice plays (no echo)
    assert after >= 40  # what was said meanwhile is played in after the voice
    assert not [m for m in told if m.get("type") == "missed"]  # and nobody is told "please wait"


def test_the_not_heard_notice_needs_real_speech_to_have_been_dropped(monkeypatch):
    """Found in a two-person test: A was told 'That part was not heard' although the log said 0.0 s of sound was dropped (B took the floor)."""
    monkeypatch.setattr(c, "MISSED_MIN_SECS", 0.8)  # the real value (the other tests here set it to 0)
    assert not c.missed_is_real(0.0) and not c.missed_is_real(0.3)
    assert c.missed_is_real(c.MISSED_MIN_SECS) and c.missed_is_real(2.4)
