"""Direct voice: speech goes straight to a speech-to-speech translation model (Google's Gemini Live Translate) and the
translated voice comes straight back. No separate speech recognition, translation and voice steps.

It plugs into the same pipeline as the standard engine: `DirectInterpreter` turns what the model returns into the same
frames the standard engine produces (what was said, the translation, the voice), so turn-taking, rooms, the echo
protection, the page's transcript and the hand-over of the voice to the other person all work unchanged.

How it differs from the standard engine, and why it is built this way:

- The model translates *continuously*, as the person talks, and has no notion of turns. A bubble in the transcript is
  therefore closed by silence (`Segmenter`), not by the model.
- A model call is fixed to ONE target language. One device (two languages, nobody taps anything): two connections,
  one per language, and the microphone goes to both. Speech in a connection's own target language is not translated
  (that is the model's rule: `echo_target_language` is off), so exactly one of them answers whichever language is
  spoken, and the app needs no language detection and no tapping. Two devices: one connection, into the other
  person's language.
- Only speech is sent (a voice detector decides), plus a moment before and after. That saves the free quota and means
  a connection can sit unused: the model closes it after 120 s without audio, and it is simply opened again when
  someone speaks (the first moments of speech are kept in a short buffer meanwhile).
"""
import asyncio
import contextlib
import difflib
import os
import wave
import re
import time
from array import array
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone

from loguru import logger

