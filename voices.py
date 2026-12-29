"""Voice choice and voice preview (update FJ).

The person can pick the voice that speaks the translation and listen to it first.

* Standard engine: Sarvam Bulbul v4 Flash personas, named `<name>_<language>_<style>`. A voice belongs to one language, so the
  choice is one voice per language (en, hi, te).
* Live voice: one Gemini preset voice for the whole call (or, by default, a copy of each speaker's own voice).

Rules that keep this safe:
* A voice name from a page is NEVER sent to a vendor unless it is in the list below (a whitelist). Anything else falls back to the default.
* A voice the vendor refused once is remembered (`mark_bad`) and no longer offered or used: the default speaks instead, never silence.
* A preview is generated once, stored on disk, and every later play is free. Previews are rate limited per address and capped per day.

Every name below comes from the vendors' own documentation (Sarvam "Voices" and "Best practices" pages, Google "Configure language and
voice" page, 25 Dec 2026). None has been played against the live service from here: that is why a refused name is handled.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import re
import struct
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path

from loguru import logger

# --- The lists --------------------------------------------------------------------------------------------------------
# (id, name shown, style, gender where the Sarvam docs state it, else "")
_F, _M = "female", "male"
# Update FY: every Standard language has voices of both kinds where Sarvam lists them. The ids are the "Bulbul v4 Flash" catalogue on Sarvam's Voices page
# (read 26 Dec 2026). For English and Hindi the gender is the one Sarvam's own cards state. For the other nine languages the page lists the voices
# without a gender, so it is taken from the person's first name (clear names only; an unclear one has no gender and appears under "Any"): the
# preview is there so the ear decides.
_STANDARD_RAW = {
    "en": [("aparna_en_companion", "companion", _F), ("sanchita_en_companion", "companion", _F), ("shalini_en_companion", "companion", _F),
           ("sunny_en_social", "social", _M), ("shubh_en_narration", "narration", _M), ("varun_en_ads", "ads", _M)],
    "hi": [("aparna_hi_customer", "customer care", _F), ("roopa_hi_companion", "companion", _F),
           ("shubh_hi_customer", "customer care", _M), ("shubh_hi_ecomm", "shopping", _M), ("ashok_hi_news", "news", _M), ("anand_hi_documentary", "documentary", _M)],
    "te": [("kavitha_te_conversation", "conversation", _F), ("pooja_te_conversation", "conversation", _F), ("sravani_te_companion", "companion", _F), ("bindu_te_customer", "customer care", _F),
           ("tarun_te_narration", "narration", _M), ("charan_te_companion", "companion", _M), ("srinath_te_customer", "customer care", _M), ("venkat_te_narration", "narration", _M)],
    "ta": [("nila_ta_customer", "customer care", _F), ("meenakshi_ta_narration", "narration", _F), ("thenmozhi_ta_customer", "customer care", _F),
           ("arun_ta_customer", "customer care", _M), ("vijay_ta_narration", "narration", _M), ("senthil_ta_documentary", "documentary", _M)],
    "bn": [("roopa_bn_conversational", "conversation", _F), ("arnab_bn_conversation", "conversation", _M), ("bimal_bn_suspense", "suspense", _M)],
    "mr": [("ishita_mr_conversational", "conversation", _F), ("neha_mr_narration", "narration", _F), ("rupali_mr_stories", "stories", _F),
           ("nilesh_mr_conversation", "conversation", _M), ("soham_mr_narration", "narration", _M), ("mukul_mr_stories", "stories", _M)],
    "gu": [("pooja_gu_conversational", "conversation", _F), ("bhavik_gu_conversation", "conversation", _M)],
    "kn": [("chaitra_kn_conversation", "conversation", _F), ("sahana_kn_customer", "customer care", _F), ("suchitra_kn_narration", "narration", _F),
           ("chetan_kn_conversation", "conversation", _M), ("darshan_kn_customer", "customer care", _M), ("prajwal_kn_narration", "narration", _M)],
    "ml": [("nimisha_ml_companion", "companion", _F), ("anagha_ml_companion", "companion", _F), ("midhun_ml_companion", "companion", _M), ("sreejith_ml_customer", "customer care", _M)],
    "pa": [("anand_pa_conversation", "conversation", _M), ("jaspal_pa_banking", "banking", _M), ("harpreet_pa_narration", "narration", "")],
    "or": [("ipsita_or_customer", "customer care", _F), ("rashmita_or_companion", "companion", _F), ("snigdha_or_customer", "customer care", _F),
           ("manas_or_customer", "customer care", _M), ("niranjan_or_companion", "companion", _M), ("prasanta_or_documentary", "documentary", _M)],
}
_STANDARD = {
    lang: [(vid, vid.split("_")[0].capitalize(), style, gender) for vid, style, gender in rows] for lang, rows in _STANDARD_RAW.items()
}
STANDARD_DEFAULTS = {
    "en": "aparna_en_companion", "hi": "aparna_hi_customer", "te": "kavitha_te_conversation", "ta": "nila_ta_customer", "bn": "roopa_bn_conversational",
    "mr": "ishita_mr_conversational", "gu": "pooja_gu_conversational", "kn": "chaitra_kn_conversation", "ml": "nimisha_ml_companion",
    "pa": "anand_pa_conversation", "or": "ipsita_or_customer",
}

# Update GQ: Deepgram Aura-2 voices (model strings from Deepgram's "TTS models" page, read 26 Dec 2026; the page groups them by feminine / masculine).
# English is the one language that has both a Sarvam (India) and a Deepgram (US) voice list. Deepgram publishes no ranking, so the first voice of each
# kind on its list is the recommended one (thalia and apollo for English are the voices its own examples use).
_DG_RAW = {
    "en": ("en", ["thalia", "andromeda", "asteria", "athena", "aurora", "callista", "cora", "helena", "luna", "juno", "harmonia", "iris", "pandora", "theia", "amalthea"],
           ["apollo", "arcas", "aries", "atlas", "draco", "hermes", "jupiter", "mars", "neptune", "orion", "orpheus", "zeus", "hyperion"]),
    "es": ("es", ["carina", "celeste", "diana", "selena", "estrella", "agustina", "antonia", "gloria", "olivia", "silvia"],
           ["sirio", "nestor", "alvaro", "aquila", "javier", "luciano", "valerio"]),
    "nl": ("nl", ["beatrix", "daphne", "cornelia", "hestia", "rhea", "leda"], ["sander", "lars", "roman"]),
    "fr": ("fr", ["agathe"], ["hector"]),
    "de": ("de", ["elara", "aurelia", "lara", "kara", "viktoria"], ["julius", "fabian"]),
    "it": ("it", ["melia", "maia", "cinzia", "livia", "demetra"], ["elio", "flavio", "cesare", "dionisio"]),
    "ja": ("ja", ["uzume", "izanami", "ama"], ["ebisu", "fujin"]),
}
_FLUX_RAW = {  # Flux TTS voice catalogue (developers.deepgram.com/docs/flux-tts/voices, read 28 Dec 2026): (name, f/m); id = flux-<name>-<lang>. Most languages are Early Access.
    "hi": "ajay:m anjali:f arjun:m divya:f jyoti:f nikhil:m pallavi:f prachi:f rahul:m rajesh:m ritu:f shreya:f sunita:f vikram:m",
    "pt": "bianca:f bruno:m claudia:f leandro:m marcia:f mariana:f marta:f mateus:m miguel:m renato:m roberto:m rodrigo:m artur:m benedita:f catarina:f hugo:m pedro:m ricardo:m",
    "ru": "andrei:m kirill:m maxim:m mikhail:m natalia:f nikolai:m olga:f polina:f vladimir:m",
    "bn": "afsana:f ishrat:f mamun:m sabbir:m shuvo:m sumaiya:f",
    "bg": "desislava:f gergana:f",
    "ca": "jordi:m judit:f",
    "zh": "bo:m haoran:m jian:m jie:m lijuan:f shufen:f wenbo:m wenjing:f zhen:f chiaying:f kuanyu:m yawen:f yuting:f manlok:m",
    "hr": "dalibor:m danijela:f domagoj:m jasna:f josipa:f mihaela:f vedran:m",
    "cs": "jakub:m",
    "da": "pernille:f rasmus:m rikke:f",
    "et": "triin:f",
    "fi": "kirsi:f teemu:m",
    "el": "kostas:m",
    "gu": "bhavna:f hetal:f jignesh:m",
    "hu": "bence:m eszter:f kinga:f tibor:m",
    "id": "dewi:f fajar:m fitri:f rizky:m teguh:m",
    "kn": "manjunath:m",
    "ko": "eunji:f hyunwoo:m mikyung:f minjun:m soojin:f sungmin:m",
    "lv": "agnese:f edgars:m",
    "lt": "goda:f neringa:f",
    "ms": "haziq:m izzah:f",
    "mr": "pooja:f pratik:m sneha:f",
    "no": "erlend:m espen:m ida:f signe:f silje:f vegard:m",
    "pl": "bartosz:m ewa:f justyna:f kacper:m konrad:m zuzanna:f",
    "ro": "cosmin:m ioana:f",
    "sk": "dominika:f juraj:m",
    "sl": "gregor:m katja:f",
    "sv": "axel:m charlotta:f frida:f ludvig:m oskar:m pontus:m wilma:f",
    "tl": "jerome:m jomar:m liezel:f noel:m trisha:f",
    "ta": "gokul:m kavya:f sowmya:f vinoth:m",
    "te": "pavan:m ravi:m sravani:f",
    "tr": "dilek:f ecem:f emre:m gizem:f mehmet:m serkan:m zeynep:f",
    "uk": "denys:m solomiya:f",
    "ur": "ambreen:f usman:m",
    "vi": "hoa:f minh:m",
}

# Update HM: Deepgram's own list of Aura-2 English voices with an accent other than American (developers.deepgram.com/docs/tts-models, read 28 Dec 2026).
# The accent is shown as the voice's style, and the page offers "English (UK)", "English (Australia)"... by picking these voices.
ENGLISH_ACCENT = {"pandora": "British", "draco": "British", "theia": "Australian", "hyperion": "Australian", "amalthea": "Filipino"}
_DEEPGRAM = {
    lang: [(f"aura-2-{n}-{code}", n.capitalize(), (ENGLISH_ACCENT.get(n, "American") if lang == "en" else "Deepgram"), _F) for n in fem]
    + [(f"aura-2-{n}-{code}", n.capitalize(), (ENGLISH_ACCENT.get(n, "American") if lang == "en" else "Deepgram"), _M) for n in mal]
    for lang, (code, fem, mal) in _DG_RAW.items()
}
for _lang, _spec in _FLUX_RAW.items():
    _DEEPGRAM[_lang] = [(f"flux-{n}-{_lang}", n.capitalize(), "Deepgram", {"f": _F, "m": _M}.get(g, "")) for n, g in (x.split(":") for x in _spec.split())]
AURA_LANGS = frozenset(_DG_RAW)  # spoken by Aura-2 (/v1/speak); every other Deepgram language is spoken by Flux TTS (/v2/speak)
DEEPGRAM_DEFAULTS = {
    lang: {"f": next((r[0] for r in rows if r[3] == _F), rows[0][0]), "m": next((r[0] for r in rows if r[3] == _M), rows[0][0])} for lang, rows in _DEEPGRAM.items()
}
DEEPGRAM_LANGS = tuple(_DEEPGRAM)


import contextvars

# update JA: ONE code base, two deployments. The zone is a SERVER setting: ZONE=india (default) or ZONE=us in ~/translator.env. A page can never change it (clean_zone below),
# so the India server is always India and the US server is always US, whatever the page asks.
DEFAULT_ZONE = "us" if os.getenv("ZONE", "india").strip().lower() == "us" else "india"
_zone_var: contextvars.ContextVar = contextvars.ContextVar("zone", default=None)


def clean_zone(value) -> str | None:
    return None  # update HZ/JA: whatever a page asks for, the zone is the server's own (DEFAULT_ZONE)


def set_zone(value) -> str:
    """The zone of THIS call (or request): the page's choice, else the server's own. Lives in the call's own context, so two calls in two zones never mix."""
    z = clean_zone(value)
    _zone_var.set(z)
    return zone()


