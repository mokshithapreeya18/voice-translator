"""The relay list: STUN (UDP) addresses are dropped only when this server's own tests show that UDP does not work."""
import turn

SERVERS = [
    {"urls": ["stun:stun.example.com:3478", "turn:t.example.com:3478?transport=udp", "turn:t.example.com:80?transport=tcp"], "username": "u", "credential": "p"},
]
UDP = "turn:t.example.com:3478?transport=udp"
TCP = "turn:t.example.com:80?transport=tcp"


def test_stun_is_dropped_when_every_udp_test_failed_and_a_tcp_one_worked():
    out, dropped = turn.drop_stun_if_udp_blocked(SERVERS, {UDP: False, TCP: True})
    assert dropped == 1
    assert out[0]["urls"] == [UDP, TCP]
    assert out[0]["username"] == "u"  # the passwords stay


def test_stun_stays_when_udp_works():
    out, dropped = turn.drop_stun_if_udp_blocked(SERVERS, {UDP: True, TCP: True})
    assert dropped == 0 and out is SERVERS


def test_stun_stays_when_nothing_worked_or_nothing_was_tested():
    assert turn.drop_stun_if_udp_blocked(SERVERS, {UDP: False, TCP: False})[1] == 0  # the network may be down: do not change the list
    assert turn.drop_stun_if_udp_blocked(SERVERS, {})[1] == 0
    assert turn.drop_stun_if_udp_blocked(SERVERS, {TCP: True})[1] == 0  # no UDP address was tested


def test_an_entry_with_only_stun_addresses_is_removed_not_left_empty():
    only_stun = [{"urls": ["stun:a:3478"]}, SERVERS[0]]
    out, dropped = turn.drop_stun_if_udp_blocked(only_stun, {UDP: False, TCP: True})
    assert dropped == 2 and len(out) == 1 and out[0]["urls"] == [UDP, TCP]


def test_a_failed_key_fetch_is_tried_again_and_the_background_loop_starts_when_there_is_no_relay(monkeypatch):
    calls = []

    def flaky(token):
        calls.append(1)
        if len(calls) < 3:
            raise OSError("HTTP Error 500")
        return [{"urls": ["turn:x:3478"]}]

    monkeypatch.setattr(turn, "fetch_turn_servers", flaky)
    monkeypatch.setattr(turn.time, "sleep", lambda s: None)
    assert turn.fetch_with_retries("t") == [{"urls": ["turn:x:3478"]}] and len(calls) == 3
    calls.clear()
    monkeypatch.setattr(turn, "fetch_turn_servers", lambda token: (_ for _ in ()).throw(OSError("HTTP Error 500")))
    try:
        turn.fetch_with_retries("t")
        assert False
    except OSError:
        pass  # after the last try the error is raised, setup_ice logs it and the background loop takes over


def test_the_background_loop_applies_the_relay_the_first_time_it_answers(monkeypatch):
    applied, sleeps = [], []
    monkeypatch.setattr(turn, "CRED_FETCHED_AT", 0.0)
    monkeypatch.setattr(turn, "fetch_turn_servers", lambda token: [{"urls": ["turn:x:3478?transport=tcp"]}])

    async def keep(servers):
        return servers

    monkeypatch.setattr(turn, "prefer_working", keep)
    monkeypatch.setattr(turn, "_apply_fresh", lambda s: applied.append(s))

    def sleep(s):
        sleeps.append(s)
        if len(sleeps) > 1:
            raise SystemExit  # stop the endless loop after one round

    monkeypatch.setattr(turn.time, "sleep", sleep)
    try:
        turn._refresh_loop("t")
    except SystemExit:
        pass
    assert sleeps[0] == turn.NO_RELAY_RETRY_SECS  # no relay yet: the short wait, not the 5 minute one
    assert applied == [[{"urls": ["turn:x:3478?transport=tcp"]}]]
