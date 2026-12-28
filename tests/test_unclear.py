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
