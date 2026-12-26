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


def test_the_other_page_is_told_even_if_re_pointing_the_pipeline_fails():
    import asyncio
    hub, a, b = two_in_a_room()
    told = []

    async def broken_apply():
        raise RuntimeError("pipeline already closing")

    async def notify(message):
        told.append(message)

    a.apply, a.notify = broken_apply, notify
    b.bye = True
    asyncio.run(hub.sync(hub.leave(b)))
    assert told and told[-1]["partner"] is False and told[-1]["gone"] == "left"


def test_a_page_that_cannot_be_reached_does_not_stop_the_other_from_being_told():
    import asyncio
    hub, a, b = two_in_a_room()
    told = []

    async def dead_notify(message):
        raise RuntimeError("page gone")

    async def notify(message):
        told.append(message)

    a.notify, b.notify = dead_notify, notify
    asyncio.run(hub.sync([a, b]))
    assert len(told) == 1


def test_the_page_is_told_even_when_the_pipeline_hangs():
    import asyncio

    hub, a, b = two_in_a_room()
    told = []

    async def stuck():
        await asyncio.sleep(60)

    async def notify(msg):
        told.append(msg)

    a.apply, a.notify = stuck, notify
    b.bye = True
    remaining = hub.leave(b)

    async def go():
        await asyncio.wait_for(hub.sync(remaining), timeout=20)

    asyncio.run(go())
    assert told and told[0]["gone"] == "left" and told[0]["partner"] is False


def test_leaving_twice_is_harmless():
    hub, a, b = two_in_a_room()
    b.bye = True
    assert hub.leave(b) == [a]  # the goodbye message
    assert hub.leave(b) == []   # the connection closing afterwards
    assert hub.state(a)["gone"] == "left"
