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
    css = (ROOT / "frontend/src/styles.css").read_text()
    assert "max-width: 420px" in css and ".top .uilang .uicap { display: none; }" in css
    assert ".dev-handle { display: none !important; }" in css


def test_headphones_are_detected_automatically_and_choice_wins():
    app = (ROOT / "frontend/src/App.jsx").read_text()
    assert "function looksLikeHeadphones" in app and '"devicechange"' in app
    assert 'hpPref === null ? hpDetected' in app          # auto unless the person chose
    assert 'headphones2' in app and "headphonesAuto" in app  # a choice is remembered; "Auto" gives control back
    assert "hp-chip" not in app                           # nothing on the call screen
