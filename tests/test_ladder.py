"""The ladder T1/T5/T10/T50 and the bootstrap range of alpha and beta (#34)."""

from __future__ import annotations

import math

import pytest

from rainfall_thresholds import Ladder, Rung, fit_ladder, fit_threshold
from rainfall_thresholds.ladder import rung_name
from rainfall_thresholds.threshold import PowerLawThreshold

# A cloud of events around I = 10 D^-0.6, spread in a fixed pattern.
EVENTS = [
    (d, 10 * d**-0.6 * 10 ** (0.3 * math.sin(7 * k)))
    for k, d in enumerate([1, 2, 3, 5, 8, 12, 18, 24, 36, 48, 72, 96, 120, 200] * 5)
]


def test_the_t5_rung_is_the_t5_fit() -> None:
    ladder = fit_ladder(EVENTS, resamples=0)
    t5 = fit_threshold(EVENTS, percentile=5).threshold
    assert ladder["T5"].threshold == t5
    assert ladder.names() == ["T1", "T5", "T10", "T50"]
    alphas = [r.threshold.alpha for r in ladder.rungs]
    assert alphas == sorted(alphas)  # T1 lowest, T50 highest
    assert len({r.threshold.beta for r in ladder.rungs}) == 1  # same slope, lowered
    # No resample: each range is the value itself.
    assert ladder["T5"].alpha_range == (t5.alpha, t5.alpha)


def test_the_ranges_hold_the_fit_and_are_reproducible() -> None:
    a = fit_ladder(EVENTS, resamples=200, seed=7, rain="gauges")
    b = fit_ladder(EVENTS, resamples=200, seed=7, rain="gauges")
    assert a == b
    assert fit_ladder(EVENTS, resamples=200, seed=8) != a
    for r in a.rungs:
        low, high = r.alpha_range
        assert low < r.threshold.alpha < high
        assert r.beta_range[0] < r.threshold.beta < r.beta_range[1]
        assert r.threshold.rain == "gauges"
    assert (a.n_events, a.resamples, a.confidence, a.seed) == (70, 200, 0.95, 7)
    narrow = fit_ladder(EVENTS, resamples=200, seed=7, confidence=0.5)["T5"].alpha_range
    wide = a["T5"].alpha_range
    assert wide[0] < narrow[0] < narrow[1] < wide[1]


def test_a_reading_places_an_event_and_says_how_sure() -> None:
    ladder = fit_ladder(EVENTS, resamples=200)
    t1, t5, _t10, t50 = ladder.rungs
    d = 24.0
    below = ladder.reading(0.5 * t1.intensity_range(d)[0], d)
    assert (below.passed, below.sure, below.possible) == (None, None, None)
    top = ladder.reading(2 * t50.intensity_range(d)[1], d)
    assert (top.passed, top.sure, top.possible, top.certain) == ("T50", "T50", "T50", True)
    # Just above the T5 line: passed, but not for sure.
    edge = ladder.reading(1.001 * t5.threshold.intensity(d), d)
    assert edge.passed == "T5" and edge.sure != "T5" and not edge.certain
    assert edge.excess_decades["T5"] == pytest.approx(math.log10(1.001))
    with pytest.raises(ValueError):
        ladder.reading(-1, d)


def test_intensity_range_spans_the_corners() -> None:
    r = Rung(5.0, PowerLawThreshold(alpha=10, beta=0.5), (8.0, 12.0), (0.4, 0.6))
    low, high = r.intensity_range(4.0)
    assert low == pytest.approx(8 * 4**-0.6) and high == pytest.approx(12 * 4**-0.4)
    assert r.name == "T5" and rung_name(2.5) == "T2.5"


def test_bad_arguments() -> None:
    with pytest.raises(ValueError, match="percentiles"):
        fit_ladder(EVENTS, percentiles=[0])
    with pytest.raises(ValueError, match="confidence"):
        fit_ladder(EVENTS, confidence=1)
    with pytest.raises(ValueError, match="resamples"):
        fit_ladder(EVENTS, resamples=-1)
    with pytest.raises(ValueError, match="at least 3"):
        fit_ladder([(1, 1), (2, 1)])
    with pytest.raises(ValueError, match="same duration"):
        fit_ladder([(3, 1), (3, 2), (3, 4)])
    ladder: Ladder = fit_ladder(EVENTS, resamples=0)
    with pytest.raises(KeyError, match="T2"):
        ladder["T2"]


def test_a_resample_with_a_single_duration_is_drawn_again() -> None:
    # Two durations, one of them once: some resamples miss it and have no slope.
    events = [(1.0, 5.0), (1.0, 6.0), (1.0, 4.0), (1.0, 5.5), (10.0, 1.0)]
    ladder = fit_ladder(events, resamples=50, seed=1)
    assert ladder.resamples == 50
