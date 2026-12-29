"""Every language the page offers has its own words for the main screens (update JV), with the same {blanks} as English."""
import json
import shutil
import subprocess

import pytest

SCRIPT = r"""
const { GROUPS, TROUBLE, NOTES, VOICES, HISTORY, CALL, SAME } = await import("./frontend/src/locales/keys.js");
const { tr } = await import("./frontend/src/strings.js");
await import("./frontend/src/locales/index.js");
const { LANGUAGES } = await import("./frontend/src/languages.js");
const packs = { ...(await import("./frontend/src/locales/india.js")).default, ...(await import("./frontend/src/locales/europe.js")).default };
const bad = [];
for (const { code } of LANGUAGES) {
  if (["en", "hi", "te"].includes(code)) continue;
  if (!packs[code]) { bad.push(code + " missing"); continue; }
  const lines = packs[code].trim().split("\n");
  if (lines.length !== GROUPS.length) bad.push(code + " has " + lines.length + " lines");
  lines.forEach((l, i) => { if (l.split("|").length !== GROUPS[i]?.length) bad.push(code + " line " + (i + 1) + " count"); });
  for (const k of GROUPS.flat()) {
    const blanks = (s) => (s.match(/\{\w+\}/g) || []).sort().join();
    const mine = tr(code, k, new Proxy({}, { get: (_, p) => "{" + p + "}" }));
    const en = tr("en", k, new Proxy({}, { get: (_, p) => "{" + p + "}" }));
    if (!mine.trim() || mine === k) bad.push(code + " " + k + " empty");
    else if (blanks(mine) !== blanks(en)) bad.push(code + " " + k + " blanks");
  }
}
const load = async (f) => (await import("./frontend/src/locales/" + f + ".js")).default;
for (const [name, groups] of [["trouble", TROUBLE], ["notes", NOTES], ["voices", VOICES], ["history", HISTORY], ["call", CALL]]) {
  const more = { ...(await load(name + "_india")), ...(await load(name + "_europe")) };
  for (const code of Object.keys(packs)) {
    const lines = (more[code] || "").trim().split("\n");
    if (lines.length !== groups.length) bad.push(code + " " + name + " has " + lines.length + " lines");
    lines.forEach((l, i) => { if (l.split("|").length !== groups[i]?.length) bad.push(code + " " + name + " line " + (i + 1) + " count"); });
    for (const k of groups.flat()) {
      const fill = new Proxy({}, { get: (_, p) => "{" + p + "}" });
      const blanks = (s) => (s.match(/\{\w+\}/g) || []).sort().join();
      const mine = tr(code, k, fill), en = tr("en", k, fill);
      if (!mine.trim() || (mine === en && en.length > 30)) bad.push(code + " " + k + " not translated");
      else if (blanks(mine) !== blanks(en)) bad.push(code + " " + k + " blanks");
    }
  }
}
for (const code of Object.keys(packs)) {
  for (const k of Object.keys(SAME)) if (tr(code, k) === tr("en", k) && tr("en", k).length > 30) bad.push(code + " repeat " + k);
  if (tr(code, "inviteMsg").split("\n").length !== 3) bad.push(code + " invite lines");
}
console.log(JSON.stringify(bad));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_every_language_has_the_main_screen_words():
    out = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == []
