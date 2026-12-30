"""Conversation history and the developer drawer: wiring, strings in all three screen languages, and the store's size cap."""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

SRC = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "src"
KEYS = ["historyTitle", "historyBtn", "historyEmpty", "historyBack", "historyTwo", "historyOne", "historyLive", "historyStd",
        "historySure", "historyYes", "historyNo", "historyClear", "historyCopy", "historyTxt", "historyDelete", "historyMe",
        "historyOther", "devDrawerOpen", "devDrawerClose"]


def table(name: str) -> str:
    text = (SRC / "strings.js").read_text(encoding="utf-8")
    start = text.index(f"const {name} = {{")
    end = text.index("\n};", start)
    return text[start:end]


@pytest.mark.parametrize("lang", ["en", "hi", "te"])
def test_history_strings_exist_in_every_language(lang):
    body = table(lang)
    for k in KEYS:
        assert re.search(rf"^\s+{k}: \"[^\"]+\",", body, re.M), f"{k} missing in {lang}"


def test_hindi_and_telugu_texts_are_not_english():
    for lang, script in (("hi", r"[\u0900-\u097F]"), ("te", r"[\u0C00-\u0C7F]")):
        body = table(lang)
        for k in KEYS:
            m = re.search(rf"^\s+{k}: \"([^\"]+)\",", body, re.M)
            assert re.search(script, m.group(1)), f"{k} in {lang} is not in its own script"


def test_app_wires_history_and_drawer():
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    assert "saveConversation(" in app and "pagehide" in app          # saved as it happens and when the page closes
    assert "HistoryPanel" in app                                      # the history drawer (its own edge tab, "Open history")
    assert "<HistoryPanel" in app and "open={debugOpen}" in app        # the drawer is always mounted (edge tab), not a pop-up
    assert 'localStorage.setItem("devDrawer"' in app                 # open or closed is remembered
    panel = (SRC / "DebugPanel.jsx").read_text(encoding="utf-8")
    assert "dev-handle" in (SRC / "HistoryPanel.jsx").read_text(encoding="utf-8") and "dbg-grip" in panel and 'aria-modal' not in panel


def test_history_store_cap_and_order(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    script = tmp_path / "t.mjs"
    script.write_text(f"""
const mem = new Map();
globalThis.localStorage = {{ getItem: k => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => {{ mem.set(k, v); }}, removeItem: k => mem.delete(k) }};
const h = await import('{(SRC / "history.js").as_uri()}');
const entry = {{ w: 'me', f: 'en', t: 'hi', o: 'x'.repeat(200), r: 'y'.repeat(200), at: 1, d: 1 }};
for (let i = 1; i <= 75; i++) h.saveConversation({{ id: i, at: i, entries: [entry] }});
let list = h.loadHistory();
const out = {{ n: list.length, first: list[0].id, last: list[list.length - 1].id }};
h.saveConversation({{ id: 75, at: 75, entries: [entry, entry] }});          // the same call again: replaced, not duplicated
out.again = h.loadHistory().filter(c => c.id === 75).length;
out.len75 = h.loadHistory().find(c => c.id === 75).entries.length;
out.afterDelete = h.deleteConversation(75).length;
out.cleared = h.clearHistory().length;
out.empty = h.saveConversation({{ id: 5, at: 5, entries: [] }}).length;     // nothing to save
mem.set('convHistory', 'not json'); out.bad = h.loadHistory().length;       // damaged data never throws
globalThis.localStorage.setItem = () => {{ throw new Error('quota'); }};     // a full disk never throws either
out.full = Array.isArray(h.saveConversation({{ id: 9, at: 9, entries: [entry] }}));
console.log(JSON.stringify(out));
""")
    res = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out["n"] == 60 and out["first"] == 75 and out["last"] == 16   # oldest dropped first
    assert out["again"] == 1 and out["len75"] == 2
    assert out["afterDelete"] == 59 and out["cleared"] == 0 and out["empty"] == 0 and out["bad"] == 0 and out["full"] is True