def zone() -> str:
    return _zone_var.get() or DEFAULT_ZONE


# --- Who may speak each language in this zone (update GQ) -------------------------------------------------------------------
# India zone: Sarvam speaks every language it has; Deepgram only what Sarvam cannot. US zone: the other way round. English is the one language
# offered by both in either zone (English India = Sarvam, English US = Deepgram).
_dg_failed: dict = {"india": set(), "us": set()}      # per zone: languages the start-up check found Deepgram refusing (see deepgram_check); their Deepgram voices are not offered or used
_dg_checked: set = set()


def zone_providers(lang: str) -> tuple:
    sar, dg = lang in STANDARD_DEFAULTS, lang in _DEEPGRAM and lang not in _dg_failed[zone()]
    if lang == "en":
        return tuple(p for p, ok in (("sarvam", sar), ("deepgram", dg)) if ok)
    if zone() == "us":
        return ("deepgram",) if dg else (("sarvam",) if sar else ())
    return ("sarvam",) if sar else (("deepgram",) if dg else ())


def deepgram_ok(lang: str) -> bool:
    return lang in _DEEPGRAM and lang not in _dg_failed[zone()]


def deepgram_host(z=None) -> str:
    """Where Deepgram is called. India zone: its India endpoint; US zone: its US endpoint (both listed on Deepgram's data-residency page). DEEPGRAM_HOST changes it."""
    return os.getenv("DEEPGRAM_HOST", "").strip() or ("api.us.deepgram.com" if (z or zone()) == "us" else "api.in.deepgram.com")


