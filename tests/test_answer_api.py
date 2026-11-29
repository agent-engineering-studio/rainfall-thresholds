"""What a tool server needs, as plain functions: each tool is one call."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

import rainfall_thresholds
from rainfall_thresholds.facts import (
    ANSWER_RULES,
    RULE,
    assess_facts,
    check_answer,
    fit_facts,
    margin_facts,
    parse_series,
    published_facts,
    threshold_facts,
    trust_facts,
)


def test_the_rules_for_whoever_words_the_answers() -> None:
    assert rainfall_thresholds.ANSWER_RULES is ANSWER_RULES
    assert "not an alert" in ANSWER_RULES and "null, never 0" in ANSWER_RULES
    assert RULE in ANSWER_RULES
    for name in ("trust_facts", "margin_facts", "check_answer"):
        assert name in ANSWER_RULES


def test_a_series_with_iso_times() -> None:
    series = parse_series(
        [
            ("2026-10-10T00:00Z", 20.0),
            ("2026-10-10T01:00+00:00", None),
            (datetime(2026, 10, 10, 2, tzinfo=UTC), 30.0),
        ]
    )
    assert [t for t, _ in series] == [datetime(2026, 10, 10, h, tzinfo=UTC) for h in range(3)]
    assert [mm for _, mm in series] == [20.0, None, 30.0]
    with pytest.raises(ValueError):
        parse_series([("yesterday", 1.0)])


def test_every_function_answers_with_facts_and_the_rule() -> None:
    t = threshold_facts("Abruzzo", 24)
    assert t["threshold"]["macroregion"] == "central" and t["rule"] == RULE
    series: list[tuple[datetime | str, float | None]] = [
        ("2026-10-10T00:00Z", 20.0),
        ("2026-10-10T01:00Z", None),
        ("2026-10-10T02:00Z", 30.0),
    ]
    a = assess_facts(series, "Calabria", source="DPC SRT1")
    assert a["strongest"]["total_mm"] == 50.0 and a["strongest"]["unmeasured_h"] == 1
    f = fit_facts([(1, 10), (10, 30), (100, 90)])
    assert f["landslides"] == 3
    wrong_unit = f"it asks {t['cumulated_mm']} mm/h"  # a total, written as an intensity
    c = check_answer(wrong_unit, t)
    assert c["faithful"] is False and c["misquotes"][0]["fault"] == "unit"
    assert check_answer(f"it asks {t['cumulated_mm']} mm", t) == {"misquotes": [], "faithful": True}


def test_trust_margin_and_published() -> None:
    t = trust_facts("Valle d'Aosta")
    assert t["position"] == "high" and t["landslides"] == 68
    series: list[tuple[datetime | str, float | None]] = [
        ("2026-10-10T00:00Z", 3.0),
        ("2026-10-10T01:00Z", 4.0),
    ]
    g = margin_facts(series, "Calabria", source="rain gauge")
    assert g["going_on"] is True and [n["more_h"] for n in g["needed"]] == [1, 3, 6]
    p = published_facts("Sicilia")
    assert p["published"][0]["id"] == "sicilia-t5"


def test_what_the_library_refuses_is_an_error_to_read() -> None:
    with pytest.raises(ValueError, match="unknown region"):
        threshold_facts("Bavaria", 24)
