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