def is_deepgram(voice) -> bool:
    return isinstance(voice, str) and voice.startswith(("aura-2-", "flux-"))


def deepgram_voice_for(lang: str, chosen=None) -> str | None:
    """The Deepgram voice for a language: the listener's choice if it is a Deepgram voice of this language, else the recommended female one."""
    if chosen and is_deepgram(chosen) and any(v[0] == chosen for v in _DEEPGRAM.get(lang, [])):
        return chosen
    return DEEPGRAM_DEFAULTS.get(lang, {}).get("f")

STANDARD_LANGS = tuple(dict.fromkeys(list(_STANDARD) + list(_DEEPGRAM)))
# Sarvam's language_code for each (Odia is "od-IN" although its voice ids say "or")
SARVAM_CODES = {"en": "en-IN", "hi": "hi-IN", "te": "te-IN", "ta": "ta-IN", "bn": "bn-IN", "mr": "mr-IN", "gu": "gu-IN", "kn": "kn-IN", "ml": "ml-IN", "pa": "pa-IN", "or": "od-IN"}

# Gemini Live preset voices: the 30 names on Google's "Configure language and voice" page with the word Google gives each one.
_LIVE_GENDER = {  # Google's "Gemini-TTS" page lists the 30 preset voices with a gender (read 26 Dec 2026)
    **{n: _F for n in "Achernar Aoede Autonoe Callirrhoe Despina Erinome Gacrux Kore Laomedeia Leda Pulcherrima Sulafat Vindemiatrix Zephyr".split()},
    **{n: _M for n in "Achird Algenib Algieba Alnilam Charon Enceladus Fenrir Iapetus Orus Puck Rasalgethi Sadachbia Sadaltager Schedar Umbriel Zubenelgenubi".split()},
}
_LIVE = [(n, g) for n, g in sorted(_LIVE_GENDER.items(), key=lambda kv: (kv[1] != _F, kv[0]))]  # (name, gender), women first
LIVE_NAMES = {name for name, _ in _LIVE}
COPY = "copy"  # Live voice: no preset voice, the model copies each speaker's own voice (the model's own default)

# The line spoken in a preview, in the language of the voice. Short on purpose (about 45 characters: a preview costs about Rs 0.1 once).
# Every line except the English one was written by Claude: a native speaker should read them.
SAMPLES = {
    "en": "Hello! This is how I will sound. Do you like it?",
    "hi": "नमस्ते! मैं ऐसी सुनाई दूँगी। क्या आपको पसंद आई?",
    "te": "నమస్కారం! నేను ఇలా వినిపిస్తాను. మీకు నచ్చిందా?",
    "ta": "வணக்கம்! நான் இப்படி ஒலிப்பேன். உங்களுக்குப் பிடித்திருக்கிறதா?",
    "bn": "নমস্কার! আমি এভাবে শোনাব। আপনার কি পছন্দ হয়েছে?",
    "mr": "नमस्कार! मी असा ऐकू येईन. तुम्हाला आवडला का?",
    "gu": "નમસ્તે! હું આવો સંભળાઈશ. તમને ગમ્યો?",
    "kn": "ನಮಸ್ಕಾರ! ನಾನು ಹೀಗೆ ಕೇಳಿಸುತ್ತೇನೆ. ನಿಮಗೆ ಇಷ್ಟವಾಯಿತೇ?",
    "ml": "നമസ്കാരം! ഞാൻ ഇങ്ങനെയാണ് കേൾക്കുക. നിങ്ങൾക്ക് ഇഷ്ടമായോ?",
    "pa": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ! ਮੈਂ ਇਸ ਤਰ੍ਹਾਂ ਸੁਣਾਈ ਦੇਵਾਂਗਾ। ਕੀ ਤੁਹਾਨੂੰ ਪਸੰਦ ਆਇਆ?",
    "pt": "Olá! É assim que eu vou soar. Você gostou?",
    "ru": "Здравствуйте! Вот так я буду звучать. Вам нравится?",
    "zh": "你好！我的声音是这样的。你喜欢吗？",
    "ko": "안녕하세요! 제 목소리는 이렇습니다. 마음에 드시나요?",
    "tr": "Merhaba! Sesim böyle olacak. Beğendiniz mi?",
    "id": "Halo! Beginilah suara saya. Apakah Anda suka?",
    "pl": "Cześć! Tak będę brzmieć. Czy ci się podoba?",
    "bg": "Здравейте! Така ще звуча. Харесва ли ви?",
    "ca": "Hola! Així sonaré jo. T'agrada?",
    "hr": "Bok! Ovako ću zvučati. Sviđa li vam se?",
    "cs": "Ahoj! Takhle budu znít. Líbí se vám to?",
    "da": "Hej! Sådan kommer jeg til at lyde. Kan du lide det?",
    "et": "Tere! Nii ma kõlan. Kas see meeldib sulle?",
    "fi": "Hei! Tältä minä kuulostan. Pidätkö siitä?",
    "el": "Γεια σας! Έτσι θα ακούγομαι. Σας αρέσει;",
    "hu": "Szia! Így fogok hangzani. Tetszik?",
    "lv": "Sveiki! Tā es skanēšu. Vai jums patīk?",
    "lt": "Sveiki! Taip skambėsiu. Ar patinka?",
    "ms": "Hai! Beginilah suara saya. Adakah anda suka?",
    "no": "Hei! Slik kommer jeg til å høres ut. Liker du det?",
    "ro": "Bună! Așa voi suna. Îți place?",
    "sk": "Ahoj! Takto budem znieť. Páči sa vám to?",
    "sl": "Živjo! Tako bom zvenel. Vam je všeč?",
    "sv": "Hej! Så här kommer jag att låta. Gillar du det?",
    "tl": "Kumusta! Ganito ang magiging boses ko. Gusto mo ba?",
    "uk": "Вітаю! Ось так я звучатиму. Вам подобається?",
    "vi": "Xin chào! Đây là giọng của tôi. Bạn có thích không?",
    "ur": "السلام علیکم! میری آواز ایسی ہوگی۔ کیا آپ کو پسند آئی؟",
    "es": "¡Hola! Así sonaré yo. ¿Te gusta?",
    "nl": "Hallo! Zo ga ik klinken. Vind je het mooi?",
    "fr": "Bonjour ! Voici comment je sonne. Cela vous plaît ?",
    "de": "Hallo! So werde ich klingen. Gefällt es dir?",
    "it": "Ciao! Ecco come suonerò. Ti piace?",
    "ja": "こんにちは。私の声はこのように聞こえます。いかがですか。",
    "or": "ନମସ୍କାର! ମୁଁ ଏହିପରି ଶୁଭିବି। ଆପଣଙ୍କୁ ଭଲ ଲାଗିଲା କି?",
}

