"""Regression tests for the QA pass (update IS)."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_server_default_origins_are_local_only():
    code = "import os,re;os.environ.pop('PIPECAT_ALLOWED_ORIGINS',None);src=open('serve.py').read();i=src.index('setdefault');print(src[i:i+400])"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True).stdout
    assert "localhost" in out and "*" not in out.split("setdefault")[1].split(")")[0]
    assert "vercel" not in out and "http://" in out


def test_page_gives_up_when_translator_never_becomes_ready():
    app = (ROOT / "frontend/src/App.jsx").read_text()
    assert "readyWatch" in app and "readyGaveUp" in app
    assert re.search(r"clearTimeout\(readyWatch\.current\);\s*setPhase\(\"listening\"\)", app)  # cleared once the bot is ready
    assert "}, 25000);" in app


def test_phone_header_does_not_overflow_rules_present():
    css = (ROOT / "frontend/src/app.css").read_text()
    app = (ROOT / "frontend/src/App.jsx").read_text()
    assert "<StackItem size=\"fill\"><Text type=\"large\" weight=\"bold\" as=\"h1\">" in app  # the home title shrinks and wraps, the controls keep their size
    assert ".dev-handle { display: none !important; }" in css


def test_headphones_are_detected_automatically_and_choice_wins():
    app = (ROOT / "frontend/src/App.jsx").read_text()
    assert "function looksLikeHeadphones" in app and '"devicechange"' in app
    assert 'hpPref === null ? hpDetected' in app          # auto unless the person chose
    assert 'headphones2' in app and "headphonesAuto" in app  # a choice is remembered; "Auto" gives control back
    assert "hp-chip" not in app                           # nothing on the call screen


def test_telugu_without_full_stops_is_not_held_because_english_had_them():
    import conversation as cv
    d = cv.Dispatcher.__new__(cv.Dispatcher)
    d._pieces, d._punctuated = 3, 3                      # English sentences earlier in the call ended with full stops
    d._punct_by_script = {"LATIN": 3}
    d.seat = type("S", (), {"speaking": "te", "spoken": []})()
    assert d._finished_text("నమస్కారం నా పేరు కృష్ణ")        # 4 words, no full stop: complete
    assert not d._finished_text("hello there my friend")  # English without a full stop is still waited for
    d._punct_by_script["TELUGU"] = 1                       # once Telugu does come back with full stops, they count again
    assert not d._finished_text("నమస్కారం నా పేరు కృష్ణ")


def test_time_queued_behind_the_previous_translation_is_kept_apart_from_the_sentences_own_delay():
    import time
    import conversation as cv
    h = cv.Handoff.__new__(cv.Handoff)
    h._clock = time.monotonic
    h.seat = type("S", (), {"marks": {}})()
    t0 = time.monotonic() - 10
    h.seat.marks.update(words=t0 + 0.5, sent=t0 + 4.2, translated=t0 + 4.3, queued=3.0)  # 3.0 s of the 3.7 s wait was standing in line
    parts = h._breakdown(t0, time.monotonic())
    assert parts["queued"] == 3.0
    assert abs(parts["wait"] - 0.7) < 0.05  # only its own pause wait is left


def test_every_kind_of_writing_is_judged_on_its_own():
    import conversation as cv
    d = cv.Dispatcher.__new__(cv.Dispatcher)
    d._pieces, d._punctuated = 4, 4
    d._punct_by_script = {"LATIN": 2, "DEVANAGARI": 2}      # English and Hindi (with danda) had full stops
    d.seat = type("S", (), {"speaking": "te", "spoken": []})()
    assert d._finished_text("నమస్కారం నా పేరు కృష్ణ")          # Telugu has none: complete anyway
    assert d._finished_text("नमस्ते मेरा नाम मोक्षिता है।")     # a danda ends it
    assert not d._finished_text("नमस्ते मेरा नाम मोक्षिता")       # Hindi that did punctuate before: no stop means unfinished
    assert d._finished_text("你好，我叫莫克什。")                 # Chinese full stop counts
    assert d._finished_text("こんにちは私の名前はモクシです")        # Japanese with no stop, long enough: complete
    assert d._finished_text("مجھے پانی چاہیے۔")                 # Urdu full stop


def test_languages_whisper_is_weak_at_are_heard_by_sarvam_when_more_languages_is_on(monkeypatch):
    import bot
    monkeypatch.setattr(bot, "SARVAM_KEY", "x")
    assert bot.whisper_weak_pair("en", "te") and bot.whisper_weak_pair("ta", "en") and bot.whisper_weak_pair("hi", "ml")
    assert not bot.whisper_weak_pair("en", "hi")        # Whisper is fine here: it stays
    assert not bot.whisper_weak_pair("en", "fr")        # Sarvam does not hear French: Whisper stays
    assert not bot.whisper_weak_pair("te", "fr")        # one side Sarvam cannot hear: Whisper stays, it hears every language
    monkeypatch.setattr(bot, "SARVAM_KEY", "")
    assert not bot.whisper_weak_pair("en", "te")        # no Sarvam key: nothing to switch to
    src = open(bot.__file__).read()
    assert "and not weak_pair and os.getenv(\"DEEPGRAM_API_KEY\")" in src  # the Deepgram multilingual route is not taken for these pairs either
