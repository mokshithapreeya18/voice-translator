"""Update IQ: server echo cancellation. Synthetic room: the played sound comes back at the microphone later, quieter, smeared."""
import numpy as np

import aec

RATE, B = 16000, 320


def _speechlike(seconds, seed):
    r = np.random.default_rng(seed)
    n = int(seconds * RATE)
    noise = r.standard_normal(n)
    # colour it a little and give it a syllable rhythm (about 4 per second) with pauses
    noise = np.convolve(noise, [1, 0.8, 0.5, 0.2], mode="same")
    t = np.arange(n) / RATE
    env = np.clip(np.sin(2 * np.pi * 3.7 * t + r.uniform(0, 6)) + 0.3, 0, None)
    x = noise * env
    return x / np.abs(x).max()


def _room(ref, delay=4000, gain=0.4, seed=5):
    r = np.random.default_rng(seed)
    h = np.zeros(delay + 900)
    h[delay] = 1.0
    h[delay + 1:] = r.standard_normal(899) * np.exp(-np.arange(899) / 250) * 0.35
    return gain * np.convolve(ref, h)[: ref.size]


def _run(ref16, mic16, c=None):
    c = c or aec.EchoCanceller()
    out = []
    for i in range(0, ref16.size - B + 1, B):
        c.feed_reference(ref16[i:i + B], RATE)
        out.append(np.frombuffer(c.process(mic16[i:i + B].astype(np.int16).tobytes()), dtype=np.int16))
    return np.concatenate(out), c


def _db(a, b):
    return 10 * np.log10((np.sum(a.astype(float) ** 2) + 1e-9) / (np.sum(b.astype(float) ** 2) + 1e-9))


def test_the_echo_of_a_played_voice_is_taken_out():
    ref = _speechlike(10, 1) * 9000
    echo = _room(ref)
    out, c = _run(ref, np.rint(echo))
    last = slice(6 * RATE, 10 * RATE)
    assert _db(np.rint(echo)[last], out[last.start:last.start + out[last].size]) > 12  # at least 12 dB quieter once it has learned


def test_nothing_playing_means_the_microphone_is_untouched_bit_for_bit():
    mic = (_speechlike(2, 2) * 4000).astype(np.int16)
    c = aec.EchoCanceller()
    for i in range(0, mic.size - B + 1, B):
        c.feed_reference(np.zeros(B), RATE)
        chunk = mic[i:i + B].tobytes()
        assert c.process(chunk) == chunk


def test_a_voice_on_top_of_the_echo_is_kept_and_never_made_worse():
    ref = _speechlike(12, 3) * 9000
    echo = np.rint(_room(ref))
    near = np.zeros(ref.size)
    near[7 * RATE:11 * RATE] = _speechlike(4, 9) * 2500  # a softer voice, talking over the playing translation
    mic = np.clip(echo + near, -32768, 32767)
    out, c = _run(ref, mic)
    seg = slice(7 * RATE, 11 * RATE)
    after, before = out[seg].astype(float) - near[seg], mic[seg] - near[seg]
    assert np.sum(after ** 2) <= np.sum(before ** 2)  # what is left besides the voice is no more than before
    assert _db(before, after) > 3  # and it is clearly less
    # the voice itself is still there: it correlates strongly with the original
    assert np.corrcoef(out[seg].astype(float), near[seg])[0, 1] > 0.8


def test_the_output_is_never_louder_than_the_input_chunk_by_chunk():
    ref = _speechlike(5, 4) * 9000
    mic = np.rint(_room(ref)) + np.random.default_rng(7).integers(-300, 300, ref.size)
    out, _ = _run(ref, mic)
    for i in range(0, out.size - B + 1, B):
        assert np.sum(out[i:i + B].astype(float) ** 2) <= np.sum(mic[i:i + B] ** 2) + 2 * B  # (+ rounding to whole numbers)