_bad: set[tuple[str, str]] = set()  # (engine, voice) a vendor refused: not offered and not used again until the server restarts


def mark_bad(engine: str, voice: str) -> None:
    if voice and (engine, voice) not in _bad:
        _bad.add((engine, voice))
        logger.warning(f"VOICE: {engine} voice '{voice}' was refused by the service; the default voice is used instead from now on")


def is_bad(engine: str, voice: str) -> bool:
    return (engine, voice) in _bad


def standard_ids(lang: str) -> list[str]:
    return [v[0] for v in _STANDARD.get(lang, [])] + [v[0] for v in _DEEPGRAM.get(lang, [])]


def default_standard(lang: str) -> str:
    """The default voice for a language (the environment can still change it: SARVAM_VOICE_EN, _HI, _TE). A language only Deepgram speaks has a Deepgram default."""
    if lang in DEEPGRAM_DEFAULTS and (lang not in STANDARD_DEFAULTS or zone() == "us") and deepgram_ok(lang):
        return DEEPGRAM_DEFAULTS[lang]["f"]
    env = os.getenv(f"SARVAM_VOICE_{lang.upper()}")
    return env or STANDARD_DEFAULTS.get(lang) or STANDARD_DEFAULTS["en"]


def default_live() -> str:
    """What Live voice uses when the person chose nothing: the server's GEMINI_VOICE, or a copy of each speaker's voice."""
    raw = (os.getenv("GEMINI_VOICE") or "").strip()
    if raw.lower() in ("", "clone", COPY):
        return COPY
    return raw  # the person running the server may name any preset voice; a page may only pick from the list


def valid_standard(lang: str, voice) -> bool:
    if not (isinstance(voice, str) and voice in standard_ids(lang)):
        return False
    provider = "deepgram" if is_deepgram(voice) else "sarvam"
    return provider in zone_providers(lang) and not is_bad(provider, voice)


def valid_live(voice) -> bool:
    return isinstance(voice, str) and (voice == COPY or voice in LIVE_NAMES) and not is_bad("gemini", voice)


def clean_standard(obj, log: bool = True) -> dict:
    """Keep only the choices that are on the list: {"hi": "aarti_hi_customer", ...}. A wrong one is dropped (the default speaks) and logged once."""
    out: dict = {}
    if not isinstance(obj, dict):
        return out
    for lang, voice in list(obj.items())[:12]:
        if isinstance(lang, str) and valid_standard(lang, voice):
            out[lang] = voice
        elif log:
            logger.warning(f"VOICE: the chosen voice for '{str(lang)[:8]}' is not on the list; the default voice is used")
    return out


def clean_live(voice, log: bool = True):
    """A Live voice choice that is on the list, else None (= use the server default)."""
    if voice is None or voice == "":
        return None
    if valid_live(voice):
        return voice
    if log:
        logger.warning("VOICE: the chosen Live voice is not on the list; the default is used")
    return None


def _owner(seat, hub):
    """In a room the voice the listener hears is the LISTENER's choice, even though the speaker's pipeline makes the sound."""
    if seat is None:
        return None
    if getattr(seat, "room", None) is not None and hub is not None:
        try:
            other = hub.partner(seat)
        except Exception:  # the choice must never break a sentence
            other = None
        if other is not None:
            return other
    return seat


def chosen_standard(seat, hub, lang: str) -> str | None:
    owner = _owner(seat, hub)
    voice = (getattr(owner, "voices", None) or {}).get(lang) if owner is not None else None
    return voice if valid_standard(lang, voice) else None


def chosen_live(seat, hub) -> str:
    """The Live voice name to use now: the listener's choice, else the server default. `copy` = no preset voice."""
    owner = _owner(seat, hub)
    voice = getattr(owner, "live_voice", None) if owner is not None else None
    return voice if valid_live(voice) else default_live()


