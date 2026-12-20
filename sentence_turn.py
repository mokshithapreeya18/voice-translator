"""Decide that the speaker is done, differently depending on WHERE they paused and WHO is speaking.

- A pause right after a finished sentence ("... for each case.") -> translate almost at once.
- A pause in the middle of a sentence ("I wrote a report, um ...") -> wait a bit longer, they are not done.
- The mid-sentence wait adapts to the speaker: if this person usually resumes after 0.3 s the wait shrinks,
  if they hesitate longer it grows (always inside the limits of the chosen pace).
The speech-to-text service adds the punctuation, so the last character tells us which kind of pause it was."""
import time
import unicodedata
from collections import deque

from pipecat.turns.user_stop.speech_timeout_user_turn_stop_strategy import SpeechTimeoutUserTurnStopStrategy

SENTENCE_ENDS = (".", "?", "!", "\u0964", "\u2026", "\u3002")  # . ? ! danda ... full stop
_CLOSERS = "\"'\u201d\u2019)]} "

# seconds of silence: mid = start value for a pause inside a sentence, floor/cap = limits when adapting,
# end = wait after a finished sentence
# hold = wait after a pause that clearly is not finished (the last word is "and", "because", a comma ...)
PACES = {
    "fast": dict(mid=0.55, floor=0.40, cap=1.0, end=0.20, hold=1.4),
    "normal": dict(mid=0.70, floor=0.50, cap=1.5, end=0.30, hold=2.2),
    "patient": dict(mid=1.10, floor=0.80, cap=3.0, end=0.50, hold=3.5),
    # For stuttering, speech blocks, slow or effortful speech: it never rushes the speaker.
    "support": dict(mid=2.50, floor=2.00, cap=6.0, end=1.50, hold=8.0),
}
DEFAULT_PACE = "normal"


# Typical speaking speed, in letters per second of speech (a rough guess for conversation, not a measurement).
REF_CHARS_PER_SEC = 14.0
MIN_TEMPO_FACTOR, MAX_TEMPO_FACTOR = 0.8, 3.0
MAX_HOLD_SECS = 12.0


def speech_chars(text: str) -> int:
    """Letters and digits (also Indian-script vowel signs), without spaces and punctuation."""
    return sum(1 for c in text if unicodedata.category(c)[0] in "LMN")


def ends_sentence(text: str) -> bool:
    return text.rstrip(_CLOSERS).endswith(SENTENCE_ENDS)


# Words a speaker rarely ends a thought on. A pause right after one means "I am thinking, more is coming".
# English, Hindi and Telugu (a short list of joining words only).
UNFINISHED_WORDS = frozenset(
    """and but or so because if that which who when while although though then also as than
    to of in on at for with from by about into the a an my our your his her their its this these those
    is are was were will would can could should i we you they he she um uh umm hmm er like
    और लेकिन पर या कि क्योंकि तो जो में से को का की के ने भी तथा परंतु अगर जब फिर
    మరియు కాని కానీ లేదా ఎందుకంటే అని అయితే""".split()
)
_TRIM = "\"'\u201c\u201d\u2018\u2019()[]{}.!?\u0964\u2026,;:\u060c"


def ends_unfinished(text: str) -> bool:
    """True when the text clearly stops in the middle of a thought: a comma, or a joining word."""
    stripped = text.rstrip(_CLOSERS)
    if not stripped or ends_sentence(stripped):
        return False
    if stripped.endswith((",", ";", ":", "\u060c")):
        return True
    words = stripped.split()
    return bool(words) and words[-1].strip(_TRIM).lower() in UNFINISHED_WORDS


