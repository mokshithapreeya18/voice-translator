"""Decide that the speaker is done, differently depending on WHERE they paused and WHO is speaking.

- A pause right after a finished sentence ("... for each case.") -> translate almost at once.
- A pause in the middle of a sentence ("I wrote a report, um ...") -> wait a bit longer, they are not done.
- The mid-sentence wait adapts to the speaker: if this person usually resumes after 0.3 s the wait shrinks,
  if they hesitate longer it grows (always inside the limits of the chosen pace).
The speech-to-text service adds the punctuation, so the last character tells us which kind of pause it was."""
import time
from collections import deque

from pipecat.turns.user_stop.speech_timeout_user_turn_stop_strategy import SpeechTimeoutUserTurnStopStrategy

SENTENCE_ENDS = (".", "?", "!", "\u0964", "\u2026", "\u3002")  # . ? ! danda ... full stop
_CLOSERS = "\"'\u201d\u2019)]} "

# seconds of silence: mid = start value for a pause inside a sentence, floor/cap = limits when adapting,
# end = wait after a finished sentence
PACES = {
    "fast": dict(mid=0.55, floor=0.40, cap=1.0, end=0.20),
    "normal": dict(mid=0.70, floor=0.50, cap=1.5, end=0.30),
    "patient": dict(mid=1.10, floor=0.80, cap=2.0, end=0.50),
}
DEFAULT_PACE = "normal"


def ends_sentence(text: str) -> bool:
    return text.rstrip(_CLOSERS).endswith(SENTENCE_ENDS)


class SentenceAwareStopStrategy(SpeechTimeoutUserTurnStopStrategy):
    def __init__(self, *, pace: str = DEFAULT_PACE, paces: dict | None = None, learn: bool = True, **kwargs):
        self._paces = paces or PACES
        self._pace_name = pace if pace in self._paces else DEFAULT_PACE
        super().__init__(user_speech_timeout=self._paces[self._pace_name]["mid"], **kwargs)
        self._learn = learn
        self._gaps: deque = deque(maxlen=12)  # how long this speaker's mid-sentence pauses lasted
        self._vad_stop_at = 0.0
        self._last_turn_text = ""

    def set_pace(self, pace: str) -> None:
        self._pace_name = pace if pace in self._paces else DEFAULT_PACE
        self._user_speech_timeout = self.mid_wait()

    def mid_wait(self) -> float:
        """Raise the wait at once when the speaker was cut off (being cut off is the costly mistake),
        lower it only after seeing a few of their pauses."""
        p = self._paces[self._pace_name]
        if not (self._learn and self._gaps):
            return p["mid"]
        recent_need = 1.25 * max(list(self._gaps)[-2:])
        if len(self._gaps) < 3:
            return min(p["cap"], max(p["mid"], recent_need))  # too few pauses seen: only ever raise
        ordered = sorted(self._gaps)
        p90 = ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))]
        return min(p["cap"], max(p["floor"], 1.25 * p90, recent_need))

    async def handle_user_turn_stopped(self):
        self._last_turn_text = self._text
        await super().handle_user_turn_stopped()

    async def _handle_vad_user_started_speaking(self, frame):
        if self._vad_stop_at:
            gap = time.monotonic() - self._vad_stop_at
            text = self._text or self._last_turn_text
            # They resumed soon after a pause that did not end a sentence: that is how long this speaker pauses.
            if 0.15 < gap < 2.5 and text and not ends_sentence(text):
                self._gaps.append(gap)
            self._vad_stop_at = 0.0
        await super()._handle_vad_user_started_speaking(frame)

    async def _handle_vad_user_stopped_speaking(self, frame):
        self._vad_stop_at = time.monotonic()
        self._user_speech_timeout = self.mid_wait()
        await super()._handle_vad_user_stopped_speaking(frame)

    async def _handle_transcription(self, frame):
        await super()._handle_transcription(frame)
        # The words for the sentence we just heard arrive a moment after the speaker went quiet.
        if self._vad_user_speaking or not self._vad_stopped or self._user_speech_wait_done:
            return
        if not ends_sentence(self._text):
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