def apply_set_voice(seat, direct: bool, data) -> tuple[bool, dict | str]:
    """The page's `set-voice` message. Returns (True, answer) or (False, error code). Only names on the list are accepted."""
    data = data if isinstance(data, dict) else {}
    engine, voice, lang = data.get("engine"), data.get("voice"), data.get("lang")
    if engine not in ("standard", "live") or (engine == "live") != bool(direct):
        return False, "wrong_engine"
    if engine == "live":
        if not valid_live(voice):
            return False, "unknown_voice"
        seat.live_voice = voice
        return True, {"ok": True, "applies": "next_sentence", "voice": voice}
    if not (isinstance(lang, str) and valid_standard(lang, voice)):
        return False, "unknown_voice"
    seat.voices = {**seat.voices, lang: voice}
    return True, {"ok": True, "applies": "next_sentence", "lang": lang, "voice": voice}


def catalog() -> dict:
    """What the page shows (GET /voices)."""
    def _rows(lang):
        out, seen = [], set()
        for provider, rows, region in (("sarvam", _STANDARD.get(lang, []), "India"), ("deepgram", _DEEPGRAM.get(lang, []), "US")):
            if provider not in zone_providers(lang):
                continue
            first = {}
            for vid, name, style, gender in rows:
                if is_bad(provider, vid):
                    continue
                rec = bool(gender) and gender not in first  # the first voice of each kind on the service's own list is the recommended one (Sarvam has no ranking either)
                if rec:
                    first[gender] = vid
                out.append({"id": vid, "name": name, "style": style, "gender": gender, "default": vid == default_standard(lang), "sample": SAMPLES.get(lang, ""),
                            "provider": provider, "region": region, "recommended": rec})
        return out

    standard = {lang: _rows(lang) for lang in STANDARD_LANGS}
    live = [{"id": COPY, "name": "Same as the speaker", "style": "copies each speaker's own voice", "default": default_live() == COPY}] + [
        {"id": n, "name": n, "style": "", "gender": g, "default": default_live() == n} for n, g in _LIVE if not is_bad("gemini", n)
    ]
    return {
        "standard": standard,
        "live": live,
        "preview": {"standard": preview_enabled("standard"), "live": preview_enabled("live")},
        "note": "Voice names come from the services' own documentation. Sample lines (except English) need a native speaker's check; the gender of the voices for the nine Indian languages other than Hindi comes from their first names.",
    }


# --- Preview ----------------------------------------------------------------------------------------------------------
def preview_enabled(engine: str) -> bool:
    if os.getenv("VOICE_PREVIEW", "1") == "0":
        return False
    if engine == "standard":
        return bool(os.getenv("SARVAM_API_KEY"))
    if engine == "live":
        return bool(os.getenv("GEMINI_API_KEY")) and os.getenv("GEMINI_PREVIEW", "1") != "0"
    return False


def wav_from_pcm(pcm: bytes, rate: int = 24000) -> bytes:
    """Wrap raw 16-bit mono PCM in a WAV header so a browser can play it."""
    head = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(pcm))
    return head + pcm


async def sarvam_preview(voice: str, lang: str, text: str) -> tuple[bytes, str]:
    """One Sarvam text-to-speech request (the same model and voice names a call uses). Returns (audio, content type)."""
    import aiohttp

    body = {
        "text": text,
        "language_code": SARVAM_CODES[lang],
        "speaker": voice,
        "model": os.getenv("SARVAM_MODEL", "bulbul:v4-flash"),
        "speech_sample_rate": 24000,
        "output_audio_codec": "mp3",
    }
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
        async with session.post("https://api.sarvam.ai/text-to-speech", json=body, headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]}) as resp:
            if resp.status != 200:
                detail = (await resp.text())[:200]
                raise PreviewError(resp.status, detail)
            data = await resp.json()
    audios = data.get("audios") or []
    if not audios:
        raise PreviewError(502, "no audio")
    return base64.b64decode(audios[0]), "audio/mpeg"


async def deepgram_preview(voice: str, lang: str, text: str) -> tuple[bytes, str]:
    """One Deepgram Aura-2 request (the same model strings a call uses). Returns (WAV audio, content type)."""
    import aiohttp

    last = None
    flux = voice.startswith("flux-")
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
        for host in [deepgram_host()]:  # only the zone's own endpoint (the global one makes no promise about where audio is processed)
            url = f"https://{host}/v2/speak?model={voice}&encoding=mp3" if flux else f"https://{host}/v1/speak?model={voice}&encoding=linear16&container=wav&sample_rate=24000"
            try:
                async with session.post(url, json={"text": text}, headers={"Authorization": "Token " + os.environ["DEEPGRAM_API_KEY"]}) as resp:
                    if resp.status == 200:
                        return await resp.read(), ("audio/mpeg" if flux else "audio/wav")
                    last = PreviewError(resp.status, (await resp.text())[:200])
                    if resp.status in (400, 401, 402, 403, 422):
                        break  # the key or the voice is the problem, another host will not help
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                last = PreviewError(502, type(e).__name__)
    raise last or PreviewError(502, "no audio")


async def deepgram_check(z=None) -> dict:
    """Update GQ: asks Deepgram, once per server start, to say one short sentence in every language it is meant to speak (on this zone's own endpoint, with this
    server's key). A language Deepgram refuses (not enabled on the key, Early Access, wrong key) is left out of the voice list and never chosen for a call, so
    a voice that does not work is never offered. Only a clear refusal counts (400, 401, 402, 403, 404, 422); a slow or broken network answer changes nothing.
    Returns {language: status}. The result is also written to deepgram_check.json next to the voice copies."""
    import aiohttp

    key = os.getenv("DEEPGRAM_API_KEY")
    if not key:
        return {}
    z = z or zone()
    host, results = deepgram_host(z), {}
    sem = asyncio.Semaphore(4)

    async def one(session, lang):
        voice = DEEPGRAM_DEFAULTS[lang]["f"]
        text = SAMPLES.get(lang) or "Hello."
        flux = voice.startswith("flux-")
        url = f"https://{host}/v2/speak?model={voice}&encoding=mp3" if flux else f"https://{host}/v1/speak?model={voice}&encoding=linear16&container=wav&sample_rate=24000"
        async with sem:
            try:
                async with session.post(url, json={"text": text}, headers={"Authorization": "Token " + key}) as resp:
                    body = await resp.read()
                    results[lang] = resp.status if resp.status != 200 else (200 if len(body) > 1500 else 204)
            except Exception as e:  # noqa: BLE001
                results[lang] = type(e).__name__

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as session:
        await asyncio.gather(*(one(session, lang) for lang in DEEPGRAM_DEFAULTS))
    refused = {lang for lang, st in results.items() if st in (400, 401, 402, 403, 404, 422)}
    _dg_failed[z].clear()
    _dg_failed[z].update(refused)
    good = sorted(lang for lang, st in results.items() if st == 200)
    logger.info(f"DEEPGRAM CHECK ({host}): works for {len(good)} languages: {' '.join(good)}")
    if refused:
        logger.warning(f"DEEPGRAM CHECK ({host}): refused for {' '.join(sorted(refused))} (statuses {sorted({results[l] for l in refused}, key=str)}); those voices are not offered")
    other = sorted(lang for lang, st in results.items() if st not in (200,) and lang not in refused)
    if other:
        logger.warning(f"DEEPGRAM CHECK ({host}): no clear answer for {' '.join(other)} (network or empty audio); they stay on the list")
    try:
        path = Path(os.getenv("CLONE_DIR", "/tmp")) / f"deepgram_check_{z}.json"
        path.write_text(json.dumps({"host": host, "zone": z, "at": int(time.time()), "results": {k: str(v) for k, v in results.items()}}))
    except OSError:
        pass
    return results