class SentenceAwareStopStrategy(SpeechTimeoutUserTurnStopStrategy):
    def __init__(self, *, pace: str = DEFAULT_PACE, paces: dict | None = None, learn: bool = True, **kwargs):
        self._paces = paces or PACES
        self._pace_name = pace if pace in self._paces else DEFAULT_PACE
        super().__init__(user_speech_timeout=self._paces[self._pace_name]["mid"], **kwargs)
        self._learn = learn
        self._gaps: deque = deque(maxlen=12)  # how long this speaker's mid-sentence pauses lasted
        self._vad_stop_at = 0.0
        self._last_turn_text = ""
        self._tempo = None  # this speaker's speed, letters per second (smoothed over turns)
        self._span_start = None  # when the current turn's first speech began
        self._span_last_stop = None  # when its latest speech ended

    def tempo_factor(self) -> float:
        """How much longer than usual this speaker needs: slower talkers get a factor above 1, fast ones below."""
        if not self._tempo:
            return 1.0
        return min(MAX_TEMPO_FACTOR, max(MIN_TEMPO_FACTOR, REF_CHARS_PER_SEC / self._tempo))

    def _record_tempo(self, text: str) -> None:
        if self._span_start is not None and self._span_last_stop is not None:
            span = self._span_last_stop - self._span_start
            chars = speech_chars(text)
            if span > 0.8 and chars >= 12:  # too little speech to judge a speed from
                rate = chars / span
                self._tempo = rate if self._tempo is None else 0.6 * self._tempo + 0.4 * rate
        self._span_start = None
        self._span_last_stop = None

    def set_pace(self, pace: str) -> None:
        self._pace_name = pace if pace in self._paces else DEFAULT_PACE
        self._user_speech_timeout = self.mid_wait()

    def mid_wait(self) -> float:
        """How long to wait after a pause inside a sentence.

        Starts from the chosen pace, scaled by how fast this speaker talks (a slow talker gets more time from the
        first turn on). Then it learns from real pauses: raised at once when the speaker was cut off (being cut off
        is the costly mistake), lowered only after seeing a few of their pauses."""
        p = self._paces[self._pace_name]
        base = min(p["cap"], max(p["floor"], p["mid"] * self.tempo_factor()))
        if not (self._learn and self._gaps):
            return base
        recent_need = 1.25 * max(list(self._gaps)[-2:])
        if len(self._gaps) < 3:
            return min(p["cap"], max(base, recent_need))  # too few pauses seen: only ever raise
        ordered = sorted(self._gaps)
        p90 = ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))]
        return min(p["cap"], max(p["floor"], 1.25 * p90, recent_need))

    async def handle_user_turn_stopped(self):
        self._last_turn_text = self._text
        self._record_tempo(self._text)
        await super().handle_user_turn_stopped()

    async def _handle_vad_user_started_speaking(self, frame):
        if self._span_start is None:
            self._span_start = time.monotonic()
        if self._vad_stop_at:
            gap = time.monotonic() - self._vad_stop_at
            text = self._text or self._last_turn_text
            # They resumed soon after a pause that did not end a sentence: that is how long this speaker pauses.
            if 0.15 < gap < 2.5 and text and not ends_sentence(text):
                self._gaps.append(gap)
            self._vad_stop_at = 0.0
        await super()._handle_vad_user_started_speaking(frame)

    async def _handle_vad_user_stopped_speaking(self, frame):
        self._vad_stop_at = self._span_last_stop = time.monotonic()
        self._user_speech_timeout = self.mid_wait()
        await super()._handle_vad_user_stopped_speaking(frame)

    async def _handle_transcription(self, frame):
        await super()._handle_transcription(frame)
        # The words for the sentence we just heard arrive a moment after the speaker went quiet.
        if self._vad_user_speaking or not self._vad_stopped or self._user_speech_wait_done:
            return
        if not ends_sentence(self._text):
            if ends_unfinished(self._text):
                await self._hold_open()
            return
        remaining = self._paces[self._pace_name]["end"] - (time.monotonic() - self._vad_stop_at)
        if remaining >= self._user_speech_timeout:
            return  # no gain
        if self._user_speech_timeout_task:
            await self.task_manager.cancel_task(self._user_speech_timeout_task)
            self._user_speech_timeout_task = None
        if remaining <= 0:
            self._user_speech_wait_done = True
            await self._maybe_report_user_turn_stopped()
        else:
            self._user_speech_timeout_task = self.task_manager.create_task(
                self._user_speech_timeout_handler(remaining), f"{self}::_sentence_end_timeout_handler"
            )

    async def _hold_open(self) -> None:
        """The speaker stopped on a joining word or a comma: give them longer to carry on."""
        hold = min(MAX_HOLD_SECS, self._paces[self._pace_name]["hold"] * max(1.0, self.tempo_factor()))
        if hold <= self._user_speech_timeout:
            return
        remaining = hold - (time.monotonic() - self._vad_stop_at)
        if self._user_speech_timeout_task:
            await self.task_manager.cancel_task(self._user_speech_timeout_task)
            self._user_speech_timeout_task = None
        if remaining <= 0:
            self._user_speech_wait_done = True
            await self._maybe_report_user_turn_stopped()
        else:
            self._user_speech_timeout_task = self.task_manager.create_task(
                self._user_speech_timeout_handler(remaining), f"{self}::_hold_open_timeout_handler"
            )

    async def translate_now(self) -> bool:
        """The speaker pressed "Translate now": end the turn immediately. False if there is nothing to translate."""
        if not self._text.strip():
            return False
        if self._user_speech_timeout_task:
            await self.task_manager.cancel_task(self._user_speech_timeout_task)
            self._user_speech_timeout_task = None
        self._vad_user_speaking = False
        self._user_speech_wait_done = True
        self._stt_wait_done = True
        await self._maybe_report_user_turn_stopped()
        return True
