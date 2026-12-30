"""Proof that a person really spoke into the microphone (update JJ).

Why: a speech recogniser writes words out of anything it is given: a hum, a TV in the next room, a far-away voice, other people. Its confidence
number alone does not tell "a soft word" from "a guess made out of noise". So the sound itself is checked too, before words are allowed to become
a bubble and a translation. The Silero voice detector that already listens (no second model, no network) says for every 32 ms window how much it
sounds like a human voice; this keeps those answers for the last seconds, together with how loud the microphone really was at that moment
(measured before the soft-voice lift, so a lifted far voice does not look near).

Measured on generated sounds (qa/audio, tests/test_evidence.py): fans, hum, traffic, music, keyboard, clicks, claps, doors, breathing, laughing-like
bursts: Silero says "not a voice" for all of them at every level. Speech from a TV or other people IS a voice, so the level decides: the person at the
microphone is much louder than a room behind them.

`judge(text, confidence, now)` -> None (let it through) or a short reason why these words are not taken as what the person said."""
import os
from collections import deque

WINDOW = float(os.getenv("EVIDENCE_WINDOW", "12"))  # words are matched against the voice heard in the seconds before they arrived
VOICED = float(os.getenv("EVIDENCE_VOICED", "0.4"))  # a 32 ms window with at least this voice confidence counts as voice (the VAD itself asks 0.6: this is the lenient side)
MIN_VOICE_SECS = float(os.getenv("EVIDENCE_MIN_SECS", "0.25"))  # less voice than this in the window = nobody spoke
NEAR_PEAK = int(os.getenv("EVIDENCE_NEAR_PEAK", "1200"))  # the loudest voiced moment (16-bit peak, before any lift) of someone at the microphone reaches this; a voice from across the room or a TV behind does not
SURE_CONFIDENCE = float(os.getenv("EVIDENCE_SURE", "0.85"))  # a far voice is still translated when the recogniser is this sure ...
SURE_WORDS = int(os.getenv("EVIDENCE_SURE_WORDS", "3"))  # ... and it wrote at least this many words (a guess out of noise is short)
USUAL_FRACTION = float(os.getenv("EVIDENCE_USUAL_FRACTION", "0.2"))  # ... and at least this part of how loud the person usually is in this call (14 dB below is a different, farther voice)
RAW_KEEP = 700  # raw 20 ms levels kept (14 s)


class VoiceEvidence:
    def __init__(self, window: float = WINDOW):
        self.window = window
        self._raw: deque = deque()  # (time, peak) of the microphone before any lift
        self._voiced: deque = deque()  # (time, seconds) windows the voice detector called voice
        self.windows = 0  # how many windows were scored at all: 0 = the detector is not connected (tests, a failed start): then nothing is judged
        self.last_note = -1e9
        self.usual = 0.0  # how loud this person usually is at this microphone (the loudest voiced moment of recent accepted sentences, slowly forgotten)

    @property
    def active(self) -> bool:
        return self.windows > 0 and bool(self._raw)

    def raw(self, peak: int, now: float) -> None:
        self._raw.append((now, peak))
        while len(self._raw) > RAW_KEEP:
            self._raw.popleft()

    def window_scored(self, prob: float, secs: float, now: float) -> None:
        self.windows += 1
        if prob >= VOICED:
            self._voiced.append((now, secs))
        while self._voiced and now - self._voiced[0][0] > self.window:
            self._voiced.popleft()

    def proof(self, now: float):
        """(seconds of voice in the last WINDOW seconds, the loudest raw peak during those voiced moments)."""
        secs, loud = 0.0, 0
        voiced = [(t, s) for t, s in self._voiced if now - t <= self.window]
        for t, s in voiced:
            secs += s
        if voiced:
            starts = [(t - s - 0.05, t + 0.02) for t, s in voiced]
            for t, peak in self._raw:
                if peak > loud and any(a <= t <= b for a, b in starts):
                    loud = peak
        return secs, loud

    def judge(self, text: str, confidence, now: float):
        """None = take the words. "no_voice": nothing that sounds like a person was heard (the words came out of noise). "far_voice": a voice was heard but
        only quietly (across the room, a TV, other people) and the recogniser is not sure of what it wrote."""
        if not self.active:
            return None
        secs, loud = self.proof(now)
        sure = confidence is not None and confidence >= SURE_CONFIDENCE and len(text.split()) >= SURE_WORDS
        if secs < MIN_VOICE_SECS:
            return None if (sure and secs > 0) else "no_voice"
        if loud < max(NEAR_PEAK, USUAL_FRACTION * self.usual):
            return None if sure else "far_voice"  # (a TV behind them is much quieter than the person has been so far in this call)
        self.usual = max(float(loud), self.usual * 0.9)
        return None