_multi_cache: dict = {}
MULTI_CHECK_LANGS = ("en", "hi", "te", "ko", "ja", "es", "fr", "de", "ta", "bn", "ar", "zh", "pt", "it", "ru")


async def deepgram_multi_probe(z: str) -> dict:
    """Update HG: does Deepgram's streaming-capable multilingual mode (Nova-3, language=multi) really hear and name these languages? Deepgram speaks one sample
    sentence per language (its own voices), then Nova-3 multi listens to it with NO language given and says which language it heard. That answers "can Deepgram
    replace Whisper for More languages?" with facts from this server's key. Kept for 10 minutes per zone; never contains the key."""
    import aiohttp

    now = time.time()
    hit = _multi_cache.get(z)
    if hit and now - hit[0] < 600:
        return hit[1]
    key = os.getenv("DEEPGRAM_API_KEY")
    host = deepgram_host(z)
    out: dict = {"zone": z, "host": host, "key_on_server": bool(key), "model": "nova-3 language=multi"}
    if not key:
        out["verdict"] = "NO KEY: DEEPGRAM_API_KEY is not set on this server."
        return out
    await deepgram_check(z)  # which Deepgram voices work on this key (the samples are made with them)
    rows: dict = {}
    sem = asyncio.Semaphore(3)

    async def one(session, lang):
        voice = DEEPGRAM_DEFAULTS.get(lang, {}).get("f")
        wav, ctype, made_by = b"", "audio/wav", "Deepgram voice"
        async with sem:
            try:
                if voice and not voice.startswith("flux-") and lang not in _dg_failed[z]:
                    async with session.post(f"https://{host}/v1/speak?model={voice}&encoding=linear16&container=wav&sample_rate=16000", json={"text": SAMPLES.get(lang) or "Hello."}, headers={"Authorization": "Token " + key}) as r:
                        wav = await r.read() if r.status == 200 else b""
                if len(wav) < 1500:  # update HG: no Deepgram voice for this language: Edge TTS makes the test sentence (this also shows whether Edge works from this server)
                    try:
                        import edge_tts

                        from languages import EDGE_VOICES

                        chunks = []
                        async for ch in edge_tts.Communicate(SAMPLES.get(lang) or "Hello.", EDGE_VOICES[lang]).stream():
                            if ch["type"] == "audio":
                                chunks.append(ch["data"])
                        wav, ctype, made_by = b"".join(chunks), "audio/mpeg", "Edge TTS voice"
                    except Exception as e:  # noqa: BLE001
                        rows[lang] = {"result": f"no test sentence could be made (Deepgram has no voice here; Edge TTS failed: {type(e).__name__})"}
                        return
                if len(wav) < 1500:
                    rows[lang] = {"result": "no test sentence could be made"}
                    return
                t0 = time.perf_counter()
                async with session.post(f"https://{host}/v1/listen?model=nova-3&language=multi&punctuate=true", data=wav, headers={"Authorization": "Token " + key, "Content-Type": ctype}) as r:
                    took = round(time.perf_counter() - t0, 2)
                    if r.status != 200:
                        rows[lang] = {"result": f"Deepgram refused (status {r.status})", "detail": (await r.text())[:120]}
                        return
                    data = await r.json()
                alt = data["results"]["channels"][0]["alternatives"][0]
                words = alt.get("words", [])
                said = sorted({(w.get("language") or "?") for w in words})
                rows[lang] = {"heard_as": said, "ok": bool(words) and said == [lang], "text": alt.get("transcript", "")[:70], "seconds": took, "test_voice": made_by}
            except Exception as e:  # noqa: BLE001
                rows[lang] = {"result": type(e).__name__}

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
        await asyncio.gather(*(one(session, lang) for lang in MULTI_CHECK_LANGS))
    out["languages"] = {l: rows.get(l, {}) for l in MULTI_CHECK_LANGS}
    tested = [r for r in rows.values() if "ok" in r]
    good = sorted(l for l, r in rows.items() if r.get("ok"))
    out["verdict"] = f"Heard and named correctly: {len(good)} of {len(tested)} tested ({' '.join(good) or 'none'}). Languages with no test sentence are not counted."
    _multi_cache[z] = (now, out)
    return out


_probe_cache: dict = {}


