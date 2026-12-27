"""Voice cloning, enrol once (update FK).

The person records 8 to 20 seconds of their own voice BEFORE the call (and agrees that it is their own voice). The server sends it to
Sarvam's Instant Voice Cloning and gets back a voice id (`svc-<uuid>`). During the call, a sentence spoken in language X is read out in the
voice cloned from X's speaker: the cloned voice speaks the TARGET language (Sarvam's clone speaks any supported language: cross-lingual).

Rules that keep this safe and cheap (all of them are switches or limits, none is a promise about the vendor):
* Off with VOICE_CLONING=0, and off when there is no SARVAM_API_KEY (the page is told why).
* The recording is checked here first (mono 16-bit WAV, 8 to 20 s, not silent, small) so a bad recording costs nothing.
* A person can make 3 per hour, the whole server 20 per day (CLONE_DAILY_MAX). A voice copy is deleted at Sarvam after CLONE_TTL_HOURS (24)
  or when the person taps delete (secret delete token, kept only as a hash). A deletion that failed is retried later.
* Speaking with a clone is capped per call (CLONE_CALL_MAX_CHARS, 3000 characters). Any failure speaks with the normal voice instead, once
  per sentence, never a retry loop, never silence.
* A voice id that is not in this server's own list is ignored (so nobody can use a voice they did not make).
* Keys are only read from the environment and never written to a log.

Everything about the vendor's API below comes from Sarvam's documentation (25 Dec 2026); none of it has been run against the live service from
here, which is why every vendor call is wrapped and every failure has a fallback.
"""
from __future__ import annotations

import array
import asyncio
import hashlib
import io
import json
import os
import re
import secrets
import time
import wave
from collections import defaultdict, deque
from pathlib import Path

from loguru import logger

