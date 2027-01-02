"""Every one of the 45 screen languages has the whole page in it: same texts, same {placeholders}, same line breaks, nothing left in English by accident."""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def _codes():
    return re.findall(r'code: "([a-z]{2})", name:', (SRC / "languages.js").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def tables():
    with tempfile.TemporaryDirectory() as d:
        mod = Path(d) / "s.mjs"
        mod.write_text((SRC / "strings.js").read_text(encoding="utf-8") + "\nexport const ALL = { en, hi, te };\n", encoding="utf-8")
        out = subprocess.check_output(["node", "-e", f'import("{mod.as_uri()}").then(m=>console.log(JSON.stringify(m.ALL)))'], text=True, encoding="utf-8")
    t = json.loads(out)
    for code in _codes():
        f = SRC / "locales" / f"{code}.json"
        if code not in t and f.exists():
            t[code] = json.loads(f.read_text(encoding="utf-8"))
    return t


def test_there_are_45_languages():
    assert len(_codes()) == 45


@pytest.mark.parametrize("code", _codes())
def test_language_is_complete(tables, code):
    assert code in tables, f"{code}: no translation of the page (frontend/src/locales/{code}.json)"
    en, t = tables["en"], tables[code]
    assert not (set(en) - set(t)), f"{code}: missing {sorted(set(en) - set(t))[:5]}"
    assert not (set(t) - set(en)), f"{code}: extra {sorted(set(t) - set(en))[:5]}"
    for k, v in en.items():
        assert t[k].strip(), f"{code}.{k} is empty"
        assert sorted(re.findall(r"\{\w+\}", v)) == sorted(re.findall(r"\{\w+\}", t[k])), f"{code}.{k}: placeholders differ"
        assert v.count("\n") == t[k].count("\n"), f"{code}.{k}: line breaks differ"


@pytest.mark.parametrize("code", [c for c in _codes() if c != "en"])
def test_language_is_really_translated(tables, code):
    """A page whose texts are mostly the English ones is a copy, not a translation (names like Sarvam and Code may match)."""
    if code not in tables:
        pytest.skip("not built yet")
    same = sum(1 for k, v in tables["en"].items() if tables[code][k] == v)
    assert same < 0.12 * len(tables["en"]), f"{code}: {same} texts are still English"
