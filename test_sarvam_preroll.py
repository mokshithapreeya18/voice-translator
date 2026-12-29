"""Update IB: the first word said before the voice detector reacts is not lost with Sarvam's manual turns."""
import asyncio

from pipecat.frames.frames import VADUserStartedSpeakingFrame, VADUserStoppedSpeakingFrame

import bot


def _service():
    svc = bot.sarvam_realtime_class()(api_key="x", endpointing="manual")
    events = []
    svc._sample_rate = 16000
    svc._is_websocket_open = lambda: True

    async def send_json(payload, *a, **k):
        events.append(payload.get("event") if isinstance(payload, dict) else payload)
        return True

    async def send_chunk(chunk):
        events.append(("audio", len(chunk)))

    async def flush():
        return None

    svc._send_json, svc._send_audio_chunk, svc._flush_audio_buffer = send_json, send_chunk, flush
    return svc, events


async def _feed(svc, n_chunks):
    size = svc._chunk_size_bytes()
    for _ in range(n_chunks):
        async for _o in svc.run_stt(b"\x01\x00" * (size // 2)):
            pass


def test_audio_between_turns_is_held_and_sent_right_after_speech_start():
    async def go():
        svc, events = _service()
        await _feed(svc, 3)
        assert events == [], "nothing is sent while no turn is open"
        await svc.process_frame(VADUserStartedSpeakingFrame(), None)
        assert events[0] == "speech_start", events
        assert [e[0] for e in events[1:]] == ["audio"] * 3
        await _feed(svc, 1)  # live audio of the open turn goes straight on
        assert events[-1][0] == "audio" and len(events) == 5
        await svc.process_frame(VADUserStoppedSpeakingFrame(), None)
        n = len(events)
        await _feed(svc, 2)
        assert len(events) == n, "after the turn closed, audio is held again"
    asyncio.run(go())


def test_the_held_audio_is_limited_to_the_preroll():
    async def go():
        svc, events = _service()
        await _feed(svc, 200)
        assert svc._pre_bytes <= svc._bytes_per_second() * bot.SARVAM_PREROLL_SECS + svc._chunk_size_bytes()
    asyncio.run(go())