CLONE_ID = re.compile(r"^svc-[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
# Update GB: one recording, spoken in any language, is used for every language the standard engine speaks (Sarvam clones across languages).
BCP47 = {"en": "en-IN", "hi": "hi-IN", "te": "te-IN", "ta": "ta-IN", "bn": "bn-IN", "mr": "mr-IN", "gu": "gu-IN", "kn": "kn-IN", "ml": "ml-IN", "pa": "pa-IN", "or": "od-IN"}
ALL = "all"  # the page's key for "this one voice for every language"
API = "https://api.sarvam.ai"

# The sentence the person reads (about 12 seconds) and the agreement they accept. The Hindi and Telugu lines were written by Claude:
# a native speaker should read them. {h} is the number of hours before the copy is deleted.
PASSAGE = {
    "en": "Hello, this is my voice. I am recording a short sample so that the translator can speak in a voice that sounds like mine. The weather is nice today, and it is a pleasure to talk with you.",
    "hi": "नमस्ते, यह मेरी आवाज़ है। यह एक छोटा सा नमूना है, ताकि अनुवादक मेरी आवाज़ जैसी आवाज़ में बोल सके। आज मौसम अच्छा है, और आपसे बात करके बहुत अच्छा लग रहा है।",
    "te": "నమస్కారం, ఇది నా గొంతు. అనువాదకుడు నా గొంతులాగే మాట్లాడగలిగేలా ఈ చిన్న నమూనాను రికార్డ్ చేస్తున్నాను. ఈ రోజు వాతావరణం బాగుంది, మీతో మాట్లాడటం చాలా సంతోషంగా ఉంది.",
}
CONSENT = {
    "en": "This is my own voice, or the speaker allowed it. My recording goes to Sarvam AI to make a voice copy. The copy is deleted after {h} hours, or when I delete it.",
    "hi": "यह मेरी अपनी आवाज़ है, या बोलने वाले ने इसकी अनुमति दी है। मेरी रिकॉर्डिंग आवाज़ की कॉपी बनाने के लिए Sarvam AI को भेजी जाती है। कॉपी {h} घंटे बाद, या मेरे मिटाने पर, हटा दी जाती है।",
    "te": "ఇది నా సొంత గొంతు, లేదా మాట్లాడే వ్యక్తి అనుమతి ఇచ్చారు. గొంతు కాపీ తయారు చేయడానికి నా రికార్డింగ్ Sarvam AI కి వెళ్తుంది. ఆ కాపీ {h} గంటల తర్వాత, లేదా నేను తొలగించినప్పుడు, తొలగించబడుతుంది.",
}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def ttl_hours() -> int:
    return max(1, _int("CLONE_TTL_HOURS", 24))


def min_secs() -> float:
    return float(_int("CLONE_MIN_SECS", 12))


def max_secs() -> float:
    return float(_int("CLONE_MAX_SECS", 30))


def status() -> tuple[bool, str]:
    """(on, reason). The reason is given to the page when it is off."""
    if os.getenv("VOICE_CLONING", "1") == "0":
        return False, "switched_off"
    if not os.getenv("SARVAM_API_KEY"):
        return False, "no_key"
    return True, ""


def info() -> dict:
    """The `cloning` part of GET /voices."""
    on, why = status()
    h = ttl_hours()
    return {
        "enabled": on,
        "reason": why,
        "min_secs": min_secs(),
        "max_secs": max_secs(),
        "passage": PASSAGE,
        "consent": {k: v.format(h=h) for k, v in CONSENT.items()},
        "ttl_hours": h,
        "price_note": "Speaking in a copied voice is billed per character (about Rs 2 per 1,000 characters, the same as a normal voice). Making the copy: price not published.",
    }


# --- The recording ----------------------------------------------------------------------------------------------------
def check_wav(data: bytes) -> tuple[bool, str, dict]:
    """Is this recording good enough to send? Returns (ok, reason, facts). Reasons: bad_audio, too_short, too_long, silent, too_big."""
    if not data or len(data) > _int("CLONE_MAX_BYTES", 3_000_000):
        return False, "too_big" if data else "bad_audio", {}
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            channels, width, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            if channels != 1 or width != 2 or not 8000 <= rate <= 48000 or w.getcomptype() != "NONE":
                return False, "bad_audio", {}
            raw = w.readframes(frames)
    except (wave.Error, EOFError, ValueError, OSError):
        return False, "bad_audio", {}
    secs = frames / rate if rate else 0.0
    facts = {"secs": round(secs, 1), "rate": rate}
    if secs < min_secs():
        return False, "too_short", facts
    if secs > max_secs():
        return False, "too_long", facts
    samples = array.array("h")
    samples.frombytes(raw[: len(raw) - len(raw) % 2])
    if samples.itemsize != 2:  # pragma: no cover
        return False, "bad_audio", facts
    import sys

    if sys.byteorder == "big":  # pragma: no cover
        samples.byteswap()
    n = len(samples)
    if n == 0:
        return False, "bad_audio", facts
    rms = (sum(s * s for s in samples) / n) ** 0.5
    peak = max(max(samples), -min(samples))
    facts["rms"] = round(rms)
    if rms < _int("CLONE_MIN_RMS", 150) or peak < _int("CLONE_MIN_PEAK", 1000):
        return False, "silent", facts
    return True, "", facts


# --- What is kept on the server ---------------------------------------------------------------------------------------
def _dir() -> Path:
    return Path(os.getenv("CLONE_DIR", "/tmp/voice-clone"))


class Registry:
    """The copies this server made: voice id, a hash of the delete token, the day made, the language. One small JSON file."""

    def __init__(self, directory=None, clock=time.time):
        self.dir = Path(directory or _dir())
        self.clock = clock
        self._data: dict | None = None

    @property
    def path(self) -> Path:
        return self.dir / "registry.json"

    def _load(self) -> dict:
        if self._data is None:
            try:
                self._data = json.loads(self.path.read_text())
            except Exception:  # noqa: BLE001
                self._data = {}
        return self._data

    def _save(self) -> None:
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data or {}))
            os.replace(tmp, self.path)
        except OSError as e:
            logger.warning(f"CLONE: could not store the list of voice copies ({type(e).__name__})")

    def add(self, voice_id: str, token_hash: str, language: str) -> None:
        self._load()[voice_id] = {"t": token_hash, "created": self.clock(), "lang": language, "fails": 0}
        self._save()

    def has(self, voice_id) -> bool:
        return isinstance(voice_id, str) and voice_id in self._load()

    def language(self, voice_id: str) -> str | None:
        return (self._load().get(voice_id) or {}).get("lang")

    def token_ok(self, voice_id: str, token: str) -> bool:
        row = self._load().get(voice_id)
        return bool(row and token and secrets.compare_digest(row["t"], hashlib.sha256(token.encode()).hexdigest()))

    def remove(self, voice_id: str) -> None:
        self._load().pop(voice_id, None)
        self._save()

    def expired(self, hours: float) -> list[str]:
        cutoff = self.clock() - hours * 3600
        return [vid for vid, row in self._load().items() if row.get("created", 0) < cutoff]

    def failed(self, voice_id: str) -> int:
        row = self._load().get(voice_id)
        if row is None:
            return 0
        row["fails"] = row.get("fails", 0) + 1
        self._save()
        return row["fails"]

    def count(self) -> int:
        return len(self._load())


