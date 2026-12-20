"""Two seats, one conversation.

Every browser that connects gets one *seat* and one full pipeline (speech recognition, translation, voice).
A seat's pipeline translates what that person says into the language of the *other* seat, and hands the translated
voice to the other seat's speaker. Two browsers in the same room are the two people of a conversation.
A seat that is not in a room is a one-device conversation: the translated voice comes back to the same speaker, and
the person chooses the target language themselves.

Frames never leave the server: audio goes from one pipeline to the other inside this process.
"""
import asyncio
import time
from dataclasses import dataclass, field

from loguru import logger

from pipecat.frames.frames import (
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
    TTSStartedFrame,
    TTSStoppedFrame,
    TTSUpdateSettingsFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.settings import TTSSettings
from pipecat.transcriptions.language import Language

CODE_LENGTH = (4, 8)
SUPPORTED = ("en", "hi", "te")  # languages the app can speak
ECHO_TAIL_SECS = 0.35  # keep the microphone closed a moment after the translated voice ends


def script_language(text: str) -> str | None:
    """Which of our languages a text is written in, judged by its letters: Devanagari = Hindi, Telugu script =
    Telugu, Latin = English. Used when the speech service does not say which language it heard."""
    counts = {"hi": 0, "te": 0, "en": 0}
    for ch in text:
        if "\u0900" <= ch <= "\u097f":
            counts["hi"] += 1
        elif "\u0c00" <= ch <= "\u0c7f":
            counts["te"] += 1
        elif ch.isascii() and ch.isalpha():
            counts["en"] += 1
    best = max(counts, key=counts.get)
    return best if counts[best] else None


def language_code(language) -> str | None:
    """Soniox/Deepgram report a Language; reduce it to its two-letter code ("hi-IN" -> "hi")."""
    raw = str(getattr(language, "value", language) or "").lower()
    return raw.split("-")[0] or None



def clean_code(raw) -> str | None:
    """A room code is 4 to 8 letters or digits. Returns it in capitals, or None when it is not valid."""
    code = "".join(c for c in str(raw or "").upper() if c.isalnum())
    return code if CODE_LENGTH[0] <= len(code) <= CODE_LENGTH[1] and code.isascii() else None


class RoomFull(Exception):
    pass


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


@dataclass(eq=False)
class Seat:
    lang: str = "en"  # the language this person speaks (one device: "language 1")
    hears: str | None = "hi"  # one device only: "language 2". None = learn it from the first other-language speech
    auto: bool = False  # one device only: work out from each sentence who is speaking
    headphones: bool = False  # True lets the person interrupt a translation; False keeps the microphone closed while it plays
    heard: str | None = None  # language detected in the latest sentence
    turn_target: str | None = None  # language the current sentence is being translated into
    voice: str | None = None  # language the voice was last set to
    playing_until: float = 0.0  # when the translated voice now playing to this person ends
    room: str | None = None
    talking: bool = False  # the person is speaking right now
    injector: Injector = field(default_factory=Injector)
    apply: object = None  # async callable(): point this seat's pipeline at its current language pair
    notify: object = None  # async callable(dict): send a message to this seat's page
    on_words: object = None  # called when new recognised words are added to `spoken`
    spoken: list = field(default_factory=list)  # recognised sentences of the current turn, not yet sent to translation


class Hub:
    """Who sits where. Pure bookkeeping: no audio, no network."""

    def __init__(self):
        self.rooms: dict[str, list[Seat]] = {}
        self.auto_available = False  # set by the app: can it tell from speech which language was spoken?

    def join(self, code: str, seat: Seat) -> None:
        seats = self.rooms.setdefault(code, [])
        if len(seats) >= 2 and seat not in seats:
            raise RoomFull(code)
        if seat not in seats:
            seats.append(seat)
        seat.room = code

    def leave(self, seat: Seat) -> list[Seat]:
        """Removes the seat. Returns the seats that are left in its room (to be told)."""
        code, seat.room = seat.room, None
        seats = self.rooms.get(code, [])
        if seat in seats:
            seats.remove(seat)
        if not seats:
            self.rooms.pop(code, None)
        return list(seats)

    def partner(self, seat: Seat) -> Seat | None:
        return next((s for s in self.rooms.get(seat.room, []) if s is not seat), None)

    def target(self, seat: Seat) -> str | None:
        """The language the current speech of this seat is translated into. None when it cannot be known yet."""
        if seat.room is not None:
            other = self.partner(seat)
            return other.lang if other else None
        if not seat.auto:
            return seat.hears
        spoken = seat.heard
        if spoken is None or spoken == seat.lang:
            return seat.hears  # language 1 was spoken: translate into language 2 (None until it is learned)
        return seat.lang  # language 2 (or any other language) was spoken: translate into language 1

    def blocked(self, seat: Seat) -> str | None:
        """Why a translation would be pointless: "alone" (nobody to hear it), "unknown" (language 2 is not
        known yet) or "same" (the same language on both sides)."""
        target = self.target(seat)
        if target is None:
            return "unknown" if seat.room is None else "alone"
        spoken = seat.lang if (seat.room is not None or not seat.auto or seat.heard is None) else seat.heard
        return "same" if target == spoken else None

    def state(self, seat: Seat) -> dict:
        other = self.partner(seat) if seat.room else None
        return {
            "type": "room",
            "room": seat.room,
            "partner": other is not None,
            "partner_lang": other.lang if other else None,
            "problem": self.blocked(seat),
            "hears": seat.hears,
            "heard": seat.heard,
            "auto": seat.auto,
            "auto_available": self.auto_available,
        }

    async def sync(self, seats) -> None:
        """Re-point the pipelines and tell the pages, after anyone joined, left or changed language."""
        for s in seats:
            if s.apply:
                await s.apply()
            if s.notify:
                await s.notify(self.state(s))

    async def publish(self, speaker: Seat, message: dict) -> None:
        """Send a message to the speaker's page and, in a room, to the other person's page."""
        seats = self.rooms.get(speaker.room) if speaker.room else [speaker]
        for s in seats or [speaker]:
            if s.notify:
                await s.notify({**message, "who": "me" if s is speaker else "peer"})


class Narrator(FrameProcessor):
    """Tells the pages what was said (kind="original", after speech recognition) and what it was translated into
    (kind="translation", after the translation). The pages show only what arrives here."""

    def __init__(self, seat: Seat, hub: Hub, kind: str, show_text: bool = True, **kwargs):
        super().__init__(**kwargs)
        self.seat, self.hub, self.kind, self.show_text = seat, hub, kind, show_text
        self._parts = []

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if self.kind == "original":
            if isinstance(frame, TranscriptionFrame) and frame.text.strip():
                text = frame.text.strip()
                spoken = self.seat.lang
                if self.seat.room is None and self.seat.auto:
                    spoken = language_code(getattr(frame, "language", None)) or script_language(text) or self.seat.lang
                    self.seat.heard = spoken
                    if self.seat.hears is None and spoken != self.seat.lang and spoken in SUPPORTED:
                        self.seat.hears = spoken  # learned the other person's language
                        logger.info(f"Learned the other language: {spoken}")
                logger.info(f"HEARD ({spoken}): {text if self.show_text else str(len(text.split())) + ' words'}")
                self.seat.spoken.append(text)
                if self.seat.on_words:
                    self.seat.on_words()
                await self.hub.publish(self.seat, {"type": "original", "lang": spoken, "text": text})
                if self.seat.room is None and self.seat.auto and self.seat.notify:
                    await self.seat.notify(self.hub.state(self.seat))
            elif isinstance(frame, InterimTranscriptionFrame) and frame.text.strip() and self.seat.notify:
                await self.seat.notify({"type": "interim", "text": frame.text.strip()})
        else:
            if isinstance(frame, LLMTextFrame):
                self._parts.append(frame.text)
            elif isinstance(frame, LLMFullResponseEndFrame):
                text = "".join(self._parts).strip()
                self._parts = []
                if text:
                    logger.info(f"TRANSLATED: {text if self.show_text else str(len(text.split())) + ' words'}")
                    await self.hub.publish(
                        self.seat,
                        {"type": "translation", "lang": self.seat.turn_target or self.hub.target(self.seat), "text": text},
                    )
            elif isinstance(frame, InterruptionFrame):
                self._parts = []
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

    ENDINGS = (".", "?", "!", "\u0964", "\u2026", "\"", ")")

    def __init__(
        self, seat: Seat, after_stop: float = 0.25, fallback: float = 1.1, patience: float = 1.2, extra: float = 0.0, max_hold: float = 4.0, **kwargs
    ):
        super().__init__(**kwargs)
        self.seat, self.after_stop, self.fallback, self.patience = seat, after_stop, fallback, patience
        self.extra = extra  # added to the wait after a pause when the speaker is not speaking English
        self.max_hold = max_hold  # longest to wait for words while the voice detector still says "speaking"
        self._timer = None
        self._speaking = False  # the voice detector says the person is talking right now
        self._last_words = 0.0
        seat.on_words = self._on_words

    def _on_words(self):
        self._last_words = asyncio.get_running_loop().time()
        self._arm(self.fallback)  # restart the "no more words" wait for every new piece

    def _finished(self) -> bool:
        text = " ".join(self.seat.spoken).strip()
        return bool(text) and text.endswith(self.ENDINGS)

    def _arm(self, delay: float):
        if self._timer:
            self._timer.cancel()
        self._timer = asyncio.get_running_loop().create_task(self._flush_after(delay))

    async def _flush_after(self, delay: float):
        try:
            await asyncio.sleep(delay)
            if not self._finished():
                await asyncio.sleep(self.patience)  # a sentence that stops mid-way: give the speaker time to go on
            loop = asyncio.get_running_loop()
            # Recognition for Hindi and Telugu can be seconds behind the voice. While the voice detector still says
            # the person is talking, silence from the recogniser is not the end of the sentence: keep waiting for
            # the stop (which arms its own timer), but not forever in case the stop never arrives.
            while self._speaking and loop.time() - self._last_words < self.max_hold:
                await asyncio.sleep(0.1)
        except asyncio.CancelledError:
            return
        await self.flush()

    async def flush(self):
        text = " ".join(self.seat.spoken).strip()
        self.seat.spoken.clear()
        if not text:
            return
        context = LLMContext()
        context.add_message({"role": "user", "content": text})
        await self.push_frame(LLMContextFrame(context))

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMContextFrame):
            return  # replaced by the request this processor builds from the recognised words
        if isinstance(frame, UserStartedSpeakingFrame):
            self._speaking = True
            if self._timer:
                self._timer.cancel()  # the speaker is talking again: hold the translation back
        elif isinstance(frame, UserStoppedSpeakingFrame):
            self._speaking = False
            self._arm(self.after_stop + (self.extra if self.seat.lang != "en" else 0.0))
        elif isinstance(frame, (CancelFrame, EndFrame)) and self._timer:
            self._timer.cancel()
        await self.push_frame(frame, direction)


