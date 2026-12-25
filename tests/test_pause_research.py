"""The numbers in docs/PAUSE_RESEARCH.md and docs/INTERVIEW_GUIDE.md are read from the real code. These tests pin them, so the documents cannot drift from the app."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import conversation as c  # noqa: E402
import pause_model as pm  # noqa: E402


def _waits(lang, scale, extra=0.2):
    seat = c.Seat(lang=lang, hears="hi" if lang == "en" else "en")
    d = c.Dispatcher(seat, after_stop=0.2, fallback=0.9, patience=1.2, extra=extra, max_hold=15.0, settle=0.8)  # settle 0.8 = the research default (the app default is lower since update FW)
    d.scale = scale
    return d.finished_wait(), d.finished_wait() + d.mid_sentence_wait()


@pytest.mark.parametrize("scale,first,second", [(0.7, 0.70, 1.54), (1.0, 1.00, 2.20), (1.8, 1.80, 3.96)])
def test_english_waits_match_the_documented_table(scale, first, second):
    f, s = _waits("en", scale)
    assert f == pytest.approx(first, abs=0.005) and s == pytest.approx(second, abs=0.005)


@pytest.mark.parametrize("scale,first,second", [(0.7, 0.84, 1.68), (1.0, 1.20, 2.40), (1.8, 2.16, 4.32)])
def test_hindi_and_telugu_waits_match_the_documented_table(scale, first, second):
    f, s = _waits("hi", scale)
    assert f == pytest.approx(first, abs=0.005) and s == pytest.approx(second, abs=0.005)


def test_the_documented_learned_wait_table():
    expected = {0.7: [(0.70, 1.54), (1.10, 2.74), (1.50, 3.94)], 1.0: [(1.00, 2.20), (1.40, 3.40), (1.80, 4.60)], 1.8: [(1.80, 3.96), (2.20, 5.16), (2.60, 6.36)]}
    for scale, rows in expected.items():
        for learned, (first, second) in zip((0.0, 0.8, 1.6), rows):
            seat = c.Seat(lang="en", hears="hi")
            d = c.Dispatcher(seat, after_stop=0.2, fallback=0.9, patience=1.2, extra=0.2, max_hold=15.0, settle=0.8)
            d.scale, d.learned = scale, learned
            assert d.finished_wait() == pytest.approx(first, abs=0.005)
            assert d.finished_wait() + d.mid_sentence_wait() == pytest.approx(second, abs=0.005)


def test_the_log_normal_fits_agree_with_the_percentages_the_authors_published():
    # Fitted from median and mean only, compared with numbers the fit did not use (Heldner and Edlund 2010, Table 7)
    for key, over500, over1000 in (("P3", 0.560, 0.277), ("P4", 0.596, 0.310)):
        mu, sg = pm.POPULATIONS[key][1]
        assert 1 - pm.cdf(0.5, mu, sg) == pytest.approx(over500, abs=0.012)
        assert 1 - pm.cdf(1.0, mu, sg) == pytest.approx(over1000, abs=0.012)


def test_quantile_is_the_inverse_of_cdf():
    mu, sg = pm.POPULATIONS["P2"][1]
    for p in (0.5, 0.9, 0.99):
        assert pm.cdf(pm.quantile(p, mu, sg), mu, sg) == pytest.approx(p, abs=1e-6)


def test_the_voice_detector_start_lag_is_the_default_in_the_simulation():
    import simulate_waits as sw

    assert sw.START_LAG == 0.2
