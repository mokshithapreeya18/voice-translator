"""One device: one automatic microphone (update FI). Static checks on the page's source, plus the strings in the three screen languages.
The behaviour itself (mute persists across a reconnect, Space mutes, the real call connects in "pair" mode) was driven in a browser against the
real server with fake vendors; see docs/UI_UX.md, "One device: one automatic microphone"."""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"
APP = (SRC / "App.jsx").read_text(encoding="utf-8")
CSS = (SRC / "styles.css").read_text(encoding="utf-8") + (SRC / "look.css").read_text(encoding="utf-8")
MAIN = (SRC / "main.jsx").read_text(encoding="utf-8")


def test_the_two_mic_cards_and_every_tap_to_speak_path_are_gone():
    for gone in ("chooseSide", "switchNow", "startSide", "stopRecording", "soloTap", "autoSolo", "tapHint", "setQueued", "setEarly", "setFinishing", "chooseSend", 'className="dock"', "talk-col"):
        assert gone not in APP, gone


def test_one_device_starts_in_pair_mode_with_the_pair_as_chosen_and_asks_for_auto_direction():
    assert 'mode: modeRef.current === "room" ? "room" : "solo"' in APP
    assert "auto: false" in APP  # set-languages: the server decides the direction of each sentence
    assert "speakingPair" not in APP  # the page never swaps source and target by itself any more


def test_the_microphone_listens_from_the_start_and_mute_is_the_only_control():
    assert "const toggleSoloMic" in APP and "const openMic" in APP and "const muteMic" in APP
    assert 'className={`cb cb-mic solo ${micStateKey}`}' in APP and "aria-pressed={rec === null}" in APP
    # at the end of a connection the microphone is opened, unless the person had muted it before the line dropped
    assert "mutedAtDrop" in APP and "stayMuted" in APP
    # a muted microphone still sends the sentence that was being said
    assert 'sendClientMessage("end-turn", {})' in APP.split("const muteMic")[1].split("const toggleSoloMic")[0]


def test_space_mutes_on_one_device_and_is_push_to_talk_in_a_room():
    assert 'if (modeRef.current !== "room") toggleSoloMic(); else pttStart(0);' in APP
    assert 'classList.contains("cb-mic")' in APP  # Space on the mic button itself must not also click it


def test_the_four_states_and_mute_are_all_drawn_and_motion_is_optional():
    for state in ("listening", "hearing", "translating", "speaking", "muted"):
        assert f".cb-mic.solo.{state}" in CSS or state in ("listening",), state
    assert "prefers-reduced-motion: no-preference" in CSS
    assert "prefers-reduced-motion: reduce" in APP  # the level ring is not driven at all when less motion is asked for


def test_a_language_that_is_not_in_the_pair_is_a_notice_not_a_translation():
    assert 'm.reason === "not_in_pair"' in APP and 'd.kind === "notinpair" ? "notInPair"' in APP


def test_the_crash_screen_is_readable_and_keeps_the_error():
    assert "#f3f4ff" in MAIN and "lastCrash" in MAIN and "<summary>Details</summary>" in MAIN


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_new_strings_exist_in_every_language_and_the_old_tap_strings_are_gone():
    text = (SRC / "strings.js").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as d:
        mod = Path(d) / "s.mjs"
        mod.write_text(text + "\nexport const ALL = { en, hi, te };\n", encoding="utf-8")
        out = subprocess.check_output(["node", "-e", f'import("{mod.as_posix()}").then(m=>console.log(JSON.stringify(m.ALL)))'], text=True)
    tables = json.loads(out)
    for lang, table in tables.items():
        for key in ("hearingNow", "micMutedNow", "notInPair"):
            assert table.get(key, "").strip(), (lang, key)
        for key in ("tapToSpeak", "recTap", "recDone", "recAuto", "nextUp", "earlyListen", "soloTapShort", "soloTapOpt", "soloAutoShort", "waitTap", "ghostMic", "tapFirst", "soloSpeak"):
            assert key not in table, (lang, key)
        assert sorted(re.findall(r"\{(\w+)\}", table["notInPair"])) == ["a", "b"], lang
    assert len(tables["en"]["micMutedNow"]) <= 12  # one short word under the microphone
