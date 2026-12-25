"""The languages the app offers, in one place.

For each language: its code, its name in English and in its own script, how the translation must be written (so the
model uses the right script), the script itself (used to tell languages apart from the letters), the free Edge voice
used when Cartesia is unavailable, and whether Deepgram's live (streaming) recogniser is trusted for it.

The last flag matters because two devices use Deepgram when they can (it recognises while the person is still
talking). For a language that is not marked, the call uses Whisper on Groq instead, which knows all of them but starts
after each pause. The flag errs on the side of caution: a language is marked when Deepgram's models page (read 26 Dec 2026) lists it for Nova-3.
The page says Nova-3 works in batch or streaming but does not mark each language: streaming per language is not proven. Set DEEPGRAM_LANGS (comma separated codes) to override.

The page has the same list in frontend/src/languages.js; a test keeps the two in step.
"""
import os
import unicodedata

from pipecat.transcriptions.language import Language

# code, English name, own name, Pipecat Language, how the translation is written, script, Edge voice, Deepgram live
_ROWS = [
    ("en", "English", "English", Language.EN, "English", "latin", "en-US-AvaNeural", True),
    ("hi", "Hindi", "हिन्दी", Language.HI, "Hindi in Devanagari script", "devanagari", "hi-IN-SwaraNeural", True),
    ("te", "Telugu", "తెలుగు", Language.TE, "Telugu in Telugu script", "telugu", "te-IN-ShrutiNeural", True),
    ("ta", "Tamil", "தமிழ்", Language.TA, "Tamil in Tamil script", "tamil", "ta-IN-PallaviNeural", True),
    ("bn", "Bengali", "বাংলা", Language.BN, "Bengali in Bengali script", "bengali", "bn-IN-TanishaaNeural", True),
    ("mr", "Marathi", "मराठी", Language.MR, "Marathi in Devanagari script", "devanagari", "mr-IN-AarohiNeural", True),
    ("gu", "Gujarati", "ગુજરાતી", Language.GU, "Gujarati in Gujarati script", "gujarati", "gu-IN-DhwaniNeural", True),
    ("kn", "Kannada", "ಕನ್ನಡ", Language.KN, "Kannada in Kannada script", "kannada", "kn-IN-SapnaNeural", True),
    ("ml", "Malayalam", "മലയാളം", Language.ML, "Malayalam in Malayalam script", "malayalam", "ml-IN-SobhanaNeural", True),
    ("pa", "Punjabi", "ਪੰਜਾਬੀ", Language.PA, "Punjabi in Gurmukhi script", "gurmukhi", "pa-IN-VaaniNeural", False),
    ("or", "Odia", "ଓଡ଼ିଆ", Language.OR, "Odia in Odia script", "odia", "or-IN-SubhasiniNeural", False),
    ("ur", "Urdu", "اردو", Language.UR, "Urdu in Urdu script", "arabic", "ur-IN-GulNeural", True),
    ("es", "Spanish", "Español", Language.ES, "Spanish", "latin", "es-ES-ElviraNeural", True),
    ("fr", "French", "Français", Language.FR, "French", "latin", "fr-FR-DeniseNeural", True),
    ("de", "German", "Deutsch", Language.DE, "German", "latin", "de-DE-KatjaNeural", True),
    ("it", "Italian", "Italiano", Language.IT, "Italian", "latin", "it-IT-ElsaNeural", True),
    ("pt", "Portuguese", "Português", Language.PT, "Portuguese", "latin", "pt-BR-FranciscaNeural", True),
    ("nl", "Dutch", "Nederlands", Language.NL, "Dutch", "latin", "nl-NL-ColetteNeural", True),
    ("ru", "Russian", "Русский", Language.RU, "Russian in Cyrillic script", "cyrillic", "ru-RU-SvetlanaNeural", True),
    ("ja", "Japanese", "日本語", Language.JA, "Japanese", "cjk", "ja-JP-NanamiNeural", True),
    ("ko", "Korean", "한국어", Language.KO, "Korean in Hangul", "hangul", "ko-KR-SunHiNeural", True),
    ("zh", "Chinese", "中文", Language.ZH, "Simplified Chinese", "cjk", "zh-CN-XiaoxiaoNeural", True),
    ("ar", "Arabic", "العربية", Language.AR, "Arabic in Arabic script", "arabic", "ar-SA-ZariyahNeural", True),
    ("tr", "Turkish", "Türkçe", Language.TR, "Turkish", "latin", "tr-TR-EmelNeural", True),
    ("id", "Indonesian", "Bahasa Indonesia", Language.ID, "Indonesian", "latin", "id-ID-GadisNeural", True),
    ("pl", "Polish", "Polski", Language.PL, "Polish", "latin", "pl-PL-ZofiaNeural", True),
    ("th", "Thai", "ไทย", Language.TH, "Thai in Thai script", "thai", "th-TH-PremwadeeNeural", True),
    ("af", "Afrikaans", "Afrikaans", Language.AF, "Afrikaans", "latin", "af-ZA-AdriNeural", True),
    ("sq", "Albanian", "Shqip", Language.SQ, "Albanian", "latin", "sq-AL-AnilaNeural", True),
    ("am", "Amharic", "አማርኛ", Language.AM, "Amharic in Ethiopic script", "ethiopic", "am-ET-MekdesNeural", True),
    ("hy", "Armenian", "Հայերեն", Language.HY, "Armenian in Armenian script", "armenian", "hy-AM-AnahitNeural", True),
    ("az", "Azerbaijani", "Azərbaycanca", Language.AZ, "Azerbaijani", "latin", "az-AZ-BanuNeural", True),
    ("bs", "Bosnian", "Bosanski", Language.BS, "Bosnian", "latin", "bs-BA-VesnaNeural", True),
    ("bg", "Bulgarian", "Български", Language.BG, "Bulgarian in Cyrillic script", "cyrillic", "bg-BG-KalinaNeural", True),
    ("ca", "Catalan", "Català", Language.CA, "Catalan", "latin", "ca-ES-JoanaNeural", True),
    ("hr", "Croatian", "Hrvatski", Language.HR, "Croatian", "latin", "hr-HR-GabrijelaNeural", True),
    ("cs", "Czech", "Čeština", Language.CS, "Czech", "latin", "cs-CZ-VlastaNeural", True),
    ("da", "Danish", "Dansk", Language.DA, "Danish", "latin", "da-DK-ChristelNeural", True),
    ("et", "Estonian", "Eesti", Language.ET, "Estonian", "latin", "et-EE-AnuNeural", True),
    ("fi", "Finnish", "Suomi", Language.FI, "Finnish", "latin", "fi-FI-NooraNeural", True),
    ("gl", "Galician", "Galego", Language.GL, "Galician", "latin", "gl-ES-SabelaNeural", True),
    ("ka", "Georgian", "ქართული", Language.KA, "Georgian in Georgian script", "georgian", "ka-GE-EkaNeural", True),
    ("el", "Greek", "Ελληνικά", Language.EL, "Greek in Greek script", "greek", "el-GR-AthinaNeural", True),
    ("he", "Hebrew", "עברית", Language.HE, "Hebrew in Hebrew script", "hebrew", "he-IL-HilaNeural", True),
    ("hu", "Hungarian", "Magyar", Language.HU, "Hungarian", "latin", "hu-HU-NoemiNeural", True),
    ("is", "Icelandic", "Íslenska", Language.IS, "Icelandic", "latin", "is-IS-GudrunNeural", True),
    ("kk", "Kazakh", "Қазақша", Language.KK, "Kazakh in Cyrillic script", "cyrillic", "kk-KZ-AigulNeural", True),
    ("lv", "Latvian", "Latviešu", Language.LV, "Latvian", "latin", "lv-LV-EveritaNeural", True),
    ("lt", "Lithuanian", "Lietuvių", Language.LT, "Lithuanian", "latin", "lt-LT-OnaNeural", True),
    ("mk", "Macedonian", "Македонски", Language.MK, "Macedonian in Cyrillic script", "cyrillic", "mk-MK-MarijaNeural", True),
    ("ms", "Malay", "Bahasa Melayu", Language.MS, "Malay", "latin", "ms-MY-YasminNeural", True),
    ("mn", "Mongolian", "Монгол", Language.MN, "Mongolian in Cyrillic script", "cyrillic", "mn-MN-YesuiNeural", True),
    ("ne", "Nepali", "नेपाली", Language.NE, "Nepali in Devanagari script", "devanagari", "ne-NP-HemkalaNeural", True),
    ("no", "Norwegian", "Norsk", Language.NO, "Norwegian", "latin", "nb-NO-PernilleNeural", True),
    ("fa", "Persian", "فارسی", Language.FA, "Persian in Arabic script", "arabic", "fa-IR-DilaraNeural", True),
    ("ps", "Pashto", "پښتو", Language.PS, "Pashto in Arabic script", "arabic", "ps-AF-LatifaNeural", True),
    ("ro", "Romanian", "Română", Language.RO, "Romanian", "latin", "ro-RO-AlinaNeural", True),
    ("sr", "Serbian", "Српски", Language.SR, "Serbian in Cyrillic script", "cyrillic", "sr-RS-SophieNeural", True),
    ("si", "Sinhala", "සිංහල", Language.SI, "Sinhala in Sinhala script", "sinhala", "si-LK-ThiliniNeural", True),
    ("sk", "Slovak", "Slovenčina", Language.SK, "Slovak", "latin", "sk-SK-ViktoriaNeural", True),
    ("sl", "Slovenian", "Slovenščina", Language.SL, "Slovenian", "latin", "sl-SI-PetraNeural", True),
    ("sw", "Swahili", "Kiswahili", Language.SW, "Swahili", "latin", "sw-KE-ZuriNeural", True),
    ("sv", "Swedish", "Svenska", Language.SV, "Swedish", "latin", "sv-SE-SofieNeural", True),
    ("tl", "Tagalog", "Filipino", Language.TL, "Tagalog", "latin", "fil-PH-BlessicaNeural", True),
    ("uk", "Ukrainian", "Українська", Language.UK, "Ukrainian in Cyrillic script", "cyrillic", "uk-UA-PolinaNeural", True),
    ("uz", "Uzbek", "Oʻzbekcha", Language.UZ, "Uzbek", "latin", "uz-UZ-MadinaNeural", True),
    ("vi", "Vietnamese", "Tiếng Việt", Language.VI, "Vietnamese", "latin", "vi-VN-HoaiMyNeural", True),
    ("cy", "Welsh", "Cymraeg", Language.CY, "Welsh", "latin", "cy-GB-NiaNeural", True),
    ("zu", "Zulu", "isiZulu", Language.ZU, "Zulu", "latin", "zu-ZA-ThandoNeural", True),
    ("so", "Somali", "Soomaali", Language.SO, "Somali", "latin", "so-SO-UbaxNeural", False),
    ("km", "Khmer", "ខ្មែរ", Language.KM, "Khmer in Khmer script", "khmer", "km-KH-SreymomNeural", False),
    ("lo", "Lao", "ລາວ", Language.LO, "Lao in Lao script", "lao", "lo-LA-KeomanyNeural", False),
    ("my", "Burmese", "မြန်မာ", Language.MY, "Burmese in Myanmar script", "myanmar", "my-MM-NilarNeural", False),
    ("mt", "Maltese", "Malti", Language.MT, "Maltese", "latin", "mt-MT-GraceNeural", False),
    ("su", "Sundanese", "Basa Sunda", Language.SU, "Sundanese", "latin", "su-ID-TutiNeural", False),
    # Update FY: languages Gemini Live Translate lists that the table did not have yet (Live voice only; no recogniser or voice of ours ever speaks them,
    # so the Pipecat value is never used where there is no member for the language, and there is no Edge voice).
    ("eu", "Basque", "Euskara", Language.EU, "Basque", "latin", "", False),
    ("be", "Belarusian", "Беларуская", Language.BE, "Belarusian in Cyrillic script", "cyrillic", "", False),
    ("ha", "Hausa", "Hausa", Language.HA, "Hausa", "latin", "", False),
    ("jv", "Javanese", "Basa Jawa", Language.JV, "Javanese", "latin", "", False),
    ("sd", "Sindhi", "سنڌي", Language.SD, "Sindhi in Arabic script", "arabic", "", False),
    ("ak", "Akan", "Akan", Language.EN, "Akan", "latin", "", False),
    ("rw", "Kinyarwanda", "Kinyarwanda", Language.EN, "Kinyarwanda", "latin", "", False),
]

