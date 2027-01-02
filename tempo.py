"""Update KU: speak faster without changing the pitch, for ANY voice (every language, every speech service).

Why: a translated voice often lasts longer than the speech it answers. In a long stretch of speech the voice then falls further
behind with every sentence. Only some voice services have a speed setting, so the speed-up is done here on the audio itself
(WSOLA: short overlapping pieces of the sound are cut out and joined again, so the words get shorter and the voice keeps its pitch).
Streaming: feed it the audio as it arrives, it gives back what is ready; `flush` at the end of a sentence gives back the rest.
"""

import numpy as np


class Tempo:
    def __init__(self, speed: float, sample_rate: int):
        self.speed = max(1.0, float(speed))
        self.win = max(64, int(sample_rate * 0.030) // 2 * 2)  # 30 ms pieces
        self.hop = self.win // 2  # 50% overlap on the way out
        self.tol = max(8, int(sample_rate * 0.008))  # how far a piece may slide to find the best join
        self.ana = self.hop * self.speed  # how far the input moves for each output hop
        self.window = np.hanning(self.win + 2)[1:-1].astype(np.float32)
        self.buf = np.zeros(0, np.float32)
        self.base = 0  # input sample number of buf[0]
        self.pos = float(self.tol)  # next natural position in the input
        self.follow = None  # what naturally follows the last piece (the target for the next join)
        self.acc = np.zeros(self.win, np.float32)  # output being built (overlap-add)
        self.first = True

    def push(self, pcm: bytes) -> bytes:
        self.buf = np.concatenate([self.buf, np.frombuffer(pcm[: len(pcm) & ~1], np.int16).astype(np.float32)])
        return self._run(final=False)

    def flush(self) -> bytes:
        out = self._run(final=True)
        rest = self.acc[: self.hop] if not self.first else np.zeros(0, np.float32)
        self.buf = np.zeros(0, np.float32)
        return out + np.clip(rest, -32768, 32767).astype(np.int16).tobytes()

    def _run(self, final: bool) -> bytes:
        out = []
        while True:
            start = int(round(self.pos)) - self.base
            if start + self.tol + self.hop + self.win > len(self.buf):
                break
            lo = max(0, start - self.tol)
            if self.first or self.follow is None:
                k = start
            else:
                seg = self.buf[lo : start + self.tol + self.win]
                corr = np.correlate(seg, self.follow, mode="valid")
                k = lo + int(np.argmax(corr))
            piece = self.buf[k : k + self.win] * self.window
            self.acc[: self.win] += piece
            out.append(self.acc[: self.hop].copy())
            self.acc = np.concatenate([self.acc[self.hop :], np.zeros(self.hop, np.float32)])
            self.follow = self.buf[k + self.hop : k + self.hop + self.win].copy()
            self.first = False
            self.pos += self.ana
        # forget input that can no longer be used
        keep_from = max(0, int(round(self.pos)) - self.base - self.tol)
        if keep_from > 0:
            self.buf = self.buf[keep_from:]
            self.base += keep_from
        if not out:
            return b""
        return np.clip(np.concatenate(out), -32768, 32767).astype(np.int16).tobytes()