# --- The vendor (replaceable in tests) --------------------------------------------------------------------------------
class VendorError(Exception):
    def __init__(self, status: int, detail: str = ""):
        super().__init__(detail)
        self.status, self.detail = status, detail


async def vendor_create(wav: bytes, name: str, lang: str) -> str:
    """POST /voices/create (multipart: file, name, language). Returns the new voice id."""
    import aiohttp

    form = aiohttp.FormData()
    form.add_field("file", wav, filename="voice.wav", content_type="audio/wav")
    form.add_field("name", name)
    form.add_field("language", BCP47[lang])
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as session:
        async with session.post(f"{API}/voices/create", data=form, headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]}) as resp:
            text = await resp.text()
            if resp.status not in (200, 201):
                raise VendorError(resp.status, text[:300])
    try:
        voice_id = json.loads(text)["data"]["voice_id"]
    except Exception as e:  # noqa: BLE001
        raise VendorError(502, "no voice id in the answer") from e
    if not CLONE_ID.match(str(voice_id)):
        raise VendorError(502, "unexpected voice id")
    return str(voice_id)


async def vendor_delete(voice_id: str) -> None:
    """DELETE /voices/delete/{voice_id}. A voice that is already gone (404) counts as deleted."""
    import aiohttp

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
        async with session.delete(f"{API}/voices/delete/{voice_id}", headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]}) as resp:
            if resp.status not in (200, 202, 204, 404):
                raise VendorError(resp.status, (await resp.text())[:200])


async def vendor_stream(voice_id: str, text: str, lang: str, codec: str = "linear16", rate: int = 24000):
    """POST /voices/clone/stream. Async generator of audio bytes. The HTTP status is checked BEFORE any body is read (a failure is a VendorError
    and nothing has been yielded); a connection that ends in the middle simply ends the stream."""
    import aiohttp

    form = aiohttp.FormData()
    form.add_field("voice_id", voice_id)
    form.add_field("text", text)
    form.add_field("language_code", BCP47[lang])
    form.add_field("output_audio_codec", codec)
    if codec != "mp3":
        form.add_field("speech_sample_rate", str(rate))
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30, sock_read=15)) as session:
        async with session.post(f"{API}/voices/clone/stream", data=form, headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]}) as resp:
            if resp.status != 200:
                raise VendorError(resp.status, (await resp.text())[:200])
            async for chunk in resp.content.iter_chunked(4096):
                if chunk:
                    yield chunk


# --- The service ------------------------------------------------------------------------------------------------------
class Reply:
    def __init__(self, status: int, body: dict | bytes, kind: str = "application/json"):
        self.status, self.body, self.kind = status, body, kind

    @staticmethod
    def error(status: int, reason: str, **more) -> "Reply":
        return Reply(status, {"error": reason, **more})


