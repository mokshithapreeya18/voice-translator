"""Update IQ: echo cancellation on the server, for ONE device with speakers.

With speakers the microphone hears the translated voice that was just played. The browser removes most of it, but not while the person talks over it, and what is left
is written down by the recogniser together with the person's own words. Here the exact audio that was sent to the speaker is the reference: an adaptive filter learns
how that sound reaches the microphone (the delay and the room) and the learned echo is subtracted.

Safety first, because a soft voice must never be hurt:
- while nothing is being played, the microphone audio passes through unchanged, bit for bit;
- a chunk is only changed when the result has LESS energy than the original (the filter can never add sound);
- while the person talks over the voice the filter learns slowly, so their speech is not learned as echo;
- any error switches the cleaner off for the rest of the call and the audio goes on as it was.

How it works: a partitioned-block frequency-domain NLMS filter (the classic "PBFDAF"): 36 blocks of 20 ms, so an echo up to 0.72 s after the sound was sent is covered."""
from __future__ import annotations

import os

import numpy as np
from loguru import logger
from pipecat.frames.frames import InputAudioRawFrame
from pipecat.processors.frame_processor import FrameProcessor

RATE = 16000
BLOCK = 320  # 20 ms: the size of one chunk of microphone audio in this app
PARTS = 36  # how far back the played sound is kept, in blocks: 36 x 20 ms = 0.72 s (the longest delay that can be found)
USE = int(os.getenv("AEC_PARTS", "12"))  # once the delay is known the filter is only this long (12 x 20 ms): it learns much faster than a long one
MU_FAST = float(os.getenv("AEC_MU", "0.6"))  # learning speed while only the echo is heard
MU_SLOW = float(os.getenv("AEC_MU_TALK", "0.04"))  # ...and while the cancelling is poor (the person is talking, or the filter is still new)
DOUBLE_TALK = float(os.getenv("AEC_DOUBLE_TALK", "3.0"))  # the left-over this many times worse than its best (and over 40% of the microphone) = someone is talking over the echo
REF_FLOOR = 60.0  # rms of the played sound below which it is "nothing playing"
BACKLOG = RATE // 4  # never keep more than 0.25 s of waiting reference (keeps both clocks together)


