"""Downloads the free Piper voices into the app image while it is being built (run by the Dockerfile).

Piper is the second voice: it runs on the server itself, needs no key and has no limit. One voice per language is
fetched (Telugu, Hindi, English). The best match in the voice list is taken: first a name given in PIPER_VOICE_TE /
PIPER_VOICE_HI / PIPER_VOICE_EN, otherwise the first 'medium' voice of that language. This script never fails the build:
if a download does not work it says so, and the app simply skips Piper for that language (the logs say so too)."""
import os
import sys
from pathlib import Path

WANTED = {"te": "te_IN", "hi": "hi_IN", "en": "en_US"}


def pick(voices: dict, prefix: str, forced: str | None) -> str | None:
    if forced and forced in voices:
        return forced
    names = sorted(v for v in voices if v.startswith(prefix + "-"))
    medium = [v for v in names if v.endswith("-medium")]
    return (medium or names or [None])[0]


def main(target: str) -> None:
    folder = Path(target)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        from piper_tts.download_voices import download_voice, get_voices

        voices = get_voices()
    except Exception as error:  # no network, or the package is missing
        print(f"PIPER: could not read the voice list ({error}); no Piper voices in this image")
        return
    for code, prefix in WANTED.items():
        name = pick(voices, prefix, os.getenv(f"PIPER_VOICE_{code.upper()}"))
        if not name:
            print(f"PIPER: no voice found for {code}")
            continue
        try:
            download_voice(name, folder)
            print(f"PIPER: {code} -> {name} OK")
        except Exception as error:
            print(f"PIPER: {code} -> {name} FAILED ({error})")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(Path.home() / "piper-voices"))
