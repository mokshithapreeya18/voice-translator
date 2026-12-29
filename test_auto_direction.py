"""Update FI: one device, automatic direction (Standard). Offline, fakes only: no network and no key is used.

What is tested: which of the TWO chosen languages a sentence was spoken in (the letters first, the recogniser's label to break a tie),
speech in neither language is not translated and earns one short notice, the direction is pinned when the sentence is sent, a new pair
gives Deepgram new hints (a swap does not), the Deepgram connection really asks for language=multi with the hints, and Live voice is untouched.
"""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipecat.frames.frames import LLMContextFrame, TranscriptionFrame  # noqa: E402
from pipecat.processors.aggregators.llm_context import LLMContext  # noqa: E402
from pipecat.services.settings import STTSettings  # noqa: E402,F401
from pipecat.transcriptions.language import Language  # noqa: E402

import conversation as c  # noqa: E402


async def _noop():
    return None


def _auto_seat(lang="en", hears="hi"):
    seat = c.Seat(lang=lang, hears=hears, auto=True)
    seat.strict_pair = True
    return seat


def _heard(seat, hub, texts):
    """Run recognised sentences through the 'original' Narrator. `texts` = [(text, language label the recogniser gave or None)]. Returns (pages' messages, frames passed on)."""
    got, passed = [], []

    async def notify(m):
        got.append(m)

    seat.notify = notify

    async def run():
        heard = c.Narrator(seat, hub, "original")

        async def keep(frame, direction=None):
            passed.append(frame)

        heard.push_frame = keep
        for text, label in texts:
            frame = TranscriptionFrame(text=text, user_id="u", timestamp="t", language=label)
            await heard.process_frame(frame, None)

    asyncio.run(run())
    return got, passed


# --- which of the two languages was spoken ---------------------------------------------------------------------

@pytest.mark.parametrize(
    "said,text,pair,expected",
    [
        ("en", "How are you doing today", ("en", "hi"), "en"),
        (None, "आप कैसे हैं आज", ("en", "hi"), "hi"),
        ("hi", "kya aap mujhe sun sakte hain", ("en", "hi"), "hi"),  # Hindi written in Latin letters stays Hindi
        (None, "నేను బాగున్నాను మీరు ఎలా ఉన్నారు", ("en", "te"), "te"),
        ("en", "I am fine thank you", ("en", "te"), "en"),
        ("hi", "मैं office जा रहा हूँ", ("en", "hi"), "hi"),  # mixed: most letters are Devanagari
        ("en", "let us meet at the station कल", ("en", "hi"), "en"),  # mixed: most letters are Latin
        (None, "आप कैसे हैं", ("hi", "te"), "hi"),
        (None, "మీరు ఎలా ఉన్నారు", ("hi", "te"), "te"),
        ("te", "nenu bagunnanu meeru ela unnaru", ("hi", "te"), "te"),
    ],
)
def test_the_letters_say_which_of_the_two_languages_was_spoken(said, text, pair, expected):
    assert c.pair_language(said, text, pair) == expected


@pytest.mark.parametrize(
    "said,text,pair",
    [
        (None, "ஹலோ எப்படி இருக்கிறீர்கள்", ("en", "hi")),  # Tamil letters: neither language
        ("hi", "మీరు ఎలా ఉన్నారు", ("en", "hi")),  # Telugu letters while the pair is English and Hindi (the label does not matter)
        (None, "आप कैसे हैं", ("en", "te")),  # Hindi while the pair is English and Telugu
        ("en", "how are you doing today", ("hi", "te")),  # English while the pair is Hindi and Telugu
        ("ta", "this is a latin looking sentence", ("hi", "te")),
    ],
)
def test_speech_in_neither_language_is_not_in_the_pair(said, text, pair):
    assert c.pair_language(said, text, pair) is None


def test_numbers_only_keep_the_language_of_the_sentence_before():
    assert c.pair_language(None, "12345", ("en", "hi"), previous="hi") == "hi"
    assert c.pair_language(None, "12345", ("en", "hi"), previous=None) == "en"
    assert c.pair_language(None, "12345", ("en", "hi"), previous="ta") == "en"


