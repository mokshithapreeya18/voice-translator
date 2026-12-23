"""The languages the app offers, in one place.

For each language: its code, its name in English and in its own script, how the translation must be written (so the
model uses the right script), the script itself (used to tell languages apart from the letters), the free Edge voice
used when Cartesia is unavailable, and whether Deepgram's live (streaming) recogniser is trusted for it.

The last flag matters because two devices use Deepgram when they can (it recognises while the person is still
talking). For a language that is not marked, the call uses Whisper on Groq instead, which knows all of them but starts
after each pause. The flag errs on the side of caution: a language is marked only when Deepgram's own change log
mentions live support for it. Set DEEPGRAM_LANGS (comma separated codes) to override.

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
    ("ta", "Tamil", "தமிழ்", Language.TA, "Tamil in Tamil script", "tamil", "ta-IN-PallaviNeural", False),
    ("bn", "Bengali", "বাংলা", Language.BN, "Bengali in Bengali script", "bengali", "bn-IN-TanishaaNeural", False),
    ("mr", "Marathi", "मराठी", Language.MR, "Marathi in Devanagari script", "devanagari", "mr-IN-AarohiNeural", False),
    ("gu", "Gujarati", "ગુજરાતી", Language.GU, "Gujarati in Gujarati script", "gujarati", "gu-IN-DhwaniNeural", False),
    ("kn", "Kannada", "ಕನ್ನಡ", Language.KN, "Kannada in Kannada script", "kannada", "kn-IN-SapnaNeural", True),
    ("ml", "Malayalam", "മലയാളം", Language.ML, "Malayalam in Malayalam script", "malayalam", "ml-IN-SobhanaNeural", False),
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
    ("zh", "Chinese", "中文", Language.ZH, "Simplified Chinese", "cjk", "zh-CN-XiaoxiaoNeural", False),
    ("ar", "Arabic", "العربية", Language.AR, "Arabic in Arabic script", "arabic", "ar-SA-ZariyahNeural", False),
    ("tr", "Turkish", "Türkçe", Language.TR, "Turkish", "latin", "tr-TR-EmelNeural", True),
    ("id", "Indonesian", "Bahasa Indonesia", Language.ID, "Indonesian", "latin", "id-ID-GadisNeural", True),
    ("pl", "Polish", "Polski", Language.PL, "Polish", "latin", "pl-PL-ZofiaNeural", True),
    ("th", "Thai", "ไทย", Language.TH, "Thai in Thai script", "thai", "th-TH-PremwadeeNeural", False),
]

_LIVE_OVERRIDE = {c.strip() for c in os.getenv("DEEPGRAM_LANGS", "").split(",") if c.strip()}

# Only these are offered for now (English, Hindi, Telugu). The others stay in the table, switched off, until each has
# been tested properly. Set LANGUAGES_ENABLED (comma separated codes) to switch more on; the page list must match.
ENABLED = [c.strip() for c in os.getenv("LANGUAGES_ENABLED", "en,hi,te").split(",") if c.strip()]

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

# (first code point, last code point, script)
_BLOCKS = [
    (0x0041, 0x024F, "latin"),
    (0x0400, 0x04FF, "cyrillic"),
    (0x0600, 0x06FF, "arabic"),
    (0x0750, 0x077F, "arabic"),
    (0x0900, 0x097F, "devanagari"),
    (0x0980, 0x09FF, "bengali"),
    (0x0A80, 0x0AFF, "gujarati"),
    (0x0B80, 0x0BFF, "tamil"),
    (0x0C00, 0x0C7F, "telugu"),
    (0x0C80, 0x0CFF, "kannada"),
    (0x0D00, 0x0D7F, "malayalam"),
    (0x0E00, 0x0E7F, "thai"),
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
