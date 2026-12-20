"""Free text-to-speech for Pipecat using Microsoft Edge's online voices (no API key).

One request per sentence: edge-tts returns MP3, miniaudio turns it into raw 16-bit
PCM, and Pipecat streams it to the browser. The voice follows the `language` setting,
so changing the target language at runtime switches the voice too.
"""
import asyncio
import os
import queue
import threading
from collections.abc import AsyncGenerator, AsyncIterator

import edge_tts
import miniaudio
from loguru import logger

from pipecat.frames.frames import ErrorFrame, Frame
from pipecat.services.settings import TTSSettings
from pipecat.services.tts_service import TTSService
from pipecat.utils.tracing.service_decorators import traced_tts

# language prefix -> Edge voice
VOICES = {
    "en": "en-US-AvaNeural",
    "hi": "hi-IN-SwaraNeural",
    "te": "te-IN-ShrutiNeural",
}
SAMPLE_RATE = 24000
CHUNK_BYTES = 9600  # 0.2 s of 24 kHz 16-bit mono
FIRST_CHUNK_BYTES = 4800  # play as soon as 0.1 s of speech is decoded
# TTS_STREAMING=0 goes back to "download the whole sentence, then play" (slower, but the simplest path).
STREAMING = os.getenv("TTS_STREAMING", "1") == "1"


class _QueueSource(miniaudio.StreamableSource):
    """Lets the MP3 decoder read bytes that are still arriving from the network (read() waits for more)."""

    def __init__(self):
        self._q: queue.Queue = queue.Queue()
        self._buf = b""

    def push(self, data: bytes) -> None:
        self._q.put(data)

    def close(self) -> None:
        self._q.put(None)

    def read(self, num_bytes: int) -> bytes:
        if not self._buf:
            item = self._q.get()
            if item is None:
                self._q.put(None)  # stay at the end for any further read
                return b""
            self._buf = item
        out, self._buf = self._buf[:num_bytes], self._buf[num_bytes:]
        return out


async def decode_mp3_stream(chunks: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    """Turn MP3 bytes into 24 kHz 16-bit mono PCM while the MP3 is still being downloaded."""
    loop = asyncio.get_running_loop()
    source = _QueueSource()
    out: asyncio.Queue = asyncio.Queue()

    def decode():
        try:
            blocks = miniaudio.stream_any(
                source,
                miniaudio.FileFormat.MP3,
                output_format=miniaudio.SampleFormat.SIGNED16,
                nchannels=1,
                sample_rate=SAMPLE_RATE,
                frames_to_read=1152,
            )
            for block in blocks:
                loop.call_soon_threadsafe(out.put_nowait, block.tobytes())
            loop.call_soon_threadsafe(out.put_nowait, None)
        except Exception as e:  # a decoding problem must reach the caller, not die in the thread
            loop.call_soon_threadsafe(out.put_nowait, e)

    threading.Thread(target=decode, daemon=True).start()

    async def feed():
        try:
            async for data in chunks:
                source.push(data)
        finally:
            source.close()

    feeder = asyncio.create_task(feed())
    try:
        pending = bytearray()
        sent_any = False
        while True:
            item = await out.get()
            if isinstance(item, Exception):
                raise item
            if item is None:
                break
            pending += item
            threshold = CHUNK_BYTES if sent_any else FIRST_CHUNK_BYTES
            while len(pending) >= threshold:
                yield bytes(pending[:CHUNK_BYTES])
                del pending[:CHUNK_BYTES]
                sent_any = True
                threshold = CHUNK_BYTES
        if pending:
            yield bytes(pending)
        await feeder  # if the download failed part-way, say so
    finally:
        feeder.cancel()
        source.close()


def _lang_prefix(value) -> str:
    raw = getattr(value, "value", value) or "en"
    return str(raw).split("-")[0].lower()


class EdgeTTSService(TTSService):
    Settings = TTSSettings
    _settings: Settings

    def __init__(self, *, settings: Settings | None = None, **kwargs):
        default_settings = self.Settings(model=None, voice=None, language="en-US")
        if settings is not None:
            default_settings.apply_update(settings)
        super().__init__(
            push_start_frame=True,
            push_stop_frames=True,
            settings=default_settings,
            **kwargs,
        )

    def can_generate_metrics(self) -> bool:
        return True

    def language_to_service_language(self, language) -> str | None:
        return str(getattr(language, "value", language))

    def _voice_for_current_language(self) -> str:
        return VOICES.get(_lang_prefix(self._settings.language), VOICES["en"])

    async def _fetch_mp3(self, text: str, voice: str) -> bytes:
        """Ask Edge for the sentence. The library already retries a dropped socket twice; one more try
        here covers the other short failures (a refused handshake, a half-sent answer) that clear up in seconds."""
        last_error = None
        for attempt in range(2):
            mp3 = bytearray()
            try:
                async for chunk in edge_tts.Communicate(text, voice).stream():
                    if chunk["type"] == "audio":
                        mp3.extend(chunk["data"])
                if mp3:
                    return bytes(mp3)
                last_error = RuntimeError("no audio came back")
            except Exception as e:  # network and service errors of every kind
                last_error = e
            logger.warning(f"{self}: voice request failed ({last_error}), attempt {attempt + 1} of 2")
            await asyncio.sleep(0.4)
        raise last_error

    async def _edge_chunks(self, text: str, voice: str) -> AsyncIterator[bytes]:
        async for chunk in edge_tts.Communicate(text, voice).stream():
            if chunk["type"] == "audio":
                yield chunk["data"]

    async def _stream_pcm(self, text: str, voice: str) -> AsyncIterator[bytes]:
        """Speech starts playing while the rest of the sentence is still being made.
        One more try if it fails before any sound; after sound has started it is too late to start over."""
        last_error = None
        for attempt in range(2):
            produced = False
            try:
                async for pcm in decode_mp3_stream(self._edge_chunks(text, voice)):
                    produced = True
                    yield pcm
                if produced:
                    return
                last_error = RuntimeError("no audio came back")
            except Exception as e:
                if produced:
                    raise
                last_error = e
            logger.warning(f"{self}: voice request failed ({last_error}), attempt {attempt + 1} of 2")
            await asyncio.sleep(0.4)
        raise last_error

    async def _whole_pcm(self, text: str, voice: str) -> AsyncIterator[bytes]:
        mp3 = await self._fetch_mp3(text, voice)
        decoded = await asyncio.to_thread(
            miniaudio.decode,
            mp3,
            output_format=miniaudio.SampleFormat.SIGNED16,
            nchannels=1,
            sample_rate=SAMPLE_RATE,
        )
        pcm = decoded.samples.tobytes()
        for i in range(0, len(pcm), CHUNK_BYTES):
            yield pcm[i : i + CHUNK_BYTES]

    @traced_tts
    async def run_tts(self, text: str, context_id: str) -> AsyncGenerator[Frame, None]:
        voice = self._voice_for_current_language()
        logger.debug(f"{self}: speaking [{text}] with {voice}")
        try:
            await self.start_tts_usage_metrics(text)
            if STREAMING:
                pcm_chunks = self._stream_pcm(text, voice)
            else:
                pcm_chunks = self._whole_pcm(text, voice)

            first = True
            async for frame in self._stream_audio_frames_from_iterator(
                pcm_chunks, in_sample_rate=SAMPLE_RATE, context_id=context_id
            ):
                if first:
                    await self.stop_ttfb_metrics()
                    first = False
                yield frame
        except Exception as e:
            logger.error(f"{self} error: {e}")
            yield ErrorFrame(error=f"Edge TTS error: {e}")
        finally:
            await self.stop_ttfb_metrics()
