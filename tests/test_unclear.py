"""Update IE: when Whisper only guesses, nothing is translated and the person is asked to repeat."""
from types import SimpleNamespace as NS

import bot

C = bot.AutoLanguageGroqSTT


def _resp(text, lp, comp=1.2, lang="ru"):
    return NS(text=text, language=lang, segments=[{"avg_logprob": lp, "compression_ratio": comp, "no_speech_prob": 0.1}])


def test_a_confident_answer_is_kept():
    assert not C.unclear(_resp("Hello, how are you", -0.2, lang="en"), "en", ["en", "te"])


def test_a_guess_in_a_language_nobody_chose_is_not_trusted():
    assert C.unclear(_resp("Салют, читаем.", -0.8), "ru", ["en", "te"])


def test_a_very_unsure_answer_is_not_trusted_even_in_a_chosen_language():
    assert C.unclear(_resp("mumble", -1.3, lang="en"), "en", ["en", "te"])
    assert not C.unclear(_resp("soft but sure", -0.7, lang="en"), "en", ["en", "te"])


def test_looping_text_is_a_guess():
    assert C.unclear(_resp("ha ha ha ha ha ha", -0.3, comp=3.5, lang="en"), "en", ["en", "te"])


def test_empty_text_or_no_segments_is_left_to_the_old_checks():
    assert not C.unclear(NS(text="", language="en", segments=[]), "en", ["en"])


def test_whisper_keeps_more_audio_from_before_the_voice_detector_fired():
    """Update IK: the detector was seen 1.00 s late; Pipecat keeps 1.0 s, so the start was cut. Now 1.6 s."""
    s = C.__new__(C)
    from pipecat.audio.speech_segment_buffer import SpeechSegmentBuffer
    import pipecat.services.groq.stt as g
    s2 = C(api_key="x")
    s2._speech_buffer.set_sample_rate(16000)
    assert s2._speech_buffer._pre_speech_size == int(16000 * 1.6) * 2


import asyncio


def _stt(first_lp, second_lp, pair=("en", "hi")):
    s = C(api_key="x")
    s.pair = pair
    calls = []

    async def fake(audio, language):
        calls.append(language)
        return NS(text="दूसरा", language=language, segments=[{"avg_logprob": second_lp, "compression_ratio": 1.1, "no_speech_prob": 0.1}])

    s._call = fake
    first = NS(text="first", language="en", segments=[{"avg_logprob": first_lp, "compression_ratio": 1.1, "no_speech_prob": 0.1}])
    return s, first, calls


def test_an_unsure_sentence_is_read_again_as_the_other_language_and_the_better_reading_wins():
    s, first, calls = _stt(-0.9, -0.2)
    resp, lang = asyncio.run(s._recheck_pair(b"", first, "en"))
    assert calls == ["hi"] and lang == "hi" and resp.text == "दूसरा"


def test_a_confident_sentence_costs_no_second_reading():
    s, first, calls = _stt(-0.2, -0.1)
    resp, lang = asyncio.run(s._recheck_pair(b"", first, "en"))
    assert calls == [] and lang == "en" and resp.text == "first"


def test_the_second_reading_must_be_clearly_better():
    s, first, calls = _stt(-0.6, -0.55)
    resp, lang = asyncio.run(s._recheck_pair(b"", first, "en"))
    assert calls == ["hi"] and lang == "en" and resp.text == "first"


def test_a_forced_reading_that_is_only_better_than_a_bad_one_is_not_used():
    # real log: English at -0.75, forced Telugu at -0.40 was nonsense. Better than the first is not enough: it must be good itself.
    s, first, calls = _stt(-0.75, -0.40)
    resp, lang = asyncio.run(s._recheck_pair(b"", first, "en"))
    assert calls == ["hi"] and lang == "en" and resp.text == "first"