_LIVE_OVERRIDE = {c.strip() for c in os.getenv("DEEPGRAM_LANGS", "").split(",") if c.strip()}

# All languages in the table are offered (update FM). English, Hindi and Telugu were designed and tested most; the rest rely on the same pipeline.
# LANGUAGES_ENABLED (comma separated codes) narrows the server list; the page list (frontend/src/languages.js) must match.
ENABLED = [c.strip() for c in os.getenv("LANGUAGES_ENABLED", ",".join(r[0] for r in _ROWS)).split(",") if c.strip()]

LANGUAGES = {
    code: {
        "name": name,
        "native": native,
        "language": enum,
        "write": write,
        "script": script,
        "edge": voice,
        "live": (code in _LIVE_OVERRIDE) if _LIVE_OVERRIDE else live,
    }
    for code, name, native, enum, write, script, voice, live in _ROWS
    if code in ENABLED
}
CODES = tuple(LANGUAGES)
EDGE_VOICES = {code: info["edge"] for code, info in LANGUAGES.items()}
WHISPER_NAMES = {info["name"].lower(): code for code, info in LANGUAGES.items()}  # Whisper answers "hindi", not "hi"
for _alias, _code in (("myanmar", "my"), ("castilian", "es"), ("flemish", "nl")):  # names Whisper itself uses for these
    if _code in LANGUAGES:
        WHISPER_NAMES[_alias] = _code

