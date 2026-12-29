"""Whoever creates a room chooses the engine (Cascading or Speech-to-speech) for everybody in it."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import conversation as c  # noqa: E402


def seats(creator_engine, visitor_engine):
    return c.Seat(lang="en", engine=creator_engine), c.Seat(lang="hi", engine=visitor_engine)


@pytest.mark.parametrize("engine", ["standard", "direct"])
def test_a_visitor_with_the_same_engine_as_the_creator_joins(engine):
    hub = c.Hub()
    a, b = seats(engine, engine)
    hub.join("ROOM12", a, create=True)
    hub.join("ROOM12", b, create=False)
    assert hub.rooms["ROOM12"] == [a, b]


@pytest.mark.parametrize("creator,visitor", [("direct", "standard"), ("standard", "direct")])
def test_a_visitor_cannot_choose_a_different_engine_than_the_creator(creator, visitor):
    hub = c.Hub()
    a, b = seats(creator, visitor)
    hub.join("ROOM12", a, create=True)
    with pytest.raises(c.EngineMismatch) as refused:
        hub.join("ROOM12", b, create=False)
    assert refused.value.expected == creator  # the page is told which engine to use
    assert hub.rooms["ROOM12"] == [a]  # a refused visitor changes nothing
    assert b.room is None


def test_the_invite_check_tells_the_visitor_which_engine_the_room_runs():
    hub = c.Hub()
    a = c.Seat(lang="en", engine="direct")
    assert hub.info("ROOM12") == {"state": "open", "partner_lang": None}  # nobody there: nothing to follow
    hub.join("ROOM12", a, create=True)
    assert hub.info("room12")["engine"] == "direct"
    assert hub.info("room12")["state"] == "waiting"


def test_the_choice_is_forgotten_when_the_room_is_empty_and_a_new_creator_chooses_again():
    hub = c.Hub()
    a = c.Seat(lang="en", engine="direct")
    hub.join("ROOM12", a, create=True)
    hub.leave(a)
    assert "ROOM12" not in hub.engines
    other = c.Seat(lang="te", engine="standard")
    hub.join("ROOM12", other, create=True)
    assert hub.room_engine("ROOM12") == "standard"


def test_the_creator_staying_decides_even_when_the_first_seat_leaves_and_a_visitor_stays():
    hub = c.Hub()
    a, b = seats("direct", "direct")
    hub.join("ROOM12", a, create=True)
    hub.join("ROOM12", b, create=False)
    hub.leave(a)  # the creator walks out: the room still runs the engine that was chosen
    third = c.Seat(lang="en", engine="standard")
    with pytest.raises(c.EngineMismatch):
        hub.join("ROOM12", third, create=False)


def test_a_creator_who_reconnects_with_another_engine_changes_the_room_engine():
    hub = c.Hub()
    a, b = seats("direct", "direct")
    hub.join("ROOM12", a, create=True)
    hub.join("ROOM12", b, create=False)
    a2 = c.Seat(lang="en", engine="standard", client_id="tab1")
    a.client_id = "tab1"
    hub.join("ROOM12", a2, create=True)  # same person, back with the standard engine (direct stopped working)
    assert hub.room_engine("ROOM12") == "standard"


def test_when_speech_to_speech_fails_the_room_carries_on_with_the_standard_engine():
    hub = c.Hub()
    a = c.Seat(lang="en", engine="direct")
    hub.join("ROOM12", a, create=True)
    hub.downgrade_engine("ROOM12")
    assert hub.info("ROOM12")["engine"] == "standard"
    b = c.Seat(lang="hi", engine="standard")
    hub.join("ROOM12", b, create=False)  # not turned away
    assert hub.rooms["ROOM12"] == [a, b]


def test_a_visitor_whose_speech_to_speech_failed_is_let_in_with_the_standard_engine():
    hub = c.Hub()
    a = c.Seat(lang="en", engine="direct")
    hub.join("ROOM12", a, create=True)
    b = c.Seat(lang="hi", engine="standard")
    with pytest.raises(c.EngineMismatch):
        hub.join("ROOM12", b, create=False)  # without the failure flag a visitor still follows the creator
    hub.join("ROOM12", b, create=False, fallback=True)  # the failure flag: carry on with Standard
    assert hub.room_engine("ROOM12") == "standard"


def test_the_failure_flag_never_lets_a_visitor_switch_to_speech_to_speech():
    hub = c.Hub()
    a, b = seats("standard", "direct")
    hub.join("ROOM12", a, create=True)
    with pytest.raises(c.EngineMismatch):
        hub.join("ROOM12", b, create=False, fallback=True)


def test_a_person_already_in_the_room_is_never_refused_by_the_engine_check():
    hub = c.Hub()
    a, b = seats("direct", "direct")
    hub.join("ROOM12", a, create=True)
    hub.join("ROOM12", b, create=False)
    hub.join("ROOM12", b, create=False)  # a repeated join of the same seat changes nothing
    assert hub.rooms["ROOM12"] == [a, b]


def test_one_device_calls_are_not_affected():
    hub = c.Hub()
    assert hub.engines == {}
    assert hub.room_engine("NOROOM") is None
