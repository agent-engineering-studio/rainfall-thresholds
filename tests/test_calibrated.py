"""The shipped lines, by rain and area, are fitted again from the data (#33, #35)."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest

from benchmarks import fitted as build
from rainfall_thresholds import (
    ITALICA_T5,
    MIN_EVENTS,
    PowerLawThreshold,
    choose_threshold,
    event_against_threshold,
    load_fitted,
)
from rainfall_thresholds.calibrated import resolve_area

F = load_fitted()


def test_the_file_is_what_the_data_give() -> None:
    """Every line, every rung: alpha and beta, without the bootstrap."""
    for rain in ("gauges", "radar_sri"):
        rows = build.events_of(rain)
        assert dict(F.counts[rain]) == dict(Counter(r for r, _, _ in rows))
        for area, level, pairs in build.areas(rows):
            line = F.get(rain, area)
            assert line is not None and line.level == level
            refit = build.fit(pairs, rain, resamples=0)
            assert line.n_events == refit.n_events >= MIN_EVENTS
            for shipped, again in zip(line.ladder.rungs, refit.rungs, strict=True):
                assert shipped.threshold.alpha == pytest.approx(again.threshold.alpha, rel=1e-12)
                assert shipped.threshold.beta == pytest.approx(again.threshold.beta, rel=1e-12)
    assert len(F.lines) == 25


@pytest.mark.parametrize(
    ("rain", "area"), [("gauges", "Sardegna"), ("gauges", "Abruzzo"), ("radar_sri", "central")]
)
def test_the_ranges_are_what_the_bootstrap_gives(rain: str, area: str) -> None:
    rows = build.events_of(rain)  # type: ignore[arg-type]
    pairs = next(p for a, _, p in build.areas(rows) if a == area)
    again = build.fit(pairs, rain, resamples=F.resamples)  # type: ignore[arg-type]
    line = F.get(rain, area)  # type: ignore[arg-type]
    assert line is not None
    for shipped, refit in zip(line.ladder.rungs, again.rungs, strict=True):
        assert shipped.alpha_range == pytest.approx(refit.alpha_range, rel=1e-12)
        assert shipped.beta_range == pytest.approx(refit.beta_range, rel=1e-12)


def test_the_gauge_t5_of_italy_and_the_macroregions_are_italica_t5() -> None:
    for area, t5 in ITALICA_T5.items():
        line = choose_threshold(area).threshold
        assert line.alpha == pytest.approx(t5.alpha, abs=5e-4)
        assert line.beta == pytest.approx(t5.beta, abs=5e-5)
        assert line.rain == t5.rain == "gauges"


def test_a_region_with_enough_landslides_has_its_own_line() -> None:
    c = choose_threshold("Liguria")
    assert c.calibrated and c.area == "Liguria" and c.reasons == ()
    assert c.fitted.level == "region" and c.fitted.n_events == 1603
    assert c.fitted.period == "1996-2021" and "e-ITALICA" in c.fitted.catalogue
    assert choose_threshold(7) == c  # ISTAT code
    assert choose_threshold("07") == c


def test_a_region_with_too_few_has_its_macroregion_not_calibrated() -> None:
    c = choose_threshold("Valle d'Aosta")
    assert not c.calibrated and c.fitted.area == "northern"
    assert "68 landslides" in c.reasons[0] and "northern Italy" in c.reasons[0]
    assert "16.2 %" in c.reasons[1] and "high" in c.reasons[1]
    molise = choose_threshold("Molise")
    assert len(molise.reasons) == 1  # as fitted there: nothing more to say
    radar = choose_threshold("Calabria", rain="radar_sri")
    assert not radar.calibrated and radar.fitted.area == "southern"
    assert radar.threshold.rain == "radar_sri"


def test_italy_and_the_macroregions_are_calibrated() -> None:
    assert choose_threshold().calibrated and choose_threshold().area == "italy"
    assert choose_threshold("central", rain="radar_sri").calibrated
    assert resolve_area("southern") == ("southern", "macroregion")
    with pytest.raises(ValueError, match="unknown region"):
        choose_threshold("Bavaria")
    with pytest.raises(ValueError, match="unknown region"):
        choose_threshold(99)
    with pytest.raises(ValueError, match="unknown region"):
        resolve_area(True)
    with pytest.raises(ValueError, match="rain must be"):
        choose_threshold("Liguria", rain="satellite")  # type: ignore[arg-type]


def test_merging_rain_has_no_line_and_says_so() -> None:
    c = choose_threshold("Liguria", rain="merging")
    assert not c.calibrated and c.fitted.rain == "gauges" and c.rain == "merging"
    assert "Merging" in c.reasons[0]


def test_a_radar_line_is_much_lower_than_the_gauge_line() -> None:
    radar = choose_threshold(rain="radar_sri")
    gauges = choose_threshold()
    assert radar.threshold.alpha < gauges.threshold.alpha / 10
    assert radar.fitted.period == "2018-2025" and radar.fitted.n_events == 1294


T0 = datetime(2026, 10, 10, tzinfo=UTC)
HOURS = {T0 + timedelta(hours=k): v for k, v in enumerate([0.0, 10.0, 20.0, 5.0, 0.0, 0.0])}


def test_a_line_of_another_rain_is_refused() -> None:
    gauges = choose_threshold().threshold
    radar = choose_threshold(rain="radar_sri").threshold
    kw = {"no_rain_break_hours": 2, "min_event_mm": 1.0}
    with pytest.raises(ValueError, match="fitted on 'gauges' rain and the series is 'radar_sri'"):
        event_against_threshold(HOURS, gauges, rain="radar_sri", **kw)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="fitted on 'radar_sri'"):
        event_against_threshold(HOURS, radar, rain="gauges", **kw)  # type: ignore[arg-type]
    # The same rain, a factor that bridges gauge to radar, or a knowing yes.
    assert event_against_threshold(HOURS, radar, rain="radar_sri", **kw)  # type: ignore[arg-type]
    bridged = event_against_threshold(
        HOURS,
        gauges,
        rain="radar_sri",
        radar_gauge_factor=0.68,
        **kw,  # type: ignore[arg-type]
    )
    assert bridged is not None and bridged.threshold.alpha == pytest.approx(0.68 * gauges.alpha)
    assert event_against_threshold(
        HOURS,
        gauges,
        rain="merging",
        allow_other_rain=True,
        **kw,  # type: ignore[arg-type]
    )
    # Not said on either side: nothing to check.
    plain = PowerLawThreshold(alpha=7.0, beta=0.5)
    assert event_against_threshold(HOURS, plain, rain="radar_sri", **kw)  # type: ignore[arg-type]
    assert event_against_threshold(HOURS, gauges, **kw)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="rain must be"):
        event_against_threshold(HOURS, gauges, rain="snow", **kw)  # type: ignore[arg-type]


def test_an_assessment_reads_its_ladder() -> None:
    c = choose_threshold("Liguria")
    a = event_against_threshold(
        HOURS, c.threshold, rain="gauges", no_rain_break_hours=2, min_event_mm=1.0
    )
    assert a is not None
    reading = a.on(c.ladder)
    # 35 mm in 3 h: above T10, below T50 in Liguria.
    assert (
        reading.passed == "T10"
        and reading.excess_decades["T50"] < 0 < reading.excess_decades["T10"]
    )
    assert reading.excess_decades["T5"] == pytest.approx(a.excess_decades)
    record = a.as_record(where=None, licence="CC0-1.0") if a.event.source else None
    assert record is None  # no source label: no record


def test_a_threshold_says_its_rain() -> None:
    t = PowerLawThreshold(alpha=7.0, beta=0.5, rain="radar_sri")
    assert t == PowerLawThreshold(alpha=7.0, beta=0.5)  # the same line
    assert t.scaled(2).rain == "radar_sri"
    with pytest.raises(ValueError, match="rain must be"):
        PowerLawThreshold(alpha=7.0, beta=0.5, rain="snow")  # type: ignore[arg-type]