from pipecat.frames.frames import (
    CancelFrame,
    EndFrame,
    InputAudioRawFrame,
    InterimTranscriptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
    StartFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameProcessor

import conversation as conv
from languages import LANGUAGES, fix_sibling_script, script_of

DEBUG_SAVE_VOICE = os.getenv("DEBUG_SAVE_VOICE", "0") == "1"  # for finding where a broken voice comes from: the last 40 s of voice are saved as sound files (see _save_debug)
DEBUG_VOICE_SECS = 40
INPUT_RATE = 16000  # what the model wants: 16-bit mono PCM at 16 kHz, sent in chunks of about 100 ms
OUTPUT_RATE = 24000  # what it returns
CHUNK_BYTES = INPUT_RATE // 10 * 2
SENTENCE_GAP_SECS = 0.8  # a pause this long before a capital letter, after a word without punctuation, means a new sentence began (the model left out the full stop)
AUDIBLE_PEAK = 150  # (of 32767) a piece of the model's voice whose loudest sample is below this is padding, not speech
QUIET_PEAK = 40  # (of 32767) one device: a frame whose loudest sample is below this is a closed microphone, not speech
PREROLL_SECS = 0.5  # (a short burst: the model is known to garble the start of a sentence when it gets much audio at once) kept before the voice detector says "speech": its first word is not lost
VOICE_DONE_SECS = 0.15  # one device, after Stop: the page is released this long after the translated voice has finished playing and no new voice came (0 s when the model says it finished)
HANGOVER_SECS = 1.5  # still sent after speech stops, so the model sees the pause and finishes the sentence
TAIL_QUIET_SECS = 1.2  # ...and while the model is still answering, the stream goes on (silence, in real time) until it has been quiet this long
TAIL_MAX_SECS = 12.0  # ...but never longer than this after the speaker stopped
WAIT_MODEL_SECS = 6.0  # a sentence is not closed as "nothing came back" until this long after the speaker stopped
MANUAL_FALLBACK_SECS = 20.0  # one device: the person forgot to tap Stop; the sentence is sent after this long
IDLE_CLOSE_SECS = 90.0  # a connection nobody used for this long is closed (the model would do it at 120 s)
CONNECT_TIMEOUT = 15.0  # a connection that is still not open after this long is given up (and reported)
UNANSWERED_SECS = 5.0  # speech that got no answer for this long is forgotten when the delay is measured
PENDING_STALE_SECS = 20.0  # audio that waited this long for a connection is forgotten when new audio arrives
RECEIVE_EMPTY_MAX = 50  # passes of receive() that return at once with nothing: the connection is dead, not quiet
PENDING_MAX_SECS = 12.0  # most audio kept for a connection that is still being opened
INTERIM_EVERY = 0.3  # the live words of the speaker are shown this often at most
REFRESH_WAIT_SECS = 15.0  # a language change waits at most this long for the sentence being spoken before the connections are moved
HOLD_SECS = float(os.getenv("DIRECT_HOLD_SECS", os.getenv("PAUSE_SECS", "0.2")))  # update GE: the translated voice waits until the speaker has been quiet this long after the voice detector says "stopped". Times "My speed" it is exactly the pause the person chose (0.1, 0.2, 0.5, 1 or 2 s); it used to be 1.0 s times the setting, five times longer than the setting said. See `_voice`
LEAD_SECS = 0.6  # a translation starts playing only when this much of it is already here (or the model has finished): fewer gaps in the voice
VERDICT_MAX_SECS = 0.5  # update GE: one device, a first voice waits at most this long for the words of the sentence (they say which connection translates, which only repeats)
LEAD_BOOST_MAX = float(os.getenv("DIRECT_LEAD_BOOST_MAX", "1.0"))  # the start of a translation waits up to this much longer after one that broke up, and goes back to normal when the next ones are smooth (0 = off)
LEAD_MAX_SECS = 0.8  # ...but never waits longer than this for that
MIC_GONE_SECS = 1.5  # no microphone sound for this long while "talking" means the microphone went away
HOLD_MAX_ROOM_SECS = 8.0  # two devices only: a very long speech is not held longer than this (nothing can be heard back there)
# Codes the model uses that differ from the app's own
GEMINI_CODES = {"zh": "zh-Hans", "tl": "fil"}  # Gemini names Chinese zh-Hans and Filipino (our Tagalog) fil
FAILURES = (  # (patterns for the error text, reason shown to the person). Whole words only: "generate" must not look like "rate".
    (("location is not supported", "not supported in your", "failed_precondition"), "region"),
    (("api key", "api_key", "permission", "unauthenticated", r"\b403\b", r"\b401\b"), "key"),
    ((r"\b429\b", "quota", "resource_exhausted", r"\brate[ _-]?limit", r"\btoo many requests\b"), "limit"),
    ((r"\b404\b", r"\bnot[ _]found\b", r"\bunsupported\b", "invalid argument", r"\b400\b"), "model"),
    (("heard but returned no translation",), "silent"),
)


def gemini_code(code: str) -> str:
    return GEMINI_CODES.get(code, code)


def base_code(raw) -> str | None:
    """"hi-IN" -> "hi", "zh-Hans" -> "zh". None when it is empty or not a language the app knows."""
    if not raw:
        return None
    base = str(raw).replace("_", "-").split("-")[0].lower()
    base = {"fil": "tl"}.get(base, base)
    return base if base in LANGUAGES else None


def failure_reason(error) -> str:
    text = f"{type(error).__name__} {error}".lower()
    for words, reason in FAILURES:
        if any(re.search(w, text) for w in words):
            return reason
    return "network"


# --- Turning a continuous stream into bubbles ---------------------------------------------------------------------
@dataclass
class Bubble:
    text: str  # what was said
    translation: str  # what the model said back
    heard: str | None  # language that was spoken (None: the model did not say)
    target: str | None  # language it was translated into (None: the model answered nothing)
    silent_input: bool = False  # the model returned no words at all for what was heard (not: words in the wrong language)


def spoken_in(pair, text: str, lang=None) -> str | None:
    """Update GC: which of the two languages of a one-device pair was spoken, judged from what one connection wrote down for it: the language
    code the model gave (when it is one of the pair), else the script of the letters (Telugu letters mean Telugu; Latin letters mean English
    when English is the only Latin-script language of the pair). None when that cannot decide (two languages in one script, no letters)."""
    if not pair or len(pair) != 2:
        return None
    code = base_code(lang) if lang else None
    if code in pair:
        return code
    script = script_of(text or "")
    if script is None:
        return None
    found = [c for c in pair if LANGUAGES.get(c, {}).get("script") == script]
    return found[0] if len(found) == 1 else None


class Segmenter:
    """Collects the pieces of text the model sends while it listens and speaks, and decides when they form one
    bubble: when everything has been quiet for `quiet` seconds (and the person is not talking).

    One device has two connections that hear the same sound. Only one of them translates it (the one whose target is
    NOT the language spoken); the other is silent. The first connection to produce output or voice is the *owner* of
    the bubble; its text is the one shown, and the other connection's voice is dropped (if both answered, the person
    would hear two translations)."""

    QUIET = 1.6  # seconds of nothing, at normal patience
    AFTER_TURN = 0.6  # when the model itself says it has finished
    CLOSING_QUIET = 0.45  # one device, after the person tapped Stop: they said they are done, so the bubble (and the microphone) is released as soon as the voice has played and the model has been quiet this long
    CLOSING_AFTER_TURN = 0.15  # ...and after this short moment when the model has also said it finished

    def __init__(self, quiet: float = QUIET):
        self.quiet, self.scale = quiet, 1.0
        self.pair: tuple | None = None  # one device: the two languages of the call (None with two devices)
        self._reset()

    def _reset(self):
        self.finals: dict[str, list[str]] = {}
        self.interim: dict[str, str] = {}
        self.langs: dict[str, str | None] = {}
        self.out: dict[str, list[str]] = {}
        self.out_at: dict[str, float] = {}  # when the last piece of the translation arrived
        self.owner: str | None = None
        self.last_spoken: str | None = None  # update GI: who spoke the sentence before; assumed again until the sound says otherwise
        self.verdicts: dict[str, str] = {}  # update GC: what each connection's own words say was spoken (one device)
        self._first: str | None = None  # one device: the connection that answered first (the owner until the words say better)
        self.last: float | None = None
        self.turn_done = False
        self.closing = False

    @property
    def spoken(self) -> str | None:
        return self.spoken_firm or self._latin_only() or (self.last_spoken if self.pair and self.last_spoken in self.pair else None)

    def _latin_only(self) -> str | None:
        found = set(self.verdicts.values())
        return next(iter(found)) if len(found) == 1 else None

    @property
    def spoken_firm(self) -> str | None:
        """Update GF: the language that was spoken this sentence (one device), or None while that is not known. In order of trust: (1) words in the
        letters of a language that is not Latin (Telugu or Devanagari letters cannot come from English speech); (2) a connection whose answer
        REPEATS what it heard is the one that translates into the spoken language, and one whose answer is clearly different from what it heard is
        translating, so the other language was spoken (the model's own language code and its letters are unreliable: it writes Telugu speech in
        Latin or Devanagari letters); (3) Latin letters alone (English, when it is the only Latin language of the pair)."""
        found = set(self.verdicts.values())
        by_letters = None
        if len(found) == 1:
            by_letters = next(iter(found))
        elif len(found) == 2:
            other = [c for c in found if LANGUAGES.get(c, {}).get("script") not in (None, "latin")]
            by_letters = other[0] if len(other) == 1 else None
        if by_letters and LANGUAGES.get(by_letters, {}).get("script") not in (None, "latin"):
            return by_letters
        return self._by_answers()

    def _by_answers(self) -> str | None:
        pair = self.pair
        if not pair or len(pair) != 2:
            return None
        texts = {t: _plain(self._heard_text(t)) for t in pair}
        longest = max(texts.values(), key=len, default="")
        verdict = None
        for t in pair:
            answer = _plain(_join(self.out.get(t, [])))
            heard = texts[t] if len(texts[t]) >= 12 else longest
            if len(answer) < 12 or len(heard) < 12:
                continue
            same = _plain_script(answer) == _plain_script(heard)
            ratio = _similar(answer, heard)
            if ratio >= 0.6:
                return t  # it repeats what it heard: this is the language that was spoken
            if ratio <= 0.45 and same and verdict is None:
                verdict = next(c for c in pair if c != t)  # its answer is something else: it translates, so the other language was spoken
        return verdict

    def close_soon(self):
        """The person tapped Stop: nothing more will be said, so the bubble does not wait the long normal time after the model's last sound."""
        self.closing = True

    @property
    def busy(self) -> bool:
        return self.last is not None

    def can_judge(self) -> bool:
        """Update GE: one device, the two languages are written in different scripts, so the words one connection writes down tell which was spoken
        (Telugu letters / Latin letters). Two languages in one script cannot be told that way."""
        if not self.pair or len(self.pair) != 2:
            return False
        a, b = (LANGUAGES.get(c, {}).get("script") for c in self.pair)
        return bool(a and b and a != b)

    @property
    def has_output(self) -> bool:
        return bool(self.out)

    def add_input(self, target: str, text: str, now: float, lang=None, interim: bool = False):
        if not text:
            return
        if lang:
            self.langs[target] = base_code(lang) or self.langs.get(target)
        verdict = spoken_in(self.pair, text, lang)
        if verdict:
            self.verdicts[target] = verdict
        if interim:
            self.interim[target] = text
        else:
            self.finals.setdefault(target, []).append(text)
            self.interim.pop(target, None)
        self.last, self.turn_done = now, False
        self._redecide()

    def _redecide(self):
        """Update GF, one device: who answers is decided from what the words and the answers say, and decided again whenever more words arrive. The
        connection into the spoken language only repeats (or stays silent); the other one translates. What a connection said while this was
        still unknown is kept (not thrown away), so the right one can still be played."""
        if not self.pair:
            return
        spoken = self.spoken
        if spoken is not None:
            self.owner = next((c for c in self.pair if c != spoken), None)  # (what the other one said is kept: it is the evidence for this verdict)
        elif self.owner is None:
            self.owner = self._first

    def add_output(self, target: str, text: str, now: float):
        if not text:
            return
        if not self.pair and self.spoken is not None and target == self.spoken:
            return  # this connection translates into the language that was spoken: nothing of it is shown or played
        if self.pair:
            if self._first is None:
                self._first = target
            self._redecide()
        elif self.owner is None:
            self.owner = target
        if self.pair or target == self.owner:
            pieces = self.out.setdefault(target, [])
            # The model often leaves out the full stop between two sentences ("Mokshita It's nice"). A new piece that starts with a capital letter, after
            # a real pause and after a word that has no punctuation, is the start of a new sentence: the stop is put in.
            before = _join(pieces)
            if (before and now - self.out_at.get(target, now) >= SENTENCE_GAP_SECS and before[-1].isalnum()
                    and text.lstrip()[:1].isupper()):
                pieces.append(".")
            pieces.append(text)
            self.out_at[target] = now
        self.last = now
        self._redecide()

    def add_audio(self, target: str, now: float) -> bool:
        """True when this connection's voice should be played (it owns the bubble)."""
        if self.pair:  # one device: both connections' voices are kept back, tagged; the one that is really translating is played (see `_release`)
            if self.spoken_firm is not None and target == self.spoken_firm:
                return False  # certainly the repeat (non-Latin letters, or its answer repeats what it heard)
            if self._first is None:
                self._first = target
            self._redecide()
            self.last, self.turn_done = now, False
            return True
        if self.owner is None:
            self.owner = target
        if target != self.owner:
            return False
        self.last, self.turn_done = now, False
        return True

    def turn_complete(self, target: str, now: float):
        """Only the connection that is answering counts: the silent one finishes its (empty) turn at once."""
        if self.last is not None and target == self.owner:
            self.turn_done = True

    def finish_now(self):
        """The person said "that is all" (Send now / tapped Done): the bubble closes as soon as the model goes quiet,
        instead of after the longer pause that normally decides it."""
        if self.last is not None:
            self.turn_done = True

    def _heard_text(self, target: str) -> str:
        parts = list(self.finals.get(target, []))
        if self.interim.get(target):
            parts.append(self.interim[target])
        return _join(parts)

    def _candidates(self):
        """(connection target, text, language) of what each connection heard, leaving out a connection that only heard
        speech in its own target language (it has nothing to translate: that is the silent one)."""
        for target in {*self.finals, *self.interim}:
            lang = self.langs.get(target)
            if lang is not None and lang == target:
                continue
            yield target, self._heard_text(target), lang

    def live_translation(self) -> tuple[str, str | None]:
        """The translation so far (the words of the connection that is answering) and the language it is in, for the live line."""
        owner = self.owner
        return (_join(self.out.get(owner, [])), owner) if owner else ("", None)

    def _own_words(self) -> tuple[str, str] | None:
        """Update GE: one device, what the speaker said as written by a connection whose words are in the script of the language that was spoken
        (Telugu letters for Telugu). The other connection may have written the same speech in a neighbouring language's script (Telugu as Hindi);
        the bubble shows the words that are certainly in the right script."""
        spoken = self.spoken
        if not spoken:
            return None
        texts = [self._heard_text(t) for t, v in self.verdicts.items() if v == spoken]
        texts = [x for x in texts if x]
        if texts:
            return max(texts, key=len), spoken
        repeat = _join(self.out.get(spoken, []))  # the connection into the spoken language wrote the speech down again, in its own letters: that is what was said
        return (repeat, spoken) if len(repeat) >= 3 else None

    def live_text(self) -> str:
        """What the speaker has said so far, for the live caption."""
        own = self._own_words()
        if own:
            return own[0]
        found = {t: (text, lang) for t, text, lang in self._candidates()}
        if self.owner in found:
            return found[self.owner][0]
        return max((text for text, _ in found.values()), key=len, default="")

    def due(self, now: float, speaking: bool = False) -> Bubble | None:
        if self.last is None or speaking:
            return None
        if self.closing:
            wait = self.CLOSING_AFTER_TURN if self.turn_done else min(self.quiet * self.scale, self.CLOSING_QUIET)
        else:
            wait = self.AFTER_TURN if self.turn_done else self.quiet * self.scale
        if now - self.last < wait:
            return None
        return self.take()

    def take(self) -> Bubble | None:
        """Close the bubble now, whatever the timers say (a new speech is starting: it must not be mixed into this one)."""
        if self.last is None:
            return None
        found = {t: (text, lang) for t, text, lang in self._candidates()}
        owner = self.owner
        own = self._own_words()
        if own:
            text, lang = own
        elif owner in found:
            text, lang = found[owner]
        elif found:
            _, (text, lang) = max(found.items(), key=lambda kv: len(kv[1][0]))
        else:
            text, lang = "", None
        self.last_spoken = self.spoken_firm or self.last_spoken
        bubble = Bubble(
            silent_input=not (self.finals or self.interim),
            text=text,
            translation=_join(self.out.get(owner, [])) if owner else "",
            heard=lang,
            target=owner,
        )
        self._reset()
        return bubble


def _plain(text: str) -> str:
    """Only the letters and digits, lower case: two texts are compared without spaces, stops and capitals."""
    return "".join(ch for ch in (text or "").lower() if ch.isalnum())


def _plain_script(text: str):
    return script_of(text) if text else None


def _similar(a: str, b: str) -> float:
    """How much two plain texts are the same (0 to 1). The shorter one is compared with the start of the longer: an answer still being written
    is compared with the first part of what was heard."""
    if not a or not b:
        return 0.0
    if len(a) < len(b):
        b = b[: int(len(a) * 1.3) + 4]
    else:
        a = a[: int(len(b) * 1.3) + 4]
    return difflib.SequenceMatcher(None, a, b).ratio()


def _join(parts) -> str:
    """The model sends words in pieces; some start with a space, some not. Join the way it meant them."""
    text = "".join(p for p in parts if p)
    return " ".join(text.split())


# --- One connection to the model ----------------------------------------------------------------------------------
class GeminiLink:
    """One live connection, fixed to one target language. It opens when audio is first sent to it, keeps what it was
    given meanwhile, reports what the model returns through `on_event(target, kind, **data)`, and closes itself when
    unused. `open_session(target)` must return an async context manager that yields a live session (the Google SDK
    provides one; the tests provide a fake)."""

    def __init__(self, target: str, open_session, on_event, clock=time.monotonic, source: str | None = None, also: tuple = ()):
        self.target, self._open, self._event, self._clock = target, open_session, on_event, clock
        self.source = source  # the language spoken into this connection (a hint for its transcription), if known
        self.also = tuple(also)  # update GC: more languages that may be spoken into it (one device: the connection's own target language too)
        self.state = "idle"  # idle, connecting, open, closed
        self.last_used = clock()
        self.ever_opened = False
        self._retry_at = 0.0  # after a failed connection, the next attempt waits until this moment (never one attempt per audio piece)
        self._fail_streak = 0
        self._pending_at = 0.0  # when audio was last queued for a connection that was not open
        self._buffer = bytearray()
        self._pending = deque()  # chunks waiting for the connection to open
        self._stack: contextlib.AsyncExitStack | None = None
        self._session = None
        self._tasks: list[asyncio.Task] = []
        self._sending = asyncio.Lock()
        self._gen = 0  # every opening is a new generation: news from an old connection must not touch a new one
        self._retire = False  # the model announced it will close this connection: replace it before the next audio
        self._odd = b""  # a half sample left over from the end of the last piece of voice
        self._no_stream_end = False  # the model did not accept "end of speech": stop sending it
        self.opened_at = 0.0
        self.turn = self._fresh_turn()  # what this connection sent and got back during the sentence in flight (for the logs)

    @staticmethod
    def _fresh_turn() -> dict:
        return {"sent": 0.0, "queued": 0.0, "heard": 0, "said": 0, "voice": 0.0, "done": 0}

    def reset_turn(self):
        self.turn = self._fresh_turn()

    async def feed(self, pcm: bytes):
        self.last_used = self._clock()
        if self._retire and self.state == "open":
            self._retire = False
            await self.close()
        if self.state in ("idle", "closed"):
            self.start()
        self._buffer.extend(pcm)
        while len(self._buffer) >= CHUNK_BYTES:
            chunk = bytes(self._buffer[:CHUNK_BYTES])
            del self._buffer[:CHUNK_BYTES]
            await self._send(chunk)

    async def _send(self, chunk: bytes):
        if self.state != "open":
            now = self._clock()
            if self._pending and now - self._pending_at > PENDING_STALE_SECS:
                self._pending.clear()  # old speech that never got through is not played into a new sentence
            self._pending_at = now
            self._pending.append(chunk)
            self.turn["queued"] += len(chunk) / 2 / INPUT_RATE
            while len(self._pending) * CHUNK_BYTES > PENDING_MAX_SECS * INPUT_RATE * 2:
                self._pending.popleft()  # the oldest goes: the live audio matters more
            return
        async with self._sending:
            try:
                from google.genai import types

                await self._session.send_realtime_input(
                    audio=types.Blob(data=chunk, mime_type=f"audio/pcm;rate={INPUT_RATE}")
                )
                self.turn["sent"] += len(chunk) / 2 / INPUT_RATE
            except Exception as e:  # the connection dropped
                await self._lost(e, self._gen)

    async def end_audio(self):
        """Tells the model the person has stopped (so it finishes the translation now), after sending the last part of
        a chunk. If the model refuses this, it is not tried again on this call: the pause then ends the turn as usual."""
        rest, self._buffer = bytes(self._buffer), bytearray()
        if rest:
            await self._send(rest)
        if self.state != "open" or self._no_stream_end:
            return
        async with self._sending:
            try:
                await self._session.send_realtime_input(audio_stream_end=True)
            except Exception as e:
                self._no_stream_end = True
                logger.warning(f"DIRECT [{self.target}]: 'end of speech' was not accepted ({type(e).__name__}: {e}); the pause decides instead")

    def _opening(self):
        if self.source and self.also:
            return self._open(self.target, self.source, also=self.also)
        return self._open(self.target, self.source) if self.source else self._open(self.target)

    def start(self):
        if self.state in ("connecting", "open"):
            return
        if self._clock() < self._retry_at:
            return  # a connection just failed: audio waits in the queue, no new attempt for a moment
        self.state, self._gen = "connecting", self._gen + 1
        self._odd = b""
        self._tasks = [asyncio.create_task(self._run(self._gen))]

    async def _run(self, gen: int):
        try:
            self._stack = contextlib.AsyncExitStack()
            self._session = await asyncio.wait_for(
                self._stack.enter_async_context(self._opening()), CONNECT_TIMEOUT
            )
        except asyncio.CancelledError:
            raise
        except Exception as e:
            if gen != self._gen:
                return
            logger.warning(f"DIRECT [{self.target}]: could not connect: {type(e).__name__}: {e}")
            self.state = "closed"
            self._fail_streak += 1
            self._retry_at = self._clock() + min(2.0 * self._fail_streak, 10.0)
            await self._event(self.target, "failed", error=e, first=not self.ever_opened)
            await self._cleanup()
            return
        self.state, self.ever_opened = "open", True
        self._fail_streak, self._retry_at = 0, 0.0
        self.opened_at = self._clock()
        logger.info(f"DIRECT [{self.target}]: connected")
        while self._pending:
            await self._send(self._pending.popleft())
        try:
            empty = 0
            while True:  # the SDK ends one pass of receive() at every turn: go on listening
                got_any = False
                async for message in self._session.receive():
                    got_any = True
                    if gen != self._gen:
                        return
                    try:
                        await self._read(message)
                    except Exception as e:  # one bad message (or a failing callback) must not end the call
                        logger.warning(f"DIRECT [{self.target}]: ignored a message that could not be handled: {type(e).__name__}: {e}")
                if gen != self._gen:
                    return
                # A pass that ends at once with nothing in it, over and over, is a connection that is gone (never a quiet one: a quiet
                # connection waits inside receive()). Without this the loop spun at full speed and froze the whole server.
                empty = 0 if got_any else empty + 1
                if empty >= RECEIVE_EMPTY_MAX:
                    raise ConnectionError("the connection returned nothing, again and again")
                if not got_any:
                    await asyncio.sleep(0.05)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            await self._lost(e, gen)

    async def _lost(self, error, gen: int):
        if gen != self._gen or self.state != "open":
            return
        self.state = "closed"
        logger.info(f"DIRECT [{self.target}]: connection ended ({type(error).__name__}: {error})")
        await self._event(self.target, "closed", error=error)
        await self._cleanup()

    async def _read(self, message):
        if getattr(message, "go_away", None):
            logger.info(f"DIRECT [{self.target}]: the model will close this connection soon; a new one opens on the next speech")
            self._retire = True
        content = getattr(message, "server_content", None)
        if content is None:
            return
        t = self.target
        for name, interim in (("input_transcription", False), ("interim_input_transcription", True)):
            got = getattr(content, name, None)
            if got is not None and isinstance(getattr(got, "text", None), str) and got.text:
                self.turn["heard"] += 1
                await self._event(t, "input", text=got.text, lang=getattr(got, "language_code", None), interim=interim)
        got = getattr(content, "output_transcription", None)
        if got is not None and isinstance(getattr(got, "text", None), str) and got.text:
            self.turn["said"] += 1
            await self._event(t, "output", text=got.text)
        turn = getattr(content, "model_turn", None)
        for part in getattr(turn, "parts", None) or []:
            blob = getattr(part, "inline_data", None)
            data = getattr(blob, "data", None) if blob is not None else None
            if isinstance(data, (bytes, bytearray)) and data:
                # A piece can end in the middle of a sample. Dropping that byte would shift every sample after it (a crackling,
                # robotic voice), so it is kept and put in front of the next piece.
                data = self._odd + bytes(data)
                self._odd = data[len(data) // 2 * 2:]
                data = data[: len(data) // 2 * 2]
                if data:
                    self.turn["voice"] += len(data) / 2 / OUTPUT_RATE
                    await self._event(t, "audio", data=data)
        if getattr(content, "generation_complete", None):
            self.turn["done"] += 1
            await self._event(t, "turn_complete")  # the model has finished producing its answer
        if getattr(content, "turn_complete", None):
            self.turn["done"] += 1
            self._odd = b""
            await self._event(t, "turn_complete")

    async def _cleanup(self):
        stack, self._stack, self._session = self._stack, None, None
        if stack is not None:
            with contextlib.suppress(Exception):
                await stack.aclose()

    async def close(self):
        self.state = "closed"
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(BaseException):
                await task
        self._tasks = []
        self._pending.clear()
        await self._cleanup()

    def idle_for(self) -> float:
        return self._clock() - self.last_used


def guide_text(target_name: str, spoken=None, terms=None) -> str:
    """The `system_instruction` for Gemini Live Translate. Google: only instructions that guide TRANSLATION and match the target language are used
    (terminology, register, speaker context, the languages spoken); anything else is ignored or can make the translation worse, so this stays short
    and is only about how to translate. It can only be set when the connection opens."""
    heard = f"The speakers talk in {' and '.join(spoken)}. " if spoken else ""
    names = f" Keep these names and terms as the speaker says them, written naturally in {target_name}: {', '.join(terms)}." if terms else ""
    return (
        f"You are a live interpreter translating speech into {target_name}. {heard}"
        "Translate the meaning of each whole sentence, not word by word. Use the whole sentence and what was said earlier to pick the right sense of every word "
        "(for example \"son\", not \"sun\", when someone talks about their child), and translate idioms and sayings by what they mean. "
        "A word that does not fit was probably misheard (\"lease\" for \"leaves\"): translate what the speaker most likely meant, if the sentence clearly points to it. "
        f"Speak the way an everyday speaker of {target_name} would, politely, using the polite form of \"you\" unless the speaker is clearly casual. "
        "Say each part as a question, statement or order, as the meaning shows. If the speaker corrects themselves (\"five, no, six\"), say the final one. "
        "Keep the speaker's gender and the tone (polite or casual, urgent or calm) as heard; in medicine, law, money, safety and directions be exact and never soften a warning. "
        f"Keep names, numbers and places exact.{names}"
    )


class HintedConnect:
    """Opens a connection with the optional settings (the transcription language hint, and a preset voice); if the server refuses one
    of them as an unknown or invalid setting, opens it again without that one (and does not try it again for the rest of the server's
    life), so an optional setting can never break the engine."""

    BAD_CONFIG = ("language_codes", "languagecodes", "invalid argument", "invalid_argument", "unknown name", "unrecognized", "400")
    GUIDE_WORDS = ("system_instruction", "systeminstruction", "system instruction")
    VOICE_WORDS = ("voice", "speech_config", "speechconfig", "prebuilt")

    def __init__(self, make, hinted: bool, state: dict, voiced: bool = False):
        self._make, self._hinted, self._voiced, self._state, self._cm = make, hinted, voiced, state, None

    async def __aenter__(self):
        for _ in range(4):
            hinted = self._hinted and self._state.get("hints", True)
            voiced = self._voiced and self._state.get("voice", True)
            cm = self._make(hinted, voiced) if self._voiced else self._make(hinted)
            try:
                session = await cm.__aenter__()
            except Exception as e:
                text = f"{type(e).__name__} {e}".lower()
                if self._state.get("guided") and any(w in text for w in self.BAD_CONFIG + self.GUIDE_WORDS) and (any(w in text for w in self.GUIDE_WORDS) or not (hinted or voiced)):
                    self._state["guide"], self._state["guided"] = False, False  # the translation guidance was refused: connect without it from now on
                    logger.warning(f"DIRECT: the translation guidance was refused ({type(e).__name__}: {e}); connecting without it from now on")
                    continue
                if (hinted or voiced) and any(w in text for w in self.BAD_CONFIG):
                    if voiced and (not hinted or any(w in text for w in self.VOICE_WORDS)):
                        refused = self._state.get("last_voice")
                        try:
                            from voices import default_live, mark_bad

                            if refused:
                                mark_bad("gemini", refused)  # a voice the person chose and Google refused: the default speaks from the next connection on
                        except Exception:  # noqa: BLE001
                            default_live = None
                        if not refused or (default_live is not None and refused == default_live()):
                            self._state["voice"] = False  # the server's own voice was refused: connect without a preset voice from now on
                        logger.warning(f"DIRECT: the preset voice was refused ({type(e).__name__}: {e}); connecting with the default instead")
                    else:
                        self._state["hints"] = False
                        logger.warning(f"DIRECT: the language hint was refused ({type(e).__name__}: {e}); connecting without it from now on")
                    continue
                raise
            self._cm = cm
            return session

    async def __aexit__(self, *exc):
        return await self._cm.__aexit__(*exc) if self._cm is not None else False


def google_sessions(api_key: str, model: str, voice=None, hint: bool = False, guide=None):
    """The real `open_session`: a Google Live connection that translates everything it hears into `target`.
    `voice` is a preset voice name, None / "copy" (the model copies each speaker's voice), or a function returning one of those: it is called
    every time a connection opens, so a voice chosen during the call is used from the next connection on (Google: a voice cannot change
    inside a running connection)."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(api_version="v1beta"))
    state: dict = {}

    def current_voice():
        name = voice() if callable(voice) else voice
        return None if (not name or str(name).lower() in ("copy", "clone")) else name

    def open_session(target: str, source: str | None = None, also=None):
        # The language hint (`language_codes`) is on by default (GEMINI_HINT=0 turns it off): Google's own SDK describes it as hints about the languages in the
        # audio, and without it the model writes Telugu speech in Kannada script. Google's page for this model does not document it, so a refusal at connect
        # time opens the connection again without it (HintedConnect).
        heard = [c for c in [source, *(also or ())] if c] if source else []
        return HintedConnect(lambda hinted, voiced=False: connect(target, heard if hinted else None, voiced), bool(source and hint), state, voiced=bool(current_voice()))

    def connect(target: str, heard: list | None, voiced: bool = True):
        speech = None
        voice = current_voice()
        state["last_voice"] = voice if (voice and voiced) else None
        if voice and voiced:  # without one, the model copies each speaker's own voice (the default of this model, "instant voice replication")
            speech = types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)))
        instruction = None
        if guide is not None and state.get("guide", True):
            try:
                instruction = guide(target, heard) or None
            except Exception as e:  # noqa: BLE001  (guidance is an extra: never stop a connection for it)
                logger.warning(f"DIRECT: could not build the translation guidance ({type(e).__name__}: {e})")
        state["guided"] = bool(instruction)
        logger.info(f"DIRECT [{target}]: opening ({model}, voice {voice if speech is not None else 'copied from the speaker'}, language hint {','.join(heard) if heard else 'off'})")
        config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            # Without a hint the model recognises any of 70+ languages and often picks a neighbouring one.
            input_audio_transcription=types.AudioTranscriptionConfig(language_codes=[gemini_code(c) for c in heard] if heard else None),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            translation_config=types.TranslationConfig(target_language_code=gemini_code(target), echo_target_language=False),
            speech_config=speech,
            system_instruction=instruction,
        )
        return client.aio.live.connect(model=model, config=config)

    return open_session


# --- The pipeline step --------------------------------------------------------------------------------------------
class DirectInterpreter(FrameProcessor):
    """Takes the microphone (after the voice detector) and gives back the frames the standard engine gives: the
    recognised words, the translated words, and the voice."""

    def __init__(self, seat, hub, open_session, on_latency=None, on_failed=None, clock=time.monotonic, **kwargs):
        super().__init__(**kwargs)
        self.seat, self.hub, self._open, self._clock = seat, hub, open_session, clock
        self.on_latency, self.on_failed = on_latency, on_failed
        self.segmenter = Segmenter()
        self.links: dict[str, GeminiLink] = {}
        self._preroll: deque = deque(maxlen=int(PREROLL_SECS / 0.02) + 1)
        self._sending_until = 0.0  # audio goes to the model while the person talks and for a moment after
        self._last_fed = 0.0  # when sound (or silence) was last given to the model: the stream is kept real-time, never in bursts
        self._stopped_at = 0.0  # when the person last stopped speaking
        self._manual_wait = False  # one device: the person is speaking and will tap Stop; nothing is cut at a pause
        self._speaking = False
        self._tts_open = False
        self.hold_secs = HOLD_SECS
        self.lead_secs = LEAD_SECS
        self._lead_boost = 0.0  # extra seconds of voice collected before a translation starts, raised after a sentence whose voice broke up (see `_emit`)
        self._dump: dict[str, bytearray] = {"raw": bytearray(), "played": bytearray()}  # only used when DEBUG_SAVE_VOICE=1
        self._v: dict = {}  # how this sentence's voice arrived and played (for the Developer report)
        self._last_audio_at = 0.0  # when the last microphone frame arrived (a muted page sends none)
        self._held: list[tuple] = []  # (connection, audio) pieces: the model's voice, kept back while the person is still talking (see `_voice`)
        self._held_since = 0.0
        self._release_at = 0.0  # the held voice may play from this moment on (inf: the person is talking)
        self._began = None  # when the person started talking: the delay to the first translated sound is measured from here
        self._m: dict = {}  # marks of the sentence in flight, for the developer panel: stopped / first_input / first_output
        self._last_interim = 0.0
        self._awaiting = False  # speech was sent and nothing has come back for it yet (see `_nothing_came_back`)
        self._silent_runs = 0  # sentences in a row to which the model gave no sign of life at all
        self._live_sent = ""  # the translation so far that the page(s) were last shown (the live line)
        self._last_live = 0.0
        self._ticker: asyncio.Task | None = None
        self._refresh_task: asyncio.Task | None = None  # moves the connections to a new language once the sentence on its way has been spoken
        self._failed = False
        self._net_fails = 0  # connection attempts in a row that failed for a network reason (see `_failure`)
        self._tick_errors = 0
        self._last_sound_at = 0.0  # last frame that was not exact silence
        self._last_voice_at = 0.0  # when the model's voice last arrived
        self._padding: list[tuple] = []  # near-silent pieces held back: kept if more voice follows (a pause), thrown away if the voice is over
        self._padding_secs = 0.0  # all the padding thrown away for this sentence (for the log)
        self._mute_count = 0  # sentences in a row that the model heard (it wrote the words) but did not translate
        self._mic_was_shut = True  # one device: the microphone sent only silence since the last stretch, so the next sound is a new tap

    @property
    def scale(self) -> float:
        return self.segmenter.scale

    @scale.setter
    def scale(self, value: float):
        self.segmenter.scale = value

    # -- which connections are needed ---------------------------------------------------------------------------
    def targets(self) -> list[str]:
        seat = self.seat
        if seat.room is None:
            return [c for c in (seat.lang, seat.hears) if c]  # both languages: whichever is spoken, the other one answers
        target = self.hub.target(seat)
        return [target] if target and not self.hub.blocked(seat) else []

    def _sync_pair(self):
        """The segmenter judges which language was spoken from the pair of this call (one device only)."""
        seat = self.seat
        pair = tuple(c for c in (seat.lang, seat.hears) if c)
        self.segmenter.pair = pair if seat.room is None and len(pair) == 2 and pair[0] != pair[1] else None

    def retire_links(self) -> int:
        """Update FY: a new voice or another speech model was chosen during the call. Every open connection is replaced the next time the person
        speaks (never in the middle of a sentence), so the choice takes effect from their next sentence. Returns how many connections were marked."""
        n = 0
        for link in self.links.values():
            if link.state in ("open", "connecting"):
                link._retire = True
                n += 1
        return n

    def _link(self, target: str) -> GeminiLink:
        link = self.links.get(target)
        if link is None:
            link = self.links[target] = GeminiLink(target, self._open, self._on_event, self._clock, source=self.source_for(target), also=self.also_for(target))
        return link

    def source_for(self, target: str) -> str | None:
        """The language the person speaks into this connection. It is told to the model's transcription, which otherwise
        tries to recognise any of 70+ languages and mixes up Hindi, Telugu and others. One device: the other language of the
        pair (this connection only ever hears that one). Two devices: this person's own language."""
        seat = self.seat
        if seat.room is None:
            pair = [c for c in (seat.lang, seat.hears) if c]
            others = [c for c in pair if c != target]
            return others[0] if len(others) == 1 else None
        return seat.lang

    def also_for(self, target: str) -> tuple:
        """Update GC: one device, either language of the pair can be spoken into either connection (the person is not asked who speaks), so the
        language hint names both. A hint naming only the other language told the model that the audio was never in its own target language,
        and it then translated the person's own language into itself, in garbled words, instead of staying quiet."""
        seat = self.seat
        return (target,) if seat.room is None and self.source_for(target) else ()

    def _mid_sentence(self) -> bool:
        """A sentence is being said, translated or spoken right now: a connection must not be closed under it."""
        seg = self.segmenter
        return bool(self._speaking or seg.busy or seg.has_output or self._clock() < self._sending_until)

    async def refresh(self, force: bool = False):
        """Languages or the room changed: connections for languages no longer needed are closed, the needed ones opened.
        A connection that is in the middle of a sentence is kept until the sentence has been spoken (at most REFRESH_WAIT_SECS), then
        replaced: a language change never cuts the voice off."""
        self._sync_pair()
        wanted = set() if self._failed else set(self.targets())
        deferred = False
        for target in list(self.links):
            if target not in wanted or self.links[target].source != self.source_for(target):
                if not force and not self._failed and self._mid_sentence():
                    deferred = True
                    continue
                await self.links.pop(target).close()  # (a connection whose speaker language changed is opened again with the new hint)
        for target in wanted:
            self._link(target).start()
        if deferred and (self._refresh_task is None or self._refresh_task.done()):
            self._refresh_task = asyncio.create_task(self._refresh_when_quiet())

    def _stale(self) -> bool:
        """A connection is open for a language or hint that is no longer the call's (the languages were changed; it was kept only to finish a sentence)."""
        self._sync_pair()
        wanted = set() if self._failed else set(self.targets())
        return any(t not in wanted or link.source != self.source_for(t) for t, link in self.links.items())

    async def _apply_language_change(self):
        """Update GF: a new sentence starts. If the languages were changed since the connections were opened, they are replaced NOW, before the new
        speech is sent: until now they were replaced only after a quiet moment, so a person who spoke soon after changing a language was heard by
        connections that still translated into (and listened for) the old languages. Audio waits in the queue until the new connection is open, so
        nothing is lost. Never while a translation is still being played."""
        if self._tts_open or self._held:
            return
        if self._stale():
            logger.info("DIRECT: the languages changed: the connections are replaced before this sentence")
            await self.refresh(force=True)

    async def _refresh_when_quiet(self):
        try:
            deadline = self._clock() + REFRESH_WAIT_SECS
            while self._mid_sentence() and self._clock() < deadline:
                await asyncio.sleep(0.25)
            await self.refresh(force=True)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(f"DIRECT: could not move the connections after the language change: {type(e).__name__}: {e}")

    # -- frames -------------------------------------------------------------------------------------------------
    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, StartFrame):
            self._ticker = asyncio.create_task(self._tick())
            await self.push_frame(frame, direction)
            await self.refresh()
            return
        if isinstance(frame, (EndFrame, CancelFrame)):
            await self.stop()
            await self.push_frame(frame, direction)
            return
        if isinstance(frame, InputAudioRawFrame):
            await self._audio(frame)
            return  # the audio goes to the model, not on through the pipeline
        await self.push_frame(frame, direction)
        if self._manual():
            # One device is manual: the person's taps decide when speech ends. The voice detector may still say it started.
            if isinstance(frame, VADUserStartedSpeakingFrame):
                await self._manual_start()
                await self._tell_page_voice("started")
            elif isinstance(frame, VADUserStoppedSpeakingFrame):
                await self._tell_page_voice("stopped")  # the page uses it to remind a person who forgot to tap Stop
            return
        # The page's "listening / processing" indicator follows these two.
        if isinstance(frame, VADUserStartedSpeakingFrame):
            await self._speech_started()
            await self.push_frame(UserStartedSpeakingFrame())
        elif isinstance(frame, VADUserStoppedSpeakingFrame):
            self._speech_stopped(float(getattr(frame, "stop_secs", 0.0) or 0.0))
            await self.push_frame(UserStoppedSpeakingFrame())

    async def stop(self):
        if self._refresh_task is not None:
            self._refresh_task.cancel()
            self._refresh_task = None
        if self._ticker:
            self._ticker.cancel()
            self._ticker = None
        for link in list(self.links.values()):
            await link.close()
        self.links.clear()
        self._held = []
        self._v = {}
        self._manual_wait = False

    # -- microphone -> model --------------------------------------------------------------------------------------
    @staticmethod
    def _silent(audio: bytes) -> bool:
        return not any(audio)  # the microphone gate sends frames of exact zeros while it is closed

    def _manual(self) -> bool:
        return bool(self.seat.manual and self.seat.room is None)

    @staticmethod
    def _peak(audio: bytes) -> int:
        samples = array("h")
        samples.frombytes(audio[: len(audio) // 2 * 2])
        return max(max(samples), -min(samples)) if samples else 0

    @staticmethod
    def _quiet(audio: bytes) -> bool:
        """A closed microphone sends silence, but not always exact zeros (the browser's own gate, a codec). Anything this low is not speech."""
        samples = array("h")
        samples.frombytes(audio[: len(audio) // 2 * 2])
        return not samples or max(max(samples), -min(samples)) < QUIET_PEAK

    async def _tell_page_voice(self, state: str):
        notify = getattr(self.seat, "notify", None)
        if notify is None:
            return
        try:
            await notify({"type": "voice", "state": state})
        except Exception as e:  # a reminder must never cost the person their translation
            logger.warning(f"DIRECT: could not tell the page the voice {state}: {type(e).__name__}: {e}")

    async def _manual_start(self):
        """One device: the first sound after the microphone was shut is the start of the person's speech."""
        if not self._speaking and not self._failed and self._mic_was_shut:
            self._mic_was_shut = False
            await self._speech_started()
            await self.push_frame(UserStartedSpeakingFrame())

    async def _audio(self, frame: InputAudioRawFrame):
        self._last_audio_at = self._clock()
        if frame.sample_rate != INPUT_RATE or frame.num_channels != 1:
            samples = array("h")
            samples.frombytes(frame.audio[: len(frame.audio) // 2 * 2])
            if frame.num_channels > 1:
                samples = samples[:: frame.num_channels]
            if frame.sample_rate != INPUT_RATE:  # nearest-sample conversion is enough for speech recognition
                step = frame.sample_rate / INPUT_RATE
                samples = array("h", (samples[int(i * step)] for i in range(int(len(samples) / step))))
            audio = samples.tobytes()
        else:
            audio = frame.audio
        manual = self._manual()
        if self._quiet(audio) if manual and not self._speaking else self._silent(audio):
            self._mic_was_shut = True
            return
        now = self._clock()
        self._last_sound_at = now
        if manual:
            await self._manual_start()  # the microphone is only open while the person has tapped it; everything they say is then sent
        if self._speaking or now < self._sending_until:
            await self._send_all(audio)
        else:
            self._preroll.append(audio)

    async def _send_all(self, audio: bytes):
        targets = self.targets()
        if not targets or self._failed:
            return
        # Update GC: one device hears the speech on BOTH connections (one translates into each language). The page does not ask who is speaking: the
        # connection into the language that was spoken has nothing to translate and stays quiet, the other one answers. (Before, only the connection
        # into the second language heard anything, so the second language could never be understood.)
        self._last_fed = self._clock()
        for target in targets:
            await self._link(target).feed(audio)

    async def _speech_started(self):
        now = self._clock()
        seat = self.seat
        if self._manual() and self.segmenter.busy and self.segmenter.closing:
            # The page opened the microphone as soon as the last voice ended, before the text of that translation was closed: close it now.
            old = self.segmenter.take()
            if old is not None:
                await self._emit(old, now)
        if not self._manual() and self.segmenter.busy and self._tts_open:
            # The person spoke again while the translation of the earlier sentence was playing (or had only just played): that is a NEW sentence. Without this the
            # new words were added to the old line and its translation, and the two were shown (and kept in the history) as one. The old line closes now; the rest of
            # its voice, if any is still coming, is simply played.
            old = self.segmenter.take()
            if old is not None:
                await self._emit(old, now)
        self.segmenter.closing = False  # a new speech has started: "close soon" belonged to the sentence before it
        self._sync_pair()
        self._awaiting = True
        self._speaking, seat.talking = True, True
        self._manual_wait = bool(seat.manual and seat.room is None)
        await self._apply_language_change()
        self._release_at = float("inf")  # still talking: the translation of what was said so far waits
        if self._began is None or (
            not self.segmenter.busy and not self._tts_open and now - self._began > UNANSWERED_SECS
        ):
            self._began = now
            self._m = {}
        floor = self.hub.floor(seat)
        if floor is not None:
            floor.claim(seat, now, conv.FLOOR_SPEAKING)
        if not self._failed:
            for target in self.targets():
                link = self._link(target)
                link.reset_turn()
                if link.state != "open" and "cold_since" not in self._m:
                    self._m["cold_since"], self._m["cold_targets"] = now, []  # the connection had to be (re)opened for this sentence
                if "cold_targets" in self._m and link.state != "open":
                    self._m["cold_targets"].append(target)
                link.start()  # opens now if it was closed while nobody talked
        while self._preroll:
            await self._send_all(self._preroll.popleft())

    def _speech_stopped(self, silence: float = 0.0):
        """`silence`: how long the voice detector had already waited before it said "stopped". The mark is the real end of the
        speech, as for the standard engine, so the delay counts that wait too."""
        now = self._clock()
        seat = self.seat
        self._speaking, seat.talking = False, False
        self._release_at = now + self.hold_secs * self.scale  # a short pause is not the end: the translation plays when it is
        self._sending_until = now + HANGOVER_SECS
        self._stopped_at = now
        end = now - max(0.0, silence)
        if self._began is not None:
            end = max(end, self._began)  # the real end can never be before the moment this speech was first heard
        self._m["stopped"] = end
        floor = self.hub.floor(seat)
        if floor is not None:
            floor.settle(seat, now + conv.FLOOR_AFTER_STOP)

    async def end_turn(self):
        """"Send now" / tapped Done: the person has finished, so nothing more is sent, the model is told so, and the
        bubble closes as soon as the translation has come back."""
        now = self._clock()
        if self._speaking:
            self._speech_stopped()  # the voice detector had not noticed yet
            await self.push_frame(UserStoppedSpeakingFrame())
        self._manual_wait = False
        self.segmenter.close_soon()
        self._stopped_at = now
        self._release_at = now  # the person said they are done: the voice does not wait any more
        # The stream is NOT cut here: the model is a few seconds behind the speaker, and when its input stops it has been seen to
        # stop speaking in the middle of the translation. Real-time silence keeps going (see `_tick`) until the model has finished.
        self._sending_until = max(self._sending_until, now + HANGOVER_SECS)

    # -- model -> bubbles and voice ---------------------------------------------------------------------------------
    async def _on_event(self, target: str, kind: str, **data):
        now = self._clock()
        seg = self.segmenter
        if kind in ("input", "output", "audio"):
            self._net_fails = 0  # the model answered: the network is fine
        if kind in ("audio", "output") and not self._speaking and self._stopped_at:
            self._sending_until = max(self._sending_until, min(now + TAIL_QUIET_SECS, self._stopped_at + TAIL_MAX_SECS))  # the model is still answering
        if kind == "input":
            self._m.setdefault("first_input", now)
            spoken = self.source_for(target)
            text, lang = data["text"], data.get("lang")
            fixed = fix_sibling_script(text, spoken)
            if fixed != text:  # the model wrote the speech in the neighbouring language's script (Telugu as Kannada): same letters, the right script
                text, lang = fixed, spoken
            seg.add_input(target, text, now, lang, data.get("interim", False))
            if now - self._last_interim >= INTERIM_EVERY:
                text = seg.live_text()
                if text:
                    self._last_interim = now
                    await self.push_frame(InterimTranscriptionFrame(text=text, user_id="", timestamp=_stamp()))
        elif kind == "output":
            self._m.setdefault("first_output", now)
            seg.add_output(target, data["text"], now)

            conv.set_stage(self.seat, "translating")
        elif kind == "audio":
            audio = data["data"]
            if DEBUG_SAVE_VOICE:
                self._save_debug("raw", audio)
            if self._peak(audio) < AUDIBLE_PEAK:
                # Padding: Google may send quiet pieces after (or between) the words. They are not voice: they must not count as "the voice is still
                # coming", and they must not sit in the speaker's queue in front of the "finished" signal. A pause inside a sentence is kept (played
                # when more voice follows); padding at the end is thrown away.
                if seg.owner in (None, target) and self._v.get("chunks"):
                    self._padding.append((target, audio))
                    if len(self._padding) > 80:  # ~8 s of pieces: never grow without limit
                        self._padding_secs += len(self._padding.pop(0)[1]) / 2 / OUTPUT_RATE
                return
            if seg.add_audio(target, now):
                self._last_voice_at = now
                conv.set_stage(self.seat, "speaking")
                pause, self._padding = self._padding, []
                for who, piece in pause:
                    await self._voice(piece, now, who)
                await self._voice(audio, now, target)
        elif kind == "turn_complete":
            seg.turn_complete(target, now)
        elif kind == "failed":
            await self._failure(data["error"], data.get("first", False))
        elif kind == "closed":
            pass  # opened again when someone next speaks

    def _direct_parts(self, began: float, now: float) -> dict | None:
        """What Gemini did, in seconds from the moment the person started talking (it translates while they talk, so there
        is no single end of sentence). Only marks that were really seen are given; nothing is guessed."""
        m = self._m
        out = {}
        for key, name in (("first_input", "hears_first_words"), ("first_output", "first_translated_text")):
            if key in m and m[key] >= began:
                out[name] = round(m[key] - began, 2)
        out["first_sound"] = round(now - began, 2)
        if "stopped" in m and began <= m["stopped"] <= now:
            out["you_talked"] = round(m["stopped"] - began, 2)
            out["after_you_stopped"] = round(now - m["stopped"], 2)
            # Split the wait after the person stopped in two: Gemini's own time (until its first voice reached us; 0 when it had
            # already arrived while they talked) and the wait we add on purpose (the voice is held until the speaker has been quiet
            # for a moment, and until a little of it is ready, so it does not play in pieces with gaps).
            first_at = (getattr(self, "_v", None) or {}).get("first_at")
            if first_at is not None:
                out["model_wait"] = round(min(max(0.0, first_at - m["stopped"]), out["after_you_stopped"]), 2)
                out["held"] = round(max(0.0, out["after_you_stopped"] - out["model_wait"]), 2)
        cold = m.get("cold_since")
        links = getattr(self, "links", None) or {}
        if cold is not None:
            opened = [links[t].opened_at for t in m.get("cold_targets", []) if t in links and links[t].opened_at >= cold]
            if opened:
                out["connection_set_up"] = round(max(opened) - cold, 2)  # from the start of speech until the connection was open
                if "stopped" in m:
                    out["connection_after_stop"] = round(max(0.0, max(opened) - m["stopped"]), 2)
        return out

    def _holding(self, now: float) -> bool:
        """True while the translated voice must wait. The model starts translating after the first words, while the person
        is still talking. On one device that voice comes out of the same speaker as the person's microphone listens to, so
        the microphone closes the moment it plays and the rest of the sentence is lost ("Hi," was translated and nothing
        after it). The voice therefore waits until the person has paused; the model keeps translating meanwhile, so most of
        it is ready when the pause comes and little time is added."""
        if self._manual_wait:
            return True  # the person has not tapped Stop yet
        if now < self._release_at:
            if self.seat.room is not None and self._held and now - self._held_since >= HOLD_MAX_ROOM_SECS:
                return False  # the other person's speaker: a long speech is played in parts instead of all at the end
            return True
        seg = self.segmenter
        if (self._held and not self._tts_open and not seg.turn_done and seg.pair and seg.spoken is None
                and now - self._held_since < VERDICT_MAX_SECS):
            return True  # one device: nobody has written the words down yet, so it is not known which connection is the one translating
        if self._held and not self._tts_open and not self.segmenter.turn_done:
            # Not started yet: wait until a little of the voice is here, so it does not play in short pieces with gaps between them.
            have = sum(len(c) for t, c in self._held if t == seg.owner or seg.owner is None) / 2 / OUTPUT_RATE
            if have < self.lead_secs + self._lead_boost and now - self._held_since < LEAD_MAX_SECS + self._lead_boost:
                return True
        return False

    async def _voice(self, audio: bytes, now: float, target: str | None = None):
        v = self._v
        v["chunks"] = v.get("chunks", 0) + 1
        v["secs"] = round(v.get("secs", 0.0) + len(audio) / 2 / OUTPUT_RATE, 3)
        v.setdefault("first_at", now)
        v["last_at"] = now
        if not self._held:
            self._held_since = now
        self._held.append((target, audio))
        if not self._holding(now):
            await self._release(now)

    async def _release(self, now: float):
        """Plays what was held back, in order."""
        held, self._held = self._held, []
        if held and self.segmenter.busy:
            self.segmenter.last = max(self.segmenter.last, now)  # the bubble closes after the voice, not before it
        seg = self.segmenter
        owner = seg.owner if seg.pair else None
        for who, chunk in held:
            if owner is not None and who is not None and who != owner:
                continue  # one device: this connection only repeated the sentence (or it is the other one that translates)
            await self._play(chunk, now)

    async def _play(self, audio: bytes, now: float):
        v = self._v
        secs = len(audio) / 2 / OUTPUT_RATE
        end = v.get("play_end")
        if end is not None and now > end + 0.03:
            v["gaps"] = v.get("gaps", 0) + 1  # the speaker had run out of sound before this piece came: a break in the voice
            v["gap_secs"] = round(v.get("gap_secs", 0.0) + (now - end), 2)
        v["play_end"] = max(now, end if end is not None else now) + secs
        if not self._tts_open:
            self._tts_open = True
            await self.push_frame(TTSStartedFrame())
            if self._began is not None:
                began = self._began
                lat, self._began = now - began, None
                if self.on_latency:
                    try:
                        # The number that matters is the wait AFTER the person stopped talking (the same measure as the standard
                        # engine). Only when no end of speech was seen (a long speech played in parts) is it counted from the start.
                        parts = self._direct_parts(began, now)
                        if parts and "after_you_stopped" in parts:
                            await self.on_latency(parts["after_you_stopped"], basis="stop", parts=parts)
                        else:
                            await self.on_latency(lat, basis="start", parts=parts)
                    except Exception as e:  # measuring the delay must never cost the person their translation
                        logger.warning(f"DIRECT: could not report the delay: {type(e).__name__}: {e}")
        if DEBUG_SAVE_VOICE:
            self._save_debug("played", audio)
        await self.push_frame(TTSAudioRawFrame(audio=audio, sample_rate=OUTPUT_RATE, num_channels=1))

    def _save_debug(self, which: str, audio: bytes):
        """DEBUG_SAVE_VOICE=1 only. `raw` = every piece of voice exactly as Google sent it (quiet pieces too); `played` = what is given to the speaker.
        Both are written as /tmp/last_voice_raw.wav and /tmp/last_voice_played.wav (the last 40 s). If `raw` is already broken or robotic, the voice
        comes from the model; if `raw` is clean and `played` is not, our code damaged it; if both are clean, the damage happens afterwards (network, browser)."""
        try:
            buf = self._dump[which]
            buf += audio[: len(audio) // 2 * 2]
            keep = DEBUG_VOICE_SECS * OUTPUT_RATE * 2
            if len(buf) > keep:
                del buf[: len(buf) - keep]
            with wave.open(f"/tmp/last_voice_{which}.wav", "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(OUTPUT_RATE)
                w.writeframes(bytes(buf))
        except Exception as e:  # a debugging aid must never cost the person their translation
            logger.warning(f"DIRECT: could not save the debug voice: {type(e).__name__}: {e}")

    def _voice_summary(self) -> dict | None:
        """How this sentence's voice arrived and played, for the Developer report: pieces, seconds of sound, breaks in it (the
        speaker ran dry between two pieces) and how fast the model delivered it (above 1 = faster than it plays)."""
        v = self._v
        if not v.get("chunks"):
            return None
        out = {"pieces": v["chunks"], "sound": round(v["secs"], 1), "breaks": v.get("gaps", 0), "break_secs": v.get("gap_secs", 0.0)}
        span = v["last_at"] - v["first_at"]
        if span > 0.3:
            out["pace"] = round(v["secs"] / span, 2)
        return out

    def _turn_summary(self) -> str:
        """For the server log: what each connection sent and got back during this sentence."""
        now = self._clock()
        parts = []
        for target, link in self.links.items():
            t = link.turn
            if t["sent"] <= 0 and not t["heard"] and not t["said"] and not t["voice"]:
                continue
            age = f"{now - link.opened_at:.0f} s" if link.opened_at else "?"
            parts.append(f"[{target}] sent {t['sent']:.1f} s of voice, heard {t['heard']} pieces of words, translated {t['said']} pieces of text, voice back {t['voice']:.1f} s, said \"finished\" {t['done']}x, connection {link.state} for {age}")
        return "; ".join(parts) or "no connection was used"

    def _spoke_target_language(self, link: "GeminiLink", bubble: Bubble) -> bool:
        """The person spoke the language this connection translates INTO (tapped the wrong mic, or spoke the other language): the model is right to
        say nothing, so this is not a fault."""
        lang = bubble.heard or self.segmenter.langs.get(link.target)
        if lang and base_code(lang) == link.target:
            return True
        ranges = {"hi": (0x0900, 0x097F), "te": (0x0C00, 0x0C7F)}.get(link.target)
        letters = [ch for ch in (bubble.text or "") if ch.isalpha()]
        if ranges and letters:
            return sum(ranges[0] <= ord(ch) <= ranges[1] for ch in letters) / len(letters) > 0.6
        return False

    async def _mute_check(self, bubble: Bubble):
        """The model wrote down what it heard but gave nothing back (a connection that opens healthy and stays mute is a reported fault
        of Google's live translation). The connection is replaced, because a new one is a new draw; if it happens twice in a row the
        page is told so it can offer the standard engine."""
        mute = [
            l for l in self.links.values()
            if l.turn["heard"] and not l.turn["said"] and not l.turn["voice"] and l.turn["sent"] >= 1.0 and not self._spoke_target_language(l, bubble)
            # update GC: one device, the other connection answered: this one is the silent one (it translates INTO the spoken language), not a fault
            and not (self.seat.room is None and bubble.target is not None and bubble.translation and l.target != bubble.target)
        ]
        if not mute:
            return
        self._mute_count += 1
        logger.warning(f"DIRECT: the model heard words but returned no translation ({self._mute_count} in a row); opening a new connection")
        self.seat.marks["why"] = f"speech to speech: the model heard the words but returned no translation ({self._mute_count} in a row)"
        for link in mute:
            await link.close()
            link.state = "idle"
        if self._mute_count >= 2 and not self._failed:
            await self._failure(RuntimeError("the model heard but returned no translation twice in a row"), first=False)

    async def _failure(self, error, first: bool):
        reason = failure_reason(error)
        # A refusal for the key, the limit, the model or the region will not get better by trying again: tell the page so it can
        # offer the standard engine. A dropped connection is just reopened, and so is a first connection that failed because of the
        # network (one bad moment on a phone must not switch the engine off for the whole call): three of those in a row are not a blip.
        if reason == "network" and not isinstance(error, TimeoutError):  # (a connection that did not open in 15 s is not a blip)
            self._net_fails += 1
            first = first and self._net_fails >= 3
        else:
            first = True
        if reason in ("key", "limit", "model", "region") and hasattr(self._open, "mark_failed") and self._open.mark_failed(reason):
            logger.warning(f"DIRECT: {reason}: the other speech-to-speech model takes over (update FP)")
            return  # not "unavailable": the next speech opens its connections on the other model
        if (first or reason in ("key", "limit", "model", "region", "silent")) and not self._failed:
            self._failed = True
            logger.warning(f"DIRECT: unavailable ({reason}): {error}")
            if self.on_failed:
                try:
                    await self.on_failed(reason)
                except Exception as e:
                    logger.warning(f"DIRECT: could not tell the page: {type(e).__name__}: {e}")

    async def _tick(self):
        """The clock of the interpreter. One step must never end it: an error in a step is logged and the next step runs 0.1 s later,
        otherwise a single unexpected error left the page on "translating" for ever (nothing closed a bubble or released a voice)."""
        while True:
            await asyncio.sleep(0.1)
            try:
                await self._tick_step()
                self._tick_errors = 0
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self._tick_errors += 1
                if self._tick_errors in (1, 10, 100):
                    logger.warning(f"DIRECT: a step of the clock failed ({self._tick_errors} in a row): {type(e).__name__}: {e}")
                if self._tick_errors == 20:
                    # The same error again and again: do not leave the page waiting. Give up on what is in flight and say so.
                    self._held, self._awaiting = [], False
                    conv.set_stage(self.seat, "")
                    with contextlib.suppress(Exception):
                        await self.seat.notify({"type": "dropped", "reason": "no_translation", "text": ""})

    async def _tick_step(self):
        now = self._clock()
        if self._speaking and not self._manual() and now - self._last_audio_at > MIC_GONE_SECS:
            # The microphone was muted or closed while the person was talking: no more sound arrives, so the voice
            # detector never says "stopped". Without this the held translation would wait for ever.
            self._speech_stopped()
            await self.push_frame(UserStoppedSpeakingFrame())
        if self._manual_wait and now - max(self._last_sound_at, self._stopped_at) > MANUAL_FALLBACK_SECS:
            await self.end_turn()  # they forgot to tap Stop (or the microphone went quiet for good)
        if not self._speaking and now < self._sending_until and self._stopped_at and now - self._stopped_at < TAIL_MAX_SECS:
            gap = now - self._last_fed
            if gap >= 0.12 and any(link.state in ("open", "connecting") for link in self.links.values()):
                await self._send_all(bytes(int(min(gap, 0.3) * INPUT_RATE) * 2))  # silence, in real time: the model's clock keeps running
        if self._held and not self._holding(now):
            await self._release(now)
        await self._show_live_translation(now)
        if (
            self._awaiting and not self._speaking and not self._manual_wait and not self._held and not self.segmenter.busy
            and self._stopped_at and now - self._stopped_at >= WAIT_MODEL_SECS
        ):
            self._awaiting = False
            await self._nothing_came_back()
        await self._release_page(now)
        seg = self.segmenter
        waiting = (
            self._manual_wait
            or bool(self._held)
            or now < self._v.get("play_end", 0.0)  # the bubble does not close while its voice is still playing
            or (seg.busy and not seg.has_output and seg.owner is None and not seg.turn_done and self._stopped_at > 0 and now - self._stopped_at < WAIT_MODEL_SECS)  # (once a voice has come, the wait for "something" is over)
        )
        bubble = seg.due(now, self._speaking or waiting)
        if bubble is not None:
            await self._emit(bubble, now)
        for target, link in list(self.links.items()):
            if link.state == "open" and link.idle_for() > IDLE_CLOSE_SECS and not self._speaking:
                logger.info(f"DIRECT [{target}]: closing a connection nobody used for {IDLE_CLOSE_SECS:.0f}s")
                await link.close()
                link.state = "idle"

    async def _tell_live(self, text: str, target: str | None):
        """The translation so far, to this person's page and (two devices) to the other person's page: they read it while the speaker is still talking."""
        message = {"type": "live_translation", "text": text, "lang": target}
        pages = [self.seat]
        other = self.hub.partner(self.seat) if self.seat.room is not None else None
        if other is not None:
            pages.append(other)
        for page in pages:
            notify = getattr(page, "notify", None)
            if notify is None:
                continue
            try:
                await notify(message)
            except Exception as e:  # a live line is an extra: it must never cost the person their translation
                logger.warning(f"DIRECT: could not show the live translation: {type(e).__name__}: {e}")

    async def _show_live_translation(self, now: float):
        text, target = self.segmenter.live_translation()
        if not text or text == self._live_sent or now - self._last_live < INTERIM_EVERY:
            return
        if self.seat.room is not None and not self.hub.may_speak(self.seat, now):
            return  # the other person has the floor: this is not shown (the same rule that drops the sentence at the end)
        self._live_sent, self._last_live = text, now
        await self._tell_live(text, target)

    async def _nothing_came_back(self):
        """The person spoke, the speech was sent, and the model gave no sign of life at all (no words heard, none translated, no voice). Without this
        the page said "translating" and then quietly went back to listening. The person is told to say it again, and the connections that were used are
        replaced (a new connection is a new draw, as for a model that hears but stays mute). Three times in a row switches the engine's offer to the page."""
        seat = self.seat
        sent = max((max(link.turn["sent"], link.turn["queued"]) for link in self.links.values()), default=0.0)
        conv.set_stage(seat, "")
        self._began = None
        if sent < 1.5:
            return  # a cough or room noise: nothing was really said
        self._silent_runs += 1
        logger.warning(f"DIRECT: nothing at all came back for {sent:.1f} s of speech ({self._silent_runs} in a row). {self._turn_summary()}")
        seat.marks["why"] = f"speech to speech: the model returned nothing for {sent:.1f} s of speech ({self._silent_runs} in a row)"
        notify = getattr(seat, "notify", None)
        if notify is not None:
            try:
                await notify({"type": "dropped", "reason": "no_translation", "text": ""})
            except Exception as e:
                logger.warning(f"DIRECT: could not tell the page nothing came back: {type(e).__name__}: {e}")
        for link in list(self.links.values()):
            if link.turn["sent"] > 0 or link.turn["queued"] > 0:
                await link.close()
                link.state = "idle"
        if self._silent_runs >= 3 and not self._failed:
            await self._failure(RuntimeError("the model heard but returned no translation three times in a row"), first=False)

    def _unanswered_note(self, bubble: Bubble) -> dict | None:
        """Something was said but nothing came back to show: the person must be told, instead of the page saying "translating" and then going quiet.
        Nothing is said for a cough or room noise (no words and less than 1.5 s of speech sent)."""
        text = (bubble.text or "").strip()
        if text == "\u2026":
            text = ""
        sent = max((link.turn["sent"] for link in self.links.values()), default=0.0)
        if not text and sent < 1.5:
            return None
        return {"type": "dropped", "reason": "no_translation", "text": text[:300]}

    def _drop_padding(self):
        self._padding_secs += sum(len(c) for _, c in self._padding) / 2 / OUTPUT_RATE
        self._padding = []

    async def _release_page(self, now: float):
        """The translated voice has finished playing and the model has nothing more to say. One device, after Stop: tell the page now (it opens the
        microphones); the text of the bubble can close a moment later, it does not have to hold the microphone. Two devices: the bubble is closed
        soon, because it is what gives the floor back to the other person (they could not answer before)."""
        if not (self._tts_open and not self._held and not self._speaking):
            return
        seg = self.segmenter
        manual = self._manual()
        if manual and not seg.closing:
            return  # the person has not tapped Stop yet
        if now < self._v.get("play_end", 0.0) + 0.05:
            return
        if not (seg.turn_done or now - self._last_voice_at >= VOICE_DONE_SECS):
            return
        why = "the model said it finished" if seg.turn_done else f"{VOICE_DONE_SECS:.2f} s without new voice"
        self._drop_padding()
        if manual:
            self._tts_open = False
            logger.info(f"DIRECT: the voice is done ({why}, {now - self._v.get('play_end', now):.2f} s after the last sound): the page is released")
            await self.push_frame(TTSStoppedFrame())
        elif not seg.closing:
            seg.close_soon()
            logger.info(f"DIRECT: the voice is done ({why}): the sentence is closed soon, so the other person can answer")

    async def _emit(self, bubble: Bubble, now: float):
        seat = self.seat
        voiced, self._tts_open = self._tts_open, False
        self._awaiting = False
        self._drop_padding()
        summary = self._voice_summary()
        if voiced and LEAD_BOOST_MAX > 0:
            # The voice broke up (the speaker ran dry between two pieces): the model delivers slower than the voice plays, so the next translation collects more
            # before it starts. A smooth sentence lowers it again, so a good connection keeps the short wait.
            if self._v.get("gaps"):
                self._lead_boost = min(LEAD_BOOST_MAX, self._lead_boost + 0.3)
            else:
                self._lead_boost = max(0.0, self._lead_boost - 0.1)
        if summary is not None and self._padding_secs > 0.05:
            summary["padding_dropped"] = round(self._padding_secs, 1)
            logger.info(f"DIRECT: threw away {self._padding_secs:.1f} s of silent padding after/between the voice")
        self._padding_secs = 0.0
        self._v = {}
        conv.set_stage(seat, "")
        self._began = None  # the next delay is measured from the next time they start talking
        if self._live_sent:
            self._live_sent = ""
            await self._tell_live("", None)  # the live line gives way to the finished bubble
        if voiced and bubble.text and not bubble.translation and bubble.target is not None:
            bubble.translation = "\u2026"  # the voice was heard but its text did not arrive: the sentence is still shown
        if bubble.translation and not bubble.text and bubble.target is not None and bubble.silent_input:
            bubble.text = "\u2026"  # the model spoke a translation but gave no words for the original: still show it
        if not bubble.translation or not bubble.text or bubble.target is None:
            logger.info(f"DIRECT: nothing to show for the last sound (no translation came back). {self._turn_summary()}")
            if voiced:
                await self.push_frame(TTSStoppedFrame())
            note = self._unanswered_note(bubble)
            if note is not None and getattr(seat, "notify", None):
                try:
                    await seat.notify(note)  # "heard, but not translated: say it again"
                except Exception as e:
                    logger.warning(f"DIRECT: could not tell the page nothing came back: {type(e).__name__}: {e}")
            await self._mute_check(bubble)
            return
        self._mute_count = self._silent_runs = 0
        logger.info(f"DIRECT: sentence done. {self._turn_summary()}")
        if (
            seat.room is not None and not self.hub.may_speak(seat, now)
        ) or (
            now < seat.echo_until and conv.echo_overlap(bubble.text, seat.echo_text) >= conv.ECHO_MATCH and not seat.headphones
        ):
            logger.info("DIRECT: ignored a sentence that is the translation played here, or came while the other person had the floor")
            if voiced:
                await self.push_frame(TTSStoppedFrame())
            return
        seat.turn_target = bubble.target
        seat.targets.clear()  # this engine labels each bubble itself
        seat.voice_stats = summary
        language = LANGUAGES[bubble.heard]["language"] if bubble.heard in LANGUAGES else None
        await self.push_frame(TranscriptionFrame(text=bubble.text, user_id="", timestamp=_stamp(), language=language))
        await self.push_frame(LLMFullResponseStartFrame())
        await self.push_frame(LLMTextFrame(bubble.translation))
        await self.push_frame(LLMFullResponseEndFrame())
        if voiced:
            await self.push_frame(TTSStoppedFrame())
        seat.spoken.clear()


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat()