# (first code point, last code point, script)
_BLOCKS = [
    (0x0041, 0x024F, "latin"),
    (0x0400, 0x04FF, "cyrillic"),
    (0x0600, 0x06FF, "arabic"),
    (0x0750, 0x077F, "arabic"),
    (0x0900, 0x097F, "devanagari"),
    (0x0980, 0x09FF, "bengali"),
    (0x0A00, 0x0A7F, "gurmukhi"),
    (0x0A80, 0x0AFF, "gujarati"),
    (0x0B00, 0x0B7F, "odia"),
    (0x0B80, 0x0BFF, "tamil"),
    (0x0C00, 0x0C7F, "telugu"),
    (0x0C80, 0x0CFF, "kannada"),
    (0x0D00, 0x0D7F, "malayalam"),
    (0x0E00, 0x0E7F, "thai"),
    (0x0E80, 0x0EFF, "lao"),
    (0x0370, 0x03FF, "greek"),
    (0x0590, 0x05FF, "hebrew"),
    (0x0530, 0x058F, "armenian"),
    (0x10A0, 0x10FF, "georgian"),
    (0x1200, 0x137F, "ethiopic"),
    (0x0D80, 0x0DFF, "sinhala"),
    (0x1780, 0x17FF, "khmer"),
    (0x1000, 0x109F, "myanmar"),
    (0x1E00, 0x1EFF, "latin"),
    (0x1100, 0x11FF, "hangul"),
    (0x3040, 0x30FF, "cjk"),
    (0x3400, 0x9FFF, "cjk"),
    (0xAC00, 0xD7AF, "hangul"),
    (0xFB50, 0xFDFF, "arabic"),
    (0xFE70, 0xFEFF, "arabic"),
]


