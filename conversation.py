"""Two seats, one conversation.

Every browser that connects gets one *seat* and one full pipeline (speech recognition, translation, voice).
A seat's pipeline translates what that person says into the language of the *other* seat, and hands the translated
voice to the other seat's speaker. Two browsers in the same room are the two people of a conversation.
A seat that is not in a room is a one-device conversation: the translated voice comes back to the same speaker, and
the person chooses the target language themselves.

Frames never leave the server: audio goes from one pipeline to the other inside this process.
"""
import asyncio
import contextlib
import os
import re
import difflib
import time
from array import array
from collections import deque
from dataclasses import dataclass, field

from loguru import logger

from pipecat.frames.frames import (
    MetricsFrame,
    InputAudioRawFrame,
    InterimTranscriptionFrame,
    InterruptionFrame,
    CancelFrame,
    EndFrame,
    LLMContextFrame,
    LLMFullResponseEndFrame,
    LLMTextFrame,
    StartFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    LLMFullResponseStartFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
    TTSUpdateSettingsFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.settings import TTSSettings
from pipecat.transcriptions.language import Language

CODE_LENGTH = (4, 8)
from languages import CODES as SUPPORTED, candidates, script_of  # noqa: E402  (languages the app can speak)
import langid  # noqa: E402  (update JJ: the language of a whole sentence)
from evidence import VoiceEvidence  # noqa: E402  (update JJ: proof from the sound that a person really spoke)
from tempo import Tempo  # noqa: E402  (update KU: speeds a voice up without changing its pitch)
HOLD_MAX_SECS = 25.0  # one device: the microphone stays closed for a translation at most this long past its last sound
PASS_DELAY_SECS = 0.5  # one device: pass the turn this long after the translated voice has ended
LISTENER_CUTS_VOICE = os.getenv("LISTENER_CUTS_VOICE", "0") == "1"
ECHO_TAIL_SECS = 0.35  # keep the microphone closed a moment after the translated voice ends

# Turn-taking with two devices: whoever starts speaking first "has the floor"; the other person's microphone stays
# closed until the first person's sentence has been translated and has finished playing.
MISSED_MIN_SECS = 0.8  # the "not heard" notice needs this much steady sound: a click, a cough or a tiny noise is not someone talking
MISSED_EVERY_SECS = 20.0  # and it is shown at most this often
FLOOR_TENTATIVE = 0.8  # a run of loud audio claims the floor this long, renewed while the sound lasts
FLOOR_SPEAKING = 2.0  # the voice detector confirms speech: keep the floor this long after the latest speech
END_TURN_PAGE_SECS = 0.45  # the page waits this long after a tap before it says "end of turn" (the last sound is still on its way to the server); keep in step with App.jsx
FLOOR_AFTER_STOP = 3.0  # after the person stops: time for late words to arrive and the translation to start
SPEECH_LINGER = 0.35  # the page still says "speaking" this long after the last speech sound (the detector's own 0.5 s hang already bridges the short gaps between words)
STEAL_IDLE_SECS = 1.5  # two devices: a floor holder with no confirmed speech, no words and nothing in flight for this long (noise) can lose the floor...
STEAL_TALKING_IDLE_SECS = float(os.getenv("STEAL_TALKING_IDLE_SECS", "3.0"))  # ...or this long when the voice detector keeps calling the noise speech but no words ever come out of it
STEAL_SPEECH_SECS = 0.4  # ...to the other person once they have been loud this long without a break
FLOOR_WAIT_VOICE = 6.0  # the sentence went to translation: how long to wait for its voice before giving up
KEEPALIVE_SECS = 0.3  # a closed microphone still sends one silent frame this often, so speech recognition stays connected
END_TURN_WAIT_SECS = 3.0  # Stop was tapped but the recogniser has not delivered ANY words yet: wait this long for them
END_TURN_MORE_SECS = 2.0  # ...and when some words are here but the voice went on after them (a second piece is still being recognised): this long
END_TURN_SETTLE_SECS = 0.3  # words that arrived this recently may be followed by more pieces of the same breath: wait for them to stop
MANUAL_FALLBACK_SECS = 20.0  # "I will tap Done" mode: if they forget to tap, it is sent after this long
CONTINUE_CONTEXT = os.getenv("CONTINUE_CONTEXT", "0") == "1"  # off: a new piece after a sentence went to translation is a NEW sentence, never added to the one in flight
CONTINUE_SECS = 12.0  # a piece that follows an unfinished one within this long is translated as its continuation
CUT_GAP_SECS = 2.5  # no microphone audio for this long when a sentence is about to be sent: it was cut, not finished
LINK_BAD_SECS = 4.0  # no microphone audio from a person for this long: their connection is poor
JOURNAL_KEEP = 40  # how many spoken/translated lines a room remembers for someone who comes back
REJOIN_SECS = 180.0  # after a drop, the person may come back to their room for this long, even if it emptied meanwhile
DISCARD_SECS = 2.5  # words recognised this soon after losing the floor belong to speech that lost, and are dropped
NOISY_AFTER = 4.0  # loud sound that the voice detector never calls speech for this long is treated as noise...
NOISY_PAUSE = 15.0
ECHO_MATCH = float(os.getenv("ECHO_MATCH", "0.85"))  # this share of the words being an in-order copy of the translation just played = the microphone heard its own speaker
ECHO_WINDOW = 40.0  # seconds after a translation was played during which that check applies
SAVE_MAX_SECS = 60.0  # most that is kept of what someone says while the other person has the floor
# What someone says while it is not their turn (the other person has the floor, or a translation is playing) used to be
# kept and translated afterwards. That loses the context: the answer arrives after the conversation has moved on. So by
# default nothing is kept: it is not heard, and the person is told so. UPDATE GA: kept again by default, in every mode (one device, two devices, Live voice).
KEEP_SPEECH = os.getenv("KEEP_SPEECH_OFF", "0") != "1"  # update GJ: the old KEEP_SPEECH=0 line in a server file no longer turns this off  # update GA: back ON by default (see the note above: the person asked that talking while a translation plays is recorded and translated right after, with no "please wait" alert). KEEP_SPEECH=0 gives the 2nd behaviour
PARALLEL_LIVE = os.getenv("PARALLEL_LISTEN_LIVE", "1") == "1"  # update GP: Live voice too (the model translates as a continuous stream, so new speech can go in while it speaks)
PARALLEL_LISTEN = os.getenv("PARALLEL_LISTEN", "1") == "1"  # update GM: OFF by default (on speakers the microphone hears the translated voice and types it); the page switch "Headphones" is the safe way to keep talking while it translates. Old note:  # update GL: one device, Standard: the microphone stays open while a translation plays (what is said is recognised and translated at once; the voice queues). PARALLEL_LISTEN=0 = the old closed microphone with keep-and-replay
HOLD_FOR_PLAYBACK = os.getenv("HOLD_FOR_PLAYBACK", "1") == "1"  # update IH: one device: a new sentence is translated after the one that is playing
EARLY_RELEASE = os.getenv("EARLY_RELEASE", "1") == "1"  # update KT: a sentence waiting for the voice before it is sent a little early (its own delay), so the new voice starts the moment the old one ends instead of after a gap
CATCH_UP_FROM = float(os.getenv("CATCH_UP_FROM", "0.15"))  # update KT/KU: seconds a sentence stood in line before its voice is sped up
CATCH_UP_GAIN = float(os.getenv("CATCH_UP_GAIN", "0.25"))  # ...by this much faster per second of standing in line
CATCH_UP_MAX = float(os.getenv("CATCH_UP_MAX", "1.4"))  # ...never faster than this (1 = switched off)
LONG_FROM = int(os.getenv("LONG_FROM", "20"))  # words after which a sentence's voice starts a little faster
LONG_GAIN = float(os.getenv("LONG_GAIN", "0.01"))  # ...by this much per extra word (at most +0.2)


def catch_up_pace(queued: float, previous: float = 1.0, words: int = 0) -> float:
    """Update KT/KU: the speed of the voice for the next sentence (1 = as the voice service made it). A sentence that stood in line `queued` seconds
    (CATCH_UP_FROM or more) raises it by CATCH_UP_GAIN per second, up to CATCH_UP_MAX; a sentence that did not stand in line lowers it 0.05, so it does not
    swing back to normal between two sentences of one long stretch of speech. A long sentence starts a little faster (its voice runs longer than the speech)."""
    want = previous + CATCH_UP_GAIN * queued if queued >= CATCH_UP_FROM else previous - 0.05
    long_pace = 1.0 + min(0.2, LONG_GAIN * max(0, words - LONG_FROM))
    return round(max(long_pace, 1.0, min(CATCH_UP_MAX, want)), 2)

ECHO_GATE = os.getenv("ECHO_GATE", "0") == "1"  # update IH: OFF by default (see HalfDuplex)
ECHO_CAL_SECS = 0.25  # update GN: at the start of a voice the microphone can only hear the echo: that level is measured first
ECHO_FACTOR = float(os.getenv("ECHO_FACTOR", "1.15"))  # a sound this much louder than the echo is the person speaking (the classic double-talk test of echo cancellers: Geigel)
ECHO_MIN_PEAK = int(os.getenv("ECHO_MIN_PEAK", "450"))
ECHO_DECAY = float(os.getenv("ECHO_DECAY", "0.985"))  # update IC: per 20 ms the echo level falls back by this much (it was 0.995): a soft voice in a quiet moment of the translated voice is heard
ECHO_HANG_SECS = 1.0  # after the last clearly loud moment the gate stays open this long, so quiet words and the gaps between words are kept
PREROLL_FRAMES = 50  # the moments just before they were heard speaking, so the first word is not lost  # ...and cannot claim the floor for this long


def script_language(text: str) -> str | None:
    """Which of our languages a text is written in, judged by its letters: Devanagari = Hindi, Telugu script =
    Telugu, Latin = English, and so on. Used when the speech service does not say which language it heard. Scripts
    shared by several languages (Latin, Devanagari, Arabic) give the first one in the list; `settle_language` is the
    careful version that knows which two languages are in play."""
    options = candidates(script_of(text))
    return options[0] if options else None


def script_mismatch(text: str, target: str | None) -> bool:
    """True when a translation is written in a script that is not the one of the language it was asked for (Hindi asked, Latin letters
    came back). Only for the Developer report: it never changes or blocks anything and costs no call. Too few letters = no verdict."""
    if not target or len(text.strip()) < 12:
        return False
    options = candidates(script_of(text))
    return bool(options) and target not in options


def settle_language(detected: str | None, text: str, pair: tuple) -> str | None:
    """Which of the two languages of a conversation a sentence was spoken in. The recogniser's answer wins when it is
    one of the two. Otherwise (Whisper sometimes names a neighbouring language) the letters decide, if only one of the
    two languages is written in that script. None = cannot tell."""
    script = script_of(text)
    here = [code for code in pair if code in candidates(script)]
    if script not in (None, "latin") and len(here) == 1:
        # Most of the letters are Devanagari (or Telugu...) and only one of the two languages is written so: that is the
        # language, even if the recogniser said otherwise. A Hindi sentence with a few English words (Hinglish) is Hindi.
        return here[0]
    if detected in pair:
        return detected
    return here[0] if len(here) == 1 else None


def pair_language(said: str | None, text: str, pair: tuple, previous: str | None = None) -> str | None:
    """One device, automatic direction (update FI): which of the TWO chosen languages a sentence was spoken in, or None when it was
    spoken in neither. The letters decide first (Devanagari = Hindi, Telugu script = Telugu, as one of the pair), the recogniser's
    own label only breaks ties where the letters cannot (Latin letters: English, or Hindi/Telugu written in Latin letters).
    Text with no letters at all (numbers) keeps the language of the sentence before it."""
    if len(pair) != 2:
        return None
    script = script_of(text)
    if script is None:
        return previous if previous in pair else pair[0]
    here = [code for code in pair if code in candidates(script)]
    if script != "latin":
        if len(here) == 1:
            return here[0]
        if len(here) > 1:  # both languages share this script: the recogniser's label chooses
            return said if said in here else here[0]
        return None  # a script that neither language uses (Tamil letters, or Hindi when the pair is English and Telugu)
    if script == "latin" and len(pair) == 2:
        # Update JJ: Latin letters can be English or Hindi/Telugu/Tamil written in Latin letters, and a recogniser says "English" for "mera naam Priya hai" after a word or two
        # it knows. The whole sentence decides: its own words (langid.py) outweigh the label; a sentence with none of either leaves the label in charge.
        roman = [c for c in pair if c in langid.ROMAN]
        if roman and "en" in pair:
            r = max(roman, key=lambda c: langid.hits(text, c, roman=True))
            r_hits, e_hits = langid.hits(text, r, roman=True), langid.hits(text, "en")
            if r_hits >= 2 and r_hits > e_hits or (r_hits >= 1 and e_hits == 0 and len(langid.words_of(text)) <= 3 and said != "en"):
                return r  # more of its words are Hindi (or Telugu...) than English
            if e_hits >= 3 and r_hits == 0 and said in roman:
                return "en"  # the label says Hindi but every word that tells is English
    if said in pair:
        return said  # Latin letters, and the recogniser says it was one of the two: Hindi or Telugu written in Latin letters stays that language
    return here[0] if len(here) == 1 else None  # Latin letters and English is one of the pair: English; otherwise English was spoken and it is not in the pair


def sentence_language(seat, text: str) -> str | None:
    """Automatic direction: the language a whole sentence (all the pieces the Dispatcher joined) was spoken in, decided when it is sent.
    Letters of a clear script decide. Latin letters are English, Hindi or Telugu written in Latin letters: there the labels the pieces got
    when they were heard decide (the one with most letters), not what happens to be heard next."""
    pair = (seat.lang, seat.hears)
    if script_of(text) not in (None, "latin"):
        return pair_language(None, text, pair, seat.heard)
    votes: dict = {}
    for piece, lang in seat.pieces:
        if piece and lang in pair and piece in text:
            votes[lang] = votes.get(lang, 0) + sum(1 for ch in piece if ch.isalpha())
    if votes:
        return max(votes, key=votes.get)
    return pair_language(None, text, pair, seat.heard)


def language_code(language) -> str | None:
    """Soniox/Deepgram report a Language; reduce it to its two-letter code ("hi-IN" -> "hi")."""
    raw = str(getattr(language, "value", language) or "").lower()
    return raw.split("-")[0] or None



def clean_code(raw) -> str | None:
    """A room code is 4 to 8 letters or digits. Returns it in capitals, or None when it is not valid."""
    code = "".join(c for c in str(raw or "").upper() if c.isalnum())
    return code if CODE_LENGTH[0] <= len(code) <= CODE_LENGTH[1] and code.isascii() else None


def clean_name(raw) -> str:
    """A display name for the other person to see: up to 24 characters, no control characters or angle brackets, spaces tidied."""
    text = "".join(c for c in str(raw or "") if c.isprintable() and c not in "<>")
    return " ".join(text.split())[:24]


class RoomFull(Exception):
    pass


class RoomGone(Exception):
    """The code is not in use: the conversation ended, or the link is old. Only a host creates a room."""


class EngineMismatch(Exception):
    """A visitor asked for a different engine than the one the room's creator chose. `expected` is the room's engine."""

    def __init__(self, code: str, expected: str):
        super().__init__(f"room {code} runs the {expected} engine")
        self.expected = expected


def frame_peak(audio: bytes) -> int:
    """The loudest sample in a chunk of 16-bit audio (0 to 32768)."""
    samples = array("h")
    samples.frombytes(audio[: len(audio) // 2 * 2])
    return max(max(samples), -min(samples)) if samples else 0


SOFT_TARGET = int(os.getenv("SOFT_TARGET", "9000"))  # update IC: a quiet voice is lifted towards this peak level
SOFT_ALERT_PEAK = int(os.getenv("SOFT_ALERT_PEAK", "2000"))  # update IN: speech that stays below this peak (even after the most the lift can add) is "too soft or too far": the person is told
SOFT_ALERT_SECS = float(os.getenv("SOFT_ALERT_SECS", "1.2"))  # ...after this much of it
SOFT_ALERT_EVERY = float(os.getenv("SOFT_ALERT_EVERY", "30"))  # ...and at most this often
SOFT_MAX_GAIN = float(os.getenv("SOFT_MAX_GAIN", "3.5"))  # update IJ: was 6: lifting noise that high made the recogniser write words out of a quiet room  # ...by at most this many times


class SoftVoiceBoost(FrameProcessor):
    """Update IC: a soft speaker's voice is lifted before it reaches the voice detector and the speech recogniser.

    The level of the person's speech is followed slowly (its loudest moments, falling back over a few seconds); the gain is the
    number that brings it to `SOFT_TARGET`, never below 1 (a loud voice is left alone) and never above `SOFT_MAX_GAIN`. The
    background noise is followed too, and a moment that is not clearly above it (less than twice) is NOT lifted, so a quiet room
    does not turn into hiss. Silence stays silence."""

    evidence = None  # (a class default: tests build this object without __init__)

    def __init__(self, on_soft=None, busy=None, clock=time.monotonic, evidence=None, **kwargs):
        super().__init__(**kwargs)
        self.evidence = evidence  # update JJ: told the microphone's own level, before any lift
        self._noise = 0.0  # the background: follows quiet moments down quickly, up very slowly
        self._level = 0.0  # the speech peak
        self._gain = 1.0
        self._run = 0
        self.on_soft = on_soft  # update IN: called (no arguments) when a voice stays too soft or too far to be heard well
        self.busy = busy  # ...but not while a translation is playing here: its echo is not the person's voice
        self._clock = clock
        self._soft_n = 0
        self._soft_at = -1e9
        self._soft_due = False

    def _watch_soft(self, speechy: bool) -> None:
        """Update IN: a voice that stays quiet however much it is lifted (peak under SOFT_ALERT_PEAK for SOFT_ALERT_SECS of speech) cannot be heard well:
        flag it, once in a while, so the person can speak up or move closer."""
        if getattr(self, "on_soft", None) is None or not speechy:
            return
        now = self._clock()
        busy = getattr(self, "busy", None)
        if busy is not None and busy():
            self._soft_n = 0
            return
        if self._level >= SOFT_ALERT_PEAK:
            self._soft_n = 0
            return
        self._soft_n = getattr(self, "_soft_n", 0) + 1
        if self._soft_n * 0.02 >= SOFT_ALERT_SECS and now - getattr(self, "_soft_at", -1e9) >= SOFT_ALERT_EVERY:
            self._soft_at, self._soft_n, self._soft_due = now, 0, True

    def _lift(self, audio: bytes) -> bytes:
        peak = frame_peak(audio)
        if self.evidence is not None:
            self.evidence.raw(peak, getattr(self, "_clock", time.monotonic)())
        self._noise = peak if self._noise == 0 else (min(self._noise * 1.002 + 1, peak) if peak < self._noise else self._noise * 1.002 + 1)
        speechy = peak > max(2.2 * self._noise, 250)
        self._run = self._run + 1 if speechy else 0  # update IJ: a click or a bump of noise is not lifted: only sound that lasts (4 chunks, 80 ms) is
        if self._run < 4:
            speechy = False
        if speechy:
            self._level = max(float(peak), self._level * 0.997)
        else:
            self._level *= 0.9993
        self._watch_soft(speechy)
        want = min(SOFT_MAX_GAIN, max(1.0, SOFT_TARGET / self._level)) if self._level > 250 else 1.0
        self._gain += (want - self._gain) * (0.35 if want < self._gain else 0.08)  # down fast (no sudden loud), up slowly
        if not speechy or self._gain < 1.05:
            return audio
        samples = array("h")
        samples.frombytes(audio[: len(audio) // 2 * 2])
        g = self._gain
        out = array("h", (max(-32768, min(32767, int(s * g))) for s in samples))
        return out.tobytes()

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, InputAudioRawFrame) and frame.num_channels == 1:
            lifted = self._lift(frame.audio)
            if getattr(self, "_soft_due", False):
                self._soft_due = False
                try:
                    self.on_soft()
                except Exception:  # noqa: BLE001  (a notice is an extra: the audio goes on)
                    pass
            if lifted is not frame.audio:
                frame = InputAudioRawFrame(audio=lifted, sample_rate=frame.sample_rate, num_channels=frame.num_channels)
        await self.push_frame(frame, direction)


class SpeechDetector:
    """A cheap, early guess that someone is speaking, from the loudness of the microphone audio alone.

    The proper voice detector sits late in the pipeline and can run seconds behind on a slow server. For deciding who
    speaks first that is too late, so each chunk of audio is checked here as it arrives. Speech needs a short run of
    loud chunks (a click is not speech) above a level that follows the background noise."""

    MIN_PEAK = 1500
    RUN = 5  # loud chunks in a row (about 0.1 s)
    HANG = 0.5  # still "speaking" this long after the last loud run
    FACTOR = 4.0  # how far above the background noise a chunk must be
    NOISE_CAP = 2000.0

    def __init__(self):
        self.noise = 300.0
        self.run = 0
        self.last_loud = None

    def update(self, peak: int, now: float) -> bool:
        if peak >= max(self.MIN_PEAK, self.FACTOR * min(self.noise, self.NOISE_CAP)):
            self.run += 1
            if self.run >= self.RUN:
                self.last_loud = now
        else:
            self.run = 0
            self.noise = min(2000.0, 0.98 * self.noise + 0.02 * peak)
        return self.last_loud is not None and now - self.last_loud <= self.HANG


class KeepDetector(SpeechDetector):
    """The same idea, tuned the other way round, for deciding what to KEEP while the microphone is closed. Missing a few
    quiet words is much worse than keeping a little noise (the speech recogniser simply finds no words in noise), so it
    reacts to softer and shorter speech and holds on longer, to keep the gaps between words. It is separate from the
    detector that decides who has the floor, which must not be set off by background noise."""

    MIN_PEAK = 200  # update IG: was 300 / factor 2.0: a soft voice stays below those and its words were not kept while the microphone was closed
    RUN = 2
    HANG = 1.2
    FACTOR = 1.7
    NOISE_CAP = 800.0


class Floor:
    """Who may speak in a room right now. Pure bookkeeping with an expiry time, no audio and no network."""

    def __init__(self):
        self.holder = None
        self.until = 0.0
        self.claimed_at = 0.0  # when the current holder first took the floor (a renewal does not change it)

    def current(self, now: float):
        if self.holder is not None and now >= self.until:
            self.holder = None
        return self.holder

    def allows(self, seat, now: float) -> bool:
        holder = self.current(now)
        return holder is None or holder is seat

    def claim(self, seat, now: float, hold: float) -> bool:
        """Take the floor (or keep it) for `hold` more seconds. False when the other person has it."""
        holder = self.current(now)
        if holder is not None and holder is not seat:
            return False
        if holder is not seat:
            self.claimed_at = now
        self.until = max(self.until if holder is seat else 0.0, now + hold)
        self.holder = seat
        return True

    def settle(self, seat, until: float) -> None:
        """The holder says exactly when it will be done (may be sooner than the time it asked for)."""
        if self.holder is seat:
            self.until = until

    def release(self, seat) -> None:
        if self.holder is seat:
            self.holder, self.until = None, 0.0


class Injector(FrameProcessor):
    """Sits just before a seat's speaker. Passes everything through, and lets the other seat's pipeline put its
    translated voice in front of this speaker."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.started = False

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, StartFrame):
            self.started = True
        await self.push_frame(frame, direction)

    async def inject(self, frame) -> bool:
        if not self.started:
            return False
        await self.push_frame(frame, FrameDirection.DOWNSTREAM)
        return True


SEAL_MIN_SECS = 0.6  # a sentence is sealed at least this long (the translation may not have started yet)
SEAL_MAX_SECS = 30.0  # and never longer than this, whatever happens to the translation
STAGE_MAX_SECS = 25.0  # a stuck stage must never show "translating" for longer than this


def looks_finished(text: str) -> bool:
    """Does what was heard end like a complete sentence (a full stop, not a word a sentence cannot end on)?"""
    t = text.strip()
    if not t or not t.endswith(Dispatcher.ENDINGS):
        return False
    words = t.rstrip("".join(Dispatcher.ENDINGS)).split()
    return not words or words[-1].lower() not in Dispatcher.CONNECTORS


def set_stage(seat, stage: str, now: float | None = None) -> None:
    seat.stage, seat.stage_at = stage, time.monotonic() if now is None else now


def sentence_in_flight(seat, now: float) -> bool:
    return bool(seat.stage) and now - seat.stage_at < STAGE_MAX_SECS


_PUNCT = ".,;:!?\"'()[]{}\u0964\u2026-\u2013\u2014"


def _tokens(text: str) -> list[str]:
    """Words as they are written: split on spaces and strip punctuation. (A regex word match would cut Hindi and Telugu
    words at their vowel signs, and make unrelated sentences look alike.)"""
    return [w for w in (t.strip(_PUNCT).lower() for t in text.split()) if w]


INVENTED_PHRASES = {
    "thanks for watching", "thank you for watching", "thanks for watching and see you next time", "please subscribe", "subscribe to the channel",
    "subtitles by the amara.org community", "subtitle by amara.org", "subtitles by amara.org", "transcribed by", "music", "applause", "silence",
}  # only phrases nobody says in a conversation: a plain "Thank you" or "Okay" can be real, so those are never dropped here


FILLER_ONLY = {
    "hmm", "hm", "hmmm", "mm", "mmm", "mhm", "mm-hmm", "uh", "uhh", "um", "umm", "uh-huh", "ah", "ahh", "oh", "ohh", "huh", "eh", "er", "erm", "ha", "haha", "hehe",
    "हम्म", "हम्म्", "हम", "ह्म्म", "उम्म", "अम्म", "आह", "ओह", "हा", "హమ్", "హ్మ్", "ఉమ్", "ఆహ్", "ఓహ్",
}  # update JG: a cough, a laugh or a TV murmur written as a word. A real "Oh" or "Ha" alone is not worth a translation; a longer sentence is never touched


def invented_text(text: str) -> bool:
    """Update IJ: speech recognisers write a stock phrase (Thanks for watching. Subtitles by ...) out of silence, noise and echo. A whole sentence made only of
    such a phrase, or less than two letters, is not what anyone said."""
    words = " ".join(_tokens(text))
    letters = sum(1 for ch in text if ch.isalpha())
    plain = text.strip()
    if plain and plain[0] in "[(*♪♫" and plain[-1] in "])*♪♫" and len(plain) <= 40:
        return True  # "[Music]", "(coughs)", "*applause*", "♪ ♪": a sound written as a tag, not words
    if plain.startswith(("♪", "♫")) or plain.endswith(("♪", "♫")):
        return True
    return letters < 2 or words in INVENTED_PHRASES or words in FILLER_ONLY


STT_MIN_CONFIDENCE = float(os.getenv("STT_MIN_CONFIDENCE", "0.55") or 0)  # update JE: below this the recogniser's own confidence says it is guessing; 0 turns the check off


def stt_confidence(frame):
    """Update JE: Deepgram's own confidence (0 to 1) for a final result, or None when the recogniser gives none (Sarvam, Whisper)."""
    result = getattr(frame, "result", None)
    try:
        alts = ((result or {}).get("channel") or {}).get("alternatives") or []
        value = alts[0].get("confidence") if alts else (result or {}).get("confidence")  # Deepgram, or Sarvam's own number
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    except (AttributeError, TypeError, ValueError):
        return None


UNSURE_BELOW = float(os.getenv("UNSURE_BELOW", "0.6"))  # a word the recogniser scored under this is passed to the translator as "unsure" (0 = off)


def unsure_words(frame, limit: int = 6) -> list[str]:
    """Update JK: the recogniser (Deepgram) scores every word it writes. Telling the translator WHICH words it was unsure of lets it repair exactly those from the
    meaning and the context (the way speech-recognition error correction with word confidences works), instead of guessing which word of the sentence is wrong."""
    if UNSURE_BELOW <= 0:
        return []
    try:
        alts = ((getattr(frame, "result", None) or {}).get("channel") or {}).get("alternatives") or []
        words = alts[0].get("words") if alts else None
        out = []
        for w in words or []:
            conf, text = w.get("confidence"), (w.get("word") or w.get("punctuated_word") or "").strip(" .,;:!?\"")
            if isinstance(conf, (int, float)) and not isinstance(conf, bool) and conf < UNSURE_BELOW and len(text) >= 2 and text.lower() not in out:
                out.append(text.lower())
        return out[:limit]
    except (AttributeError, TypeError, ValueError):
        return []


def terms_only(text: str, terms) -> bool:
    """Update JE: a recogniser that is given names to listen for (keyterms) writes one of them out of noise, a cough or a clap. A sentence made ONLY of the given
    names (each word is, or is nearly, one of them) is not treated as speech. A name inside a real sentence is untouched."""
    if not terms:
        return False
    import difflib

    known = {w for t in terms for w in _tokens(t)}
    words = _tokens(text)
    if not known or not words or len(words) > 4:
        return False
    return all(w in known or difflib.get_close_matches(w, known, n=1, cutoff=0.8) for w in words)


def echo_overlap(heard: str, played: str) -> float:
    """How much of `heard` is a copy, in the same order, of the translation that was just played (0 to 1).

    A real echo (the microphone hearing the speaker) comes back as a near-copy of the played sentence, or of a long
    stretch of it. A person answering uses some of the same words ("Is it three o'clock?" - "Yes, three o'clock"), but not
    a long stretch in the same order, so only runs of 3 or more words in a row count, and short phrases never count: it
    is far worse to throw away something a person really said than to translate an echo again."""
    words, known = _tokens(heard), _tokens(played)
    if len(words) < 4 or not known:
        return 0.0
    blocks = difflib.SequenceMatcher(None, words, known, autojunk=False).get_matching_blocks()
    return sum(b.size for b in blocks if b.size >= 3) / len(words)


_UNSET = object()  # "no language was passed" (None is a real answer: not known)


@dataclass(eq=False)
class Seat:
    lang: str = "en"  # the language this person speaks (one device: "language 1")
    hears: str | None = "hi"  # one device only: "language 2". None = learn it from the first other-language speech
    auto: bool = False  # one device only: work out from each sentence who is speaking
    can_detect: bool = False  # the speech recogniser in use can tell which language was spoken
    strict_pair: bool = False  # one device, automatic direction (update FI): speech in neither of the two languages is not translated
    pair_multi: bool = False  # ... and it is heard by ONE Deepgram multilingual connection that is told the two languages as hints
    hint_set: tuple = ()  # the languages that connection was last given as hints
    pieces: list = field(default_factory=list)  # automatic direction: (words, language they were heard in) of the latest pieces, to settle a joined sentence
    force_lang: str | None = None  # a manual correction (force-language): the next sentence is taken as this language
    outside_at: float = -1e9  # when the "that language is not in your pair" notice was last sent
    provider: str = ""  # which speech recogniser this call uses
    spec: object = None  # update JL: the Speculator that translates partial text early (speculate.py), only when SPECULATE=1
    unsure: list = field(default_factory=list)  # update JK: words the recogniser was unsure of in the sentence being collected (see unsure_words)
    evidence: object = field(default_factory=VoiceEvidence)  # update JJ: proof from the microphone sound that a person really spoke (see evidence.py)
    voices: dict = field(default_factory=dict)  # update FJ: the voice this person chose for each language they hear in the Standard engine ({"hi": "aarti_hi_customer"}); empty = defaults
    live_voice: str | None = None  # update FJ: the Live voice this person chose (a Gemini preset name or "copy"); None = the server default
    engine: str = "standard"  # "standard" (recogniser, translator, voice) or "direct" (one speech-to-speech model)
    marks: dict = field(default_factory=dict)  # when each stage of the sentence in flight finished (see Handoff)
    last_thought: str = ""  # the whole thought of the last sentence when it was said in pieces (a pause in the middle), so it can be translated again as one
    last_target: str = ""  # the language the last sentence of this person was really translated into (decided when it was sent)
    resender: object = None  # async callable(text) -> bool: translates a sentence of THIS person again (set by the bot; the other person's page uses it after changing language)
    retranslate_task: object = None  # one device: the task that translates the last sentence again after the language was changed under it
    headphones: bool = False  # True lets the person interrupt a translation; False keeps the microphone closed while it plays
    heard: str | None = None  # language detected in the latest sentence
    turn_target: str | None = None  # language the current sentence is being translated into

    @property
    def speaking(self) -> str:
        """The language being spoken now: what was heard when the direction is automatic, else the language of the person."""
        return self.heard if (self.room is None and self.auto and self.heard) else self.lang
    mismatches: int = 0  # translations whose letters did not match the language they were asked for (only counted, for the Developer report)
    targets: list = field(default_factory=list)  # one entry per translation request on its way: the language IT goes into (the next sentence may already be gated)
    voice: str | None = None  # language the voice was last set to
    playing_until: float = 0.0  # when the translated voice now playing to this person ends
    src_words: int = 0  # update KT: words in the sentence now being translated
    pace_level: float = 1.0  # update KT: the voice pace now in use for this person's translations (1 = normal; see catch_up_pace in bot.py)
    own_lead: float = 0.5  # update KT: how long a sentence takes from being sent to its first sound (recent average); the next sentence is sent this much BEFORE the playing voice ends
    alternate: bool = False  # one device, tap-to-speak: after a translation has played, the other card gets the turn
    pass_pending: bool = False  # a translation was spoken and the turn has not been passed yet
    tts_open: bool = False  # the voice is still producing the translation (its sentences may have gaps)
    llm_open: bool = False  # the translation text is still being written
    hold_until: float = 0.0  # safety: a stuck flag must never keep the microphone closed past this time
    detect_until: float = 0.0  # one device: until then the language of each sentence is detected (kept speech is replayed)
    room: str | None = None
    bye: bool = False  # the person pressed End (or closed the page) on purpose, so a leave is not a dropped connection
    talking: bool = False  # the person is speaking right now
    confirmed_at: float = -1e9  # when the voice detector last confirmed speech from this person (see HalfDuplex._take_over)
    speech_at: float = -1e9  # when the sound detector last heard speech from this microphone (quicker than `talking`)
    injector: Injector = field(default_factory=Injector)
    apply: object = None  # async callable(): point this seat's pipeline at its current language pair
    notify: object = None  # async callable(dict): send a message to this seat's page
    on_words: object = None  # called when new recognised words are added to `spoken`
    on_gate: object = None  # called when the other person takes the floor: drop what this seat had heard so far
    detector: SpeechDetector = field(default_factory=SpeechDetector)
    keeper: SpeechDetector = field(default_factory=KeepDetector)  # decides what is kept while the microphone is closed
    replay_rate: float = 1.6  # kept speech is played back this many times faster than it was said (it has to be above 1 to catch up)
    stage: str = ""  # the sentence in flight: "" (none), "translating" or "speaking"; used to tell the page
    stage_at: float = 0.0
    discard_until: float = 0.0  # words recognised before this time came from speech that lost the floor
    noisy_until: float = 0.0  # loud sound without speech: cannot claim the floor until then
    floor_sent: str | None = None  # the floor state the page was last told: "free", "you" or "them"
    stt_lang: str | None = None  # language the speech recognition is listening for (None: not known)
    llm_busy: bool = False  # update IH: a translation is being written for this person's sentence
    voice_open: bool = False  # ...or its voice is being made
    switching_until: float = 0.0  # the speech recogniser is being pointed at a new language: until then the microphone is closed
    sealed: bool = False  # two devices: this person's sentence was sent to be translated; nothing more is taken from them until it has played
    sealed_at: float = 0.0
    echo_text: str = ""  # the translation just played on this seat's speaker (to recognise it if the microphone hears it back)
    echo_until: float = 0.0
    said: list = field(default_factory=list)  # what was heard since the last translation (to keep it if the translation cannot happen)
    last_audio: float = 0.0  # when microphone audio last arrived from this person's page
    mic_off: bool = False  # the person's own microphone is switched off (muted, or paused between turns): no audio is expected, which is not a bad connection
    voice_stats: dict | None = None  # speech-to-speech: how the last sentence's voice arrived and played (shown in the Developer report)
    manual: bool = False  # the person ends each turn by tapping Done (nothing is sent on a timer)
    keep_early: bool = False  # one device: the other card was tapped while the first translation was still being made or played: what is said now is kept and translated as soon as the voice has ended
    last_source: str = ""  # the last sentence sent for translation and what it was translated to (context for a continuation)
    past: list = field(default_factory=list)  # (source, translation) of the last translations: CleanTranslation drops a model's repeat of one of them
    last_translation: str = ""
    last_sent_at: float = 0.0
    cut_text: str = ""  # the half sentence that was not translated because the connection went in the middle of it
    link: str = "good"  # "bad" while the audio has stopped arriving for a few seconds (the other person is told)
    rejoined: bool = False  # this seat replaced someone who had just dropped (it may be sent what it missed)
    terms: list = field(default_factory=list)  # names and words the speech recogniser should listen for and the translation must keep (see clean_terms in bot.py)
    name: str = ""  # what this person typed as their name (two devices): shown to the other person, may be empty
    client_id: str = ""  # random per browser tab: lets a person who reconnects replace their own stale seat
    same_room: bool = False  # two devices in one room: each microphone also hears the other person, so nothing is kept out of turn
    spoken: list = field(default_factory=list)  # recognised sentences of the current turn, not yet sent to translation


def missed_is_real(dropped_secs: float) -> bool:
    """Was enough sound thrown away to tell the person "not heard"? (0 s, a click or a cough: no.)"""
    return dropped_secs >= MISSED_MIN_SECS


class Hub:
    """Who sits where. Pure bookkeeping: no audio, no network."""

    def __init__(self, clock=time.monotonic):
        self.rooms: dict[str, list[Seat]] = {}
        self.floors: dict[str, Floor] = {}
        self.clock = clock
        self.journal: dict[str, dict] = {}  # room -> {"n": last number, "items": [...], "until": None or the time it may be forgotten}
        self.recent: dict[tuple[str, str], float] = {}  # (room, tab id) -> until when that person may walk back into their room
        self.engines: dict[str, str] = {}  # room -> the engine the creator chose: every visitor must use the same one
        self.exits: dict[str, str] = {}  # room -> how the last person went away: "left" (on purpose) or "lost" (connection)
        self.auto_available = False  # set by the app: can it tell from speech which language was spoken?

    def join(self, code: str, seat: Seat, create: bool = True, fallback: bool = False) -> None:
        now = self.clock()
        self.recent = {k: t for k, t in self.recent.items() if t > now}
        came_back = bool(seat.client_id) and self.recent.get((code, seat.client_id), 0.0) > now
        self.journal = {c: j for c, j in self.journal.items() if c in self.rooms or j["until"] is None or j["until"] > now}
        if code in self.journal:
            self.journal[code]["until"] = None
        if not create and not self.rooms.get(code) and not came_back:
            raise RoomGone(code)  # a visitor cannot open a room with an old or guessed code. Someone who was in it a moment ago can.
        # A person whose connection dropped comes back before the server has noticed (that can take half a minute): the old
        # seat is theirs, so it is replaced at once instead of making the room look full.
        for stale in list(self.rooms.get(code, [])):
            if stale is not seat and seat.client_id and stale.client_id == seat.client_id:
                self.leave(stale)
                came_back = True
        existing = self.rooms.get(code, [])
        if len(existing) >= 2 and seat not in existing:
            raise RoomFull(code)  # checked before anything changes: a refused join leaves the person where they were
        wanted = self.room_engine(code)
        # `fallback`: this visitor's speech-to-speech engine just failed and the page carries on with the standard one. That
        # is the only way in with a different engine than the creator's, and the room then runs the standard engine.
        downgrading = fallback and seat.engine == "standard" and wanted == "direct"
        if not create and wanted and seat not in existing and seat.engine != wanted and not downgrading:
            raise EngineMismatch(code, wanted)  # the creator decides the engine; a visitor cannot pick another one
        if seat.room is not None and seat.room != code:
            self.leave(seat)  # one seat is never in two rooms
        seats = self.rooms.setdefault(code, [])
        if seat not in seats:
            seats.append(seat)
        seat.room = code
        if create or downgrading:
            self.engines[code] = seat.engine  # whoever creates the room decides (and a creator who comes back may change it)
        seat.floor_sent = None
        seat.rejoined = came_back
        seat.bye = False
        self.exits.pop(code, None)  # someone is here again: the note about who went away no longer applies

    def leave(self, seat: Seat) -> list[Seat]:
        """Removes the seat. Returns the seats that are left in its room (to be told)."""
        code, seat.room = seat.room, None
        if code and seat.client_id:
            self.recent[(code, seat.client_id)] = self.clock() + REJOIN_SECS  # like a meeting app: you may walk back in
        seats = self.rooms.get(code, [])
        if seat in seats:
            seats.remove(seat)
            if code:
                self.exits[code] = "left" if seat.bye else "lost"
        floor = self.floors.get(code)
        if floor:
            floor.release(seat)
        if not seats:
            self.rooms.pop(code, None)
            self.floors.pop(code, None)
            self.engines.pop(code, None)
            self.exits.pop(code, None)
            if code in self.journal:
                self.journal[code]["until"] = self.clock() + REJOIN_SECS  # kept for a while: someone may come back
        seat.floor_sent = None
        return list(seats)

    def room_engine(self, code: str) -> str | None:
        """The engine every person in this room must use: the creator's. None when nobody is in the room."""
        seats = self.rooms.get(code, [])
        if not seats:
            return None
        return self.engines.get(code) or seats[0].engine

    def downgrade_engine(self, code: str | None) -> None:
        """The speech-to-speech engine stopped working for someone here (key, limit, model, region): the room carries on
        with the standard engine, so a person who reconnects with it is not turned away as a mismatch."""
        if code and code in self.rooms:
            self.engines[code] = "standard"

    def info(self, raw) -> dict:
        """What a person who holds a code would find: used by the invite page before they join."""
        code = clean_code(raw)
        if code is None:
            return {"state": "invalid"}
        seats = self.rooms.get(code, [])
        if not seats:
            return {"state": "open", "partner_lang": None}  # nobody is there yet: the visitor would be first
        if len(seats) >= 2:
            return {"state": "full", "partner_lang": None}
        return {"state": "waiting", "partner_lang": seats[0].lang, "partner_name": seats[0].name, "engine": self.room_engine(code)}

    # --- turn-taking ---------------------------------------------------------------------------------------
    def floor(self, seat) -> Floor | None:
        return None if seat.room is None else self.floors.setdefault(seat.room, Floor())

    def may_speak(self, seat, now: float) -> bool:
        """False when the other person has the floor, or this seat just lost it (its words are stale)."""
        floor = self.floor(seat)
        return True if floor is None else floor.allows(seat, now) and now >= seat.discard_until

    def release_floor(self, seat) -> None:
        floor = self.floor(seat)
        if floor:
            floor.release(seat)

    def _busy(self, seat, now: float) -> bool:
        """This person's sentence is being translated, or its translation is still playing to the other person."""
        other = self.partner(seat)
        return sentence_in_flight(seat, now) or bool(other is not None and now < other.playing_until)

    def floor_view(self, seat, now: float) -> str:
        """One honest state for the page, from what is really happening (not from a timer):
        "you" (speaking), "you_wait" (my sentence is being recognised, translated or played for them), "them" (they are
        speaking), "them_wait" (their sentence is being recognised or translated, or its voice is playing for me),
        "free" (nothing is going on). It is never "free" while a sentence is still in flight, even after the floor timer ran out."""
        other = self.partner(seat)
        if other is None:
            return "free"
        floor = self.floor(seat)
        holder = floor.current(now) if floor else None
        if seat.talking or now - seat.speech_at < SPEECH_LINGER:
            return "you"
        if other.talking or now - other.speech_at < SPEECH_LINGER:
            return "them"
        if self._busy(seat, now) or seat.spoken:
            return "you_wait"  # stopped talking: the words are being recognised, translated or played
        if self._busy(other, now) or other.spoken or now < seat.playing_until:
            return "them_wait"
        return "you" if holder is seat else "them" if holder is other else "free"  # floor still held a moment, nothing in flight

    async def announce_floor(self, seat, now: float) -> None:
        """Tell each page whether it is free to speak, when that has changed."""
        for s in self.rooms.get(seat.room, []) if seat.room else []:
            view = self.floor_view(s, now)
            if view != s.floor_sent:
                s.floor_sent = view
                logger.info(f"FLOOR: {s.lang} speaker is now '{view}'")
                if s.notify:
                    await s.notify({"type": "floor", "state": view})

    def partner(self, seat: Seat) -> Seat | None:
        return next((s for s in self.rooms.get(seat.room, []) if s is not seat), None)

    def target(self, seat: Seat, heard=_UNSET) -> str | None:
        """The language the current speech of this seat is translated into. None when it cannot be known yet.
        `heard` = the language the sentence was really spoken in (the Dispatcher passes it when it sends the sentence)."""
        if seat.room is not None:
            other = self.partner(seat)
            return other.lang if other else None
        if getattr(seat, "multi", False):
            return seat.hears  # "More languages": one way. Whatever is spoken goes into the right card's language (never back into the main one)
        if not seat.auto:
            return seat.hears
        spoken = seat.heard if heard is _UNSET else heard
        if spoken is None or spoken == seat.lang:
            return seat.hears  # language 1 was spoken: translate into language 2 (None until it is learned)
        return seat.lang  # language 2 (or any other language) was spoken: translate into language 1

    def blocked(self, seat: Seat, heard=_UNSET) -> str | None:
        """Why a translation would be pointless: "alone" (nobody to hear it), "unknown" (language 2 is not
        known yet), "same" (the same language on both sides) or "other_language" (automatic direction: it was
        spoken in neither of the two languages)."""
        _heard = seat.heard if heard is _UNSET else heard
        target = self.target(seat, heard)
        if target is None:
            return "unknown" if seat.room is None else "alone"
        if seat.room is None and seat.auto and seat.strict_pair and _heard is not None and seat.hears and _heard not in (seat.lang, seat.hears):
            return "other_language"
        if seat.room is None and getattr(seat, "multi", False) and _heard is not None:
            # update HF, "More languages": whatever is spoken goes into the language on the right card. A language we cannot hear or speak gets the
            # "sorry, no translation for this language" alert, and words already in the right card's language are not translated into themselves.
            if _heard not in SUPPORTED:
                return "other_language"
            return None  # even when it was spoken in the right card's language: the output is ALWAYS that language (the interpreter repeats it unchanged), never the main one
        spoken = seat.lang if (seat.room is not None or not seat.auto or _heard is None) else _heard
        return "same" if target == spoken else None

    def state(self, seat: Seat) -> dict:
        other = self.partner(seat) if seat.room else None
        return {
            "type": "room",
            "room": seat.room,
            "partner": other is not None,
            "partner_lang": other.lang if other else None,
            "partner_name": other.name if other else "",
            "gone": self.exits.get(seat.room) if (seat.room and other is None) else None,
            "problem": self.blocked(seat),
            "hears": seat.hears,
            "heard": seat.heard,
            "auto": seat.auto,
            "auto_available": seat.can_detect,
            "engine": seat.engine,
            "partner_engine": other.engine if other else None,
        }

    async def sync(self, seats) -> None:
        """Re-point the pipelines and tell the pages, after anyone joined, left or changed language."""
        for s in seats:
            # The page is told FIRST: what the person sees must never wait for a pipeline that is slow or stuck.
            try:
                if s.notify:
                    await asyncio.wait_for(s.notify(self.state(s)), timeout=5)
            except Exception as e:  # one page that is already gone must not stop the others from being told
                logger.warning(f"Could not tell a page ({e!r})")
            try:
                if s.apply:
                    await asyncio.wait_for(s.apply(), timeout=8)
            except Exception as e:  # a pipeline that cannot be re-pointed must never stop the page from being told
                logger.warning(f"Could not re-point a pipeline ({e!r}); the page is still told")

    async def publish(self, speaker: Seat, message: dict) -> None:
        """Send a message to the speaker's page and, in a room, to the other person's page."""
        seats = self.rooms.get(speaker.room) if speaker.room else [speaker]
        if speaker.room and message.get("type") in ("original", "translation"):
            # Numbered and kept (the last JOURNAL_KEEP), so a page that dropped out can ask for what it missed.
            j = self.journal.setdefault(speaker.room, {"n": 0, "items": [], "until": None})
            j["n"] += 1
            j["items"].append({"n": j["n"], "by": speaker.client_id or f"seat{id(speaker)}", "msg": dict(message)})
            del j["items"][:-JOURNAL_KEEP]
            message = {**message, "n": j["n"]}
        for s in seats or [speaker]:
            if s.notify:
                await s.notify({**message, "who": "me" if s is speaker else "peer"})

    def catch_up(self, seat: Seat, since) -> list[dict]:
        """What a person who just came back missed: the spoken and translated text since the last thing their page saw."""
        j = self.journal.get(seat.room or "")
        if not j or not seat.rejoined:
            return []
        start = since if isinstance(since, int) and not isinstance(since, bool) and since >= 0 else j["n"]
        out = []
        for item in j["items"]:
            if item["n"] > start:
                who = "me" if seat.client_id and item["by"] == seat.client_id else "peer"
                out.append({**item["msg"], "n": item["n"], "who": who, "replayed": True})
        return out

    async def check_link(self, seat: Seat, now: float) -> None:
        """Watches a person's connection by whether their microphone audio keeps arriving (the server cannot know a
        connection is dead for about half a minute, but it notices missing audio within seconds).

        When the audio stops: the other person is told the connection is poor. If the person was in the middle of a
        sentence, or had said anything that was not yet sent for translation, it is NOT translated: the server may have
        lost the end of it, and a half translation spoken to the listener is worse than none. The other person is told
        it was cut off, and the speaker is told to say it again once their connection is back. One rule, no guessing
        whether it "looked finished": when in doubt, say it again. A sentence already sent for translation before the
        audio stopped is not touched: it finishes and is spoken to the listener."""
        if not seat.last_audio:
            return  # nothing has arrived yet: the call is just starting
        if seat.mic_off:
            seat.last_audio = now  # a switched-off microphone sends nothing: that is silence by choice, never "their connection is weak"
        state = "bad" if now - seat.last_audio > LINK_BAD_SECS else "good"
        other = self.partner(seat) if seat.room else None
        if state == "bad" and seat.link != "bad":
            seat.link = "bad"
            pending = " ".join(seat.spoken).strip()
            if pending:  # anything not yet sent for translation is thrown away: the person says it again
                seat.cut_text = pending
                if seat.on_gate:
                    seat.on_gate()  # forgets the half sentence and its timer
                seat.said.clear()
                set_stage(seat, "", now)
                self.release_floor(seat)
                logger.info("Connection lost in the middle of a sentence: the half sentence is not translated")
                if other is not None and other.notify:
                    await other.notify({"type": "peer_cut"})
            if other is not None and other.notify:
                await other.notify({"type": "peer_link", "state": "bad"})
        elif state == "good" and seat.link == "bad":
            seat.link = "good"
            if other is not None and other.notify:
                await other.notify({"type": "peer_link", "state": "good"})
        if state == "good" and seat.cut_text:
            text, seat.cut_text = seat.cut_text, ""
            if seat.notify:
                await seat.notify({"type": "dropped", "reason": "cut", "text": text})


EMPTY_ANSWER_WAIT = 2.0  # how long an empty answer waits for a repeated request to answer, before the person is told


class Narrator(FrameProcessor):
    """Tells the pages what was said (kind="original", after speech recognition) and what it was translated into
    (kind="translation", after the translation). The pages show only what arrives here."""

    def __init__(self, seat: Seat, hub: Hub, kind: str, show_text: bool = True, **kwargs):
        super().__init__(**kwargs)
        self.seat, self.hub, self.kind, self.show_text = seat, hub, kind, show_text
        self._parts = []
        self._last_caption = 0.0
        self._empty_check: asyncio.Task | None = None

    async def _fix_original(self, text: str) -> None:
        """Update KZ2: English said aloud but written in Telugu (Hindi...) letters: the line on the page is corrected to the English words. Display only."""
        try:
            fixed = await self.seat.fix_original(text)
        except Exception as e:  # noqa: BLE001  (an extra nicety: any failure leaves the line as heard)
            logger.debug(f"original check skipped: {type(e).__name__}")
            return
        if fixed and fixed != text:
            logger.info("MULTI-LANGUAGE: the words were English written in another script: the line is corrected")
            await self.hub.publish(self.seat, {"type": "original_fix", "old": text, "text": fixed, "lang": "en"})

    async def _nothing_translated(self, sent_at: float, source: str):
        """The sentence was sent for translation and the translator ended with no words. Tell the person (and clear "translating") unless
        a newer request is on its way or an answer arrived meanwhile."""
        try:
            await asyncio.sleep(EMPTY_ANSWER_WAIT)
            seat = self.seat
            if seat.last_translation or seat.last_sent_at != sent_at:
                return
            logger.warning("TRANSLATION: the translator finished with no words; the person is told to say it again")
            seat.marks["why"] = "the translator returned no words for this sentence"
            set_stage(seat, "", self.hub.clock())
            if seat.notify:
                await seat.notify({"type": "dropped", "reason": "no_translation", "text": source})
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(f"TRANSLATION: could not tell the page: {type(e).__name__}: {e}")

    async def _outside_pair(self, text: str, said: str | None) -> None:
        """Automatic direction: the words are in neither of the two chosen languages (or the recogniser could not tell). They are not translated.
        Only real speech earns a notice (a cough or a short noise is dropped quietly), and at most one notice every 20 seconds."""
        seat = self.seat
        letters = sum(1 for ch in text if ch.isalpha())
        found = script_language(text)
        logger.info(f"Ignored words in a language outside the pair ({seat.lang}, {seat.hears}): heard as {said or found or 'unknown'}")
        if letters < 6 or not seat.notify:
            return
        now = self.hub.clock()
        if now - seat.outside_at < 20:
            return
        seat.outside_at = now
        await seat.notify({"type": "dropped", "reason": "no_translation", "why": "other_language", "lang": (said or found or ""), "pair": [seat.lang, seat.hears], "text": text[:300]})

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if self.kind == "original":
            if (
                isinstance(frame, (TranscriptionFrame, InterimTranscriptionFrame))
                and self.seat.room is not None
                and not self.hub.may_speak(self.seat, self.hub.clock())
            ):
                logger.info("Ignored words heard while the other person has the floor")
                return
            if isinstance(frame, (TranscriptionFrame, InterimTranscriptionFrame)) and self.seat.room is not None and self.hub.partner(self.seat) is None:
                return  # alone in a room: nothing is shown, kept or translated until the other person is in
            if (
                isinstance(frame, TranscriptionFrame)
                and not self.seat.headphones  # one device hears itself too, and so does a room with both devices together  # with headphones nothing can be heard back
                and self.hub.clock() < self.seat.echo_until
                and echo_overlap(frame.text, self.seat.echo_text) >= ECHO_MATCH
            ):
                logger.info("Ignored words that repeat the translation that was just played here (echo)")
                if self.seat.notify and frame.text.strip():
                    # Never lose words silently: the person sees what was set aside, and can say it again if it mattered.
                    await self.seat.notify({"type": "dropped", "reason": "echo", "text": frame.text.strip()})
                return
            if isinstance(frame, TranscriptionFrame) and frame.text.strip() and invented_text(frame.text):
                logger.info("Ignored text that recognisers invent out of silence or noise")
                return
            if isinstance(frame, (TranscriptionFrame, InterimTranscriptionFrame)) and frame.text.strip():
                # Update JJ: words are only taken as the person's when the microphone sound backs them up (see evidence.py): a hum, a TV or a voice from
                # across the room can make a recogniser write a believable sentence that nobody said to this microphone.
                final = isinstance(frame, TranscriptionFrame)
                verdict = self.seat.evidence.judge(frame.text, stt_confidence(frame) if final else None, time.monotonic())
                if verdict == "far_voice" and (not final or self.seat.engine == "direct"):
                    verdict = None  # a half-heard piece is judged when it is final; the speech-to-speech model has no confidence to go by and its own rules for soft voices (only "no voice at all" is refused there)
                if verdict:
                    logger.info(f"NOT HEARD ({verdict}): no clear voice at the microphone for {frame.text.strip()[:60]!r}: not shown, not translated")
                    now = time.monotonic()
                    if final and verdict == "far_voice" and self.seat.notify and now - self.seat.evidence.last_note > 8:
                        self.seat.evidence.last_note = now
                        await self.seat.notify({"type": "unclear"})  # the person is asked to speak closer / again
                    return
                spec = getattr(self.seat, "spec", None)
                if spec is not None:  # update JL: a partial text is translated early (speculate.py); a final one cancels a guess that has not started
                    if final:
                        spec.final()
                    else:
                        spec.hear(frame.text, self.seat.turn_target or self.seat.hears or self.seat.lang)
            if isinstance(frame, TranscriptionFrame) and frame.text.strip() and STT_MIN_CONFIDENCE > 0:
                conf = stt_confidence(frame)
                short = len(frame.text.split()) <= 1  # a single word ("Yes", "Okay") often scores lower and is cheap to get wrong: a lower limit
                if conf is not None and conf < (min(STT_MIN_CONFIDENCE, 0.35) if short else STT_MIN_CONFIDENCE):
                    # A far or soft voice, a TV or a second speaker gives a half-right, half-invented sentence. Better to ask again than to translate a guess.
                    logger.info(f"UNCLEAR: the recogniser's confidence is {conf:.2f} (below {STT_MIN_CONFIDENCE:g}) for {frame.text.strip()[:60]!r}: not translated, the person is asked to repeat")
                    if self.seat.notify:
                        await self.seat.notify({"type": "unclear"})
                    return
            if isinstance(frame, TranscriptionFrame) and frame.text.strip():
                self.seat.unsure.extend(w for w in unsure_words(frame) if w not in self.seat.unsure)  # update JK: kept until the sentence is sent to the translator
            if isinstance(frame, TranscriptionFrame) and frame.text.strip() and terms_only(frame.text, getattr(self.seat, "terms", None)):
                logger.info(f"Ignored a result that is only a given name ({frame.text.strip()!r}): recognisers write a listed name out of noise")
                return
            if isinstance(frame, TranscriptionFrame) and frame.text.strip():
                text = frame.text.strip()
                spoken = self.seat.lang
                if self.seat.room is None and self.seat.auto:
                    pair = tuple(code for code in (self.seat.lang, self.seat.hears) if code)
                    said = language_code(getattr(frame, "language", None))
                    if self.seat.strict_pair and len(pair) == 2:
                        # One device, automatic direction: the letters (and, to break a tie, the recogniser) say which of the TWO languages this was.
                        forced, self.seat.force_lang = self.seat.force_lang, None
                        if forced in pair:
                            spoken = forced  # the person corrected the direction by hand: the next sentence goes as they said
                        else:
                            spoken = pair_language(said, text, pair, self.seat.heard)
                        if spoken is None:
                            await self._outside_pair(text, said)
                            return
                    else:
                        spoken = (
                            settle_language(said, text, pair) if len(pair) == 2 else None
                        ) or said or script_language(text) or self.seat.lang
                    self.seat.heard = spoken
                    if self.seat.notify and spoken in SUPPORTED:
                        await self.seat.notify({"type": "speaker", "lang": spoken})  # the card of the language that was heard lights up
                    if self.seat.hears is None and spoken != self.seat.lang and spoken in SUPPORTED:
                        self.seat.hears = spoken  # learned the other person's language
                        logger.info(f"Learned the other language: {spoken}")
                wrong_script = False
                if getattr(self.seat, "multi", False) and script_of(text) in (None, "latin"):
                    heard_multi = language_code(getattr(frame, "language", None))  # update HE: Latin letters can be English, Spanish, French...: the recogniser's own answer decides
                    if heard_multi in SUPPORTED:
                        spoken = heard_multi
                if getattr(self.seat, "multi", False):
                    _raw = language_code(getattr(frame, "language", None))
                    if _raw and script_of(text) in (None, "latin") and _raw not in SUPPORTED:
                        spoken = _raw  # Latin letters and a language we do not have (Swahili, Dutch...): the alert, not a guess
                multi_off = (  # update HE: "More languages" is on and even a very short word is written in a script that is not the main language's (Telugu letters on the English card)
                    getattr(self.seat, "multi", False)
                    and script_of(text) not in (None, "latin")
                    and spoken not in candidates(script_of(text))
                    and len([c for c in text if c.isalpha()]) >= 1
                )
                if not (self.seat.room is None and self.seat.auto) and (script_mismatch(text, spoken) or multi_off):
                    # The card says one language but the letters are clearly another (English words came out of a Hindi listener, say). The bubble
                    # is labelled with the language it is really written in; the direction of the translation is left as the person chose it.
                    real = script_language(text)
                    if multi_off and not script_mismatch(text, spoken):
                        logger.info(f"MULTI-LANGUAGE: the words are written like {real}, not {spoken}: the line is labelled {real}")  # expected in this mode: no warning, no count
                    else:
                        wrong_script = True
                        self.seat.mismatches += 1
                        logger.warning(f"LANGUAGE CHECK: the words heard look like {real}, not {spoken} (count {self.seat.mismatches})")
                    if real in SUPPORTED:
                        spoken = real
                if getattr(self.seat, "multi", False):
                    self.seat.heard = spoken  # update HF: what was really spoken (the gate above decides: translate / same language / not supported)
                if self.seat.strict_pair and self.seat.room is None:
                    self.seat.pieces.append((text, spoken))
                    del self.seat.pieces[:-12]
                _conf = stt_confidence(frame)
                logger.info(f"HEARD ({spoken}{'' if _conf is None else f', confidence {_conf:.2f}'}): {text if self.show_text else str(len(text.split())) + ' words'}")
                self.seat.spoken.append(text)
                self.seat.said.append(text)
                del self.seat.said[:-10]
                if self.seat.on_words:
                    self.seat.on_words()
                await self.hub.publish(self.seat, {"type": "original", "lang": spoken, "text": text, **({"script_mismatch": True} if wrong_script else {})})
                if getattr(self.seat, "fix_original", None) and getattr(self.seat, "multi", False) and script_of(text) not in (None, "latin") and len(text.split()) >= 2:
                    asyncio.create_task(self._fix_original(text))  # update KZ2: a background check; the sentence is already on its way
                if self.seat.room is None and self.seat.auto and self.seat.notify:
                    await self.seat.notify(self.hub.state(self.seat))
            elif isinstance(frame, InterimTranscriptionFrame) and frame.text.strip() and self.seat.notify:
                await self.seat.notify({"type": "interim", "text": frame.text.strip()})
                # The listener cannot hear the speaker (only the translation later), so they see the words as they come.
                other = self.hub.partner(self.seat) if self.seat.room is not None else None
                now = self.hub.clock()
                if other is not None and other.notify and now - self._last_caption >= 0.5:
                    self._last_caption = now
                    await other.notify({"type": "caption", "text": frame.text.strip()})
        else:
            if isinstance(frame, LLMTextFrame):
                self._parts.append(frame.text)
                self.seat.marks.setdefault("translated", time.monotonic())  # the first translated words came out
            elif isinstance(frame, LLMFullResponseEndFrame):
                text = "".join(self._parts).strip()
                self._parts = []
                label = self.seat.targets.pop(0) if self.seat.targets else None  # the language THIS answer was asked for, not the next sentence's
                if text:
                    other = self.hub.partner(self.seat) if self.seat.room is not None else None
                    if other is not None:
                        other.echo_text, other.echo_until = text, self.hub.clock() + ECHO_WINDOW
                    elif self.seat.room is None:
                        if self.hub.clock() < self.seat.echo_until and PARALLEL_LISTEN:  # update GL: translations queue up while the person keeps talking: all of them can come back as echo
                            text_all = (self.seat.echo_text + " " + text)[-2000:]
                        else:
                            text_all = text
                        self.seat.echo_text, self.seat.echo_until = text_all, self.hub.clock() + ECHO_WINDOW  # this speaker plays it
                    self.seat.said.clear()  # it was translated: nothing is waiting
                    self.seat.last_translation = text
                    self.seat.past.append((self.seat.last_source, text))
                    del self.seat.past[:-4]
                    logger.info(f"TRANSLATED: {text if self.show_text else str(len(text.split())) + ' words'}")
                    note = {"voice": self.seat.voice_stats} if self.seat.voice_stats else {}
                    if script_mismatch(text, label or self.seat.turn_target):
                        self.seat.mismatches += 1
                        note["script_mismatch"] = True
                        logger.warning(f"LANGUAGE CHECK: the translation does not look like {label or self.seat.turn_target} (count {self.seat.mismatches})")
                    self.seat.voice_stats = None
                    await self.hub.publish(
                        self.seat,
                        {"type": "translation", "lang": label or self.seat.turn_target or self.hub.target(self.seat), "text": text, **note},
                    )
                elif self.seat.last_source and not self.seat.last_translation:
                    # The translator finished and gave no words (an error, a refusal, or only tags). Until now the page said "translating"
                    # for up to 25 s and then showed nothing. A moment is given first: a request that failed and is repeated on the backup
                    # service ends empty once and then answers.
                    self._empty_check = asyncio.create_task(self._nothing_translated(self.seat.last_sent_at, self.seat.last_source))
            elif isinstance(frame, InterruptionFrame):
                self._parts = []
        await self.push_frame(frame, direction)


# Which clock the Dispatcher's silence wait is counted from. "vad" (default since update DL): from the voice detector's "stopped", the
# moment the wait times were designed and simulated from. "turn": from the end of Pipecat's turn timer, as before (about 0.5 to 0.9 s later,
# so every wait was that much longer). DISPATCH_FROM=turn in ~/translator.env goes back, without a new upload.
DISPATCH_FROM_VAD = os.getenv("DISPATCH_FROM", "vad").strip().lower() != "turn"

ECHOED = "translate into"  # the first line of every request: some models repeat it before the translation
WRAPPER_TAGS = ("speech", "translation", "translated", "output", "answer", "unsure", "context")  # tags a model sometimes writes into its answer
_TAG_RE = re.compile(r"</?\s*(?:" + "|".join(WRAPPER_TAGS) + r")\s*>", re.IGNORECASE)
_LABEL_RE = re.compile(r"^\s*(?:translation|translated text|output)\s*:\s*", re.IGNORECASE)
MAX_ECHO_BLOCK = 1200  # the longest piece of speech one request carries: a block longer than this is not waited for


def strip_tags(text: str) -> str:
    """Remove the wrapper tags (<speech>, </speech>, <translation> ...) from a finished piece of text."""
    return _TAG_RE.sub("", text)


class TagStripper:
    """Takes out the wrapper tags from words that arrive in small pieces. A tag can be split anywhere ("</", "speech", ">"), so the end
    of a piece that could still turn into a tag is held back until the next piece shows what it is; flush() gives back what is left."""

    _TAGS = tuple(f"<{x}>" for x in WRAPPER_TAGS) + tuple(f"</{x}>" for x in WRAPPER_TAGS)

    def __init__(self):
        self._held = ""

    def feed(self, text: str) -> str:
        text = strip_tags(self._held + text)
        self._held = ""
        cut = text.rfind("<")
        if cut >= 0 and any(t.startswith(text[cut:].lower()) for t in self._TAGS):
            self._held, text = text[cut:], text[:cut]
        return text

    def flush(self) -> str:
        out, self._held = self._held, ""
        return out if not _TAG_RE.fullmatch(out) else ""


def head_verdict(head: str, ended: bool) -> tuple[str, str]:
    """What to do with the first words of an answer: ("hold", "") to keep waiting, or ("go", text) with the text to release.
    Handles a repeated instruction line, a wrapper tag around the answer, a label such as "Translation:", and the case seen in
    Telugu where the model first writes the speech between <speech> tags in the target script (a copy of what was said) and only
    then the translation: that copy is dropped and the translation is kept."""
    low = head.lstrip().lower()
    if not ended:
        if len(low) < len(ECHOED) and ECHOED.startswith(low):
            return "hold", ""
        if low.startswith("<") and ">" not in low and len(low) < 16:
            return "hold", ""
        if re.match(r"^(translation|translated text|output)\s*$", low) or (len(low) < 16 and any(x.startswith(low) for x in ("translation", "translated text", "output"))):
            return "hold", ""
    if low.startswith(ECHOED):
        if "\n" not in head:
            return ("go", head) if ended else ("hold", "")  # no line break by the end: it is a real sentence
        return "go", head.split("\n", 1)[1].lstrip("\n")
    text = head.lstrip()
    label = _LABEL_RE.match(text)
    if label:
        text = text[label.end():]
        return ("go", text) if text.strip() else (("go", "") if ended else ("hold", ""))
    opening = re.match(r"<\s*(" + "|".join(WRAPPER_TAGS) + r")\s*>", text, re.IGNORECASE)
    if opening:
        body = text[opening.end():]
        closing = re.search(r"</\s*" + opening.group(1) + r"\s*>", body, re.IGNORECASE)
        if closing is None:
            return ("go", strip_tags(body)) if ended or len(body) > MAX_ECHO_BLOCK else ("hold", "")
        block, after = body[: closing.start()], body[closing.end():]
        if opening.group(1).lower() == "speech":
            if after.strip():
                return "go", strip_tags(after).lstrip()  # the copy of the speech is dropped, the translation after it is kept
            return ("go", strip_tags(block).strip()) if ended else ("hold", "")  # nothing follows: the block was the translation itself
        return "go", strip_tags(block + after).strip()
    return "go", head


def _plain(s: str) -> str:
    return " ".join(re.sub(r"[\W_]+", " ", s.lower()).split())


def _cut_prefix(text: str, prefix: str) -> str | None:
    """`text` without its first words when they are `prefix` (capitals, spaces and punctuation ignored), otherwise None."""
    want, i = _plain(prefix).replace(" ", ""), 0
    if not want:
        return None
    for pos, ch in enumerate(text):
        if not (ch.isalnum()):
            continue
        if i >= len(want) or ch.lower() != want[i]:
            return None if i < len(want) else text[pos:].lstrip(" .,;:!?\u0964\u2026-")
        i += 1
    return "" if i >= len(want) else None


def repeats_of_earlier(past, source: str) -> list[str]:
    """The earlier translations a model may wrongly repeat in front of the new one: those whose own sentence is NOT part of the sentence
    being translated now (when it is, the repeat is real: the person said it again)."""
    here = _plain(source)
    def long_enough(t):  # 6 letters, or 3 in a script written without spaces (Chinese, Japanese, Thai), where 3 characters are already a few words
        p = _plain(t)
        return len(p) >= (3 if any("\u0e00" <= ch <= "\u0e7f" or "\u3040" <= ch <= "\u30ff" or "\u4e00" <= ch <= "\u9fff" for ch in p) else 6)
    return [t for s, t in reversed(past or []) if long_enough(t) and (not _plain(s) or _plain(s) not in here)]


def history_verdict(head: str, ended: bool, earlier: list[str]) -> tuple[str, str]:
    """A translation model that was shown the sentences said before sometimes translates them again in front of the new one
    ("Hello, my name is Priya. You are doing great. Take it again here."). The new words start after the earlier translations:
    ("hold", "") while the first words could still be the start of one of them, else ("go", text) without the repeated part.
    An answer that is nothing but a repeat is left as it is."""
    text, cut = head, False
    while earlier:
        found = False
        for e in earlier:
            rest = _cut_prefix(text, e)
            if rest is None:
                continue
            if rest:
                text, cut, found = rest, True, True
                break
            return ("go", head) if ended else ("hold", "")  # nothing but a repeat so far: wait for the rest, and at the end leave the answer as it is
        if not found:
            break
    if not ended and text.strip() and len(text) < 400:
        plain = _plain(text).replace(" ", "")
        if plain and any(_plain(e).replace(" ", "").startswith(plain) for e in earlier):
            return "hold", ""
    return "go", text


_SENT_END = re.compile(r"[.!?\u0964\u061f\u2026]+[\"')\]]*\s|[\u3002\uff01\uff1f]")


# Update KH: the translation model sometimes starts writing its own thoughts after the translation ("<extra>The user wants me to translate the speech ..."), 157 words
# in a real call, which the voice then read out for a minute while the next sentences waited. Everything from such a tag on is cut, and nothing more is let through.
_CHATTER = re.compile(r"<\s*(?:extra|think|thinking|reasoning|analysis|context|unsure|note|notes|assistant|user|system)\b", re.I)


def _sent_bits(text: str) -> set:
    """Comparable pieces of a sentence: its words (split on spaces and stripped of punctuation, so Telugu and Hindi words stay whole), or pairs of characters in a script written without spaces."""
    words = [w for w in (re.sub(r"^[\W_]+|[\W_]+$", "", w.lower()) for w in text.split()) if w]
    if len(words) >= 3 or len(text.strip()) < 8:
        return set(words)
    flat = re.sub(r"[\W_]+", "", text.lower())
    return {flat[i:i + 2] for i in range(len(flat) - 1)}


def _size(text: str) -> float:
    """How long a sentence is, in words (split on spaces: the plain form breaks Telugu and Hindi words at their vowel signs), or in characters / 2.5 when it has no spaces."""
    words = text.split()
    return float(len(words)) if len(words) >= 3 or len(text.strip()) < 8 else len(text.replace(" ", "")) / 2.5


def is_reworded_repeat(sentence: str, earlier: list[str]) -> bool:
    """Update KH: the sentence says (nearly) what an earlier translation said, in other words ("In my opinion, my daughter did very well." then
    "I feel like my daughter did very well."). Six tenths of the smaller sentence found in the other; too short ones never count."""
    a = _sent_bits(sentence)
    for e in earlier:
        b = _sent_bits(e)
        small = min(len(a), len(b))
        if small >= (6 if any(len(t) == 2 and not t.isascii() for t in a) else 4) and len(a & b) / small >= 0.6:
            return True
    return False


class CleanTranslation(FrameProcessor):
    """The translation model is told "Translate into <language> (<script>):" on the first line and the speech between <speech> tags. Some
    models repeat that line, or write the tags, or copy the speech before the translation (all seen with Telugu: the page showed it and the
    voice read it out). The first words that come out of the model are held until it is clear what they are, then released; instruction
    lines, tags and a copy of the speech are dropped, and tags that appear later in the answer are taken out as it streams."""

    def __init__(self, seat=None, **kwargs):
        super().__init__(**kwargs)
        self.seat = seat
        self._earlier: list[str] = []
        self._head = ""
        self._first = None
        self._decided = False
        self._tags = TagStripper()
        self._buf, self._held, self._gating = "", [], False
        self._earlier_all: list[str] = []
        self._pend, self._dead = "", False

    def _reset(self):
        self._pend, self._dead = "", False
        self._head, self._first, self._decided = "", None, False
        self._buf, self._held, self._gating = "", [], False
        self._tags = TagStripper()
        self._earlier = repeats_of_earlier(getattr(self.seat, "past", None), getattr(self.seat, "last_source", "")) if self.seat is not None else []
        self._earlier_all = self._earlier[:4]

    def _screen(self, text: str, end: bool = False) -> str:
        """Cuts the model's own chatter (a <extra> or <think> tag and everything after it) out of the stream; a tag split between two chunks is waited for."""
        if self._dead:
            return ""
        s = self._pend + text
        self._pend = ""
        m = _CHATTER.search(s)
        if m:
            self._dead = True
            logger.info("CLEAN: the model started writing its own thoughts after the translation; everything from there on was cut")
            return s[:m.start()].rstrip()
        i = s.rfind("<")
        if not end and i != -1 and len(s) - i < 14:
            self._pend = s[i:]
            return s[:i]
        return s

    def _gate(self, text: str, end: bool = False) -> str:
        """Update KH (found in a real call: "I feel like my daughter did very well. This is my daughter, well, not my daughter ... " in front of the new sentence).
        A model that saw earlier sentences as context sometimes translates them again, reworded, in front of the new one, and the exact-match check cannot see that.
        While the answer still starts like an earlier translation, its sentences are held; the first sentence that does not is the new one and the held ones are dropped
        (only when the answer is clearly longer than what was said). An answer that is nothing but such sentences is left as it is. Costs nothing when the first
        sentence is new: it is released at once."""
        if not self._gating:
            return text
        self._buf += text
        src = getattr(self.seat, "last_source", "") or ""
        while True:
            m = _SENT_END.search(self._buf)
            if not m:
                break
            sent, self._buf = self._buf[:m.end()], self._buf[m.end():]
            if is_reworded_repeat(sent, self._earlier_all):
                self._held.append(sent)
                continue
            held, self._held, self._gating = self._held, [], False
            out = sent + self._buf
            self._buf = ""
            if held and _size(" ".join(held + [sent])) > 1.2 * _size(src) + 2:
                logger.info(f"CLEAN: the model put {len(held)} reworded earlier sentence(s) in front of the new one; they were dropped")
                return out
            return "".join(held) + out
        if end or len(self._buf) > 400 or (not self._held and len(self._buf) > 200):
            held, rest, self._held, self._buf, self._gating = self._held, self._buf, [], "", False
            if held and rest.strip() and not is_reworded_repeat(rest, self._earlier_all) and _size(" ".join(held + [rest])) > 1.2 * _size(src) + 2:
                logger.info(f"CLEAN: the model put {len(held)} reworded earlier sentence(s) in front of the new one; they were dropped")
                return rest
            return "".join(held) + rest
        return ""

    async def _release(self, text: str, direction):
        text = self._screen(self._tags.feed(text))
        if self._earlier_all:
            self._gating = True
            text = self._gate(text)
        if text and self._first is not None:
            self._first.text = text
            frame, self._first = self._first, None
            await self.push_frame(frame, direction)


    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMFullResponseStartFrame):
            self._reset()
        elif isinstance(frame, LLMTextFrame):
            if self._decided:
                frame.text = self._gate(self._screen(self._tags.feed(frame.text)))
                if frame.text:
                    await self.push_frame(frame, direction)
                return
            if self._first is None:
                self._first = frame
            self._head += frame.text
            verdict, text = head_verdict(self._head, False)
            if verdict == "hold":
                return
            if self._earlier:
                verdict, text2 = history_verdict(text, False, self._earlier)
                if verdict == "hold":
                    return
                if text2 != text:
                    logger.info("CLEAN: the model translated earlier sentences again in front of the new one; the repeat was dropped")
                    self._head, text = text2, text2
            self._decided = True
            if text != self._head:
                logger.info("CLEAN: the model wrote something around the translation (an instruction line, a tag, a label or a copy of the speech); it was dropped")
            await self._release(text, direction)
            return
        elif isinstance(frame, LLMFullResponseEndFrame):
            if not self._decided:
                self._decided = True
                if self._head:
                    verdict, text = head_verdict(self._head, True)
                    if self._earlier:
                        _, text2 = history_verdict(text, True, self._earlier)
                        if text2 != text:
                            logger.info("CLEAN: the model translated earlier sentences again in front of the new one; the repeat was dropped")
                        text = text2
                    await self._release(text, direction)  # a short answer that was held (no line break came: it is a real sentence)
            tail = self._screen(self._tags.flush(), end=True)
            if self._gating:
                tail = self._gate(tail, end=True)
            if tail:
                await self.push_frame(LLMTextFrame(tail), direction)
            self._reset()
        await self.push_frame(frame, direction)


class DropAudio(FrameProcessor):
    """Stops microphone audio after the turn detector, which is the last part that needs it. Without this, every
    20 ms of audio travels through all the later steps for nothing. On a very small free server that
    pass-through alone is a third of the work, and the app falls behind real time."""

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if not isinstance(frame, InputAudioRawFrame):
            await self.push_frame(frame, direction)


class Dispatcher(FrameProcessor):
    """Decides when a sentence is sent to translation, from the recognised text itself.

    Why: Pipecat's own turn aggregator wipes the recognised words if its voice detector reports "speaking" after the
    words have already arrived, and on a slow server it does exactly that, so a heard sentence was never translated.
    Here the words are kept by `Narrator` in `seat.spoken`, and this processor sends them on when either of these
    happens: the voice detector says the person stopped (plus a moment for late words), or no new words arrived for
    `fallback` seconds (in case the detector is late or never says so).

    People pause in the middle of a sentence, and translating half a sentence breaks the meaning. So the wait depends
    on the text: if it ends like a finished sentence (. ? ! or the Hindi stop) the translation starts quickly; if it
    ends in the middle (no punctuation) it waits `patience` seconds longer for the rest. If the person starts
    talking again, the pending translation is held back and the new words are joined to the old ones.
    Hindi and Telugu get a slightly longer wait after a pause (`extra`): their speech recognition reports a sentence
    in pieces, and people resume a moment after a pause, which cancelled a translation that had already started.
    The aggregator's own request is dropped, so a sentence is never translated twice."""

    ENDINGS = (".", "?", "!", "\u0964", "\u2026", "\"", ")", "\u3002", "\uff01", "\uff1f", "\uff0e", "\u061f", "\u06d4", "\u037e")  # update IY: also Chinese/Japanese, Urdu and Greek endings
    # Words a sentence cannot end on: a pause after one of these is a pause in the middle of a sentence, even if the
    # recogniser put a full stop there.
    CONNECTORS = frozenset(
        "and but or so because when while if that which who then with to of in on for at the a an my our i also like "
        "\u0914\u0930 \u0932\u0947\u0915\u093f\u0928 \u092a\u0930 \u0915\u094d\u092f\u094b\u0902\u0915\u093f \u091c\u092c \u0924\u094b \u0915\u093f \u092e\u0947\u0902 \u0915\u094b \u0938\u0947 \u0915\u093e \u0915\u0940 \u0915\u0947 \u092d\u0940 \u092f\u093e "
        "\u0c2e\u0c30\u0c3f\u0c2f\u0c41 \u0c15\u0c3e\u0c28\u0c3f \u0c0e\u0c02\u0c26\u0c41\u0c15\u0c02\u0c1f\u0c47".split()
    )
    # Words that leave a thought open only when nothing closes it ("My name is" is open, "Yes I can." is not).
    DANGLING = frozenset(
        "is are was were am be been have has had will would can could should shall may might must do does did not very "
        "from by about as than these those um uh umm er hmm well actually basically "
        "\u0928\u0947 \u0924\u0915 \u0932\u093f\u090f \u0938\u093e\u0925 \u0905\u0917\u0930 \u092f\u093e\u0928\u0940 \u092e\u0924\u0932\u092c".split()
    )
    MAX_INCOMPLETE_WAIT = 6.0  # never wait longer than this for a sentence to go on
    MAX_LEARNED = 3.0
    # Even a sentence that ends in a full stop may be only the first part of a longer thought: the recogniser puts a
    # full stop at every pause. So a finished-looking sentence also waits a little (scaled by the person's setting)
    # before it is sent, otherwise a speaker who pauses 1.5 s between two halves gets two translations.
    FINISHED_WAIT = float(os.getenv("FINISHED_WAIT", "0.1"))
    ONE_PAUSE_FINISHED_WAIT = float(os.getenv("ONE_PAUSE_FINISHED_WAIT", "0.0"))

    def __init__(
        self,
        seat: Seat,
        after_stop: float = 0.25,
        fallback: float = 1.1,
        patience: float = 1.2,
        extra: float = 0.0,
        max_hold: float = 8.0,
        hub: Hub | None = None,
        settle: float | None = None,
        one_pause: bool = False,
        **kwargs,
    ):
        super().__init__(**kwargs)
        if settle is not None:
            self.FINISHED_WAIT = settle  # how long a finished-looking sentence waits (tests use 0)
        self.seat, self.after_stop, self.fallback, self.patience = seat, after_stop, fallback, patience
        self.one_pause = one_pause  # update FY: the person's pause setting is the whole wait for a finished-looking sentence (the live app); tests of the older design leave it off
        self.hub = hub  # in a room: where the floor (who may speak) is kept
        self.extra = extra  # added to the wait after a pause when the speaker is not speaking English
        self.max_hold = max_hold  # longest to wait for words while the voice detector still says "speaking"
        self._timer = None
        self._voiced = False  # the person has spoken since the last sentence was sent
        self._stopped_loop: float | None = None  # when the turn ended (Pipecat's turn timer, after the voice detector's stop); None while talking
        self._vad_stop_loop: float | None = None  # when the voice detector said "stopped" (loop time): the clock the waits below are counted from
        self.ending = False  # a turn is being ended right now (see wait_until_turn_ended)
        self._pending_words = False  # the voice detector heard the voice (start or stop) and no recognised words have arrived since
        self.scale = 1.0  # the person's own setting: how long to wait after a pause (short 0.7, normal 1, long 1.8)
        self.learned = 0.0  # extra wait learned in this call from a speaker who kept carrying on after a pause
        self._flushed_at = -100.0
        self._flushed_unfinished = False
        self._flushed_open = False  # a sentence was just sent and the speaker has not started again yet
        self.cuts = {"likely": 0, "maybe": 0}  # for the dashboard: sentences that probably were cut in two (see _note_cut)
        self._speaking = False  # the voice detector says the person is talking right now
        self._sent_unfinished = False  # the last thing sent looked unfinished (the next piece is probably its continuation)
        self._last_words = 0.0
        self._pieces = 0  # recognised pieces seen in this call, and how many of them ended with sentence punctuation
        self._punctuated = 0
        self._punct_by_script: dict[str, int] = {}  # update IW/IY: full stops seen, counted per kind of writing, see _script_key
        self._words_total = 0  # update JC: every piece of recognised words that ever arrived (for the speech ledger below)
        self._ledger = [0, 0]  # voice stretches the detector heard (0.6 s or more), and how many of them got no words back
        self._seg_started = None
        seat.on_words = self._on_words
        seat.on_gate = self._drop_pending

    LEDGER_WAIT = 3.5  # seconds after the voice stops in which words must come back
    LEDGER_MIN = 0.6  # shorter stretches (a click, a cough) are not counted

    def _ledger_check(self, began_words: int, secs: float):
        """Update JC, evidence for the log: the voice detector heard a stretch of speech, did any words come back for it? If not, one line says so, so a report
        of "it did not catch something" can be matched with a real moment in the log instead of a guess."""
        async def later():
            try:
                await asyncio.sleep(self.LEDGER_WAIT)
                self._ledger[0] += 1
                if self._words_total == began_words:
                    self._ledger[1] += 1
                    logger.warning(f"SPEECH LEDGER: the voice detector heard {secs:.1f} s of speech and NO words came back within {self.LEDGER_WAIT:g} s ({self._ledger[1]} of {self._ledger[0]} voice stretches so far); "
                                   f"possible reasons: too soft or too far, a language the recogniser does not take, or noise")
            except asyncio.CancelledError:
                return
            except Exception:  # noqa: BLE001  (a diagnostic must never hurt a call)
                return
        try:
            asyncio.get_running_loop().create_task(later())
        except RuntimeError:
            pass

    def _floor(self):
        return self.hub.floor(self.seat) if self.hub is not None else None

    def _now(self) -> float:
        return self.hub.clock() if self.hub is not None else time.monotonic()

    def _drop_pending(self):
        """The other person took the floor first: what this seat heard so far was not meant to be translated."""
        if self._timer:
            self._timer.cancel()
        self.seat.spoken.clear()

    def _on_words(self):
        if self.seat.spoken:
            self._pieces += 1
            if self.seat.spoken[-1].strip().endswith(self.ENDINGS):
                self._punctuated += 1
                key = self._script_key(self.seat.spoken[-1])
                self._punct_by_script[key] = self._punct_by_script.get(key, 0) + 1
        set_stage(self.seat, "translating", self._now())
        self.seat.marks["words"] = time.monotonic()
        self._last_words = asyncio.get_running_loop().time()
        self._words_total += 1
        self._pending_words = False
        floor = self._floor()
        if floor is not None:
            floor.claim(self.seat, self._now(), FLOOR_AFTER_STOP)  # words are still arriving: keep the floor
        if self.seat.manual:
            # "I tap when I am done": words arriving, however long the gaps between them, never start a translation. Only the person's
            # Stop tap does (`end_turn`), or, as a safety net for a forgotten tap, the long wait armed when the voice stops. Before this
            # check every recognised piece restarted a short timer, and a long sentence was sent in the middle of the person speaking:
            # the translation then played, the microphone was closed for it, and the rest of the sentence was lost.
            return
        if not self._speaking and self._finished():
            # The voice detector already heard the end and the recogniser's words end a sentence (Hindi and Telugu
            # words often arrive after the stop): no reason to wait the long "more words may come" time.
            self._arm(self.finished_wait(), credit=True)
        else:
            self._arm(self.fallback * self.scale)  # (scaled by the speed setting) restart the "no more words" wait for every new piece

    SLOW_FROM_SCALE = 5.0  # the slow settings: a turn timer of 1 s or more (scale 5 and 10; update FW moved the scale, the list is now 0.1, 0.2, 0.5, 1 and 2 s)
    SLOW_MIN_FINISHED = 1.7  # in "Slow" a finished-looking sentence waits at least this long after the voice stopped, in every language

    def finished_wait(self) -> float:
        """How long to wait after the voice stopped and the words look like a finished sentence."""
        if self.one_pause:
            # Update FY: the person's one pause setting (the turn timer) already is the wait after they stop. A sentence that looks finished adds
            # (almost) nothing on top of it: no "after stop" step, no extra for Hindi or Telugu, and nothing "learned" from earlier cut sentences
            # (that learned part made "Hi." wait 0.5 s in a real call). The longer wait is kept only for a sentence that is NOT finished.
            wait = self.ONE_PAUSE_FINISHED_WAIT * self.scale
        else:
            wait = (
                self.after_stop * self.scale
                + self.FINISHED_WAIT * self.scale
                + self.learned * 0.5
                + (self.extra * self.scale if self.seat.speaking != "en" else 0.0)  # the speed setting shortens or lengthens this too
            )
        if self.scale >= self.SLOW_FROM_SCALE and not self.one_pause:  # update JK: with the one pause setting the wait IS the setting: "Slow 1 s" waited 1.7 s before
            # Found by simulation (update DA): English in "Slow" waited only 1.28 s while Hindi and Telugu waited 2.09 s, so a slow English
            # speaker who paused 1.7 s in the middle of a sentence was cut in two. "Slow" now means the same patience in every language.
            wait = max(wait, self.SLOW_MIN_FINISHED)
        return wait

    @staticmethod
    def _script_key(text: str) -> str:
        """The kind of writing: "LATIN", "TELUGU", "DEVANAGARI", "CJK", "CYRILLIC", ... Update IW/IY: a log showed every Telugu sentence waiting an extra 1.2 to 1.4 s,
        because English sentences earlier in the call had ended with full stops and so the recogniser was believed to punctuate Telugu too (Whisper does not).
        Full stops are now learned per kind of writing, so this holds for every language (Hindi, Tamil, Bengali, Japanese, Russian, ...)."""
        import unicodedata

        for c in text:
            if c.isalpha():
                try:
                    name = unicodedata.name(c).split()[0]
                except ValueError:
                    return "LATIN"
                return "CJK" if name in ("CJK", "HIRAGANA", "KATAKANA") else name
        return "LATIN"

    def _recogniser_punctuates(self, text: str = "") -> bool:
        """Does the recogniser put full stops at all for this speaker? Some (Hindi and Telugu especially) often write a
        whole sentence with none. If nothing it has returned in this call ever ended with one, a missing full stop
        says nothing about whether the sentence is finished. Judged per kind of writing: full stops in English say nothing about Telugu."""
        if text and self._script_key(text) != "LATIN":
            return self._punct_by_script.get(self._script_key(text), 0) > 0
        return self._pieces == 0 or self._punctuated > 0 or (self.seat.speaking == "en" and self._pieces < 2)

    def _units(self, text: str) -> int:
        """Words; for Chinese and Japanese, which are written without spaces, about two letters count as a word."""
        if self._script_key(text) == "CJK":
            return sum(1 for c in text if c.isalpha()) // 2
        return len(text.split())

    def _finished_text(self, text: str) -> bool:
        text = text.strip()
        if not text:
            return False
        if text.endswith(self.ENDINGS):
            return True
        # No punctuation from this recogniser, so judge by the words: a few words that do not end on a word a
        # sentence cannot end on count as finished (the person stopped, and the silence was already waited for).
        return (not self._recogniser_punctuates(text)) and self._units(text) >= 3 and not self._ends_on_connector_text(text)

    def _ends_on_connector_text(self, text: str) -> bool:
        text = text.strip().lower()
        words = text.rstrip(".,;:!?\u0964\u2026").split()
        if not words:
            return False
        return words[-1] in self.CONNECTORS or (words[-1] in self.DANGLING and not text.endswith(self.ENDINGS))

    # Phrases that ask for something but do not say what ("Can you tell me?" ... "When does the meeting start?").
    OPEN_ENDINGS = ("tell me", "let me know", "do you know", "i want to know", "i would like to know", "बता सकते हैं", "बता सकती हैं")
    OPEN_EXTRA_SECS = float(os.getenv("OPEN_EXTRA_SECS", "0.8"))

    def _ends_open_text(self, text: str) -> bool:
        """True when the words end on a word or phrase a sentence cannot end on: the speaker is almost surely still thinking."""
        t = text.strip().lower().rstrip(".,;:!?\u0964\u2026 ")
        return self._ends_on_connector_text(text) or t.endswith(self.OPEN_ENDINGS)

    def _finished(self) -> bool:
        return self._finished_text(" ".join(self.seat.spoken))

    def _ends_on_connector(self) -> bool:
        return self._ends_on_connector_text(" ".join(self.seat.spoken))

    def mid_sentence_wait(self) -> float:
        """How long to keep waiting when the words stop in the middle of a sentence: the base wait, scaled by what the
        person chose, plus what this call has taught us about how long this speaker pauses."""
        wait = self.patience * self.scale + self.learned + (0.6 * self.scale if self._ends_on_connector() else 0.0)
        return min(wait, self.MAX_INCOMPLETE_WAIT)

    async def _note_cut(self, kind: str, since: float):
        """For the Developer dashboard, which until update DL measured only speed and so looked best exactly when a sentence had been cut.
        The speaker started again right after a translation went out. "likely": the sentence sent did not look finished (no full stop, or
        ended on a word a sentence cannot end on), so the rest of it probably followed. "maybe": it looked finished and the next one came
        within 2 s, which is often just the next sentence. Counted from what the server saw, not from anyone listening."""
        if self.seat.manual:
            return  # "I tap when done": starting again after a tap is a new sentence, never a cut one
        self.cuts[kind] += 1
        if self.hub is not None:
            try:
                await self.hub.publish(self.seat, {"type": "cut", "kind": kind, "after": round(since, 1), **self.cuts})
            except Exception as e:  # a counter must never disturb a conversation
                logger.warning(f"CUTS: could not report: {type(e).__name__}: {e}")

    def _arm(self, delay: float, credit: bool = False):
        """`credit`: the wait is the silence after the voice stopped, and the recogniser needs time to return the words (Sarvam about
        0.8 s). That time has already been silence, so it counts: waiting the full wait again from the moment the words arrive would
        make the person wait for the recogniser and then again for the pause. The silence is counted from the voice detector's "stopped"
        (the same moment the wait times were designed and simulated from), not from the end of Pipecat's turn timer, which comes
        0.5 s or more later and, counted from there, stacked a second wait on the first (update DL)."""
        if self._timer:
            self._timer.cancel()
        self._timer = asyncio.get_running_loop().create_task(self._flush_after(delay, credit))

    def _keep_floor(self, secs: float):
        """Two devices: while this sentence is deliberately being held back, the other person must not be able to take
        the floor, or the held sentence would be thrown away as stale."""
        floor = self._floor()
        if floor is not None:
            floor.claim(self.seat, self._now(), secs)

    async def _flush_after(self, delay: float, credit: bool = False):
        try:
            since = (self._vad_stop_loop if DISPATCH_FROM_VAD else None) or self._stopped_loop
            if credit and not self._speaking and since is not None:
                delay = max(0.0, delay - (asyncio.get_running_loop().time() - since))
            self._keep_floor(delay + 1.0)
            await asyncio.sleep(delay)
            if self.seat.manual:
                # the person decides when they are done (a tap); this is only the safety net
                self.seat.marks["why"] = f"one device: no Stop tap came for {delay:.0f} s after the voice stopped, so the safety wait sent what was said"
            elif not self.one_pause and (not self._finished() or self._ends_on_connector()):  # update JK: with the one pause setting nothing is added to the pause the person chose (a sentence that stops mid-way is no longer held longer)
                wait = self.mid_sentence_wait()
                why = "ends on a word a sentence cannot end on" if self._ends_on_connector() else "no full stop at the end"
                self.seat.marks["why"] = f"waited {wait:.1f} s more: {why}"
                logger.info(f"DISPATCHER: {self.seat.marks['why']}")
                self._keep_floor(wait + 1.0)
                await asyncio.sleep(wait)  # a sentence that stops mid-way: give the speaker time to go on
            elif self.one_pause and self._ends_open_text(" ".join(self.seat.spoken)):
                # Only a sentence that plainly stops mid-thought waits a little more; every other sentence keeps exactly the chosen pause.
                self.seat.marks["why"] = f"waited {self.OPEN_EXTRA_SECS:.1f} s more: the words end on something a sentence cannot end on"
                logger.info(f"DISPATCHER: {self.seat.marks['why']}")
                self._keep_floor(self.OPEN_EXTRA_SECS + 1.0)
                await asyncio.sleep(self.OPEN_EXTRA_SECS)
            loop = asyncio.get_running_loop()
            # Recognition for Hindi and Telugu can be seconds behind the voice. While the voice detector still says
            # the person is talking, silence from the recogniser is not the end of the sentence: keep waiting for
            # the stop (which arms its own timer), but not forever in case the stop never arrives.
            while self._speaking and loop.time() - self._last_words < self.max_hold:
                await asyncio.sleep(0.1)
            if HOLD_FOR_PLAYBACK and self.seat.room is None and not self.seat.manual:
                await self._wait_for_playback()
        except asyncio.CancelledError:
            return
        try:
            await self.flush()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error(f"DISPATCHER: sending a sentence failed: {type(e).__name__}: {e}")
            await self._sentence_lost("")

    async def _wait_for_playback(self, limit: float = 30.0):
        """Update IH, one device: what the person says while a translation is still being written or played is heard, recognised and shown at once, but its
        own translation starts only when the one before has finished playing. Sent earlier, it ran at the same time as the playing one and could cut it off
        (a change of voice or language on the speech service, the voice made twice at once). Nothing is thrown away; it is only put in line."""
        loop = asyncio.get_running_loop()
        began = loop.time()
        seat = self.seat
        while loop.time() - began < limit and (seat.llm_busy or seat.voice_open or self._now() < seat.playing_until - (min(max(seat.own_lead, 0.25), 1.0) if EARLY_RELEASE else 0.0)):
            await asyncio.sleep(0.1)
        if loop.time() - began > 0.2:
            seat.marks["queued"] = round(loop.time() - began, 2)  # update IX: kept apart from this sentence's own delay (see Handoff._breakdown)
            logger.info(f"DISPATCHER: this sentence waited {loop.time() - began:.1f} s for the translation before it to finish playing (it is never cut off)")

    async def wait_until_turn_ended(self, limit: float = 4.0):
        """Used before a language change on one device: if the person's turn is being ended right now (their last words are still
        being waited for), the change must come AFTER it, or those words would be translated the new way round."""
        loop = asyncio.get_running_loop()
        began = loop.time()
        while self.ending and loop.time() - began < limit:
            await asyncio.sleep(0.02)
        if loop.time() - began > 0.1:
            logger.info(f"The language change waited {loop.time() - began:.1f} s for the end of the turn")

    async def end_turn(self):
        """The person tapped Stop (or Done): send what they said now, without waiting for any pause. The recogniser can be a
        moment behind the voice, so if they did speak but the words have not all arrived yet, wait a little for them."""
        self.ending = True
        try:
            await self._end_turn()
        finally:
            self.ending = False

    async def _end_turn(self):
        if self._timer:
            self._timer.cancel()
        self.seat.marks["tap"] = time.monotonic()  # one device, manual: the delay the person feels starts at the tap, not when the voice stopped
        vad = self.seat.marks.get("vad")
        if vad is not None and time.monotonic() - vad < 60:
            # The Developer report counts the delay from when the voice stopped. On one device the person taps Stop later: say so.
            self.seat.marks["why"] = f"one device: Stop was tapped {time.monotonic() - vad:.1f} s after the voice stopped (the page then waits {END_TURN_PAGE_SECS:.2f} s for the last words, and the server waits for any words still being recognised)"
        loop = asyncio.get_running_loop()
        began = loop.time()
        while True:
            now = loop.time()
            spoken = bool(self.seat.spoken)
            # Words are still on their way when the person's voice was heard and no words have come since (the recogniser is a moment
            # behind the voice; Sarvam answers about 0.8 s after the voice stops), or when words just arrived and may be followed by more.
            expecting = (self._voiced and not spoken) or self._pending_words
            settling = spoken and now - self._last_words < END_TURN_SETTLE_SECS
            if not (expecting or settling) or now - began >= (END_TURN_MORE_SECS if spoken else END_TURN_WAIT_SECS):
                break
            await asyncio.sleep(0.05)
        if self.seat.spoken:
            await self.flush()
        self._voiced = False
        self._pending_words = False

    async def _cut(self, text: str):
        """The end of what this person was saying never arrived (their microphone audio stopped): do not translate half of it."""
        seat = self.seat
        logger.info("Audio stopped in the middle of a sentence: the half sentence is not translated")
        seat.cut_text = text
        seat.spoken.clear()
        seat.said.clear()
        set_stage(seat, "", self._now())
        if self.hub is not None:
            self.hub.release_floor(seat)
            other = self.hub.partner(seat) if seat.room else None
            if other is not None and other.notify:
                await other.notify({"type": "peer_cut"})

    async def flush(self):
        text = " ".join(self.seat.spoken).strip()
        last = self.seat.last_audio
        if text and last and time.monotonic() - last > CUT_GAP_SECS:
            # Microphone audio normally arrives every 20 ms, silence included. A gap means the connection is failing.
            await self._cut(text)
            return
        self._flushed_unfinished = not self._finished() or self._ends_on_connector()
        self._flushed_at = asyncio.get_running_loop().time()
        if text:
            # One line that says why the sentence was sent NOW: how many recognised pieces, how long since the last words came, how long since the
            # voice stopped, and the waits in force. When a sentence is cut in two, these lines show which wait ran out.
            _loop_now = self._flushed_at
            self.seat.src_words = len(text.split())  # update KT: a long sentence is spoken a little faster from its first word (see catch_up_pace in bot.py)
            _quiet = (_loop_now - self._vad_stop_loop) if self._vad_stop_loop else -1.0
            logger.info(
                f"DISPATCHER: sent {len(self.seat.spoken)} piece(s), {len(text.split())} words; last words {_loop_now - self._last_words:.1f}s ago, "
                f"voice stopped {_quiet:.1f}s ago, speaking={self._speaking}, scale={self.scale:g}, finished_wait={self.finished_wait():.2f}, "
                f"fallback={self.fallback:.2f}, learned={self.learned:.1f}, lang={self.seat.lang}"
            )
        self._flushed_open = bool(text)
        if text and self.hub is not None and self.seat.room is not None and not self._speaking:
            # The turn is decided: this sentence goes to be translated and nothing more is taken from the speaker until
            # its translation has finished playing (they are told "not heard, say it again" if they speak meanwhile).
            # Not when the voice detector says they are still talking (a forced send after a long silence from the recogniser): what they
            # say next must not be thrown away, it is simply the next sentence.
            self.seat.sealed, self.seat.sealed_at = True, self._now()
        self.seat.spoken.clear()
        if text:
            self.seat.marks["sent"] = time.monotonic()
        try:
            await self.flush_with(text)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            # The sentence could not be handed on (an error further down the line). Without this the timer task died silently: the
            # page said "translating", the floor and the seal stayed held, and nobody was told. Now it is logged, released and reported.
            logger.error(f"DISPATCHER: could not send a sentence for translation: {type(e).__name__}: {e}")
            await self._sentence_lost(text)

    async def _sentence_lost(self, text: str):
        seat = self.seat
        seat.sealed = False
        set_stage(seat, "", self._now())
        if self.hub is not None:
            self.hub.release_floor(seat)
        if seat.notify:
            with contextlib.suppress(Exception):
                await seat.notify({"type": "dropped", "reason": "no_translation", "text": text})

    RESEND_MAX_CHARS = 1500

    async def resend(self, text: str) -> bool:
        """After a dropped connection: the words the person's page had already recognised, but whose translation never arrived, are translated
        now, as if they had just been said (their direction is the one set again by the page on reconnecting). Returns False when there is
        nothing to send, or the person is already talking again (then they simply continue; the page asks them to repeat instead)."""
        text = " ".join(str(text or "").split())[: self.RESEND_MAX_CHARS]
        seat = self.seat
        if not text or self._speaking or seat.spoken:
            return False
        if seat.room is not None:
            seat.sealed, seat.sealed_at = True, self._now()  # as for any sentence in a room: nothing more is taken until it has played
        self._sent_unfinished = False  # the words given are a whole thought: no earlier piece is added in front of them
        set_stage(seat, "translating", self._now())
        seat.marks["sent"] = time.monotonic()
        logger.info("RESEND: the sentence whose translation was lost with the connection is translated again")
        try:
            await self.flush_with(text)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error(f"DISPATCHER: could not translate a sentence again: {type(e).__name__}: {e}")
            await self._sentence_lost(text)
            return False
        return True

    async def flush_with(self, text: str):
        if not text:
            return
        floor = self._floor()
        if floor is not None:
            floor.claim(self.seat, self._now(), FLOOR_WAIT_VOICE)  # keep it until the translated voice has played
        context = LLMContext()
        seat = self.seat
        now = time.monotonic()
        _continues = bool(CONTINUE_CONTEXT and self._sent_unfinished and seat.last_source and seat.last_translation and now - seat.last_sent_at < CONTINUE_SECS)
        seat.last_thought = f"{seat.last_thought} {text}".strip() if _continues and seat.last_thought else (f"{seat.last_source} {text}".strip() if _continues else text)
        if _continues:
            # The speaker paused in the middle of a thought and went on: the model is shown the piece before and its
            # translation, so this piece is translated as a continuation of it, not as a sentence out of nowhere.
            context.add_message({"role": "user", "content": seat.last_source})
            context.add_message({"role": "assistant", "content": seat.last_translation})
        context.add_message({"role": "user", "content": text})
        self._sent_unfinished = not self._finished_text(text) or self._ends_on_connector_text(text)
        seat.last_source, seat.last_translation, seat.last_sent_at = text, "", now
        out = LLMContextFrame(context)
        # The direction is decided NOW, as the person meant it. On one device the other card may be tapped a moment later (the
        # languages then change while this sentence is still on its way to the translator); it must still go the way it was said.
        _heard = _UNSET
        if self.hub is not None and seat.room is None and seat.auto and seat.strict_pair and seat.hears:
            # Automatic direction: the language of the WHOLE sentence (the letters of all its pieces, a mixed sentence goes by the majority),
            # decided now, so a next sentence heard a moment later cannot turn this one round.
            _heard = sentence_language(seat, text)
        _block = _UNSET
        if _heard is None:  # automatic direction and it is in neither of the two languages: it is not translated (the Gate skips it)
            _heard, _block = _UNSET, "other_language"
        out.pinned_target = self.hub.target(self.seat, _heard) if self.hub is not None else None
        out.pinned_block = (_block if _block is not _UNSET else self.hub.blocked(self.seat, _heard)) if self.hub is not None else None
        out.pinned_heard = None if _heard is _UNSET else _heard
        seat.last_target = out.pinned_target or ""
        await self.push_frame(out)

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMContextFrame):
            return  # replaced by the request this processor builds from the recognised words
        floor = self._floor()
        if isinstance(frame, UserStartedSpeakingFrame):
            self._speaking = True
            self._voiced = True
            self._pending_words = True
            self._seg_started = (asyncio.get_running_loop().time(), self._words_total)
            self._stopped_loop = None
            self._vad_stop_loop = None
            since = asyncio.get_running_loop().time() - self._flushed_at
            if self._flushed_unfinished and since < 4.0:
                # They carried on right after a translation of a sentence that was not finished: this speaker pauses
                # longer than we waited. Wait longer from now on in this call.
                self.learned = min(self.MAX_LEARNED, self.learned + 0.8)
                self._flushed_unfinished = self._flushed_open = False
                logger.info(f"The speaker carried on after a pause: waiting {self.learned:.1f} s longer from now on")
                await self._note_cut("likely", since)
            elif self.learned > 0 and since >= 4.0 and self._flushed_at > 0:
                # A clean turn: the last sentence was not followed by "and another thing" within a few seconds. Back off a little, so a
                # speaker who was quick for a while does not keep the extra wait for the rest of the call.
                self.learned = max(0.0, self.learned - 0.3)
            elif self._flushed_at > 0 and not self._flushed_unfinished and since < 2.0 and self._flushed_open:
                # Same after a sentence that looked finished (a full stop at the pause), a smaller step: people also
                # really do start a new sentence a moment after finishing one.
                self.learned = min(self.MAX_LEARNED, self.learned + 0.5)
                self._flushed_open = False
                logger.info(f"The speaker carried on right after a finished sentence: waiting {self.learned * 0.5:.1f} s longer")
                await self._note_cut("maybe", since)
            if floor is not None:
                floor.claim(self.seat, self._now(), FLOOR_SPEAKING)
            if self._timer:
                self._timer.cancel()  # the speaker is talking again: hold the translation back
        elif isinstance(frame, VADUserStoppedSpeakingFrame):
            self._vad_stop_loop = asyncio.get_running_loop().time()
        elif isinstance(frame, UserStoppedSpeakingFrame):
            self._speaking = False
            self._stopped_loop = asyncio.get_running_loop().time()
            if self._seg_started is not None:
                began, words_then = self._seg_started
                self._seg_started = None
                if self._stopped_loop - began >= self.LEDGER_MIN:
                    self._ledger_check(words_then, self._stopped_loop - began)
            self._pending_words = self._pending_words or self._voiced
            if floor is not None:
                floor.settle(self.seat, self._now() + FLOOR_AFTER_STOP)
            self._arm(MANUAL_FALLBACK_SECS if self.seat.manual else self.finished_wait(), credit=not self.seat.manual)
        elif isinstance(frame, (CancelFrame, EndFrame)) and self._timer:
            self._timer.cancel()
        await self.push_frame(frame, direction)


class Gate(FrameProcessor):
    """Decides, for each sentence, which language it is translated into, and makes the voice speak that language.
    A translation nobody could hear (alone in a room: nothing is kept for later, the same language on both sides, language 2 not known yet)
    is skipped, which also saves the free translation quota."""

    def __init__(self, seat: Seat, hub: Hub, **kwargs):
        super().__init__(**kwargs)
        self.seat, self.hub = seat, hub

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMContextFrame):
            reason = getattr(frame, "pinned_block", None) if hasattr(frame, "pinned_block") else self.hub.blocked(self.seat)
            if reason:
                logger.info(f"Skipped a translation ({reason})")
                if reason == "alone":
                    self.seat.said.clear()  # nobody is there: nothing is kept for later
                    self.seat.spoken.clear()
                set_stage(self.seat, "")
                self.hub.release_floor(self.seat)
                if reason == "other_language" and self.seat.notify:
                    # Never lose words silently: the sentence was joined from pieces that no longer fit the two languages (the pair was changed meanwhile).
                    try:
                        said = str(frame.context.messages[-1].get("content", ""))[:300]
                    except Exception:
                        said = ""
                    await self.seat.notify({"type": "dropped", "reason": "no_translation", "why": "unsupported_language" if getattr(self.seat, "multi", False) else "other_language", "lang": "", "pair": [self.seat.lang, self.seat.hears], "text": said})
                if self.seat.notify:
                    await self.seat.notify(self.hub.state(self.seat))
                return
            self.seat.turn_target = getattr(frame, "pinned_target", None) or self.hub.target(self.seat)
            if self.seat.voice != self.seat.turn_target:
                self.seat.voice = self.seat.turn_target
                await self.push_frame(
                    TTSUpdateSettingsFrame(
                        delta=TTSSettings(language=Language(self.seat.turn_target)), reach_inactive_services=True
                    ),
                    direction,
                )
        await self.push_frame(frame, direction)


class HalfDuplex(FrameProcessor):
    """Closes the microphone while it must not be heard.

    On one device: while a translated voice plays on this person's speaker (and for a moment afterwards), unless they
    use headphones, so the microphone does not hear the translation and translate it again. The audio is replaced by
    silence, not removed, so the speech service keeps receiving a steady stream.

    With two devices it also decides who may speak (see `Floor`). The first person to start has the floor; the other
    person's microphone stays closed until the first person's sentence has been translated and has finished playing, so
    nobody can talk over anyone, and the translation is never cut off. Both microphones are also closed while a
    translation plays on the other device, because that device may be right next to this one. A closed microphone
    sends only one silent frame every `KEEPALIVE_SECS` instead of a steady stream, which saves a lot of work on a
    small server."""

    def __init__(self, seat: Seat, clock=time.monotonic, hub: Hub | None = None, **kwargs):
        super().__init__(**kwargs)
        self.seat, self._clock, self.hub = seat, clock, hub
        self._closed = False
        self._announced = 0.0
        self._last_keepalive = 0.0
        self._unconfirmed = None  # since when loud sound has been claiming the floor without the voice detector agreeing
        self._loud_since = None  # while the microphone is closed: since when it has been hearing speech-like sound without a break
        self._recent = deque(maxlen=PREROLL_FRAMES)  # the last quiet moments while closed (kept only as a pre-roll)
        self._saved = deque()  # what was said while closed; played into the pipeline once the floor is free
        self._saved_secs = 0.0
        self._saving = False
        self._own_kept = False  # what is kept is this person's own next part, said while their previous part was being translated
        self._told = False
        self._told_at = -1e9  # when the "not heard" notice was last sent
        self._saved_tell_at = 0.0
        self._pb_start = None  # update GN: speakers, one device: when this stretch of playing voice began (None = not playing)
        self._pb_last = 0.0
        self._onset = None  # when the latest stretch of loud sound began (for the SPEECH ONSET log line)
        self._last_loud = -1e9
        self._cal = []
        self._echo_level = 0.0  # the loudest the microphone is while ONLY the echo is there
        self._gate_until = 0.0
        self._pre = deque(maxlen=PREROLL_FRAMES)
        self._gate_pass = self._gate_cut = 0.0  # seconds let through / silenced in this stretch of voice (for the log)
        self._credit = 0.0  # fractions of a frame owed to the replay speed
        self._kept_total = 0.0  # seconds kept during this stretch of closed microphone (for the log)
        self._over_limit = 0.0  # seconds that did not fit in the limit
        self._seen_frames = self._seen_peak = self._seen_kept = 0  # for the MIC CLOSED log line

    @property
    def saved_secs(self) -> float:
        """Seconds of speech kept while the microphone was closed and not yet played back."""
        return self._saved_secs if self._saved else 0.0

    @staticmethod
    def _silence(frame):
        return InputAudioRawFrame(
            audio=b"\x00" * len(frame.audio), sample_rate=frame.sample_rate, num_channels=frame.num_channels
        )

    @staticmethod
    def _secs(frame) -> float:
        return len(frame.audio) / (2 * max(1, frame.sample_rate) * max(1, frame.num_channels))

    async def _tell(self, message: dict):
        if self.seat.notify:
            await self.seat.notify(message)

    async def _save(self, frame, now: float, own: bool = False):
        """Keeps what the person says while it is not their turn, to translate it afterwards. The browser's own echo
        cancellation keeps the translated voice out of the microphone. Two devices in one room cannot do this (each
        microphone also hears the other person talking), so there nothing is kept."""
        seat = self.seat
        peak = frame_peak(frame.audio)
        speech = seat.keeper.update(peak, now)
        if not speech:
            self._loud_since = None
        elif self._loud_since is None:
            self._loud_since = now
        # Evidence for the log: what the closed microphone actually heard, so a "nothing was kept" report can be read.
        self._seen_frames += 1
        self._seen_peak = max(self._seen_peak, peak)
        self._seen_kept += 1 if speech else 0
        if self._seen_frames >= 250:
            logger.info(
                f"MIC CLOSED ({seat.lang} seat): last {self._seen_frames} frames, loudest {self._seen_peak}, background {seat.keeper.noise:.0f}, "
                f"counted as speech {self._seen_kept}, kept so far {self._saved_secs:.1f}s"
            )
            self._seen_frames = self._seen_peak = self._seen_kept = 0
        if seat.same_room:
            self._recent.clear()
            return
        if not KEEP_SPEECH and not own:
            self._recent.append(frame)  # only the last half second, so that a take-over of the floor does not lose the first word
            # Nothing is stored. The person is told once per stretch that they were not heard, so they can say it again.
            if speech and not self._told and self._loud_since is not None and now - self._loud_since >= MISSED_MIN_SECS and now - self._told_at >= MISSED_EVERY_SECS:
                self._told = True
                self._told_at = now
                logger.info("Speech while it was not this person's turn: not kept, the person is told")
                await self._tell({"type": "missed"})
            return
        if not speech:
            self._saving = False
            self._recent.append(frame)
            return
        if not self._saving:
            self._saving = True
            for old in self._recent:
                self._saved.append(old)
                self._saved_secs += self._secs(old)
            self._recent.clear()
        if self._saved_secs + self._secs(frame) <= SAVE_MAX_SECS:
            self._saved.append(frame)
            self._saved_secs += self._secs(frame)
            self._kept_total += self._secs(frame)
            if self._told != "full" and (not self._told or now - self._saved_tell_at >= 1.0):  # update GL: the page is told every second how much is recorded
                self._told = True
                self._saved_tell_at = now
                await self._tell({"type": "saved", "state": "saving", "max": int(SAVE_MAX_SECS), "secs": round(self._saved_secs, 1)})
        else:
            self._over_limit += self._secs(frame)
        if self._over_limit and self._told != "full":
            self._told = "full"
            await self._tell({"type": "saved", "state": "full", "max": int(SAVE_MAX_SECS)})

    def _echo_gate(self, frame, now: float) -> bool:
        """Update GN: speakers on one device, a translation is playing. Is the microphone hearing the PERSON, or only the voice from the speaker?
        Like an echo canceller's double-talk detector: the microphone is measured while only the echo is there (the first moments of a voice), and a
        sound clearly louder than that is the person. True = pass this frame on; False = it is echo, silence replaces it."""
        peak = frame_peak(frame.audio)
        if self._pb_start is not None and now - self._pb_last > 0.6 and (self._gate_pass or self._gate_cut):
            logger.info(f"ECHO GATE: a voice stretch ended: echo level {self._echo_level:.0f}, microphone let through {self._gate_pass:.1f}s, silenced {self._gate_cut:.1f}s")
            self._gate_pass = self._gate_cut = 0.0
        if self._pb_start is None or now - self._pb_last > 0.6:
            # update IF: the first 0.25 s of every translated voice used to be spent measuring the echo with the microphone closed: a person who started talking at
            # that moment lost their first words. The level of the last voice is a good guess (same room, same volume), so measuring is only done the first time.
            known = self._echo_level > 0
            self._pb_start = now if (now >= self._gate_until and not known) else None
            self._cal = []
            self._echo_level *= 0.9
            self._pre.clear()
        self._pb_last = now
        if self._pb_start is not None and now - self._pb_start < ECHO_CAL_SECS:
            # update HZ: the echo level is a low-middle value of what is heard in these first moments, not the loudest: if the person talks over the start
            # of the translation, their own voice used to become "the echo level" and everything they said was thrown away as echo.
            self._cal.append(peak)
            mid = sorted(self._cal)[len(self._cal) * 3 // 10]  # a low-middle value: a few loud words of the person do not set the level
            self._echo_level = mid
            self._pre.append(frame)
            return False
        threshold = max(ECHO_MIN_PEAK, ECHO_FACTOR * self._echo_level)
        if peak >= threshold:
            self._gate_until = now + ECHO_HANG_SECS
            return True
        if now < self._gate_until:
            return True
        self._echo_level = max(self._echo_level * ECHO_DECAY, peak)  # only echo reaches here: follow its level (louder words of the voice raise it, slowly falls back)
        self._pre.append(frame)
        return False

    async def _replay(self, frame):
        """The floor is free for this person and something was saved: play the saved audio first, a little faster than
        real time so the delay shrinks, then carry on with the live audio."""
        self._saved.append(frame)
        self._saved_secs += self._secs(frame)
        self._credit += self.seat.replay_rate
        for _ in range(int(self._credit)):
            if self._saved:
                old = self._saved.popleft()
                self._saved_secs -= self._secs(old)
                await self.push_frame(old)
        self._credit -= int(self._credit)
        if not self._saved:
            self._saved_secs, self._saving, self._own_kept = 0.0, False, False
            self.seat.keep_early = False  # caught up: from here the live audio goes straight on
            if self._kept_total > 0.3:
                logger.info(
                    f"KEPT: {self._kept_total:.1f}s of speech said while the microphone was paused, all played back"
                    + (f"; {self._over_limit:.1f}s did not fit in the {SAVE_MAX_SECS:.0f}s limit" if self._over_limit else "")
                )
            self._kept_total = self._over_limit = 0.0
            if self._told:
                self._told = False
                await self._tell({"type": "saved", "state": "done"})

    def _take_over(self, floor, now: float) -> bool:
        """The other person holds the floor, but only on sound: no confirmed speech, no recognised words, nothing being
        translated or played, for a while (a fan, traffic, a TV, a cough). This person has been speaking for a moment, so
        the floor goes to them. A real speaker is never interrupted: words in flight, a sentence being translated or played,
        or recent confirmed speech all keep the floor where it is."""
        seat, hub = self.seat, self.hub
        holder = floor.current(now)
        if holder is None or holder is seat or seat.same_room or holder.same_room:
            return False
        if self._loud_since is None or now - self._loud_since < STEAL_SPEECH_SECS:
            return False
        if holder.sealed or holder.spoken or hub._busy(holder, now):
            return False
        if holder.talking:
            idle = now - floor.claimed_at
            limit = STEAL_TALKING_IDLE_SECS
        else:
            idle = now - max(holder.confirmed_at, floor.claimed_at)
            limit = STEAL_IDLE_SECS
        return idle >= limit

    async def _take_turns(self, frame, now: float):
        """Returns the frame to pass on (maybe a silent one), or None to drop it."""
        seat, hub = self.seat, self.hub
        if now - self._announced >= 0.05:
            self._announced = now
            await hub.announce_floor(seat, now)
        floor, partner = hub.floor(seat), hub.partner(seat)
        closed = None
        if seat.sealed and (now - seat.sealed_at > SEAL_MAX_SECS or (now - seat.sealed_at > SEAL_MIN_SECS and not hub._busy(seat, now))):
            seat.sealed = False  # the translation has finished playing (or never came): the person may speak again
        if partner is not None and not seat.sealed and not floor.allows(seat, now) and self._take_over(floor, now):
            logger.info(f"FLOOR: the {partner.lang} speaker held it on sound only (no words, nothing in flight): the {seat.lang} speaker, who is speaking, takes it")
            floor.release(partner)
            for old in self._recent:  # the first half second of what they said was heard while it was closed: play it first
                self._saved.append(old)
                self._saved_secs += self._secs(old)
            self._recent.clear()
            self._saving = False
        if partner is None:
            closed = "alone"  # nobody to hear it: nothing is heard, kept, recognised or translated until the other person is in
        elif seat.sealed:
            closed = "sealed"  # my last sentence is still being translated or played: nothing more is taken from me
        elif not floor.allows(seat, now):
            closed = "floor"
        elif partner is not None and seat.same_room and not partner.headphones and now < partner.playing_until + ECHO_TAIL_SECS:
            closed = "echo"  # only when both devices are in one room and the other person's speaker is audible here
        else:
            speaking = now >= seat.noisy_until and seat.detector.update(frame_peak(frame.audio), now)
            if speaking:
                seat.speech_at = now
            if not speaking:
                self._unconfirmed = None
            elif not floor.claim(seat, now, FLOOR_SPEAKING if seat.talking else FLOOR_TENTATIVE):
                closed = "floor"
            elif seat.talking:
                self._unconfirmed = None
            elif self._unconfirmed is None:
                self._unconfirmed = now
            elif now - self._unconfirmed > NOISY_AFTER:
                logger.warning("Loud sound that is not speech: it cannot claim the floor for a while")
                seat.noisy_until, self._unconfirmed = now + NOISY_PAUSE, None
                floor.release(seat)
        if closed is None and self._saved and not floor.claim(seat, now, FLOOR_SPEAKING):
            closed = "floor"  # the other person started in the meantime: keep waiting, keep saving
        if closed is None:
            self._closed = False
            if not KEEP_SPEECH:
                self._told = False  # a new stretch of closed microphone may tell the person again
            return frame
        if closed == "floor" and self._own_kept:
            # The other person took the floor while this person's own next part was being kept: it would arrive after the conversation moved on.
            dropped_secs = self._saved_secs
            self._saved.clear()
            self._saved_secs, self._saving, self._own_kept = 0.0, False, False
            await self._tell({"type": "saved", "state": "done"})
            # Found in a two-person test: the person was told "not heard" although 0.0 s of sound was dropped (the flag was set by silence and
            # noise). Only tell them when real speech was thrown away, with the same minimum as everywhere else.
            logger.info(f"MISSED ({seat.lang} seat): the other person took the floor while this person's own next part was being kept ({dropped_secs:.1f} s of sound dropped){'' if missed_is_real(dropped_secs) else ': too little to be speech, not told'}")
            if missed_is_real(dropped_secs):
                await self._tell({"type": "missed"})
            self._told = True
        if closed in ("floor", "sealed"):
            # Sealed = this person's own earlier part is being translated and played, and they are carrying on with the same speech (a long speech with a pause):
            # that is kept and translated right after, never thrown away. (Two devices in one room cannot do this: each microphone hears the other.)
            own = closed == "sealed" and not seat.same_room
            if own:
                self._own_kept = True
            await self._save(frame, now, own=own)
        if closed == "alone" and (self._saved or seat.spoken or seat.said or seat.stage):
            self._saved.clear()
            self._saved_secs = 0.0
            seat.said.clear()
            seat.spoken.clear()
            set_stage(seat, "", now)
            if seat.on_gate:
                seat.on_gate()  # forgets anything half heard and its timer
        if not self._closed:
            self._closed = True
            if closed == "floor":
                seat.discard_until = now + DISCARD_SECS
                if seat.on_gate:
                    seat.on_gate()
        if now - self._last_keepalive >= KEEPALIVE_SECS:
            self._last_keepalive = now
            return self._silence(frame)
        return None

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, VADUserStartedSpeakingFrame) and self._onset is not None:
            # update IF: evidence for the log: how long after the first loud sound the voice detector said "speech" (the audio of that gap is kept and sent: see the pre-rolls)
            logger.info(f"SPEECH ONSET: the voice detector said speech {self._clock() - self._onset:.2f}s after the first loud sound")
            self._onset = None
        if isinstance(frame, InputAudioRawFrame):
            now = self._clock()
            if frame_peak(frame.audio) >= 500:
                if self._onset is None and now - self._last_loud > 0.8:
                    self._onset = now
                self._last_loud = now
            if now < self.seat.switching_until:
                # The recogniser is switching to another language (it reconnects and drops audio meanwhile): nothing is
                # heard for a moment, and the page says so, instead of half a sentence being misheard.
                await self.push_frame(self._silence(frame), direction)
                return
            self.seat.last_audio = now  # proof that this person's connection is delivering audio (see the link check)
            if self.seat.talking:
                self.seat.confirmed_at = now
            if self.hub is not None and self.seat.room is not None:
                frame = await self._take_turns(frame, now)
                if frame is None:
                    return
                if not self._closed and self._saved:
                    await self._replay(frame)
                    return
            keeps = self.seat.room is None and (KEEP_SPEECH or self.seat.auto or self.seat.alternate or self.seat.keep_early)  # one device, old two-language mode (or the other card was tapped early): nothing said is lost
            if (
                (self.seat.room is None or self.seat.same_room)
                and not self.seat.headphones
                and not (PARALLEL_LISTEN and self.seat.room is None and (getattr(self.seat, "engine", None) == "standard" or (PARALLEL_LIVE and getattr(self.seat, "engine", None) == "direct")))
                and (
                    now < self.seat.playing_until + ECHO_TAIL_SECS
                    or translation_in_flight(self.seat, now)
                    or (self.seat.keep_early and sentence_in_flight(self.seat, now))  # the first translation is still being made: what is said now waits for it
                )
            ):
                # One device (or one room): the microphone would hear the voice that is playing. It is closed; when the
                # other person talks meanwhile, that speech is kept and translated as soon as the voice has finished.
                if keeps or (not KEEP_SPEECH and self.seat.room is None):
                    # (without KEEP_SPEECH nothing is stored, except for a person who tapped the other card early: the person is told once that it was not heard)
                    await self._save(frame, now, own=self.seat.keep_early)
                frame = self._silence(frame)
            elif (
                PARALLEL_LISTEN
                and self.seat.room is None
                and not self.seat.headphones
                and (getattr(self.seat, "engine", None) == "standard" or (PARALLEL_LIVE and getattr(self.seat, "engine", None) == "direct"))
                and now < self.seat.playing_until + ECHO_TAIL_SECS
            ):
                # update GN: speakers, one device: the microphone stays open, but only what is clearly the person (louder than the echo) goes on.
                # update IH: that gate threw away what a soft voice said while a translation played (the person said something and "nothing happened"). Default now: EVERYTHING
                # the microphone hears goes on (the browser's echo canceller is on, and words that are a copy of the translation are still set aside and shown, see ECHO_MATCH).
                # ECHO_GATE=1 brings the gate back.
                if not ECHO_GATE:
                    await self.push_frame(frame, direction)
                    return
                was_open = now < self._gate_until
                passed = self._echo_gate(frame, now)
                if passed:
                    self._gate_pass += self._secs(frame)
                else:
                    self._gate_cut += self._secs(frame)
                if passed:
                    if not was_open:
                        for old in list(self._pre)[-30:]:  # update HZ: the last 0.6 s before the loud part (it includes the first moments of the voice), so the start of a word said over the translation is not cut off
                            await self.push_frame(old, direction)
                        self._pre.clear()
                else:
                    frame = self._silence(frame)
            elif keeps and self._saved:
                await self._replay(frame)
                return
            elif not KEEP_SPEECH and self.seat.room is None:
                self._told = False  # the translation has finished playing: the next out-of-turn speech tells the person again
                if self.seat.keep_early and not self._saved and not sentence_in_flight(self.seat, now):
                    self.seat.keep_early = False  # the first translation is over and nothing is waiting to be replayed
        await self.push_frame(frame, direction)


def translation_in_flight(seat: Seat, now: float) -> bool:
    """One device, tap-to-speak: the voice is playing, or has played and the turn has not passed yet. The microphone is
    closed meanwhile and what is said is kept, so the translation is never cut off. Before the voice starts (the
    translation is still being written) the microphone stays open: the speaker may simply be carrying on, and that
    is translated as the next sentence, in the same direction."""
    return bool(seat.alternate and now < seat.hold_until and (seat.tts_open or seat.pass_pending))


def next_speaker(seat: Seat) -> tuple[str, str]:
    """One device: who has the turn after a translation. The person the last translation was meant for (the language it
    was translated into). Works the same whoever spoke last, also when speech that was kept turns out to be the first
    speaker carrying on. Returns (speaking, hearing)."""
    pair = (seat.lang, seat.hears)
    nxt = seat.turn_target if seat.turn_target in pair else seat.hears
    return (nxt, pair[0] if nxt == pair[1] else pair[1])


STUCK_FLAG_GRACE = 5.0  # a "still writing / still speaking" flag this long past its safety time is stuck


def clear_stuck_flags(seat: Seat, now: float) -> bool:
    """One device: "the translation is still being written" and "the voice is still speaking" are set by frames that must be followed by an
    end frame. If the service died in between (a voice that failed, a translator cut off) the end never comes, and the turn never passed to
    the other card. Each flag has a safety time (`hold_until`); well past it, the flag is cleared. The turn is NOT passed: the sentence did
    not play, so the same person is told to say it again. Returns True when something was cleared."""
    if not (seat.tts_open or seat.llm_open) or not seat.hold_until or now < seat.hold_until + STUCK_FLAG_GRACE:
        return False
    seat.tts_open = seat.llm_open = False
    set_stage(seat, "", now)
    return True


def pass_due(seat: Seat, now: float) -> bool:
    """One device: a translation has been spoken, is not still being made or played, and nobody tapped meanwhile."""
    return (
        seat.alternate
        and seat.pass_pending
        and not seat.tts_open
        and not seat.llm_open
        and seat.room is None
        and now >= seat.playing_until + PASS_DELAY_SECS
    )


class Handoff(FrameProcessor):
    """After the voice. In a room, the translated voice goes to the other person's speaker instead of this
    person's own (and is dropped if nobody is there). On one device it simply continues to the speaker.

    Also measures the delay: from the moment the speaker stopped talking to the first translated sound leaving."""

    SOUND = (TTSAudioRawFrame, TTSStartedFrame, TTSStoppedFrame)

    def __init__(self, seat: Seat, hub: Hub, on_latency=None, on_delivered=None, clock=time.monotonic, **kwargs):
        super().__init__(**kwargs)
        self.seat, self.hub = seat, hub
        self._on_latency, self._on_delivered, self._clock = on_latency, on_delivered, clock
        self._stopped_at = None
        self._vad_stopped_at = None  # when the voice detector heard the speech end: the honest start of the delay
        self._muted = False  # the listener started talking: drop the rest of the sentence they interrupted
        self._pace_level, self._pace_frame, self._in_tail = 1.0, None, False
        self._tempo = None  # update KU: speeds the voice of a sentence that stood in line (any voice service, any language)

    def _breakdown(self, began: float, now: float) -> dict | None:
        """Where the delay went, in seconds: recognising the words, the wait on purpose (so a sentence is not cut in two),
        translating, and making the voice. Only when every stage was seen on this clock; otherwise nothing is guessed."""
        m = self.seat.marks
        if self._clock is not time.monotonic or not all(k in m for k in ("words", "sent", "translated")):
            return None
        words, sent, translated, ended = m["words"], m["sent"], m["translated"], time.monotonic()
        if not began <= sent <= translated <= ended:
            return None
        reached = max(words, began)
        # Update IX: the time this sentence stood in line behind the translation before it is NOT its own delay (the person was still hearing the earlier
        # sentence, and spoke over it). It is shown as its own part and left out of "wait", so the two conversations are never mixed up.
        queued = m.get("queued")
        queued = round(min(float(queued), max(0.0, sent - reached)), 2) if isinstance(queued, (int, float)) and queued > 0 else 0.0
        # A timeline from the real end of the speech: when each part said "done". The recogniser works at the same time
        # as the voice detector and the turn timer, so the panel uses these marks to show the path that was really waited on.
        timeline = {"audio": round(ended - began, 2)}
        for key, at in (("vad", m.get("vad")), ("turn", m.get("turn")), ("words", words), ("sent", sent), ("translated", translated)):
            if at is not None and began - 0.05 <= at <= ended:
                timeline[key] = round(max(0.0, at - began), 2)
        return {
            "recognise": round(max(0.0, reached - began), 2),
            "wait": round(max(0.0, sent - reached - queued), 2),
            **({"queued": queued} if queued > 0 else {}),
            "translate": round(translated - sent, 2),
            "voice": round(ended - translated, 2),
            "t": timeline,
            **({"why": m["why"]} if isinstance(m.get("why"), str) else {}),
        }

    async def _report_metrics(self, frame):
        """Pipecat times each service itself (time to first byte, processing time). Send them to the developer panel, named
        by the service that measured them. A failure here must never cost the person their translation."""
        items = []
        for d in getattr(frame, "data", None) or []:
            kind = {"TTFBMetricsData": "first byte", "ProcessingMetricsData": "processing"}.get(type(d).__name__)
            value = getattr(d, "value", None)
            if kind and isinstance(value, (int, float)):
                items.append({"service": str(getattr(d, "processor", "") or "?"), "model": getattr(d, "model", None), "kind": kind, "secs": round(float(value), 3)})
        if items:
            try:
                await self.hub.publish(self.seat, {"type": "metrics", "items": items})
            except Exception as e:
                logger.warning(f"METRICS: could not report: {type(e).__name__}: {e}")

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, MetricsFrame):
            await self._report_metrics(frame)
        if isinstance(frame, LLMFullResponseStartFrame):
            self.seat.llm_busy = True
        elif isinstance(frame, LLMFullResponseEndFrame):
            self.seat.llm_busy = False
        elif isinstance(frame, TTSStartedFrame):
            self.seat.voice_open = True
        elif isinstance(frame, TTSStoppedFrame):
            self.seat.voice_open = False
        if isinstance(frame, UserStartedSpeakingFrame):
            self.seat.talking = True
        elif isinstance(frame, UserStoppedSpeakingFrame):
            self.seat.talking = False
            self._stopped_at = self._clock()
            self.seat.marks["turn"] = time.monotonic()
        elif isinstance(frame, VADUserStoppedSpeakingFrame):
            self._vad_stopped_at = self._clock() - float(getattr(frame, "stop_secs", 0.0) or 0.0)
            self.seat.marks["vad"] = time.monotonic()

        if self.seat.alternate:
            if isinstance(frame, (LLMFullResponseStartFrame, TTSStartedFrame)):
                self.seat.hold_until = self._clock() + HOLD_MAX_SECS
            if isinstance(frame, LLMFullResponseStartFrame):
                self.seat.llm_open, self.seat.pass_pending = True, False
            elif isinstance(frame, LLMFullResponseEndFrame):
                self.seat.llm_open = False
            elif isinstance(frame, TTSStartedFrame):
                self.seat.tts_open, self.seat.pass_pending = True, False
            elif isinstance(frame, TTSStoppedFrame):
                self.seat.tts_open, self.seat.pass_pending = False, True

        if isinstance(frame, TTSStartedFrame):
            set_stage(self.seat, "speaking", self._clock())
        elif isinstance(frame, TTSStoppedFrame):
            set_stage(self.seat, "", self._clock())  # what is left is playing on the listener's speaker (`playing_until`)
        if isinstance(frame, TTSStartedFrame):
            self._tempo = None
            self._pace_frame = None
            try:
                level = self.seat.pace_level = catch_up_pace(float(self.seat.marks.get("queued") or 0.0), self.seat.pace_level, self.seat.src_words)
                if level > 1.0:
                    logger.info(f"VOICE: this sentence is spoken {level:g} times as fast (it stood in line {float(self.seat.marks.get('queued') or 0.0):.1f} s, {self.seat.src_words} words)")
                self._pace_level = level
            except Exception as e:  # noqa: BLE001  (an extra: a failure here means normal speed)
                self._pace_level = 1.0
                logger.warning(f"VOICE: speed-up skipped ({type(e).__name__})")
        elif isinstance(frame, TTSAudioRawFrame) and getattr(self, "_pace_level", 1.0) > 1.0 and not getattr(self, "_in_tail", False):
            try:
                if self._tempo is None:
                    self._tempo = Tempo(self._pace_level, frame.sample_rate)
                    self._pace_frame = frame
                audio = self._tempo.push(frame.audio)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"VOICE: speed-up stopped ({type(e).__name__}); normal speed")
                self._pace_level, self._tempo, audio = 1.0, None, frame.audio
            if not audio:
                return
            frame = TTSAudioRawFrame(audio, frame.sample_rate, frame.num_channels, context_id=getattr(frame, "context_id", None))
        elif isinstance(frame, TTSStoppedFrame) and self._tempo is not None:
            tail, ref, self._tempo = self._tempo.flush(), self._pace_frame, None
            if tail:
                self._in_tail = True
                try:
                    await self.process_frame(TTSAudioRawFrame(tail, ref.sample_rate, ref.num_channels, context_id=getattr(ref, "context_id", None)), direction)
                finally:
                    self._in_tail = False
        if isinstance(frame, self.SOUND):
            listener = self.hub.partner(self.seat) if self.seat.room else None
            if self.seat.room is not None:
                # update IG: a translation is NEVER cut off because the listener talks (it used to be dropped from that moment on, so the person heard half of it, and
                # a cough or the room's noise was enough). What the listener says meanwhile is kept and translated right after (see HalfDuplex). LISTENER_CUTS_VOICE=1 restores the old way.
                if isinstance(frame, TTSStartedFrame):
                    self._muted = LISTENER_CUTS_VOICE and bool(listener and listener.talking)
                elif LISTENER_CUTS_VOICE and listener and listener.talking:
                    self._muted = True
                delivered = (
                    listener is not None
                    and not self._muted
                    and await listener.injector.inject(frame)
                )
                if not delivered:
                    return  # never back to the speaker
            else:
                delivered = True
            if delivered and isinstance(frame, TTSAudioRawFrame):
                hearer = listener if self.seat.room is not None else self.seat
                if hearer is not None:
                    seconds = len(frame.audio) / (2 * max(1, frame.sample_rate) * max(1, frame.num_channels))
                    hearer.playing_until = max(self._clock(), hearer.playing_until) + seconds
                    hearer.hold_until = max(hearer.hold_until, hearer.playing_until + HOLD_MAX_SECS)
                    if self.seat.room is not None:
                        # The floor stays with the speaker until their translation has finished playing to the listener.
                        floor = self.hub.floor(self.seat)
                        if floor:
                            floor.settle(self.seat, hearer.playing_until + ECHO_TAIL_SECS)
                if self._on_delivered:
                    self._on_delivered()
                if self._stopped_at is not None:
                    began = min(t for t in (self._stopped_at, self._vad_stopped_at) if t is not None)
                    now = self._clock()
                    # One device, "I tap when I'm done": how long the person took to tap is their own choice, not a delay. The wait they
                    # feel starts at the tap. (The marks use time.monotonic(); a test clock has no tap marks.)
                    tap = self.seat.marks.get("tap")
                    tap_gap = None
                    if self.seat.manual and self.seat.room is None and tap is not None and self._clock is time.monotonic and tap > began:
                        tap_gap, began = round(tap - began, 2), tap
                    secs, self._stopped_at, self._vad_stopped_at = now - began, None, None
                    parts = self._breakdown(began, now)
                    if parts is not None and tap_gap is not None:
                        parts["tap_gap"] = tap_gap
                    if parts is not None and parts.get("queued"):
                        parts["felt"] = round(secs, 2)  # what the person felt, line-up included
                        secs = max(0.0, secs - parts["queued"])  # the sentence's own delay: this is what the delay figure and the typical (median) delay use
                    if parts is not None:
                        own = parts["translate"] + parts["voice"]
                        self.seat.own_lead = round(0.7 * self.seat.own_lead + 0.3 * min(max(own, 0.25), 1.0), 3)
                    self.seat.marks.clear()
                    if self._on_latency:
                        await (self._on_latency(secs, parts=parts) if parts else self._on_latency(secs))
            if self.seat.room is not None:
                return
        await self.push_frame(frame, direction)
