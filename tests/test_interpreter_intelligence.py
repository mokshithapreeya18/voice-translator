"""Update JK: what the translator is told besides the words (the other person's last sentence, the words the recogniser was unsure of)."""
import asyncio

import bot
import conversation as c


def _frame(words, text="I want to buy to tickets for tonight"):
    from pipecat.frames.frames import TranscriptionFrame

    return TranscriptionFrame(text, "u", "t", None, result={"channel": {"alternatives": [{"confidence": 0.8, "words": [{"word": w, "confidence": p} for w, p in words]}]}})


def test_only_words_the_recogniser_was_unsure_of_are_listed():
    f = _frame([("I", 0.99), ("want", 0.98), ("to", 0.97), ("buy", 0.95), ("to", 0.4), ("tickets", 0.9), ("for", 0.2), ("tonight", 0.93)])
    assert c.unsure_words(f) == ["to", "for"]
    f2 = _frame([("sun", 0.31), ("is", 0.9), ("sick", 0.95), ("A", 0.1)])
    assert c.unsure_words(f2) == ["sun"]  # a one-letter word is never listed


def test_no_word_scores_or_a_recogniser_without_them_gives_nothing():
    from pipecat.frames.frames import TranscriptionFrame

    assert c.unsure_words(TranscriptionFrame("hello there", "u", "t", None)) == []
    assert c.unsure_words(TranscriptionFrame("hello there", "u", "t", None, result={"channel": {"alternatives": [{}]}})) == []
    assert c.unsure_words(TranscriptionFrame("hello", "u", "t", None, result="garbage")) == []


def test_the_unsure_line_names_only_words_that_are_in_the_sentence():
    p = bot.make_prompt("hi", [], "my sun is sick", None, None, ["sun", "banana"])
    assert p.endswith("<speech>my sun is sick</speech>\n<unsure>sun</unsure>")
    assert "<unsure>" not in bot.make_prompt("hi", [], "my son is sick", None, None, ["sun"])
    assert "<unsure>" not in bot.make_prompt("hi", [], "my son is sick")


def test_the_translator_is_told_what_to_do_with_the_unsure_line_and_the_other_persons_words():
    assert "<unsure>" in bot.SYSTEM_PROMPT and "other person:" in bot.SYSTEM_PROMPT
    p = bot.make_prompt("en", [], "tomorrow", ["what day"], "कब मिलेंगे?")
    assert "other person: कब मिलेंगे?" in p and p.index("other person") < p.index("what day")


def test_the_narrator_keeps_unsure_words_until_the_sentence_is_sent():
    async def run():
        seat = c.Seat(lang="en")
        n = c.Narrator(seat, c.Hub(), "original")

        async def keep(f, direction=None):
            pass

        n.push_frame = keep
        await n.process_frame(_frame([("my", 0.9), ("sun", 0.3), ("is", 0.9), ("sick", 0.9)], "my sun is sick"), None)
        return list(seat.unsure)

    assert asyncio.run(run()) == ["sun"]


def test_a_model_that_echoes_the_new_tags_has_them_removed():
    assert "unsure" in c.WRAPPER_TAGS and "context" in c.WRAPPER_TAGS


def test_the_other_persons_last_sentence_reaches_the_translator_only_in_a_room_and_only_when_recent(monkeypatch):
    class Clock:
        t = 1000.0

        def __call__(self):
            return self.t

    clock = Clock()
    hub = c.Hub(clock=clock)
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM1", a)
    hub.join("ROOM1", b)
    monkeypatch.setattr(bot, "HUB", hub)
    latest = bot.LatestOnly.__new__(bot.LatestOnly)
    latest.seat = a
    assert latest._other_said() is None  # the other person has said nothing yet
    b.last_source, b.last_sent_at = "कब मिलेंगे?", clock.t
    assert latest._other_said() == "कब मिलेंगे?"
    clock.t += latest.OTHER_SAID_SECS + 1
    assert latest._other_said() is None  # too old to be what "tomorrow" answers
    lone = bot.LatestOnly.__new__(bot.LatestOnly)
    lone.seat = c.Seat(lang="en")
    assert lone._other_said() is None  # one device, no room