def script_of(text: str) -> str | None:
    """The script most of the letters of a text are written in, or None when there are no letters."""
    counts: dict[str, int] = {}
    for ch in text:
        if unicodedata.category(ch)[0] not in "LM":  # letters and the marks that belong to them (Indic vowel signs)
            continue
        cp = ord(ch)
        for low, high, script in _BLOCKS:
            if low <= cp <= high:
                counts[script] = counts.get(script, 0) + 1
                break
    return max(counts, key=counts.get) if counts else None


def candidates(script: str | None) -> list[str]:
    """The offered languages written in that script, in the order of the list."""
    return [code for code, info in LANGUAGES.items() if info["script"] == script]


# Telugu and Kannada are written in scripts laid out the same way in Unicode (each letter sits exactly 0x80 after the same letter of the other). A speech
# recogniser that mistakes one language for the other writes the right sounds in the wrong script, so the letters can be moved back one for one.
_TELUGU = (0x0C00, 0x0C7F)
_KANNADA = (0x0C80, 0x0CFF)


def fix_sibling_script(text: str, expected: str | None) -> str:
    """When `expected` is Telugu and the text came out in Kannada script (or the other way round), the same text in the expected script. Anything else is unchanged."""
    if not text or expected not in LANGUAGES:
        return text
    want = LANGUAGES[expected]["script"]
    have = script_of(text)
    if have == want or {have, want} != {"telugu", "kannada"}:
        return text
    shift = _TELUGU[0] - _KANNADA[0] if want == "telugu" else _KANNADA[0] - _TELUGU[0]
    low, high = (_KANNADA if have == "kannada" else _TELUGU)
    return "".join(chr(ord(ch) + shift) if low <= ord(ch) <= high else ch for ch in text)


