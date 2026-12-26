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
STANDARD_LANGS = tuple(_STANDARD)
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
    return [v[0] for v in _STANDARD.get(lang, [])]


def default_standard(lang: str) -> str:
    """The default Sarvam voice for a language (the environment can still change it: SARVAM_VOICE_EN, _HI, _TE)."""
    env = os.getenv(f"SARVAM_VOICE_{lang.upper()}")
    return env or STANDARD_DEFAULTS.get(lang) or STANDARD_DEFAULTS["en"]


def default_live() -> str:
    """What Live voice uses when the person chose nothing: the server's GEMINI_VOICE, or a copy of each speaker's voice."""
    raw = (os.getenv("GEMINI_VOICE") or "").strip()
    if raw.lower() in ("", "clone", COPY):
        return COPY
    return raw  # the person running the server may name any preset voice; a page may only pick from the list


def valid_standard(lang: str, voice) -> bool:
    return isinstance(voice, str) and voice in standard_ids(lang) and not is_bad("sarvam", voice)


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
    standard = {
        lang: [
            {"id": vid, "name": name, "style": style, "gender": gender, "default": vid == default_standard(lang), "sample": SAMPLES.get(lang, "")}
            for vid, name, style, gender in rows
            if not is_bad("sarvam", vid)
        ]
        for lang, rows in _STANDARD.items()
    }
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

    def __init__(self, cache_dir=None, per_ip_per_min=10, daily_max=None, daily_max_live=None, clock=time.time, sarvam=None, gemini=None):
        self.dir = Path(cache_dir or os.getenv("VOICE_PREVIEW_DIR", "/tmp/voice-preview"))
        self.per_ip = per_ip_per_min
        self.daily = {
            "standard": int(daily_max if daily_max is not None else os.getenv("VOICE_PREVIEW_DAILY_MAX", "60")),
            "live": int(daily_max_live if daily_max_live is not None else os.getenv("VOICE_PREVIEW_LIVE_DAILY_MAX", "30")),
        }
        self.clock = clock
        self.sarvam, self.gemini = sarvam or sarvam_preview, gemini or gemini_preview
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
        if not preview_enabled(engine):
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
                audio, kind = await (self.sarvam(voice, lang, text) if engine == "standard" else self.gemini(voice, lang, text))
            except PreviewError as e:
                if e.status in (400, 404, 422):
                    mark_bad("sarvam" if engine == "standard" else "gemini", voice)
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
        if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD") or scope["path"].rstrip("/") not in ("/voices", "/voice-preview"):
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/")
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