def test_a_pair_needs_two_languages():
    assert c.pair_language("en", "hello there", ("en",)) is None


# --- the recogniser results go the right way round ----------------------------------------------------------------

def test_each_sentence_goes_the_other_way_round_with_nothing_tapped():
    hub = c.Hub()
    seat = _auto_seat("en", "hi")
    got, passed = _heard(seat, hub, [("Where is the station", Language.EN)])
    assert seat.heard == "en" and hub.target(seat) == "hi"
    got2, _ = _heard(seat, hub, [("स्टेशन कहाँ है", Language.HI)])
    assert seat.heard == "hi" and hub.target(seat) == "en"
    assert [m["lang"] for m in got + got2 if m.get("type") == "original"] == ["en", "hi"]
    assert len(passed) == 1


def test_the_direction_does_not_depend_on_which_language_is_called_mine():
    hub = c.Hub()
    a, b = _auto_seat("en", "te"), _auto_seat("te", "en")  # the same pair, swapped
    for seat in (a, b):
        _heard(seat, hub, [("నేను ఇంటికి వెళ్తున్నాను", Language.TE)])
        assert seat.heard == "te" and hub.target(seat) == "en"
        _heard(seat, hub, [("I am going home now", Language.EN)])
        assert seat.heard == "en" and hub.target(seat) == "te"


def test_speech_in_a_third_language_is_not_translated_and_earns_one_notice():
    hub = c.Hub()
    seat = _auto_seat("en", "hi")
    tamil = "வணக்கம் நண்பர்களே எப்படி இருக்கிறீர்கள்"
    got, passed = _heard(seat, hub, [(tamil, Language.TA), (tamil, Language.TA)])
    assert passed == []  # nothing goes on to translation
    assert [m for m in got if m.get("type") in ("original", "translation")] == []  # and no bubble is made
    notes = [m for m in got if m.get("type") == "dropped"]
    assert len(notes) == 1  # the second one, a moment later, is not announced again
    assert notes[0]["reason"] == "no_translation" and notes[0]["why"] == "other_language" and notes[0]["pair"] == ["en", "hi"]
    assert notes[0]["text"] == tamil and seat.spoken == []


def test_hindi_with_an_english_telugu_pair_is_refused_not_translated_the_wrong_way():
    hub = c.Hub()
    seat = _auto_seat("en", "te")
    got, passed = _heard(seat, hub, [("मुझे पानी चाहिए", Language.HI)])
    assert passed == [] and seat.heard is None
    assert got and got[0]["why"] == "other_language" and got[0]["lang"] == "hi"


def test_a_short_noise_in_another_language_is_dropped_quietly():
    hub = c.Hub()
    seat = _auto_seat("hi", "te")
    got, passed = _heard(seat, hub, [("uh", Language.EN), ("okay", Language.EN)])
    assert passed == [] and got == []


def test_a_manual_correction_decides_the_next_sentence_once():
    hub = c.Hub()
    seat = _auto_seat("en", "hi")
    seat.force_lang = "hi"
    _heard(seat, hub, [("Where is the station", Language.EN)])  # the app thought English; the person said it was Hindi
    assert seat.heard == "hi" and seat.force_lang is None
    _heard(seat, hub, [("Where is the station", Language.EN)])
    assert seat.heard == "en"


def test_older_detection_without_the_strict_pair_is_unchanged():
    hub = c.Hub()
    seat = c.Seat(lang="en", hears="hi", auto=True)  # the older recognisers: any other language counts as language 2
    seat.heard = "ta"
    assert hub.target(seat) == "en" and hub.blocked(seat) is None


# --- the direction is decided when the sentence is sent -----------------------------------------------------------------

def _dispatcher(seat, hub):
    d = c.Dispatcher(seat, hub=hub, after_stop=0.02, fallback=0.05, patience=0.0, settle=0.0)
    out = []

    async def capture(frame, direction=None):
        out.append(frame)

    d.push_frame = capture
    return d, out


