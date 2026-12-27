"""Downloads the free Piper backup voices into the app image while it is being built (run by the Dockerfile).

Piper runs on the server itself: free, no key, no limit. One voice per language is fetched, taken from piper_voices.PIPER_CHOICE (one real
speaker, medium quality or better, best first; if the best one will not download, the next is tried). PIPER_LANGS="te,hi,en" in the build
limits it to those languages (less disk). PIPER_VOICE_<LANG> names another voice. This script never fails the build: a language whose
download does not work is simply skipped (Edge TTS backs it up, and the server log says so)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from piper_voices import PIPER_CHOICE  # noqa: E402

# Same order of preference for Telugu as PIPER_PREFERRED in bot.py (keep the two in step): "google" (a blend of volunteers) only as a last choice.
PREFERRED = {"te": ["maya", "padmavathi", "venkatesh", "google"]}
WANTED = {code: names[0].split("-")[0] for code, names in PIPER_CHOICE.items()}


def candidates(voices: dict, code: str, prefix: str, forced: str | None) -> list:
    """Every voice to try for a language, best first: the forced name, the curated list, then (Telugu and the like) the rest of the language by the old rule."""
    names = [v for v in voices if v.startswith(prefix + "-")]
    order = PREFERRED.get(code, [])

    def rank(v: str):
        speaker = v.split("-")[1] if v.count("-") >= 2 else ""
        return (order.index(speaker) if speaker in order else len(order), not v.endswith("-medium"), v)

    curated = [n for n in PIPER_CHOICE.get(code, []) if n in voices]
    ranked = sorted(names, key=rank) if code == "te" else []
    out = ([forced] if forced and forced in voices else []) + curated + ranked
    return list(dict.fromkeys(out))


def main(target: str) -> None:
    folder = Path(target)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        from piper_tts.download_voices import download_voice, get_voices

        voices = get_voices()
    except Exception as error:  # no network, or the package is missing
        print(f"PIPER: could not read the voice list ({error}); no Piper voices in this image")
        return
    only = {x.strip().lower() for x in os.getenv("PIPER_LANGS", "").split(",") if x.strip()}
    for code, prefix in WANTED.items():
        if only and code not in only:
            continue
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
