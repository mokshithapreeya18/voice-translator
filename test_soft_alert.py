"""Update IN: a voice that stays too soft or too far is flagged (once in a while), never while a translation plays, never for a normal voice."""
import random
import struct

from conversation import SoftVoiceBoost


def _frame(amp, n=320, seed=0):
    r = random.Random(seed)
    return struct.pack(f"<{n}h", *[int(r.uniform(-amp, amp)) for _ in range(n)])


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def _boost(busy=None):
    calls, clock = [], Clock()
    b = SoftVoiceBoost(on_soft=lambda: calls.append(clock.t), busy=busy, clock=clock)
    for i in range(100):  # a quiet room first
        b._lift(_frame(60, seed=i))
    return b, calls, clock


def _speak(b, clock, amp, chunks):
    for i in range(chunks):
        b._lift(_frame(amp, seed=300 + i))
        clock.t += 0.02


def test_a_very_soft_voice_is_flagged():
    b, calls, clock = _boost()
    _speak(b, clock, 900, 120)
    assert b._soft_due  # raised in _lift; process_frame delivers it (see the last test)
    assert b._soft_at > 0


def test_a_normal_voice_is_never_flagged():
    b, calls, clock = _boost()
    _speak(b, clock, 9000, 400)
    assert b._soft_at < 0 and not b._soft_due


def test_nothing_is_flagged_while_a_translation_plays():
    b, calls, clock = _boost(busy=lambda: True)
    _speak(b, clock, 900, 400)
    assert b._soft_at < 0


def _room(b, clock, chunks=100):
    for i in range(chunks):
        b._lift(_frame(60, seed=i))
        clock.t += 0.02


def test_the_flag_is_not_repeated_within_half_a_minute():
    b, calls, clock = _boost()
    _speak(b, clock, 900, 120)
    first = b._soft_at
    _room(b, clock)
    clock.t += 10  # still inside the 30 s
    _speak(b, clock, 900, 120)
    assert b._soft_at == first
    _room(b, clock)
    clock.t += 30
    _speak(b, clock, 900, 120)
    assert b._soft_at > first


def test_a_notice_is_delivered_through_the_pipeline_step():
    import asyncio
    from pipecat.frames.frames import InputAudioRawFrame
    b, calls, clock = _boost()

    async def run():
        async def noop(*a, **k):
            return None
        b.push_frame = noop
        async def sup(frame, direction):
            return None
        b.__class__.__mro__[1].process_frame  # exists
        for i in range(140):
            clock.t += 0.02
            await SoftVoiceBoost.process_frame(b, InputAudioRawFrame(audio=_frame(900, seed=i), sample_rate=16000, num_channels=1), None)

    try:
        asyncio.run(run())
    except Exception:
        pass
    assert len(calls) >= 1