class CloneService:
    def __init__(self, registry: Registry | None = None, create=None, delete=None, stream=None, clock=time.time, per_ip_per_hour=3, daily_max=None, previewer=None):
        self.registry = registry or Registry(clock=clock)
        self.create, self.delete, self.stream = create or vendor_create, delete or vendor_delete, stream or vendor_stream
        self.clock = clock
        self.per_ip = per_ip_per_hour
        self.daily_max = int(daily_max if daily_max is not None else _int("CLONE_DAILY_MAX", 20))
        self.previewer = previewer
        self.hits: dict[str, deque] = defaultdict(deque)
        self.locks: dict[str, asyncio.Lock] = {}
        self._last_cleanup = 0.0
        self._creating = asyncio.Lock()

    # counts of creations today, kept in a file so a restart does not give a new allowance
    def _counts(self) -> dict:
        day = time.strftime("%Y-%m-%d", time.gmtime(self.clock()))
        try:
            data = json.loads((self.registry.dir / "counts.json").read_text())
            if data.get("day") == day:
                return data
        except Exception:  # noqa: BLE001
            pass
        return {"day": day, "created": 0}

    def _save_counts(self, data: dict) -> None:
        try:
            self.registry.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.registry.dir / "counts.json.tmp"
            tmp.write_text(json.dumps(data))
            os.replace(tmp, self.registry.dir / "counts.json")
        except OSError:
            pass

    def _limited(self, ip: str) -> bool:
        now, q = self.clock(), self.hits[ip]
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= self.per_ip:
            return True
        q.append(now)
        return False

    async def create_voice(self, wav: bytes, language: str, consent: bool, ip: str = "unknown") -> Reply:
        on, why = status()
        if not on:
            return Reply.error(503, "off" if why == "switched_off" else "no_key")
        if language in ("any", "", None):
            language = "en"  # the person may speak in any language; the language only labels the recording for the service
        if language not in BCP47:
            return Reply.error(400, "bad_request")
        if not consent:
            return Reply.error(400, "no_consent")
        ok, reason, facts = check_wav(wav)
        if not ok:
            return Reply.error(400, reason, **facts)
        if self._limited(ip):
            return Reply.error(429, "slow_down")
        async with self._creating:  # the daily count and the vendor call are one step: two people cannot both take the last place
            counts = self._counts()
            if counts["created"] >= self.daily_max:
                return Reply.error(429, "daily_limit")
            counts["created"] += 1  # counted before the call: a failing call must not be repeated without end either
            self._save_counts(counts)
            try:
                voice_id = await self.create(wav, "tv-" + secrets.token_hex(4), language)
            except VendorError as e:
                logger.warning(f"CLONE: Sarvam refused to make a voice copy (status {e.status})")
                return Reply.error(502, "vendor_failed", vendor_status=e.status if e.status in (400, 401, 402, 403, 422, 429) else 502)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"CLONE: making a voice copy failed ({type(e).__name__})")
                return Reply.error(502, "vendor_failed")
        token = secrets.token_urlsafe(24)
        self.registry.add(voice_id, hashlib.sha256(token.encode()).hexdigest(), language)
        logger.info(f"CLONE: a voice copy was made ({language}, {facts.get('secs')} s); deleted after {ttl_hours()} h")
        self.schedule_cleanup()
        return Reply(200, {"voice_id": voice_id, "delete_token": token, "language": language, "expires_in_hours": ttl_hours()})

    async def delete_voice(self, voice_id: str, token: str) -> Reply:
        if not CLONE_ID.match(voice_id or "") or not self.registry.has(voice_id):
            return Reply.error(404, "unknown_voice")
        if not self.registry.token_ok(voice_id, token or ""):
            return Reply.error(403, "bad_token")
        try:
            await self.delete(voice_id)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"CLONE: could not delete a voice copy now ({type(e).__name__}); it is tried again later")
            return Reply.error(502, "vendor_failed")
        self.registry.remove(voice_id)
        logger.info("CLONE: a voice copy was deleted by its owner")
        return Reply(200, {"ok": True})

    async def cleanup(self) -> int:
        """Delete the copies older than the limit. A failed deletion stays on the list and is tried again (given up after 5 tries, logged)."""
        done = 0
        if not os.getenv("SARVAM_API_KEY"):
            return 0
        for vid in self.registry.expired(ttl_hours()):
            try:
                await self.delete(vid)
                self.registry.remove(vid)
                done += 1
            except Exception as e:  # noqa: BLE001
                if self.registry.failed(vid) >= 5:
                    self.registry.remove(vid)
                    logger.warning(f"CLONE: gave up deleting an old voice copy ({type(e).__name__}); delete it by hand in the Sarvam dashboard")
        if done:
            logger.info(f"CLONE: {done} old voice cop{'y' if done == 1 else 'ies'} deleted")
        return done

    def schedule_cleanup(self) -> None:
        """At most every 15 minutes, in the background, when the server is used."""
        now = self.clock()
        if now - self._last_cleanup < 900:
            return
        self._last_cleanup = now
        try:
            asyncio.get_running_loop().create_task(self.cleanup())
        except RuntimeError:
            pass

    async def preview(self, voice_id: str, lang: str | None, ip: str = "unknown") -> Reply:
        """A short sample (the same line the voice list uses) in the copied voice. Made once, kept on disk, counted in the preview daily cap."""
        from voices import SAMPLES

        on, why = status()
        if not on:
            return Reply.error(503, "off" if why == "switched_off" else "no_key")
        if not self.registry.has(voice_id):
            return Reply.error(404, "unknown_voice")
        lang = lang if lang in SAMPLES else (self.registry.language(voice_id) or "en")
        text = SAMPLES[lang]
        path = self.registry.dir / "preview" / (hashlib.sha256(f"{voice_id}|{lang}|{text}".encode()).hexdigest()[:40] + ".mp3")
        try:
            if path.exists():
                return Reply(200, path.read_bytes(), "audio/mpeg")
        except OSError:
            pass
        pv = self.previewer
        if pv is not None and pv._limited(ip):
            return Reply.error(429, "slow_down")
        lock = self.locks.setdefault(path.name, asyncio.Lock())
        async with lock:
            if path.exists():
                try:
                    return Reply(200, path.read_bytes(), "audio/mpeg")
                except OSError:
                    pass
            if pv is not None:
                counts = pv._counts()
                if counts["standard"] >= pv.daily["standard"]:
                    return Reply.error(429, "daily_limit")
                counts["standard"] += 1
                pv._save_counts(counts)
            audio = bytearray()
            try:
                async for chunk in self.stream(voice_id, text, lang, "mp3", 24000):
                    audio += chunk
                    if len(audio) > 2_000_000:
                        break
            except VendorError as e:
                logger.warning(f"CLONE: preview refused (status {e.status})")
                return Reply.error(502, "preview_failed")
            except Exception as e:  # noqa: BLE001
                logger.warning(f"CLONE: preview failed ({type(e).__name__})")
                return Reply.error(502, "preview_failed")
            if not audio:
                return Reply.error(502, "preview_failed")
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(bytes(audio))
                os.replace(tmp, path)
            except OSError:
                pass
            return Reply(200, bytes(audio), "audio/mpeg")


