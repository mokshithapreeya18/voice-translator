"""The page's interruption rules (frontend/src/recovery.js) are plain functions: run here with node, case by case."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parent.parent / "frontend" / "src" / "recovery.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def run(expr):
    code = f'import("{JS.as_posix()}").then(m=>{{console.log(JSON.stringify({expr}))}})'
    return json.loads(subprocess.check_output(["node", "-e", code], text=True))


def drop(**kw):
    base = dict(entry=None, interim="", phase="listening", wordsPending=False, voiceAgeMs=999999, engine="standard")
    base.update(kw)
    return run(f"m.planDrop({json.dumps(base)})")


def test_a_fully_recognised_sentence_without_translation_is_translated_again():
    plan = drop(entry={"id": 7, "original": "Where is the station", "translated": "", "engine": "standard"})
    assert plan == {"kind": "resend", "text": "Where is the station", "id": 7}


def test_a_sentence_still_being_said_must_be_said_again_with_all_its_known_words():
    plan = drop(entry={"id": 7, "original": "Where is", "translated": "", "engine": "standard"}, interim="the stat")
    assert plan["kind"] == "repeat" and plan["text"] == "Where is the stat" and plan["id"] == 7
    assert drop(interim="Where is the")["kind"] == "repeat"  # only live words, nothing recognised yet


def test_live_voice_has_no_words_to_send_so_the_person_is_asked():
    plan = drop(entry={"id": 3, "original": "Where is the station", "translated": "", "engine": "direct"}, engine="direct")
    assert plan["kind"] == "repeat"
    assert drop(phase="processing")["kind"] == "repeat"  # something was being translated, nothing is on the page
    assert drop(wordsPending=True, voiceAgeMs=5000)["kind"] == "repeat"


def test_a_translated_sentence_or_a_quiet_moment_is_left_alone():
    assert drop(entry={"id": 1, "original": "Hello", "translated": "नमस्ते", "engine": "standard"})["kind"] == "none"
    assert drop()["kind"] == "none"
    assert drop(wordsPending=True, voiceAgeMs=120000)["kind"] == "none"  # a sound from long ago


def back(plan, entry_now, dropped_for):
    return run(f"m.planBack({json.dumps(plan)}, {json.dumps({'entryNow': entry_now, 'droppedFor': dropped_for})})")


def test_when_the_connection_is_back_a_catch_up_that_already_delivered_the_translation_cancels_the_resend():
    plan = {"kind": "resend", "text": "Where is the station", "id": 7}
    assert back(plan, {"id": 7, "translated": "स्टेशन कहाँ है"}, 5000)["kind"] == "none"  # two devices: the missed line arrived with the catch-up
    assert back(plan, None, 5000)["kind"] == "none"  # the line is gone
    assert back(plan, {"id": 7, "translated": ""}, 5000)["kind"] == "resend"


def test_after_a_long_outage_the_person_is_asked_instead_of_a_voice_starting_by_itself():
    plan = {"kind": "resend", "text": "Where is the station", "id": 7}
    assert back(plan, {"id": 7, "translated": ""}, 59000)["kind"] == "resend"
    assert back(plan, {"id": 7, "translated": ""}, 61000)["kind"] == "repeat"


def test_one_device_gets_the_microphone_back_only_when_it_was_open():
    assert run('m.micAfterBack({recWas: 1, inRoom: false})') == 1
    assert run('m.micAfterBack({recWas: 0, inRoom: false})') == 0
    assert run('m.micAfterBack({recWas: null, inRoom: false})') is None
    assert run('m.micAfterBack({recWas: 1, inRoom: true})') is None


def test_a_connection_that_carries_nothing_is_noticed_but_never_accused_without_evidence():
    ok = lambda **k: run(f"m.linkState({json.dumps(dict(now=100000, lastBeat=95000, beatsSeen=True, hidden=False) | k)})")
    assert ok() == "ok"  # 5 s since the last sign of life: normal
    assert ok(lastBeat=87000) == "stalled"  # 13 s: four beats missed
    assert ok(lastBeat=87000, beatsSeen=False) == "ok"  # an older server sends none: nothing to judge
    assert ok(lastBeat=87000, hidden=True) == "ok"  # a hidden tab is throttled by the browser
    assert ok(lastBeat=0) == "ok"


def test_the_slow_note_shows_only_while_waiting_and_online():
    assert run('m.slowNote({phase: "processing", waitedMs: 9000, offline: false})') == "slow"
    assert run('m.slowNote({phase: "processing", waitedMs: 3000, offline: false})') == ""
    assert run('m.slowNote({phase: "processing", waitedMs: 9000, offline: true})') == ""  # offline has its own, clearer note
    assert run('m.slowNote({phase: "listening", waitedMs: 9000, offline: false})') == ""


def test_the_limits_are_in_step_with_the_server():
    limits = run("({beat: m.BEAT_EVERY_MS, stale: m.BEAT_STALE_MS, resend: m.RESEND_MAX_MS, connect: m.CONNECT_MAX_MS, close: m.CLOSE_MAX_MS})")
    import bot

    assert limits["beat"] == bot.HEARTBEAT_SECS * 1000  # the page counts beats at the pace the server sends them
    assert limits["stale"] >= 3 * limits["beat"]  # at least three missed beats: one late beat is not a dead connection
    assert limits["close"] < limits["connect"]
