"""Downloads the free Piper voices into the app image while it is being built (run by the Dockerfile).

Piper is the second voice: it runs on the server itself, needs no key and has no limit. One voice per language is
fetched (Telugu, Hindi, English). The best match in the voice list is taken: first a name given in PIPER_VOICE_TE /
PIPER_VOICE_HI / PIPER_VOICE_EN, otherwise the preferred speaker (Telugu: maya), otherwise the first 'medium' voice. This script never fails the build:
if a download does not work it says so, and the app simply skips Piper for that language (the logs say so too)."""
import os
import sys
from pathlib import Path

WANTED = {"te": "te_IN", "hi": "hi_IN", "en": "en_US"}


# Same preference as PIPER_PREFERRED in bot.py (keep the two in step). Telugu: one real speaker first; "google" (a blend of 39
# volunteers) only as the last choice.
PREFERRED = {"te": ["maya", "padmavathi", "venkatesh", "google"]}


def candidates(voices: dict, code: str, prefix: str, forced: str | None) -> list:
    """Every voice of the language, best first: the forced name, then the preferred speakers, then medium quality."""
    names = [v for v in voices if v.startswith(prefix + "-")]
    order = PREFERRED.get(code, [])

    def rank(v: str):
        speaker = v.split("-")[1] if v.count("-") >= 2 else ""
        return (order.index(speaker) if speaker in order else len(order), not v.endswith("-medium"), v)

    ranked = sorted(names, key=rank)
    return ([forced] if forced and forced in voices else []) + [v for v in ranked if v != forced]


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
        names = candidates(voices, code, prefix, os.getenv(f"PIPER_VOICE_{code.upper()}"))
        if not names:
            print(f"PIPER: no voice found for {code}")
            continue
        for name in names[:3]:  # if the best one will not download, the next best is tried
            try:
                download_voice(name, folder)
                print(f"PIPER: {code} -> {name} OK")
                break
            except Exception as error:
                print(f"PIPER: {code} -> {name} FAILED ({error})")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(Path.home() / "piper-voices"))