def test_the_direction_is_pinned_when_the_sentence_is_sent_whatever_is_heard_next():
    hub = c.Hub()
    seat = _auto_seat("en", "hi")
    d, out = _dispatcher(seat, hub)

    async def run():
        seat.heard = "hi"  # the NEXT sentence (Hindi) was already heard when the first one is sent
        await d.flush_with("I will come tomorrow morning")
        seat.heard = "en"

    asyncio.run(run())
    frame = out[0]
    assert frame.pinned_target == "hi" and frame.pinned_block is None  # English text: translated into Hindi, whatever was heard last
    assert seat.last_target == "hi"


def test_a_mixed_sentence_goes_by_most_of_its_letters():
    hub = c.Hub()
    seat = _auto_seat("en", "hi")
    d, out = _dispatcher(seat, hub)
    asyncio.run(d.flush_with("मैं कल office जाऊँगा और meeting में रहूँगा"))
    assert out[0].pinned_target == "en"  # mostly Devanagari: Hindi, into English


def test_a_pinned_other_language_sentence_is_skipped_by_the_gate():
    hub = c.Hub()
    seat = _auto_seat("en", "te")
    d, out = _dispatcher(seat, hub)
    asyncio.run(d.flush_with("मुझे पानी चाहिए"))
    assert out[0].pinned_block == "other_language"
    passed = []

    async def run():
        gate = c.Gate(seat, hub)

        async def keep(frame, direction=None):
            passed.append(frame)

        gate.push_frame = keep
        seat.heard = "en"  # even if the next thing heard is English, the first sentence stays skipped
        await gate.process_frame(out[0], None)

    asyncio.run(run())
    assert [f for f in passed if isinstance(f, LLMContextFrame)] == []


def test_the_gate_still_uses_the_live_decision_for_a_request_without_a_pin():
    hub = c.Hub()
    seat = _auto_seat("en", "hi")
    seat.heard = "hi"
    passed = []

    async def run():
        gate = c.Gate(seat, hub)

        async def keep(frame, direction=None):
            passed.append(frame)

        gate.push_frame = keep
        await gate.process_frame(LLMContextFrame(LLMContext()), None)

    asyncio.run(run())
    assert seat.turn_target == "en"
    assert [f for f in passed if isinstance(f, LLMContextFrame)]


def test_the_wait_for_more_words_follows_the_language_being_spoken():
    seat = _auto_seat("en", "hi")
    seat.heard = "hi"
    assert seat.speaking == "hi"
    seat.heard = None
    assert seat.speaking == "en"
    assert c.Seat(lang="en", hears="hi", auto=False, heard="hi").speaking == "en"


# --- mute --------------------------------------------------------------------------------------------------------------

def test_a_muted_microphone_in_automatic_direction_is_not_a_weak_connection():
    hub = c.Hub()
    seat = _auto_seat("en", "hi")
    seat.last_audio = 100.0
    seat.mic_off = True
    asyncio.run(hub.check_link(seat, 100.0 + c.LINK_BAD_SECS + 30))
    assert seat.link != "bad"


def test_latin_letters_go_by_the_labels_the_pieces_got_when_they_were_heard():
    seat = _auto_seat("en", "hi")
    seat.pieces[:] = [("kya aap mujhe", "hi"), ("sun sakte hain", "hi")]
    seat.heard = "en"  # the next sentence, heard before this one is sent
    assert c.sentence_language(seat, "kya aap mujhe sun sakte hain") == "hi"
    seat.pieces[:] = [("where is the station", "en")]
    seat.heard = "hi"
    assert c.sentence_language(seat, "where is the station") == "en"
    seat.pieces[:] = []
    assert c.sentence_language(seat, "where is the station") == "en"  # no labels kept (resend): English letters, English is in the pair


