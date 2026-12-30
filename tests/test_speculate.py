"""Update JL: translating the partial text early (off unless SPECULATE=1)."""
import asyncio

import bot
import conversation as c
import speculate as sp


def run(coro):
    return asyncio.run(coro)


def test_norm_ignores_case_and_punctuation():
    assert sp.norm("Hello, there!") == sp.norm("hello  there") == "hello there"


def test_same_words_reuse_the_early_translation_and_other_words_do_not():
    async def go():
        seen = []

        async def tr(text, target):
            seen.append(text)
            return f"T:{text}"

        s = sp.Speculator(tr, wait=0.01, min_words=3)
        s.hear("I want two tickets", "hi")
        await asyncio.sleep(0.05)
        assert await s.take("I want two tickets.", "hi") == "T:I want two tickets"
        assert await s.take("I want two tickets", "hi") is None  # used once
        s.hear("I want two tickets", "hi")
        await asyncio.sleep(0.05)
        assert await s.take("I want three tickets", "hi") is None  # the person said something else
        assert await s.take("I want two tickets", "te") is None  # another language
        return seen

    assert len(run(go())) == 2


def test_a_partial_that_keeps_changing_is_only_translated_when_it_settles():
    async def go():
        seen = []

        async def tr(text, target):
            seen.append(text)
            return "x"

        s = sp.Speculator(tr, wait=0.05, min_words=2)
        for t in ("I want", "I want two", "I want two tickets"):
            s.hear(t, "hi")
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.15)
        return seen

    assert run(go()) == ["I want two tickets"]


def test_short_text_a_final_text_and_failures_start_or_use_nothing():
    async def go():
        async def boom(text, target):
            raise RuntimeError("x")

        s = sp.Speculator(boom, wait=0.01, min_words=4)
        s.hear("hi there", "hi")
        await asyncio.sleep(0.05)
        assert s.calls == 0
        s.hear("I want two tickets", "hi")
        s.final()  # the final arrived before the guess started
        await asyncio.sleep(0.05)
        assert s.calls == 0
        s.hear("I want two tickets", "hi")
        await asyncio.sleep(0.05)
        assert await s.take("I want two tickets", "hi") is None  # the call failed: the normal path translates it

    run(go())


def test_a_slow_guess_is_waited_for_only_a_moment():
    async def go():
        async def slow(text, target):
            await asyncio.sleep(2)
            return "late"

        s = sp.Speculator(slow, wait=0.01, min_words=2)
        s.hear("I want tickets", "hi")
        await asyncio.sleep(0.05)
        return await s.take("I want tickets", "hi", timeout=0.1)

    assert run(go()) is None


def _latest(seat, early):
    class Spec:
        async def take(self, text, target, timeout=0.5):
            return early

    seat.spec = Spec()
    latest = bot.LatestOnly(seat, merge=False)
    out = []

    async def keep(frame, direction=None):
        out.append(frame)

    latest.push_frame = keep
    return latest, out


def _ctx(text):
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.frames.frames import LLMContextFrame

    ctx = LLMContext()
    ctx.add_message({"role": "user", "content": f"<speech>{text}</speech>"})
    return LLMContextFrame(ctx)


def test_a_ready_translation_replaces_the_model_call_with_the_frames_the_model_would_send():
    from pipecat.frames.frames import LLMFullResponseEndFrame, LLMFullResponseStartFrame, LLMTextFrame

    async def go(early):
        seat = c.Seat(lang="en")
        seat.turn_target = "hi"
        latest, out = _latest(seat, early)
        await latest.process_frame(_ctx("I want two tickets for tonight"), None)
        return [type(f).__name__ for f in out if "Start" in type(f).__name__ or "Text" in type(f).__name__ or "End" in type(f).__name__ or "LLMContext" in type(f).__name__], seat

    names, seat = run(go("मुझे दो टिकट चाहिए"))
    assert names[-3:] == ["LLMFullResponseStartFrame", "LLMTextFrame", "LLMFullResponseEndFrame"] and "LLMContextFrame" not in names
    assert seat.targets == ["hi"]  # the same bookkeeping as a real answer
    names, _ = run(go(None))
    assert names[-1] == "LLMContextFrame"  # no early answer: the normal request goes to the model


def test_off_by_default_and_the_narrator_feeds_partial_text_to_the_speculator():
    assert bot.SPECULATE is False
    assert getattr(c.Seat(lang="en"), "spec", "missing") is None


def test_the_narrator_hands_partial_text_to_the_speculator_and_the_final_cancels_the_wait():
    from pipecat.frames.frames import InterimTranscriptionFrame, TranscriptionFrame

    async def go():
        seat = c.Seat(lang="en")
        seat.turn_target = "hi"
        calls = []

        class Spec:
            def hear(self, text, target):
                calls.append(("hear", text, target))

            def final(self):
                calls.append(("final",))

        seat.spec = Spec()
        n = c.Narrator(seat, c.Hub(), "original")

        async def keep(f, direction=None):
            pass

        n.push_frame = keep
        await n.process_frame(InterimTranscriptionFrame("I want two tickets", "u", "t", None), None)
        await n.process_frame(TranscriptionFrame("I want two tickets.", "u", "t", None), None)
        return calls

    assert run(go()) == [("hear", "I want two tickets", "hi"), ("final",)]