# The languages the Standard (step by step) engine offers for now: Sarvam listens, translates and speaks all of them.
# Any other language is Live voice only. Mirrors STANDARD_CODES in frontend/src/languages.js (a test compares them).
STANDARD_LANGUAGES = ("en", "hi", "te", "ta", "bn", "mr", "gu", "kn", "ml", "pa", "or")


# Update FY: which languages each speech-to-speech model takes. From the models' own pages (read 26 Dec 2026):
#  - Gemini 4 Live Translate: 70+ languages, the same list for listening and speaking (Chinese as zh-Hans, Filipino as fil, which is our Tagalog).
#  - OpenAI gpt-realtime-translate: over 70 languages in, only 13 out (es pt fr ja ru zh de ko hi id vi it en).
# Odia, Bosnian, Pashto, Welsh, Somali and Maltese are not on Gemini's list: Live voice does not offer them (Standard has Odia).
GEMINI_LIVE = frozenset(
    "af am ar hy az eu be bn bg my ca zh hr cs da nl en et tl fi fr gl ka de el gu ha he hi hu is id it ja jv kn kk km rw ko lo lv lt mk ms ml mr mn ne no fa pl pt pa ro ru sr sd si sk sl es su sw sv ta te th tr uk ur uz vi zu ak sq".split()
) & frozenset(c for c, *_ in _ROWS)
OPENAI_OUT = frozenset("es pt fr ja ru zh de ko hi id vi it en".split()) & frozenset(c for c, *_ in _ROWS)
OPENAI_IN = frozenset(
    "ar af az be bn bs bg ca zh hr cs da nl en et eu fa fi tl fr gl de el gu he hi hu hy id it ja jv ka kk ko lv lt mk ms ml mi mn my ne no pl pt pa ro ru sr sk sl sq es sw sv te th tr uk uz vi cy".split()
) & frozenset(c for c, *_ in _ROWS)


def live_pair_ok(model: str, source: str, target: str) -> bool:
    """Can this speech-to-speech model listen to `source` and speak `target`? (model: "gemini" or "openai")"""
    if model == "openai":
        return source in OPENAI_IN and target in OPENAI_OUT
    return source in GEMINI_LIVE and target in GEMINI_LIVE