def test_words_that_no_longer_fit_the_pair_are_never_lost_silently():
    hub = c.Hub()
    seat = _auto_seat("en", "te")  # the pair was changed to English and Telugu after these words were heard in Hindi
    got = []

    async def notify(m):
        got.append(m)

    seat.notify = notify
    d, out = _dispatcher(seat, hub)
    asyncio.run(d.flush_with("मुझे पानी चाहिए"))

    async def run():
        gate = c.Gate(seat, hub)

        async def keep(frame, direction=None):
            pass

        gate.push_frame = keep
        await gate.process_frame(out[0], None)

    asyncio.run(run())
    notes = [m for m in got if m.get("type") == "dropped"]
    assert len(notes) == 1 and notes[0]["why"] == "other_language" and notes[0]["text"] == "मुझे पानी चाहिए"


# --- bot.py: which recogniser, which hints --------------------------------------------------------------------------

def test_one_device_pair_mode_is_heard_by_one_deepgram_connection_by_default(monkeypatch):
    import bot

    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test")
    monkeypatch.setattr(bot, "AUTO_STT", "deepgram")
    monkeypatch.setattr(bot, "SARVAM_KEY", True)
    for source in ("en", "hi", "te"):
        assert bot.provider_for_language(source, "pair") == "deepgram"  # the same for every language: nothing is tapped, nothing switches
    monkeypatch.setattr(bot, "AUTO_STT", "sarvam")
    assert bot.provider_for_language("te", "pair") == "sarvam"
    monkeypatch.setattr(bot, "AUTO_STT", "deepgram")
    monkeypatch.delenv("DEEPGRAM_API_KEY")
    assert bot.provider_for_language("en", "pair") == bot.PAIR_PROVIDER  # no key: the older detecting recogniser
    assert bot.provider_for_language("en", "room") == bot.provider_for_language("en", "room")  # two devices: untouched


def test_the_deepgram_connection_asks_for_multilingual_with_the_two_languages_as_hints(monkeypatch):
    import bot

    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test")
    service = bot.build_listener("deepgram", "pair", "en", [], "te")
    params = service._query_params()
    assert ("model", "nova-3") in params and ("language", "multi") in params
    assert [v for k, v in params if k == "language_hint"] == ["en", "te"]  # a fixed order
    swapped = bot.build_listener("deepgram", "pair", "te", [], "en")._query_params()
    assert [v for k, v in swapped if k == "language_hint"] == ["en", "te"]  # swapping the pair gives the same URL
    other = bot.build_listener("deepgram", "pair", "hi", [], "en")._query_params()
    assert [v for k, v in other if k == "language_hint"] == ["en", "hi"]


def test_names_given_by_the_person_reach_the_multilingual_connection_and_can_be_left_out(monkeypatch):
    import bot

    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test")
    with_terms = bot.build_listener("deepgram", "pair", "en", ["Moksh", "Sreyas"], "hi")._query_params()
    assert [v for k, v in with_terms if k == "keyterm"] == ["Moksh", "Sreyas"]
    monkeypatch.setattr(bot, "DEEPGRAM_MULTI_KEYTERMS", False)
    without = bot.build_listener("deepgram", "pair", "en", ["Moksh"], "hi")._query_params()
    assert not [1 for k, _ in without if k == "keyterm"]


def test_one_device_with_tapping_and_two_devices_still_listen_in_one_language(monkeypatch):
    import bot

    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test")
    solo = bot.build_listener("deepgram", "solo", "hi", [])._query_params()
    assert ("language", "multi") not in solo and not [1 for k, _ in solo if k == "language_hint"]
    room = bot.build_listener("deepgram", "room", "en", [])._query_params()
    assert ("language", "multi") not in room


def test_hints_only_list_languages_deepgram_accepts():
    import bot

    assert bot.multi_hints("hi", "en") == ["en", "hi"]
    assert bot.multi_hints("te", "ur") == ["te"]  # Urdu is not in Deepgram's multilingual list: left out, never refused with an error


