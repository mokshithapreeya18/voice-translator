"""Saved developer reports: one per conversation, and Standard and Live voice are always told apart."""
import pathlib
import re
import shutil
import subprocess

import pytest

SRC = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "src"


def test_report_is_saved_per_conversation_not_per_page_visit():
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    assert "repId.current = log[0].at" in app                    # the id comes from the conversation's first sentence
    assert "id: sessionId" not in app                            # the old per-visit id would overwrite an earlier call
    assert re.search(r"engine: pipeline\.engine === \"direct\"", app)
    assert "setTimeout(write, 1200)" in app                      # saved about a second after each sentence


def test_engine_is_named_in_copied_report_and_shown_with_badge():
    panel = (SRC / "DebugPanel.jsx").read_text(encoding="utf-8")
    assert "ENGINE: Standard (cascading: listen, translate, speak)" in panel
    assert "ENGINE: Live voice (speech to speech: one model)" in panel
    # (the All / Standard / Live voice tabs of the saved-reports list went when the developer panel became "latency only": the page shows one engine at a time)
    hist = (SRC / "History.jsx").read_text(encoding="utf-8")
    assert "EngineIcon" in hist and "historyLive" in hist        # same labels and icons in History


def test_standard_and_live_sections_stay_separate():
    panel = (SRC / "DebugPanel.jsx").read_text(encoding="utf-8")
    assert "!direct" in panel and "direct &&" in panel            # Standard and Live voice are told apart everywhere in the panel
    assert "direct && pipeline?.direct_waits" in panel            # Live voice waits only for Live voice


def test_two_conversations_in_one_visit_are_both_kept(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    src = (SRC / "DebugPanel.jsx").read_text(encoding="utf-8")
    start = src.index("const KEY = ")
    end = src.index("const when = ")
    body = src[start:end].replace("export function", "function")
    script = tmp_path / "t.mjs"
    script.write_text(
        "const mem = new Map();\n"
        "globalThis.localStorage = { getItem: k => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => { mem.set(k, v); }, removeItem: k => mem.delete(k) };\n"
        + body
        + "\nsaveReport({ id: 1, engine: 'standard', text: 'a' }); saveReport({ id: 2, engine: 'direct', text: 'b' }); saveReport({ id: 1, engine: 'standard', text: 'a2' });\n"
        "for (let i = 3; i < 90; i++) saveReport({ id: i, engine: 'standard', text: 'x' });\n"
        "const l = loadSaved(); console.log(JSON.stringify({ n: l.length, first: l[0].id }));\n",
        encoding="utf-8",
    )
    out = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert '"n":60' in out.stdout and '"first":89' in out.stdout


def test_a_service_out_of_credits_is_told_to_the_person_not_left_as_listening():
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    assert app.count('tr(uiLang, "errCredits")') == 2             # the fatal path and the "non-fatal" path both say it
    assert app.index('"errCredits"') < app.index('"errLimit"')    # credits are checked before the generic "limit" wording
    strings = (SRC / "strings.js").read_text(encoding="utf-8")
    assert strings.count("errCredits:") == 3                      # English, Hindi, Telugu


def test_the_page_says_to_wait_for_listening_while_it_connects():
    # Measured: Start -> "Listening" took about 7-9 s, and a sentence spoken before that was lost without a word.
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    assert 't("connectWait")' in app and 'conn === "connecting"' in app.split('t("connectWait")')[0].splitlines()[-1]
    strings = (SRC / "strings.js").read_text(encoding="utf-8")
    assert strings.count("connectWait:") == 3                     # English, Hindi, Telugu
