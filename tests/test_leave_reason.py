"""The other person is told WHY someone is gone: they left on purpose (End, closed page) or the connection dropped."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import conversation as c  # noqa: E402


def two_in_a_room():
    hub = c.Hub()
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    hub.join("ROOM12", a, create=True)
    hub.join("ROOM12", b, create=False)
    return hub, a, b


def test_nobody_is_gone_while_both_are_here():
    hub, a, b = two_in_a_room()
    assert hub.state(a)["gone"] is None and hub.state(b)["gone"] is None


def test_pressing_end_is_reported_as_left():
    hub, a, b = two_in_a_room()
    b.bye = True
    remaining = hub.leave(b)
    assert remaining == [a]
    assert hub.state(a)["partner"] is False
    assert hub.state(a)["gone"] == "left"


def test_a_dropped_connection_is_reported_as_lost():
    hub, a, b = two_in_a_room()
    hub.leave(b)  # no "bye" arrived: the connection just died
    assert hub.state(a)["gone"] == "lost"


def test_coming_back_clears_the_note_and_the_flag():
    hub, a, b = two_in_a_room()
    b.bye = True
    hub.leave(b)
    again = c.Seat(lang="hi")
    hub.join("ROOM12", again, create=False)
    assert hub.state(a)["partner"] is True
    assert hub.state(a)["gone"] is None
    assert again.bye is False


def test_an_empty_room_keeps_no_note():
    hub, a, b = two_in_a_room()
    hub.leave(a)
    hub.leave(b)
    assert "ROOM12" not in hub.exits


def test_a_person_alone_before_anyone_came_has_no_gone_note():
    hub = c.Hub()
    a = c.Seat(lang="en")
    hub.join("ROOM12", a, create=True)
    assert hub.state(a)["gone"] is None
