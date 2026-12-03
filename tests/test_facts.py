from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from rainfall_thresholds import ITALICA_T5, choose_threshold
from rainfall_thresholds.facts import (
    ALERT_URL,
    ITALICA_EVENTS,
    RULE,
    assess_facts,
    fit_facts,
    resolve,
    threshold_facts,
)

T0 = datetime(2026, 10, 10, tzinfo=UTC)


def series(values: list[float | None]) -> list[tuple[datetime, float | None]]:
    return [(T0 + timedelta(hours=i), v) for i, v in enumerate(values)]


def test_every_answer_carries_the_rule() -> None:
    assert ALERT_URL in RULE and "not an alert" in RULE
    assert threshold_facts("italy", 24)["rule"] == RULE
    assert assess_facts(series([0]), "italy")["rule"] == RULE
    assert fit_facts([(1, 10), (10, 30), (100, 90)])["rule"] == RULE


def test_regions_resolve_like_e_italica() -> None:
    assert resolve("Abruzzo") == "central"
    assert resolve("southern") == "southern"
    with pytest.raises(ValueError, match="unknown region"):
        resolve("Bavaria")


def test_threshold_facts() -> None:
    f = threshold_facts("Liguria", 24)
    assert f["threshold"]["area"] == "Liguria" and f["threshold"]["calibrated"] is True
    assert f["threshold"]["landslides"] == 1603 and f["threshold"]["rain"] == "gauges"
    assert f["cumulated_mm"] == 32.5
    assert f["intensity_mm_h"] == 1.36
    assert [r["rung"] for r in f["ladder"]] == ["T1", "T5", "T10", "T50"]
    t5 = f["ladder"][1]
    assert t5["cumulated_low_mm"] < t5["cumulated_mm"] == 32.5 < t5["cumulated_high_mm"]


def test_threshold_facts_of_a_region_with_too_few_landslides() -> None:
    f = threshold_facts("Molise", 24)
    assert f["threshold"]["area"] == "central" and f["threshold"]["calibrated"] is False
    assert "17 landslides" in f["threshold"]["reasons"][0]
    assert f["threshold"]["landslides"] == ITALICA_EVENTS["central"] == 1890
    r = threshold_facts("Molise", 24, rain="merging")["threshold"]
    assert r["rain"] == "gauges" and "Merging" in r["reasons"][0]


def test_threshold_facts_on_radar_rain() -> None:
    f = threshold_facts("Liguria", 24, rain="radar_sri")
    assert f["threshold"]["rain"] == "radar_sri" and f["threshold"]["calibrated"] is True
    assert f["cumulated_mm"] < threshold_facts("Liguria", 24)["cumulated_mm"] / 2


def test_assess_reads_the_storm_and_flags_what_it_cannot_vouch_for() -> None:
    f = assess_facts(series([20, 30, None, 20, *[0] * 6, 1.0, 1.5]), "Calabria", source="radar")
    assert len(f["events"]) == 2
    storm = f["strongest"]
    assert storm["total_mm"] == 70.0 and storm["unmeasured_h"] == 1
    t = choose_threshold("Calabria").threshold
    assert storm["exceedance_decades"] == round(t.exceedance(70 / 4, 4), 2)
    assert storm["ladder"]["passed"] == "T50" and storm["ladder"]["certain"] is True
    assert f["above_threshold"] is True
    assert any("not gauge rain" in n for n in f["notes"])
    assert any("lower bound" in n for n in f["notes"])


def test_assess_with_gauge_rain_and_no_event() -> None:
    f = assess_facts(series([0, 0, 0]), "italy", source="rain gauge")
    assert f["strongest"] is None and f["above_threshold"] is None
    assert f["notes"] == []


def test_assess_with_a_seasonal_dry_gap() -> None:
    wet: list[float | None] = [
        5.0,
        *[0.0] * 10,
        5.0,
    ]  # ten dry hours: two events at 6 h, one at 48 h
    assert len(assess_facts(series(wet), "italy")["events"]) == 2
    assert len(assess_facts(series(wet), "italy", no_rain_break_hours="seasonal")["events"]) == 1
    with pytest.raises(ValueError, match="seasonal"):
        assess_facts(series(wet), "italy", no_rain_break_hours="weekly")
    assert ITALICA_T5["italy"].alpha == pytest.approx(choose_threshold().threshold.alpha, abs=5e-4)


def test_fit_facts_skips_zero_durations() -> None:
    f = fit_facts([(0, 5), (1, 10), (10, 30), (100, 90)], percentile=5)
    assert f["landslides"] == 3


def test_assess_on_radar_rain_uses_the_radar_line_and_says_what_it_is() -> None:
    f = assess_facts(series([20, 30, 0]), "Liguria", source="DPC SRI", rain="radar_sri")
    assert f["threshold"]["rain"] == "radar_sri" and f["rain"] == "radar_sri"
    assert any("radar line is flat" in n for n in f["notes"])
    assert not any("not gauge rain" in n for n in f["notes"])
