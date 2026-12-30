"""Test audio for the noise tests: real speech clips (made once by make_speech.py) and generated room sounds. 16 kHz, 16-bit mono."""
import os, wave
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
SR = 16000

def load_speech(name: str) -> np.ndarray:
    wav = os.path.join(HERE, name + ".wav")
    if not os.path.exists(wav):
        import av
        out = []
        with av.open(os.path.join(HERE, name + ".mp3")) as c:
            rs = av.AudioResampler(format="s16", layout="mono", rate=SR)
            for f in c.decode(audio=0):
                for g in rs.resample(f):
                    out.append(g.to_ndarray().reshape(-1))
        x = np.concatenate(out).astype(np.int16)
        with wave.open(wav, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(x.tobytes())
    with wave.open(wav) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)

def rms(x): return float(np.sqrt(np.mean(np.square(x))) + 1e-9)

def normalise(x, dbfs):
    return x * (10 ** (dbfs / 20) * 32768 / rms(x))

def white(n, rng): return rng.standard_normal(n).astype(np.float32)
def pink(n, rng):
    f = np.fft.rfft(rng.standard_normal(n)); k = np.arange(len(f)); k[0] = 1
    return np.fft.irfft(f / np.sqrt(k), n).astype(np.float32)
def brown(n, rng):
    x = np.cumsum(rng.standard_normal(n)); x -= np.linspace(x[0], x[-1], n); return x.astype(np.float32)
def fan_hum(n, rng):
    t = np.arange(n) / SR; x = sum(np.sin(2 * np.pi * f * t) / (i + 1) for i, f in enumerate((50, 100, 150, 200, 300)))
    return (x + 0.3 * pink(n, rng) / pink(n, rng).std()).astype(np.float32)
def clicks(n, rng, per_sec=3):
    x = np.zeros(n, np.float32)
    for p in rng.integers(0, n - 400, int(per_sec * n / SR)):
        x[p:p + 300] += rng.standard_normal(300) * np.exp(-np.arange(300) / 40)
    return x
def door_slam(n, rng):
    x = np.zeros(n, np.float32); p = n // 3; m = min(n - p, SR // 2)
    x[p:p + m] = rng.standard_normal(m) * np.exp(-np.arange(m) / 1800); return x
def clap(n, rng): 
    x = np.zeros(n, np.float32)
    for p in (n // 4, n // 4 + 3000, n // 2):
        m = 1500; x[p:p + m] += rng.standard_normal(m) * np.exp(-np.arange(m) / 250)
    return x
def music(n, rng):
    t = np.arange(n) / SR; x = np.zeros(n)
    for i, (f0, d) in enumerate(((261.6, 0), (329.6, 0), (392.0, 0), (523.3, 1.0))):
        x += sum(np.sin(2 * np.pi * f0 * h * t + i) / h for h in range(1, 6)) * (np.sin(np.pi * ((t + d) % 2) / 2) ** 2)
    return x.astype(np.float32)
def typing(n, rng): return clicks(n, rng, 7)
def traffic(n, rng): 
    x = brown(n, rng); t = np.arange(n) / SR; return (x * (0.6 + 0.4 * np.sin(2 * np.pi * 0.25 * t))).astype(np.float32)
def laugh_like(n, rng):  # periodic noise bursts, 5 per second
    t = np.arange(n) / SR; return (pink(n, rng) * (np.sin(2 * np.pi * 5 * t) > 0.3)).astype(np.float32)
def breath(n, rng):
    t = np.arange(n) / SR; return (pink(n, rng) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.3 * t)) ** 2).astype(np.float32)
def speech_babble(n, rng, names=("en", "en2", "es", "hi", "te")):
    x = np.zeros(n, np.float32)
    for nm in names:
        s = load_speech(nm); s = np.tile(s, n // len(s) + 1)[:n]; x += normalise(s, -30)
    return x

NOISES = {"white": white, "pink": pink, "brown": brown, "fan": fan_hum, "clicks": clicks, "door": door_slam, "clap": clap,
          "music": music, "typing": typing, "traffic": traffic, "laugh_like": laugh_like, "breath": breath}

def to_bytes(x): return np.clip(x, -32768, 32767).astype(np.int16).tobytes()

def mix(speech, noise_name, snr_db, seconds=6.0, lead=1.5, seed=1):
    """Speech starts after `lead` seconds over a steady room sound; snr_db = speech level above the noise level."""
    rng = np.random.default_rng(seed); n = int(seconds * SR)
    bed = normalise(NOISES[noise_name](n, rng), -45) if noise_name else np.zeros(n, np.float32)
    s = normalise(speech, -45 + snr_db)
    out = bed.copy(); a = int(lead * SR); out[a:a + len(s)] += s[: n - a]
    return out, (a, min(n, a + len(s)))
