from conversation import Hub, Seat, clean_name


def test_clean_name_tidies_and_limits():
    assert clean_name("  Ravi   Kumar ") == "Ravi Kumar"
    assert clean_name("<b>Ravi</b>") == "bRavi/b"
    assert clean_name("a\x00b\nc") == "abc" or clean_name("a\x00b\nc") == "ab c"
    assert len(clean_name("x" * 100)) == 24
    assert clean_name(None) == "" and clean_name(123) == "123"


def test_other_person_sees_the_name_before_and_after_joining():
    hub = Hub()
    a, b = Seat(lang="en"), Seat(lang="hi")
    a.name, b.name = "Mokshitha", "Ravi"
    hub.join("K7M2QX", a, create=True)
    assert hub.info("K7M2QX")["partner_name"] == "Mokshitha"
    hub.join("K7M2QX", b, create=False)
    assert hub.state(a)["partner_name"] == "Ravi"
    assert hub.state(b)["partner_name"] == "Mokshitha"


def test_no_name_is_an_empty_string():
    hub = Hub()
    a = Seat(lang="en")
    hub.join("K7M2QX", a, create=True)
    assert hub.state(a)["partner_name"] == ""