SERVICE: CloneService | None = None


def service() -> CloneService:
    global SERVICE
    if SERVICE is None:
        from voices import Previewer

        SERVICE = CloneService(previewer=Previewer())
    return SERVICE


# --- The call ---------------------------------------------------------------------------------------------------------
def clean_clones(obj, log: bool = True, registry: Registry | None = None) -> dict:
    """The `clones` field of the page: {language: voice id}. Only a well-formed id that this server made is kept."""
    out: dict = {}
    if not isinstance(obj, dict):
        return out
    reg = registry or service().registry
    for lang, vid in obj.items():
        if (lang not in BCP47 and lang != ALL) or vid is None:
            continue
        if isinstance(vid, str) and CLONE_ID.match(vid) and reg.has(vid):
            if lang == ALL:
                out.update({code: vid for code in BCP47})  # one voice for every language
            else:
                out[lang] = vid
        elif log:
            logger.info("CLONE: a voice copy from the page was ignored (unknown or badly formed)")
    return out if status()[0] else {}


def apply_clone(seat, data) -> tuple[bool, dict | str]:
    """`set-voice` with {engine:'standard', clone:{lang, voice_id|null}}. Used from the next sentence."""
    clone = data.get("clone") if isinstance(data, dict) else None
    if not isinstance(clone, dict) or data.get("engine") != "standard":
        return False, "unknown_voice"
    lang, vid = clone.get("lang"), clone.get("voice_id")
    if lang not in BCP47 and lang != ALL:
        return False, "unknown_voice"
    clones = dict(getattr(seat, "clones", None) or {})
    targets = list(BCP47) if lang == ALL else [lang]
    if vid is None:
        for code in targets:
            clones.pop(code, None)
        seat.clones = clones
        return True, {"ok": True, "applies": "next_sentence", "lang": lang, "clone": None}
    if not status()[0]:
        return False, "cloning_off"
    if not (isinstance(vid, str) and CLONE_ID.match(vid) and service().registry.has(vid)):
        return False, "unknown_voice"
    for code in targets:
        clones[code] = vid
    seat.clones = clones
    seat.clone_failures = 0
    return True, {"ok": True, "applies": "next_sentence", "lang": lang, "clone": vid}


