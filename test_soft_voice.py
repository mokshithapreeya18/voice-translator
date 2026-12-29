"""Update IC: soft voices are lifted; quiet rooms and loud voices are left alone."""
import random
import struct

from conversation import SoftVoiceBoost, frame_peak


def _frame(amp, n=320, seed=0):
    r = random.Random(seed)
    return struct.pack(f"<{n}h", *[int(r.uniform(-amp, amp)) for _ in range(n)])


def _run(noise_amp, voice_amp, frames=200):
    b = SoftVoiceBoost.__new__(SoftVoiceBoost)
    b._noise, b._level, b._gain = 0.0, 0.0, 1.0
    for i in range(100):  # a quiet room first
        b._lift(_frame(noise_amp, seed=i))
    peaks = []
    for i in range(frames):
        peaks.append(frame_peak(b._lift(_frame(voice_amp, seed=500 + i))))
    return peaks, b


def test_a_soft_voice_is_lifted_but_not_beyond_the_limit():
    peaks, b = _run(60, 900)
    assert peaks[-1] > 3 * 900 * 0.9
    assert peaks[-1] <= 900 * 6.01
    assert max(peaks) < 32768


def test_a_loud_voice_is_left_alone():
    peaks, _ = _run(60, 12000)
    assert peaks[-1] == frame_peak(_frame(12000, seed=699))


def test_a_quiet_room_is_not_turned_into_hiss():
    b = SoftVoiceBoost.__new__(SoftVoiceBoost)
    b._noise, b._level, b._gain = 0.0, 0.0, 1.0
    for i in range(300):
        out = b._lift(_frame(80, seed=i))
    assert frame_peak(out) <= 80