class Gate(FrameProcessor):
    """Decides, for each sentence, which language it is translated into, and makes the voice speak that language.
    A translation nobody could hear (alone in a room, the same language on both sides, language 2 not known yet)
    is skipped, which also saves the free translation quota."""

    def __init__(self, seat: Seat, hub: Hub, **kwargs):
        super().__init__(**kwargs)
        self.seat, self.hub = seat, hub

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMContextFrame):
            reason = self.hub.blocked(self.seat)
            if reason:
                logger.info(f"Skipped a translation ({reason})")
                if self.seat.notify:
                    await self.seat.notify(self.hub.state(self.seat))
                return
            self.seat.turn_target = self.hub.target(self.seat)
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
    """Closes the microphone while a translated voice is playing on this person's speaker (and for a moment
    afterwards), so the microphone does not hear the translation and translate it again. This is what makes the
    app usable without headphones. With `seat.headphones` the microphone stays open and the person can interrupt.

    The audio is replaced by silence, not removed, so the speech service keeps receiving a steady stream."""

    def __init__(self, seat: Seat, clock=time.monotonic, **kwargs):
        super().__init__(**kwargs)
        self.seat, self._clock = seat, clock

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if (
            isinstance(frame, InputAudioRawFrame)
            and not self.seat.headphones
            and self._clock() < self.seat.playing_until + ECHO_TAIL_SECS
        ):
            frame = InputAudioRawFrame(
                audio=b"\x00" * len(frame.audio), sample_rate=frame.sample_rate, num_channels=frame.num_channels
            )
        await self.push_frame(frame, direction)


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
        self._muted = False  # the listener started talking: drop the rest of the sentence they interrupted

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, UserStartedSpeakingFrame):
            self.seat.talking = True
        elif isinstance(frame, UserStoppedSpeakingFrame):
            self.seat.talking = False
            self._stopped_at = self._clock()

        if isinstance(frame, self.SOUND):
            listener = self.hub.partner(self.seat) if self.seat.room else None
            if self.seat.room is not None:
                if isinstance(frame, TTSStartedFrame):
                    self._muted = bool(listener and listener.talking)  # a new sentence: play it unless they talk
                elif listener and listener.talking:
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
                if self._on_delivered:
                    self._on_delivered()
                if self._stopped_at is not None:
                    secs, self._stopped_at = self._clock() - self._stopped_at, None
                    if self._on_latency:
                        await self._on_latency(secs)
            if self.seat.room is not None:
                return
        await self.push_frame(frame, direction)