def clone_for(seat, target: str) -> tuple[str, str] | None:
    """Which copy speaks a sentence that is read out in `target`? The one of the person who SPOKE it: the other language of the pair
    (one device: the two languages of the pair; two devices: this page's own language). Returns (voice id, source language) or None."""
    clones = getattr(seat, "clones", None)
    if not clones or getattr(seat, "clone_failures", 0) >= 2 or getattr(seat, "clone_chars", 0) >= _int("CLONE_CALL_MAX_CHARS", 3000):
        return None
    for source in (getattr(seat, "lang", None), getattr(seat, "hears", None)):
        if source and source != target and source in clones:
            return clones[source], source
    return None


def split_text(text: str, limit: int = 1000) -> list[str]:
    """Pieces of at most `limit` characters, cut at a sentence end where possible."""
    text = (text or "").strip()
    out = []
    while len(text) > limit:
        cut = max(text.rfind(m, 0, limit) for m in (". ", "? ", "! ", "। ", "\n"))
        cut = cut + 1 if cut > 0 else limit
        out.append(text[:cut].strip())
        text = text[cut:].strip()
    if text:
        out.append(text)
    return out


# --- Voice discovery --------------------------------------------------------------------------------------------------
SPEAKER = re.compile(r"\b([a-z]+_(?:en|hi|te|ta|kn|ml|mr|bn|gu|pa|od)_[a-z_]+)\b")


def parse_speakers(text: str) -> dict:
    """The valid speaker names in a 400 answer, grouped by language. Never raises."""
    try:
        found: dict[str, list] = {}
        for name in SPEAKER.findall(str(text or "")):
            lang = name.split("_")[1]
            if name not in found.setdefault(lang, []):
                found[lang].append(name)
        return found
    except Exception:  # noqa: BLE001
        return {}


async def discover(post=None) -> dict:
    """ONE text-to-speech request with a speaker name that does not exist and a one-character text. Sarvam answers 400 and lists the valid
    speakers; they are logged (one line) and stored, so the Telugu voices can be picked from the real list. Never raises. Whether Sarvam
    bills a refused request is NOT verified (a 400 produces no audio); VOICE_DISCOVERY=0 switches it off."""
    if os.getenv("VOICE_DISCOVERY", "1") == "0" or not os.getenv("SARVAM_API_KEY"):
        return {}
    path = _dir() / "speakers.json"
    try:
        old = json.loads(path.read_text())
        if time.time() - old.get("at", 0) < 7 * 86400 and old.get("speakers"):
            return old["speakers"]
    except Exception:  # noqa: BLE001
        pass
    try:
        if post is None:
            import aiohttp

            async def post(body):
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
                    async with session.post(f"{API}/text-to-speech", json=body, headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]}) as resp:
                        return resp.status, await resp.text()

        status_code, text = await post({"text": "a", "target_language_code": "en-IN", "speaker": "zz_invalid_voice", "model": os.getenv("SARVAM_MODEL", "bulbul:v4-flash")})
        speakers = parse_speakers(text) if status_code == 400 else {}
        if not speakers:
            logger.info(f"VOICES: discovery found no list (status {status_code})")
            return {}
        logger.info("VOICES: sarvam v4 " + " ".join(f"{lang}: {sorted(names)}" for lang, names in sorted(speakers.items()) if lang in ("te", "hi", "en")))
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"at": time.time(), "speakers": speakers}))
        except OSError:
            pass
        return speakers
    except Exception as e:  # noqa: BLE001
        logger.info(f"VOICES: discovery failed ({type(e).__name__})")
        return {}


