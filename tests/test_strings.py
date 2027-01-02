"""The page's words, in English, Hindi and Telugu (the three built-in tables; the other 42 languages are checked in test_locales.py): nothing missing, nothing empty, every placeholder kept."""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src" / "strings.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


@pytest.fixture(scope="module")
def tables():
    with tempfile.TemporaryDirectory() as d:
        mod = Path(d) / "s.mjs"
        mod.write_text(SRC.read_text(encoding="utf-8") + "\nexport const ALL = { en, hi, te };\n", encoding="utf-8")
        out = subprocess.check_output(["node", "-e", f'import("{mod.as_uri()}").then(m=>console.log(JSON.stringify(m.ALL)))'], text=True)
    return json.loads(out)


def test_hindi_and_telugu_have_every_english_key(tables):
    missing = {lang: sorted(set(tables["en"]) - set(tables[lang])) for lang in ("hi", "te")}
    assert missing == {"hi": [], "te": []}


def test_no_text_is_empty_or_leftover(tables):
    for lang, table in tables.items():
        for key, value in table.items():
            if isinstance(value, str):
                assert value.strip(), f"{lang}.{key} is empty"
                assert "TODO" not in value and "undefined" not in value, f"{lang}.{key}: {value[:60]}"


def test_placeholders_match_in_every_language(tables):
    find = lambda text: sorted(re.findall(r"\{(\w+)\}", text))  # noqa: E731
    for key, value in tables["en"].items():
        if isinstance(value, str):
            for lang in ("hi", "te"):
                other = tables[lang].get(key)
                if isinstance(other, str):
                    assert find(other) == find(value), f"{lang}.{key} has different placeholders: {find(other)} vs {find(value)}"


def test_hindi_and_telugu_are_written_in_their_own_script(tables):
    # A line left in English by mistake is a translation nobody did. Short technical words and names are allowed.
    for lang, block in (("hi", r"[\u0900-\u097F]"), ("te", r"[\u0C00-\u0C7F]")):
        for key, value in tables[lang].items():
            if isinstance(value, str) and len(value) > 40:
                assert re.search(block, value), f"{lang}.{key} has no {lang} text: {value[:60]}"


def test_strings_file_is_valid_javascript(tmp_path):
    """A missing comma once broke the whole build and the page silently stayed old."""
    import shutil, subprocess
    node = shutil.which("node")
    if not node:
        return
    from pathlib import Path
    src = Path(__file__).resolve().parent.parent / "frontend" / "src" / "strings.js"
    copy = tmp_path / "strings.mjs"
    copy.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    r = subprocess.run([node, "--check", str(copy)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_home_headline_is_different_for_one_device_and_two_devices():
    root = __import__("pathlib").Path(__file__).resolve().parent.parent / "frontend" / "src"
    src = (root / "strings.js").read_text(encoding="utf-8")
    assert "Speak your language.\\nBe heard in theirs." in src
    assert "Speak your language. Be heard in theirs.\\nAnd hear them in yours." in src   # says what the mode is, for someone who sees it for the first time
    assert src.count("showTitleRoom:") == 3 and src.count("showSubRoom:") == 3      # en, hi, te
    assert 't(inRoom ? "showTitleRoom" : "showTitle")' in (root / "App.jsx").read_text(encoding="utf-8")
