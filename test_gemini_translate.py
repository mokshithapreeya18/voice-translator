"""Tests Google's live translation on its own, WITHOUT the rest of the app, so we can tell "Google" from "our code".

Run it inside the running container (the key is already there; the script never prints it):

    podman exec translator python scripts/test_gemini_translate.py

It makes a short spoken sentence (Microsoft's free Edge voice), plays it to Google at normal speed with the same plain settings as
the app, and writes down what came back and when. Each model is tried twice, because sessions differ from one another.
Options:  --models a,b   --to hi   --from en   --tries 2
"""
import argparse
import array
import asyncio
import os
import sys
import time

INPUT_RATE = 16000
OUTPUT_RATE = 24000
VOICES = {"en": ("en-IN-NeerjaNeural", "Where is the nearest pharmacy, please?"),
          "hi": ("hi-IN-SwaraNeural", "मुझे कल सुबह डॉक्टर से मिलना है।"),
          "te": ("te-IN-ShrutiNeural", "నాకు దగ్గరలో ఉన్న మందుల దుకాణం ఎక్కడ ఉందో చెప్పండి.")}
DEFAULT_MODELS = "gemini-3.5-live-translate-preview,gemini-4-live-translate"


def clean(text: str) -> str:
    key = os.environ.get("GEMINI_API_KEY", "")
    return text.replace(key, "<key>") if key else text


async def make_speech(lang: str) -> bytes:
    import edge_tts
    import miniaudio

    voice, text = VOICES[lang]
    mp3 = b""
    async for part in edge_tts.Communicate(text, voice).stream():
        if part["type"] == "audio":
            mp3 += part["data"]
    decoded = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=INPUT_RATE)
    return array.array("h", decoded.samples).tobytes()


async def trial(open_session, pcm: bytes, tail_secs: float = 8.0) -> dict:
    """One session: connect, play `pcm` in real time, wait for the answer. Times are seconds from the first sound sent."""
    result = {"connect": None, "first_heard": None, "first_text": None, "first_voice": None,
              "heard": "", "said": "", "voice_secs": 0.0, "error": None, "closed": None}
    began = {"t": None}

    def at():
        return None if began["t"] is None else round(time.monotonic() - began["t"], 2)

    t0 = time.monotonic()
    try:
        async with open_session() as session:
            result["connect"] = round(time.monotonic() - t0, 2)

            async def read():
                try:
                    while True:
                        async for m in session.receive():
                            c = getattr(m, "server_content", None)
                            if c is None:
                                continue
                            got = getattr(c, "input_transcription", None)
                            if got is not None and getattr(got, "text", None):
                                result["first_heard"] = result["first_heard"] or at()
                                result["heard"] += got.text
                            got = getattr(c, "output_transcription", None)
                            if got is not None and getattr(got, "text", None):
                                result["first_text"] = result["first_text"] or at()
                                result["said"] += got.text
                            for part in getattr(getattr(c, "model_turn", None), "parts", None) or []:
                                data = getattr(getattr(part, "inline_data", None), "data", None)
                                if data:
                                    result["first_voice"] = result["first_voice"] or at()
                                    result["voice_secs"] += len(data) / 2 / OUTPUT_RATE
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    result["closed"] = f"{type(e).__name__}: {clean(str(e))[:200]}"

            reader = asyncio.create_task(read())
            from google.genai import types

            chunk = INPUT_RATE * 2 // 10  # 100 ms
            began["t"] = time.monotonic()
            for i in range(0, len(pcm), chunk):
                await session.send_realtime_input(audio=types.Blob(data=pcm[i:i + chunk], mime_type=f"audio/pcm;rate={INPUT_RATE}"))
                await asyncio.sleep(0.1)
            quiet = bytes(chunk)
            for _ in range(int(tail_secs * 10)):  # real-time silence, so the model sees the end of the sentence
                await session.send_realtime_input(audio=types.Blob(data=quiet, mime_type=f"audio/pcm;rate={INPUT_RATE}"))
                await asyncio.sleep(0.1)
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
    except Exception as e:
        result["error"] = f"{type(e).__name__}: {clean(str(e))[:300]}"
    return result


def verdict(r: dict) -> str:
    if r["error"]:
        return "FAILED TO RUN: " + r["error"]
    if r["voice_secs"] > 0 and r["said"]:
        return "OK (words and voice came back)"
    if r["voice_secs"] > 0:
        return "VOICE ONLY (voice came back, no written translation)"
    if r["said"]:
        return "TEXT ONLY (translation written, no voice)"
    if r["heard"]:
        return "BORN MUTE (Google wrote down what it heard but returned no translation and no voice)"
    return "DEAD (Google returned nothing at all, not even the words it heard)" + (f"; connection ended: {r['closed']}" if r["closed"] else "")


def opener(client, model: str, target: str):
    from google.genai import types

    def open_session():
        config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            translation_config=types.TranslationConfig(target_language_code=target, echo_target_language=False),
        )
        return client.aio.live.connect(model=model, config=config)

    return open_session


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default=DEFAULT_MODELS)
    ap.add_argument("--to", default="hi")
    ap.add_argument("--from", dest="src", default="en")
    ap.add_argument("--tries", type=int, default=2)
    a = ap.parse_args()
    if not os.environ.get("GEMINI_API_KEY"):
        print("GEMINI_API_KEY is not set here. Run this with: podman exec translator python scripts/test_gemini_translate.py")
        return 1
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta"))
    print(f"Making the test sentence ({a.src}) ...")
    pcm = await make_speech(a.src)
    print(f"Sentence is {len(pcm) / 2 / INPUT_RATE:.1f} s long. Translating into {a.to}.\n")
    for model in a.models.split(","):
        for n in range(1, a.tries + 1):
            r = await trial(opener(client, model.strip(), a.to), pcm)
            print(f"{model} try {n}: {verdict(r)}")
            print(f"    connect {r['connect']} s | first words heard {r['first_heard']} s | first translated text {r['first_text']} s | first voice {r['first_voice']} s | voice {r['voice_secs']:.1f} s")
            if r["heard"] or r["said"]:
                print(f"    heard: {r['heard'][:120]!r}\n    said:  {r['said'][:120]!r}")
            if r["closed"] and not r["error"]:
                print(f"    connection ended: {r['closed']}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