class EchoCanceller:
    def __init__(self):
        self.prev_x = np.zeros(BLOCK)
        self.Xh = np.zeros((PARTS + USE, BLOCK + 1), dtype=np.complex128)  # the played sound of the last blocks, newest first
        self.W = np.zeros((PARTS, BLOCK + 1), dtype=np.complex128)
        self.delay = None  # blocks of delay between "sent to the speaker" and "heard by the microphone", once found (None = not known yet)
        self.ref_hist = np.zeros(RATE * 2)  # the last 2 s of played sound and microphone sound, to find that delay
        self.mic_hist = np.zeros(RATE * 2)
        self.since = 0
        self.misses = 0
        self.candidate = None
        self.lag = None
        self.ref = np.zeros(0, dtype=np.float64)
        self.ref_rms = np.zeros(PARTS)  # rms of the last PARTS reference blocks
        self.em_s = self.ee_s = 0.0  # microphone and left-over energy, smoothed over a few blocks
        self.rbest = 1.0  # the best (lowest) left-over / microphone ratio lately: the cancelling at its best
        self.stats = [0.0, 0.0, 0]  # microphone energy, output energy, chunks (while something plays)
        self.off = False

    def feed_reference(self, samples: np.ndarray, rate: int) -> None:
        """What was just sent to the speaker (16-bit mono). Called from the audio sender, in real time (it also sends silence)."""
        if self.off:
            return
        x = np.asarray(samples, dtype=np.float64).reshape(-1)
        if rate != RATE and x.size:
            n = max(1, int(round(x.size * RATE / rate)))
            x = np.interp(np.linspace(0, x.size - 1, n), np.arange(x.size), x)
        self.ref = np.concatenate([self.ref, x])
        if self.ref.size > BACKLOG + BLOCK:
            self.ref = self.ref[-(BACKLOG + BLOCK):]

    def _next_ref(self) -> np.ndarray:
        block = self.ref[:BLOCK]
        self.ref = self.ref[BLOCK:]
        if block.size < BLOCK:
            block = np.concatenate([block, np.zeros(BLOCK - block.size)])
        return block

    def playing(self) -> bool:
        return bool(self.ref_rms.max() > REF_FLOOR)

    def process(self, mic: bytes) -> bytes:
        """One 20 ms chunk of microphone audio in, the same chunk with the echo taken out. Never raises."""
        if self.off or len(mic) != BLOCK * 2:
            return mic
        try:
            return self._process(mic)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"ECHO CANCEL: switched off for this call ({type(e).__name__}: {e})")
            self.off = True
            return mic

    def _process(self, mic: bytes) -> bytes:
        d = np.frombuffer(mic, dtype=np.int16).astype(np.float64)
        x = self._next_ref()
        self.ref_rms = np.roll(self.ref_rms, 1)
        self.ref_rms[0] = float(np.sqrt(np.mean(x * x)))
        X = np.fft.rfft(np.concatenate([self.prev_x, x]))
        self.prev_x = x
        self.Xh = np.roll(self.Xh, 1, axis=0)
        self.Xh[0] = X
        self.ref_hist = np.concatenate([self.ref_hist[BLOCK:], x])
        self.mic_hist = np.concatenate([self.mic_hist[BLOCK:], d])
        if not self.playing():
            return mic  # nothing is playing: bit for bit the same audio
        self.since += 1
        if self.since >= 25:  # every half second while something plays: where is the echo?
            self.since = 0
            self._find_delay()
        if self.delay is None:
            return mic  # no echo has been found (headphones, or nothing comes back): the microphone is left exactly as it is
        n, first = USE, self.delay
        Xw = self.Xh[first:first + n]
        y = np.fft.irfft((self.W[:n] * Xw).sum(axis=0))[BLOCK:]
        e = d - y
        em, ee = float(np.dot(d, d)), float(np.dot(e, e))
        # learn fast while the cancelling is still poor or works well; slowly when it suddenly gets much worse than it has been (a voice on top of the echo)
        self.em_s = 0.8 * self.em_s + 0.2 * em
        self.ee_s = 0.8 * self.ee_s + 0.2 * ee
        r = self.ee_s / (self.em_s + 1.0)
        if self.em_s > 1e4:  # (not while the microphone is almost silent: the ratio means nothing then)
            self.rbest = min(self.rbest * 1.005, r, 1.0)
        talking = self.rbest < 0.3 and r > max(0.4, DOUBLE_TALK * self.rbest)  # only once the cancelling has worked: before that, learn at full speed
        mu = MU_SLOW if talking else MU_FAST
        E = np.fft.rfft(np.concatenate([np.zeros(BLOCK), e]))
        norm = (np.abs(Xw) ** 2).sum(axis=0) + 1e3
        grad = np.fft.irfft(np.conj(Xw) * E / norm, axis=1)
        grad[:, BLOCK:] = 0.0
        self.W[:n] += mu * np.fft.rfft(grad, axis=1)
        self.stats[0] += em
        self.stats[2] += 1
        if ee >= em:  # never add sound: keep the original
            self.stats[1] += em
            return mic
        self.stats[1] += ee
        return np.clip(np.rint(e), -32768, 32767).astype(np.int16).tobytes()

    def _find_delay(self) -> None:
        """Cross-correlate the last second of microphone sound with the played sound (phase transform: a sharp peak for broadband sound) to find the delay."""
        N, L, M = RATE, PARTS * BLOCK, 32768
        r, m = self.ref_hist[-(N + L):], self.mic_hist[-N:]
        if r.size < N + L or np.sqrt(np.mean(m * m)) < 5.0:
            return
        R, Mm = np.fft.rfft(r, M), np.fft.rfft(m, M)
        cross = R * np.conj(Mm)
        c = np.fft.irfft(cross / (np.abs(cross) + 1e-6), M)[: L + 1]
        k = int(np.argmax(c))
        peak, typical = float(c[k]), float(np.median(np.abs(c)) + 1e-9)
        if peak < 20.0 * typical:  # (measured: a real echo scores 50 to 80, chance matches 7 to 15)
            self.misses += 1
            self.candidate = None
            if self.delay is not None and self.misses >= 10:  # about 5 s of playing with no echo at all (headphones were put on): back to "leave the microphone alone"
                self.delay, self.lag = None, None
                self.W[:] = 0.0
                logger.info("ECHO CANCEL: no echo any more (headphones?): the microphone is left as it is")
            return  # no clear echo in this second
        lag = L - k  # samples
        blocks = max(0, lag // BLOCK - 1)
        blocks = min(blocks, PARTS - 1)
        previous, self.candidate = self.candidate, blocks
        if previous is None or abs(previous - blocks) > 1:
            return  # a delay is only believed when two checks in a row agree
        self.misses = 0
        if self.delay is None or abs(blocks - self.delay) > 1:
            self.W[:] = 0.0  # the echo moved: learn it again from the new place
            self.delay = blocks
            self.lag = lag
            logger.info(f"ECHO CANCEL: the voice reaches the microphone about {lag * 1000 // RATE} ms after it is sent")

    def reduction_db(self) -> float:
        """How much quieter the microphone got, in dB, over the time something was playing (0 = no change)."""
        mic, out, n = self.stats
        return 0.0 if n == 0 or out <= 0 or mic <= 0 else 10.0 * float(np.log10(mic / out))


_HOOKED = False


def install_hook() -> None:
    """The WebRTC output track sends audio in real time, 10 ms at a time (silence too). Each chunk is also handed to `track._aec_feed`, if one is set."""
    global _HOOKED
    if _HOOKED:
        return
    from pipecat.transports.smallwebrtc.transport import RawAudioTrack

    original = RawAudioTrack.recv

    async def recv(self):
        frame = await original(self)
        feed = getattr(self, "_aec_feed", None)
        if feed is not None:
            try:
                feed(frame.to_ndarray().reshape(-1), frame.sample_rate)
            except Exception:  # noqa: BLE001
                self._aec_feed = None
        return frame

    RawAudioTrack.recv = recv
    _HOOKED = True


ENABLED = os.getenv("SERVER_AEC", "1") != "0"


class EchoCancel(FrameProcessor):
    """First step after the microphone. Only for one device without headphones (`active()`); everything else passes untouched."""

    def __init__(self, transport=None, active=None, **kwargs):
        super().__init__(**kwargs)
        self.cancel = EchoCanceller()
        self.transport = transport
        self.active = active or (lambda: True)
        self._n = 0
        self._logged = 0.0
        if ENABLED and transport is not None:
            try:
                install_hook()
            except Exception as e:  # noqa: BLE001
                logger.warning(f"ECHO CANCEL: not available ({type(e).__name__})")
                self.cancel.off = True

    def _attach(self) -> None:
        try:
            track = getattr(self.transport.output(), "_audio_output_track", None)
        except Exception:  # noqa: BLE001
            track = None
        if track is not None and getattr(track, "_aec_feed", None) != self.cancel.feed_reference:
            track._aec_feed = self.cancel.feed_reference

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if ENABLED and not self.cancel.off and isinstance(frame, InputAudioRawFrame) and frame.num_channels == 1 and frame.sample_rate == RATE:
            self._n += 1
            if self._n % 25 == 1 and self.transport is not None:
                self._attach()  # the output track is made when the call connects (and again after a reconnect)
            try:
                on = bool(self.active())
            except Exception:  # noqa: BLE001
                on = False
            if on:
                cleaned = self.cancel.process(frame.audio)
                if cleaned is not frame.audio:
                    frame = InputAudioRawFrame(audio=cleaned, sample_rate=frame.sample_rate, num_channels=1)
                if self.cancel.stats[2] and self.cancel.stats[2] % 500 == 0 and self.cancel.stats[2] != self._logged:
                    self._logged = self.cancel.stats[2]
                    logger.info(f"ECHO CANCEL: while a translation played, the microphone got {self.cancel.reduction_db():.1f} dB quieter ({self.cancel.stats[2]} chunks)")
        await self.push_frame(frame, direction)
