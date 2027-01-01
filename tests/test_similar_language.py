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


# ---- update KA: Telugu, Hindi or Tamil written in Latin letters and labelled English ---------------------------------------------------------------

def test_a_short_telugu_sentence_written_in_latin_letters_is_read_again_as_telugu():
    s = _stt({"en": ("Em chey.", -0.60), "te": ("\u0c0f\u0c02 \u0c1a\u0c47\u0c2f\u0c3f.", -0.30)}, pair=("te", "en"))
    r, code = asyncio.run(s._settle_similar(b"", _first("Em chey.", -0.60, "en"), "en"))
    assert code == "te" and "te" in s.calls  # two words, no Telugu word the list knew: the audio is read again and the Telugu reading wins


def test_a_one_word_telugu_question_is_read_again_too():
    s = _stt({"en": ("Baagunnaava?", -0.55), "te": ("\u0c2c\u0c3e\u0c17\u0c41\u0c28\u0c4d\u0c28\u0c3e\u0c35\u0c3e?", -0.25)}, pair=("te", "en"))
    r, code = asyncio.run(s._settle_similar(b"", _first("Baagunnaava?", -0.55, "en"), "en"))
    assert code == "te"


def test_a_language_used_a_moment_ago_counts_even_when_it_is_not_in_the_pair():
    s = _stt({"en": ("Nuvvem chesthunnavu?", -0.60), "te": ("\u0c28\u0c41\u0c35\u0c4d\u0c35\u0c47\u0c02 \u0c1a\u0c47\u0c38\u0c4d\u0c24\u0c41\u0c28\u0c4d\u0c28\u0c3e\u0c35\u0c41?", -0.30)}, pair=("en", "hi"), recent=["te", "te"])
    r, code = asyncio.run(s._settle_similar(b"", _first("Nuvvem chesthunnavu?", -0.60, "en"), "en"))
    assert code == "te"


def test_plain_english_is_never_read_again_as_telugu():
    for said in ("Good morning.", "Where is the nearest railway station?", "Yes.", "Thank you", "My flight leaves at six"):
        s = _stt({"en": (said, -0.3), "te": ("x", -0.3)}, pair=("te", "en"))
        r, code = asyncio.run(s._settle_similar(b"", _first(said, -0.30, "en"), "en"))
        assert code == "en" and "te" not in s.calls, said


def test_the_everyday_english_check_flags_latin_letter_indian_sentences_and_no_english_one():
    for said in ("Em chey.", "Ela unnavu?", "Baagunnaava?", "Yaar pesuraangala?", "Aap kaise hain", "Mera naam Priya hai"):
        assert L.looks_unenglish(said), said
    for said in ("Good morning.", "Sure", "Okay.", "Jeevitha is speaking.", "Two tickets to Hyderabad", "Take this mistake again here."):
        assert not L.looks_unenglish(said), said


def test_every_language_with_its_own_script_is_read_again_when_it_comes_back_as_english_letters():
    import languages as LG
    own = [c for c, v in LG.LANGUAGES.items() if c != "en" and v.get("script") not in (None, "latin")]
    assert len(own) >= 15
    for code in own:
        s = _stt({"en": ("Em chey.", -0.60), code: ("native " + code, -0.30)}, pair=(code, "en"))
        r, got = asyncio.run(s._settle_similar(b"", _first("Em chey.", -0.60, "en"), "en"))
        assert got == code and r.text == "native " + code, code
        s2 = _stt({"en": ("Em chey.", -0.60), code: ("native " + code, -0.30)}, pair=("en", "en"), recent=[code, code])  # not in the call, but used a moment ago
        r, got = asyncio.run(s2._settle_similar(b"", _first("Em chey.", -0.60, "en"), "en"))
        assert got == code, code


def test_english_stays_english_when_it_is_clearly_the_better_reading():
    s = _stt({"en": ("Rhythm Hmm", -0.10), "te": ("x", -0.90)}, pair=("te", "en"))
    r, code = asyncio.run(s._settle_similar(b"", _first("Rhythm Hmm", -0.10, "en"), "en"))
    assert code == "en"


# ---- update KG: found with real speech on 1 Jan 2027 (Telugu written in Hindi letters) ------------------------------------------------------

TE = "\u0c28\u0c3e\u0c15\u0c41 \u0c12\u0c15 \u0c15\u0c2a\u0c4d\u0c2a\u0c41 \u0c1f\u0c40 \u0c15\u0c3e\u0c35\u0c3e\u0c32\u0c3f"
TE_IN_HINDI_LETTERS = "\u0928\u093e\u0915\u0941 \u0913\u0915 \u0915\u092a\u094d\u092a\u0942 \u091f\u0940 \u0915\u093e\u0935\u0932\u0940"
REAL_HINDI = "\u092e\u0941\u091d\u0947 \u090f\u0915 \u0915\u092a \u091a\u093e\u092f \u091a\u093e\u0939\u093f\u090f"


def test_telugu_written_in_hindi_letters_right_after_telugu_is_read_again_as_telugu():
    s = _stt({"te": (TE, -0.07), "hi": (TE_IN_HINDI_LETTERS, -0.13)}, pair=("en", "hi"), recent=("te", "te"))
    r, code = asyncio.run(s._settle_similar(b"", _first(TE_IN_HINDI_LETTERS, -0.13, "hi"), "hi"))
    assert code == "te" and r.text == TE and s.calls == ["te"]


def test_real_hindi_right_after_telugu_stays_hindi_when_the_telugu_reading_is_not_surer():
    s = _stt({"te": ("\u0c2e\u0c41\u0c1d\u0c47 \u0c0f\u0c15 \u0c15\u0c2a\u0c4d \u0c1a\u0c3e\u0c2f\u0c4d", -0.15), "hi": (REAL_HINDI, -0.08)}, pair=("en", "hi"), recent=("te", "te"))
    r, code = asyncio.run(s._settle_similar(b"", _first(REAL_HINDI, -0.08, "hi"), "hi"))
    assert code == "hi" and r.text == REAL_HINDI


def test_hindi_with_hindi_marker_words_is_never_listened_to_again_as_telugu():
    said = "\u0906\u092a \u0915\u0948\u0938\u0947 \u0939\u0948\u0902"
    s = _stt({"te": ("x", -0.01), "hi": (said, -0.2)}, pair=("en", "hi"), recent=("te",))
    r, code = asyncio.run(s._settle_similar(b"", _first(said, -0.2, "hi"), "hi"))
    assert code == "hi" and "te" not in s.calls


def test_hindi_without_any_telugu_before_it_is_left_alone():
    s = _stt({"te": (TE, 0.0), "hi": (TE_IN_HINDI_LETTERS, -0.2)}, pair=("en", "hi"), recent=("hi", "hi"))
    r, code = asyncio.run(s._settle_similar(b"", _first(TE_IN_HINDI_LETTERS, -0.2, "hi"), "hi"))
    assert code == "hi" and "te" not in s.calls


def test_an_english_label_on_words_written_in_another_script_is_read_again_in_the_language_used_a_moment_ago():
    s = _stt({"en": (TE_IN_HINDI_LETTERS, -0.5), "te": (TE, -0.2), "hi": (TE_IN_HINDI_LETTERS, -0.4)}, pair=("en", "hi"), recent=("te",))
    r, code = asyncio.run(s._settle_similar(b"", _first(TE_IN_HINDI_LETTERS, -0.5, "en"), "en"))
    assert code == "te" and s.calls[0] == "te"
