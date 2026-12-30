"""Update JJ: close languages are told apart from the whole sentence, never from a word or two (langid.py, bot.py _settle_similar, conversation.pair_language)."""
import asyncio
import types
from collections import deque

import pytest

import bot
import conversation as c
import langid as L


# ---- the words of the whole sentence decide ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("label,text,expect", [
    ("es", "Hola, tengo una cita con el doctor mañana por la mañana, ¿puede usted ayudarme?", "es"),
    ("es", "Olá, tenho uma consulta amanhã e não sei onde fica, você pode me ajudar?", "pt"),  # the recogniser said Spanish, every word that tells is Portuguese
    ("pt", "Hola, tengo una cita mañana y no sé dónde está, ¿puede ayudarme?", "es"),
    ("es", "Ciao, non so dove sia la farmacia, vorrei un caffè e anche un panino", "it"),
    ("it", "Hola, quiero un café y también un bocadillo, muchas gracias", "es"),
    ("ca", "Hola, tinc una cita demà i no sé on és, però molt bé, gràcies", "ca"),
    ("id", "Aku nggak tahu, besok bisa kamu bantu aku sih", "id"),
    ("id", "Saya tak tahu, boleh awak tolong saya esok, kenapa macam ni", "ms"),
    ("ms", "Aku nggak mau, gimana sih kamu, udah dulu ya", "id"),
    ("cs", "Děkuji, kde je nádraží? Já nevím, ale chci jet zítra", "cs"),
    ("cs", "Ďakujem, kde je stanica? Ja neviem, ale chcem ísť zajtra, veľmi pekne", "sk"),
    ("sv", "Jag vet inte, tack, vad är det? Det är mycket bra också", "sv"),
    ("no", "Jeg vet ikke, takk, hva er det? Det er veldig bra også", "no"),
    ("da", "Jeg ved ikke, tak, hvad er det? Det er meget godt også", "da"),
    ("ru", "Дякую, я не знаю де це, але добре, зараз піду", "uk"),
    ("uk", "Спасибо, я не знаю, где это, но хорошо, сейчас пойду", "ru"),
    ("hr", "Hvala, ne znam gdje je to, što želim sutra, vrlo dobro", "hr"),
    ("hr", "Hvala, ne vem kje je to, kaj želim jutri, zelo dobro, tudi lahko", "sl"),
    ("hi", "मेरा नाम प्रिया है और मुझे कल डॉक्टर से मिलना है, क्या आप मदद करेंगे", "hi"),
    ("hi", "माझं नाव प्रिया आहे आणि मला उद्या डॉक्टरकडे जायचे आहे, तुम्ही मदत कराल का", "mr"),
])
def test_the_whole_sentence_names_its_language(label, text, expect):
    v = L.decide(label, text, ("en", "hi") if label in ("hi", "mr") else ())
    assert v.code == expect and v.sure, (v.code, v.sure, v.why)


@pytest.mark.parametrize("text", ["Terima kasih", "ok", "Hola", "Sí", "Da", "No", "Hmm okay", "Si"])
def test_a_word_or_two_that_both_neighbours_have_never_overrules_the_recogniser(text):
    for label in ("es", "pt", "it", "id", "ms", "da", "no", "ru", "uk", "ca"):
        assert L.decide(label, text).code == label, (label, text)


def test_a_single_word_of_only_one_neighbour_is_noticed_but_the_audio_is_read_again_before_it_is_believed():
    v = L.decide("es", "Obrigado")
    assert v.code == "pt" and v.sure  # the word belongs to Portuguese only; _settle_similar still reads the audio again as Portuguese and keeps the old answer if that reads worse


def test_shared_words_count_for_neither_neighbour():
    # "yang dan tidak saya ini itu dengan untuk" are the same word in Indonesian and Malay
    v = L.decide("id", "Saya tidak tahu yang ini dan itu dengan untuk saya", ())
    assert v.code == "id" and not v.sure  # nothing tells them apart: not sure, so the audio is listened to again
    v = L.decide("ms", "Saya tidak tahu yang ini dan itu dengan untuk saya", ())
    assert v.code == "ms"


def test_the_call_pair_and_the_last_sentences_break_a_tie_but_never_beat_a_clear_sentence():
    text = "Saya tidak tahu yang ini dan itu dengan untuk saya"
    assert L.decide("id", text, ("ms", "en"), ["ms", "ms"]).code == "id"  # the label keeps its head start unless the words say otherwise...
    clear = "Aku nggak mau, gimana sih kamu, udah dulu ya"
    assert L.decide("ms", clear, ("ms", "en"), ["ms", "ms", "ms"]).code == "id"  # ...and a sentence full of Indonesian words wins over all of it


# ---- Hindi (and Telugu, Tamil) written in Latin letters ------------------------------------------------------------------------------------