def discovered() -> dict:
    try:
        return json.loads((_dir() / "speakers.json").read_text()).get("speakers", {})
    except Exception:  # noqa: BLE001
        return {}


_discovery_started = False


def start_discovery() -> None:
    """Once per server run, in the background, the first time the server is used."""
    global _discovery_started
    if _discovery_started:
        return
    _discovery_started = True
    try:
        asyncio.get_running_loop().create_task(discover())
    except RuntimeError:
        _discovery_started = False


# --- HTTP -------------------------------------------------------------------------------------------------------------
class CloneRoutes:
    """ASGI middleware: POST /voice-clone/create?language=hi&consent=yes (body = the WAV), DELETE /voice-clone/<id> (header X-Delete-Token),
    POST /voice-clone/preview (JSON {voice_id, lang?}). Everything else passes on."""

    def __init__(self, app, svc: CloneService | None = None, trust_cloudflare: bool = False):
        self.app, self._svc, self.trust_cloudflare = app, svc, trust_cloudflare

    @property
    def svc(self) -> CloneService:
        return self._svc or service()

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

    async def _body(self, receive, limit: int) -> bytes | None:
        chunks, size = [], 0
        while True:
            msg = await receive()
            if msg["type"] != "http.request":
                return None
            chunks.append(msg.get("body", b""))
            size += len(chunks[-1])
            if size > limit:
                return None
            if not msg.get("more_body"):
                return b"".join(chunks)

    async def _send(self, send, reply: Reply):
        body = reply.body if isinstance(reply.body, bytes) else json.dumps(reply.body).encode()
        await send({"type": "http.response.start", "status": reply.status, "headers": [
            (b"content-type", reply.kind.encode()), (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff")]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "") if scope["type"] == "http" else ""
        if not path.startswith("/voice-clone/") or scope["method"] not in ("POST", "DELETE"):
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        ip = self._ip(scope)
        query = dict(re.findall(r"([^&=]+)=([^&]*)", scope.get("query_string", b"").decode("latin-1")))
        try:
            if path == "/voice-clone/create" and scope["method"] == "POST":
                body = await self._body(receive, _int("CLONE_MAX_BYTES", 3_000_000))
                if body is None:
                    return await self._send(send, Reply.error(400, "too_big"))
                reply = await self.svc.create_voice(body, query.get("language", ""), query.get("consent") == "yes", ip)
            elif path == "/voice-clone/preview" and scope["method"] == "POST":
                body = await self._body(receive, 2000)
                data = json.loads(body or b"{}") if body is not None else {}
                data = data if isinstance(data, dict) else {}
                reply = await self.svc.preview(str(data.get("voice_id", ""))[:60], data.get("lang"), ip)
            elif scope["method"] == "DELETE":
                from urllib.parse import unquote

                reply = await self.svc.delete_voice(unquote(path[len("/voice-clone/"):])[:60], headers.get(b"x-delete-token", b"").decode("latin-1")[:80])
            else:
                reply = Reply.error(404, "not_found")
        except Exception as e:  # noqa: BLE001  (a failing route must never take the server down)
            logger.warning(f"CLONE: route failed ({type(e).__name__})")
            reply = Reply.error(500, "failed")
        await self._send(send, reply)