async def deepgram_probe(z: str) -> dict:
    """Update GS: one answer to "does Deepgram work on this server, on this zone's endpoint, with this key?" for the page /deepgram-check. It listens to one second
    of silence with Nova-3 (speech to text) and asks for one short sentence per language (text to speech). Kept for 10 minutes per zone, so opening the page
    again and again costs nothing and nobody can use it to spend the Deepgram allowance. Never contains the key."""
    import io
    import wave

    import aiohttp

    now = time.time()
    hit = _probe_cache.get(z)
    if hit and now - hit[0] < 600:
        return hit[1]
    key = os.getenv("DEEPGRAM_API_KEY")
    host = deepgram_host(z)
    out: dict = {"zone": z, "host": host, "key_on_server": bool(key)}
    if not key:
        out["verdict"] = "NO KEY: DEEPGRAM_API_KEY is not set on this server, so Deepgram cannot be used at all."
        return out
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 16000)
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            async with session.post(f"https://{host}/v1/listen?model=nova-3&language=en", data=buf.getvalue(), headers={"Authorization": "Token " + key, "Content-Type": "audio/wav"}) as resp:
                out["speech_to_text_nova3"] = resp.status
                if resp.status != 200:
                    out["speech_to_text_error"] = (await resp.text())[:200]
    except Exception as e:  # noqa: BLE001
        out["speech_to_text_nova3"] = type(e).__name__
    results = await deepgram_check(z)
    out["text_to_speech_works"] = sorted(k for k, st in results.items() if st == 200)
    out["text_to_speech_refused"] = {k: st for k, st in sorted(results.items()) if st in (400, 401, 402, 403, 404, 422)}
    out["text_to_speech_unclear"] = {k: str(st) for k, st in sorted(results.items()) if st != 200 and st not in (400, 401, 402, 403, 404, 422)}
    stt_ok = out.get("speech_to_text_nova3") == 200
    out["verdict"] = ("WORKS: listening and speaking both answered." if stt_ok and out["text_to_speech_works"] else
                      "KEY or ENDPOINT PROBLEM: Deepgram refused the key (401/403)." if out.get("speech_to_text_nova3") in (401, 403) else
                      "PARTLY: see the numbers (200 = good, 401/403 = key refused, 402 = no credit left, 429 = too many at once).")
    _probe_cache[z] = (now, out)
    return out


def start_deepgram_check() -> None:
    """Runs deepgram_check once in the background (the server calls this when the first call starts)."""
    z = zone()
    if z in _dg_checked or not os.getenv("DEEPGRAM_API_KEY") or os.getenv("DEEPGRAM_CHECK", "1") == "0":
        return
    _dg_checked.add(z)  # once per zone per server run
    try:
        asyncio.get_running_loop().create_task(deepgram_check(z))
    except RuntimeError:
        pass