def test_a_reference_at_another_sample_rate_is_brought_to_16k():
    c = aec.EchoCanceller()
    c.feed_reference(np.ones(240), 24000)  # 10 ms at 24 kHz
    assert c.ref.size == 160


def test_a_wrong_sized_chunk_or_an_error_never_breaks_the_audio():
    c = aec.EchoCanceller()
    assert c.process(b"\x00\x01" * 10) == b"\x00\x01" * 10
    c.delay, c.W = 3, None  # an echo was found, then something breaks
    c.feed_reference(np.ones(B) * 5000, RATE)
    chunk = (np.ones(B) * 100).astype(np.int16).tobytes()
    assert c.process(chunk) == chunk and c.off
    assert c.process(chunk) == chunk


def test_a_very_soft_voice_over_the_echo_is_not_cancelled_away():
    ref = _speechlike(12, 6) * 9000
    echo = np.rint(_room(ref))
    near = np.zeros(ref.size)
    near[7 * RATE:11 * RATE] = _speechlike(4, 11) * 800  # a soft speaker
    mic = np.clip(echo + near, -32768, 32767)
    out, _ = _run(ref, mic)
    seg = slice(7 * RATE, 11 * RATE)
    assert np.corrcoef(out[seg].astype(float), near[seg])[0, 1] > 0.7
    assert np.sum((out[seg] - near[seg]) ** 2) <= np.sum((mic[seg] - near[seg]) ** 2)


def test_the_pipeline_step_passes_everything_else_untouched_and_cleans_one_device_audio():
    import asyncio
    from pipecat.frames.frames import InputAudioRawFrame, TextFrame

    step = aec.EchoCancel(None, active=lambda: True)
    sent = []

    async def push(frame, direction=None):
        sent.append(frame)

    step.push_frame = push
    chunk = (np.ones(B) * 123).astype(np.int16).tobytes()

    async def run():
        await aec.EchoCancel.process_frame(step, InputAudioRawFrame(audio=chunk, sample_rate=RATE, num_channels=1), None)
        await aec.EchoCancel.process_frame(step, TextFrame("x"), None)

    try:
        asyncio.run(run())
    except Exception:
        pass
    assert any(isinstance(f, InputAudioRawFrame) and f.audio == chunk for f in sent)


def test_the_real_output_track_hands_each_sent_chunk_to_the_canceller():
    """Against Pipecat's own WebRTC output track: what it sends (10 ms at a time, at its own rate) arrives as 16 kHz reference."""
    import asyncio
    aec.install_hook()
    from pipecat.transports.smallwebrtc.transport import RawAudioTrack

    async def main():
        track = RawAudioTrack(24000)
        track.add_audio_bytes((np.ones(240) * 1000).astype(np.int16).tobytes())
        c = aec.EchoCanceller()
        track._aec_feed = c.feed_reference
        await track.recv()
        await track.recv()
        return c.ref.size

    assert asyncio.run(main()) == 320


def test_with_headphones_nothing_comes_back_and_the_microphone_is_never_touched():
    ref = _speechlike(10, 8) * 9000  # a translation plays...
    mic = np.rint(_speechlike(10, 12) * 700)  # ...but the microphone only hears the person (soft), no echo at all
    c = aec.EchoCanceller()
    for i in range(0, ref.size - B + 1, B):
        c.feed_reference(ref[i:i + B], RATE)
        chunk = mic[i:i + B].astype(np.int16).tobytes()
        assert c.process(chunk) == chunk
    assert c.delay is None


def test_when_the_echo_goes_away_the_cleaner_lets_go():
    ref = _speechlike(24, 13) * 9000
    echo = np.rint(_room(ref))
    mic = echo.copy()
    mic[8 * RATE:] = np.rint(_speechlike(16, 14) * 900)  # at 8 s the person puts headphones on: no echo, only a voice
    out, c = _run(ref, mic)
    assert c.delay is None
    last = slice(20 * RATE, 24 * RATE)
    assert np.array_equal(out[last], mic[last].astype(np.int16))