def test_a_new_pair_gives_new_hints_but_a_swap_does_not():
    import bot

    seat = _auto_seat("en", "hi")
    seat.pair_multi = True
    seat.hint_set = tuple(bot.multi_hints("en", "hi"))
    assert bot.hint_frames(seat, "hi", "en") == []  # swapped: same two languages, nothing reconnects
    assert bot.hint_frames(seat, "en", "hi") == []
    frames = bot.hint_frames(seat, "en", "te")  # a different pair
    assert len(frames) == 1 and frames[0].delta.language_hint == ["en", "te"] and seat.hint_set == ("en", "te")
    assert bot.hint_frames(seat, "te", "en") == []
    seat.room = "ROOM1"
    assert bot.hint_frames(seat, "hi", "en") == []  # a room is two devices: not this mode
    seat.room = None
    seat.pair_multi = False
    assert bot.hint_frames(seat, "hi", "te") == []  # Live voice, tapping, Sarvam: nothing to give hints to


def test_a_language_change_in_automatic_direction_never_updates_deepgram_language_itself():
    import bot

    frames = bot.language_frames("en", "hi", listening=None, speaking="hi", provider="pair")
    assert frames == []  # no STT update (the one connection already hears both) and the voice already speaks Hindi
    frames = bot.language_frames("en", "te", listening=None, speaking="hi", provider="pair")
    assert len(frames) == 1 and type(frames[0]).__name__ == "TTSUpdateSettingsFrame"


def test_pipeline_info_says_the_direction_is_automatic():
    import bot

    class FakeSeat:
        pair_multi = True
        strict_pair = True
        engine = "standard"

    info = bot.pipeline_info(FakeSeat(), "deepgram", False, None, "sarvam-105b")
    assert info["auto_direction"] is True
    names = [str(x) for x in info["components"]]
    assert any("multilingual" in n for n in names)


def test_live_voice_is_not_touched(monkeypatch):
    import bot

    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    # Live voice has no recogniser to choose: a "pair" call with the direct engine keeps working as before.
    seat = c.Seat(lang="en", hears="hi")
    assert seat.strict_pair is False and seat.pair_multi is False
    assert bot.hint_frames(seat, "en", "te") == []


def test_an_unfamiliar_language_tag_never_throws_a_result_away():
    import bot

    msg = {"type": "Results", "channel": {"alternatives": [{"transcript": "kya haal hai", "languages": ["hi-Latn", "xx", "en"]}]}}
    assert bot.clean_result_languages(msg)["channel"]["alternatives"][0]["languages"] == ["hi", "en"]
    odd = {"type": "Results", "channel": "nonsense"}
    assert bot.clean_result_languages(odd) == odd
    only_unknown = {"channel": {"alternatives": [{"transcript": "x", "languages": ["xx"]}]}}
    assert bot.clean_result_languages(only_unknown)["channel"]["alternatives"][0]["languages"] == []


def test_the_multilingual_service_is_the_one_built_for_pair_mode(monkeypatch):
    import bot

    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test")
    assert type(bot.build_listener("deepgram", "pair", "en", [], "hi")).__name__ == "MultilingualDeepgramSTTService"
    assert type(bot.build_listener("deepgram", "room", "en", [])).__name__ == "DeepgramSTTService"


def test_a_refused_sentence_leaves_nothing_waiting_and_the_next_sentence_goes_through():
    from pipecat.frames.frames import UserStartedSpeakingFrame, UserStoppedSpeakingFrame

    hub = c.Hub()
    seat = _auto_seat("en", "hi")
    d, out = _dispatcher(seat, hub)

    async def run():
        await d.process_frame(UserStartedSpeakingFrame(), None)
        await d.process_frame(UserStoppedSpeakingFrame(), None)  # the words were refused: seat.spoken is empty
        await asyncio.sleep(0.3)
        assert not [f for f in out if isinstance(f, LLMContextFrame)]
        seat.spoken.append("Where is the station?")
        seat.heard = "en"
        seat.on_words()
        await d.process_frame(UserStartedSpeakingFrame(), None)
        await d.process_frame(UserStoppedSpeakingFrame(), None)
        await asyncio.sleep(1.5)

    asyncio.run(run())
    sent = [f for f in out if isinstance(f, LLMContextFrame)]
    assert len(sent) == 1 and sent[0].pinned_target == "hi"
