"""Free text-to-speech for Pipecat using Microsoft Edge's online voices (no API key).

One request per sentence: edge-tts returns MP3, miniaudio turns it into raw 16-bit
PCM, and Pipecat streams it to the browser. The voice follows the `language` setting,
so changing the target language at runtime switches the voice too.
"""
import asyncio
from collections.abc import AsyncGenerator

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

    @traced_tts
    async def run_tts(self, text: str, context_id: str) -> AsyncGenerator[Frame, None]:
        voice = self._voice_for_current_language()
        logger.debug(f"{self}: speaking [{text}] with {voice}")
        try:
            await self.start_tts_usage_metrics(text)
            mp3 = await self._fetch_mp3(text, voice)
            if not mp3:
                yield ErrorFrame(error=f"Edge TTS returned no audio for voice {voice}")
                return

            decoded = await asyncio.to_thread(
                miniaudio.decode,
                bytes(mp3),
                output_format=miniaudio.SampleFormat.SIGNED16,
                nchannels=1,
                sample_rate=SAMPLE_RATE,
            )
            pcm = decoded.samples.tobytes()

            async def chunks():
                for i in range(0, len(pcm), CHUNK_BYTES):
                    yield pcm[i : i + CHUNK_BYTES]

            first = True
            async for frame in self._stream_audio_frames_from_iterator(
                chunks(), in_sample_rate=SAMPLE_RATE, context_id=context_id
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