async def gemini_preview(voice: str, lang: str, text: str) -> tuple[bytes, str]:
    """A short sample of a Gemini preset voice with Google's text-to-speech model, which has a free tier (pricing page, 25 Dec 2026)."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta"))
    config = types.GenerateContentConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice))),
    )
    try:
        reply = await client.aio.models.generate_content(model=os.getenv("GEMINI_PREVIEW_MODEL", "gemini-3.8-flash-tts"), contents=text, config=config)
        part = reply.candidates[0].content.parts[0].inline_data
        pcm = part.data
    except Exception as e:  # noqa: BLE001
        raise PreviewError(502, f"{type(e).__name__}: {e}"[:200])
    return wav_from_pcm(pcm, 24000), "audio/wav"


class PreviewError(Exception):
    def __init__(self, status: int, detail: str = ""):
        super().__init__(detail)
        self.status, self.detail = status, detail


@dataclass
class Result:
    status: int
    body: bytes
    kind: str = "application/json"

    @staticmethod
    def error(status: int, reason: str) -> "Result":
        return Result(status, json.dumps({"error": reason}).encode())


class Previewer:
    """Makes and keeps voice previews. All the vendor calls go through `sarvam` and `gemini` so tests can replace them."""

    def __init__(self, cache_dir=None, per_ip_per_min=10, daily_max=None, daily_max_live=None, clock=time.time, sarvam=None, gemini=None, deepgram=None):
        self.dir = Path(cache_dir or os.getenv("VOICE_PREVIEW_DIR", "/tmp/voice-preview"))
        self.per_ip = per_ip_per_min
        self.daily = {
            "standard": int(daily_max if daily_max is not None else os.getenv("VOICE_PREVIEW_DAILY_MAX", "60")),
            "live": int(daily_max_live if daily_max_live is not None else os.getenv("VOICE_PREVIEW_LIVE_DAILY_MAX", "30")),
        }
        self.clock = clock
        self.sarvam, self.gemini = sarvam or sarvam_preview, gemini or gemini_preview
        self.deepgram = deepgram or deepgram_preview
        self.hits: dict[str, deque] = defaultdict(deque)
        self.locks: dict[str, asyncio.Lock] = {}

    # the day's count of NEW previews, kept in a small file so a restart does not give a new allowance
    def _counts(self) -> dict:
        day = time.strftime("%Y-%m-%d", time.gmtime(self.clock()))
        try:
            data = json.loads((self.dir / "counts.json").read_text())
            if data.get("day") == day:
                return data
        except Exception:  # noqa: BLE001
            pass
        return {"day": day, "standard": 0, "live": 0}

    def _save_counts(self, data: dict) -> None:
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.dir / "counts.json.tmp"
            tmp.write_text(json.dumps(data))
            os.replace(tmp, self.dir / "counts.json")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"VOICE PREVIEW: could not save the day's count ({type(e).__name__})")

    def _limited(self, ip: str) -> bool:
        now = self.clock()
        q = self.hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= self.per_ip:
            return True
        q.append(now)
        if len(self.hits) > 2000:  # forget old addresses
            for key in [k for k, v in self.hits.items() if not v or now - v[-1] > 60]:
                self.hits.pop(key, None)
        return False

    def _path(self, engine: str, lang: str, voice: str, text: str) -> Path:
        model = os.getenv("SARVAM_MODEL", "bulbul:v4-flash") if engine == "standard" else os.getenv("GEMINI_PREVIEW_MODEL", "gemini-3.8-flash-tts")
        key = hashlib.sha256(f"{engine}|{model}|{voice}|{lang}|{text}".encode()).hexdigest()[:40]
        return self.dir / f"{key}.audio"

    async def get(self, engine: str, lang: str, voice: str, ip: str = "unknown") -> Result:
        if engine == "live" and lang not in SAMPLES:
            lang = "en"  # update FY: a Live voice speaks any language; the sample is in English when we have no line for the language
        if engine not in ("standard", "live") or lang not in SAMPLES:
            return Result.error(400, "bad_request")
        valid = valid_standard(lang, voice) if engine == "standard" else (valid_live(voice) and voice != COPY)
        if not valid:
            return Result.error(400, "unknown_voice")
        if not preview_enabled(engine) or (engine == "standard" and is_deepgram(voice) and not os.getenv("DEEPGRAM_API_KEY")):
            return Result.error(503, "preview_off")
        if self._limited(ip):
            return Result.error(429, "slow_down")
        text = SAMPLES[lang]
        path = self._path(engine, lang, voice, text)
        try:
            if path.exists():
                data = path.read_bytes()
                return Result(200, data, "audio/mpeg" if data[:3] in (b"ID3",) or data[:2] == b"\xff\xfb" else "audio/wav")
        except OSError:
            pass
        lock = self.locks.setdefault(path.name, asyncio.Lock())
        async with lock:  # two people pressing the same preview at once make it once
            try:
                if path.exists():
                    data = path.read_bytes()
                    return Result(200, data, "audio/mpeg" if data[:3] == b"ID3" or data[:2] == b"\xff\xfb" else "audio/wav")
            except OSError:
                pass
            counts = self._counts()
            if counts[engine] >= self.daily[engine]:
                return Result.error(429, "daily_limit")
            counts[engine] += 1  # counted before the call: a failing call must not be repeated without end either
            self._save_counts(counts)
            try:
                audio, kind = await ((self.deepgram if is_deepgram(voice) else self.sarvam)(voice, lang, text) if engine == "standard" else self.gemini(voice, lang, text))
            except PreviewError as e:
                if e.status in (400, 404, 422):
                    mark_bad(("deepgram" if is_deepgram(voice) else "sarvam") if engine == "standard" else "gemini", voice)
                    return Result.error(502, "voice_refused")
                if e.status in (402, 403):
                    logger.warning(f"VOICE PREVIEW: the {engine} service refused the request ({e.status}); previews stay unavailable until it is fixed")
                    return Result.error(503, "preview_unavailable")
                return Result.error(502, "preview_failed")
            except Exception as e:  # noqa: BLE001
                logger.warning(f"VOICE PREVIEW: {type(e).__name__}")
                return Result.error(502, "preview_failed")
            try:
                self.dir.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(audio)
                os.replace(tmp, path)
            except OSError as e:
                logger.warning(f"VOICE PREVIEW: could not store a preview ({type(e).__name__}); it will be made again next time")
            return Result(200, audio, kind)


# --- HTTP -------------------------------------------------------------------------------------------------------------
class VoiceRoutes:
    """ASGI middleware: GET /voices (the lists) and GET /voice-preview?engine=&lang=&voice= (a short sample). Everything else passes on."""

    def __init__(self, app, previewer: Previewer | None = None, trust_cloudflare: bool = False):
        self.app, self.previewer, self.trust_cloudflare = app, previewer or Previewer(), trust_cloudflare

    def _ip(self, scope) -> str:
        headers = dict(scope.get("headers", []))
        real = headers.get(b"cf-connecting-ip", b"").strip() if self.trust_cloudflare else b""
        if real:
            return real.decode("latin-1")
        value = headers.get(b"x-forwarded-for", b"").strip()
        if value:
            return value.decode("latin-1").split(",")[-1].strip()
        client = scope.get("client")
        return client[0] if client else "unknown"

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD") or scope["path"].rstrip("/") not in ("/voices", "/voice-preview", "/deepgram-check", "/deepgram-multi-check"):
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/")
        set_zone(dict(re.findall(r"([^&=]+)=([^&]*)", scope.get("query_string", b"").decode("latin-1"))).get("zone"))  # the page's region for this request
        if path == "/deepgram-multi-check":
            body = json.dumps(await deepgram_multi_probe(zone()), indent=2, ensure_ascii=False).encode()
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json; charset=utf-8"), (b"cache-control", b"no-store"), (b"access-control-allow-origin", b"*")]})
            return await send({"type": "http.response.body", "body": b"" if scope["method"] == "HEAD" else body})
        if path == "/deepgram-check":
            body = json.dumps(await deepgram_probe(zone()), indent=2).encode()
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json"), (b"cache-control", b"no-store"), (b"access-control-allow-origin", b"*")]})
            return await send({"type": "http.response.body", "body": b"" if scope["method"] == "HEAD" else body})
        if path == "/voices":
            query = dict(re.findall(r"([^&=]+)=([^&]*)", scope.get("query_string", b"").decode("latin-1")))
            data = catalog()
            try:  # update FN: which speech-to-speech models this server can use (names only, never keys)
                data["live_providers"] = [n for n, v in (("gemini", "GEMINI_API_KEY"), ("openai", "OPENAI_API_KEY")) if os.environ.get(v) and (n == "gemini" or os.getenv("ENABLE_OPENAI") == "1")]
            except Exception:  # noqa: BLE001
                data["live_providers"] = ["gemini"]
            try:  # update FK: the voice-copy settings, and (with ?all=1) the speaker names Sarvam listed at start-up; never able to break the list
                import clone

                data["cloning"] = clone.info()
                if query.get("all") == "1":
                    data["discovered"] = clone.discovered()
                clone.start_discovery()
                clone.service().schedule_cleanup()
            except Exception as e:  # noqa: BLE001
                logger.warning(f"VOICES: the voice-copy part failed ({type(e).__name__})")
                data["cloning"] = {"enabled": False, "reason": "error"}
            res = Result(200, json.dumps(data).encode())
            cache = b"no-store" if query.get("all") == "1" else b"public, max-age=60"
        else:
            query = dict(re.findall(r"([^&=]+)=([^&]*)", scope.get("query_string", b"").decode("latin-1")))
            res = await self.previewer.get(query.get("engine", ""), query.get("lang", ""), _unquote(query.get("voice", "")), self._ip(scope))
            cache = b"public, max-age=86400" if res.status == 200 else b"no-store"
        headers = [(b"content-type", res.kind.encode()), (b"cache-control", cache), (b"x-content-type-options", b"nosniff")]
        await send({"type": "http.response.start", "status": res.status, "headers": headers})
        await send({"type": "http.response.body", "body": b"" if scope["method"] == "HEAD" else res.body})


def _unquote(value: str) -> str:
    from urllib.parse import unquote

    return unquote(value)[:64]