@pytest.mark.parametrize("said,text,pair,expect", [
    ("en", "mera naam Priya hai aur main kal doctor se milna chahti hoon", ("en", "hi"), "hi"),
    ("en", "ok kal milte hain", ("en", "hi"), "hi"),
    ("en", "nenu repu doctor ni kalavali meeru ela unnaru", ("en", "te"), "te"),
    ("en", "I want to go to the market tomorrow morning", ("en", "hi"), "en"),
    ("hi", "please send me the report today and thank you", ("en", "hi"), "en"),  # the label says Hindi, every word that tells is English
    ("en", "okay", ("en", "hi"), "en"),
    ("en", "Hello, my name is Priya and I live in Hyderabad", ("en", "hi"), "en"),
    ("hi", "kal milte hain", ("en", "hi"), "hi"),
])
def test_roman_hindi_is_not_taken_for_english_and_english_is_not_taken_for_hindi(said, text, pair, expect):
    assert c.pair_language(said, text, pair) == expect


def test_a_mixed_sentence_goes_to_the_language_with_more_of_its_own_words():
    assert c.pair_language("en", "kal meeting hai aur main late aaunga please wait", ("en", "hi")) == "hi"
    assert c.pair_language("en", "please tell him that the meeting is at five and kal nahi", ("en", "hi")) == "en"


# ---- the wrapper listens again when the words do not settle it ---------------------------------------------------------------------------------

def _stt(readings, pair=("es", "pt"), recent=()):
    """A recogniser whose answer for each language the audio is read as comes from `readings` {language: (text, avg_logprob)}."""
    s = bot.AutoLanguageGroqSTT.__new__(bot.AutoLanguageGroqSTT)
    s.pair, s.recent, s.calls = pair, deque(recent, maxlen=4), []

    async def call(audio, language):
        s.calls.append(language)
        text, lp = readings[language]
        return types.SimpleNamespace(text=text, segments=[{"avg_logprob": lp, "no_speech_prob": 0.01, "compression_ratio": 1.1, "text": text}], language=language)

    s._call = call
    return s


def _first(text, lp=-0.3, lang="es"):
    return types.SimpleNamespace(text=text, segments=[{"avg_logprob": lp, "no_speech_prob": 0.01, "compression_ratio": 1.1, "text": text}], language=lang)


def test_a_sentence_of_portuguese_words_labelled_spanish_is_read_again_as_portuguese():
    pt = "Olá, tenho uma consulta amanhã e não sei onde fica, você pode me ajudar?"
    s = _stt({"pt": (pt, -0.25), "es": ("hola tengo una consulta mañana", -0.5)})
    r, code = asyncio.run(s._settle_similar(b"", _first(pt, -0.40), "es"))
    assert code == "pt" and r.text == pt and s.calls == ["pt"]


def test_a_sentence_that_the_words_cannot_settle_is_listened_to_again_once_per_candidate_and_the_better_reading_wins():
    text_id = "Saya tidak tahu yang ini dan itu dengan untuk saya"
    s = _stt({"id": (text_id, -0.20), "ms": (text_id, -0.45)}, pair=("en", "hi"))
    r, code = asyncio.run(s._settle_similar(b"", _first(text_id, -0.40, "ms"), "ms"))
    assert code == "id" and sorted(s.calls) == ["id"]


def test_the_recogniser_keeps_its_answer_when_the_other_reading_is_not_clearly_better():
    text = "Saya tidak tahu yang ini dan itu dengan untuk saya"
    s = _stt({"id": (text, -0.40), "ms": (text, -0.41)}, pair=("en", "hi"))
    r, code = asyncio.run(s._settle_similar(b"", _first(text, -0.40, "ms"), "ms"))
    assert code == "ms"


def test_a_tie_goes_to_the_language_the_person_has_just_been_using():
    text = "Saya tidak tahu yang ini dan itu dengan untuk saya"
    s = _stt({"id": (text, -0.40), "ms": (text, -0.40)}, pair=("en", "hi"), recent=["id", "id", "id"])
    r, code = asyncio.run(s._settle_similar(b"", _first(text, -0.40, "ms"), "ms"))
    assert code == "id"


def test_a_one_word_sentence_costs_no_extra_listening_and_follows_the_last_language():
    s = _stt({"pt": ("Obrigado", -0.3), "es": ("Obrigado", -0.3)}, recent=["pt", "pt", "pt"])
    r, code = asyncio.run(s._settle_similar(b"", _first("Obrigado", -0.3, "es"), "es"))
    assert code == "pt"  # the last sentences were Portuguese; one extra read, not one per candidate
    s2 = _stt({"es": ("Hola", -0.3), "pt": ("Hola", -0.3)})
    r, code = asyncio.run(s2._settle_similar(b"", _first("Hola", -0.3, "es"), "es"))
    assert code == "es" and s2.calls == []  # nothing recent to go by: the recogniser's answer stands, no extra call


def test_a_language_with_no_close_neighbour_is_never_listened_to_again():
    s = _stt({"ja": ("こんにちは", -0.2), "en": ("hello", -0.2)}, pair=("ja", "en"))
    r, code = asyncio.run(s._settle_similar(b"", _first("こんにちは、元気ですか", -0.2, "ja"), "ja"))
    assert code == "ja" and s.calls == []


def test_a_failing_second_reading_never_breaks_the_call():
    s = _stt({})
    r, code = asyncio.run(s._settle_similar(b"", _first("Olá, tenho uma consulta amanhã e não sei onde fica", -0.3, "es"), "es"))
    assert code == "es"  # the first answer stands
