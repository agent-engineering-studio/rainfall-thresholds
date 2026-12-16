from __future__ import annotations

import math
from itertools import pairwise

import pytest

from rainfall_thresholds import auc, best_cutoff, cutoff_at_budget, roc, skill, skill_at_budget


def test_skill_counts_both_sides_at_the_cutoff() -> None:
    s = skill([0.5, 0.2, -0.1, 0.0], [-1.0, -0.5, 0.0, 0.3, -0.2], cutoff=0.0)
    assert (s.caught, s.landslides, s.alerts, s.ordinary) == (3, 4, 2, 5)
    assert s.hit_rate == 0.75
    assert s.alert_share == 0.4
    assert s.discrimination == pytest.approx(1.875)
    assert s.alerts_per_caught == pytest.approx(2 / 3)


def test_not_measured_is_left_out_and_counted() -> None:
    s = skill([0.5, None, math.nan], [None, -1.0], cutoff=0.0)
    assert (s.caught, s.landslides, s.ordinary, s.unmeasured) == (1, 1, 1, 3)


def test_unknown_ratios_are_none_not_zero() -> None:
    empty = skill([], [], cutoff=0.0)
    assert empty.hit_rate is None and empty.alert_share is None
    assert empty.discrimination is None and empty.alerts_per_caught is None
    nothing_on_alert = skill([1.0], [-1.0], cutoff=0.0)
    assert nothing_on_alert.alert_share == 0.0
    assert nothing_on_alert.discrimination is None


def test_cutoff_at_budget_is_the_kth_highest() -> None:
    ordinary = [float(x) for x in range(1, 101)]  # 1..100
    assert cutoff_at_budget(ordinary, 0.05) == 96.0
    assert cutoff_at_budget(ordinary, 0.001) == 100.0  # at least one unit
    assert cutoff_at_budget(ordinary, 1.0) == 1.0


def test_ties_can_put_more_than_the_budget_on_alert() -> None:
    s = skill_at_budget([], [5.0, 5.0, 5.0, 1.0], budget=0.25)
    assert s.cutoff == 5.0
    assert s.alert_share == 0.75


def test_a_floor_never_alerts() -> None:
    mostly_zero = [0.0] * 98 + [0.4, 0.9]
    assert cutoff_at_budget(mostly_zero, 0.05) == 0.0
    assert cutoff_at_budget(mostly_zero, 0.05, floor=0.0) == 0.4
    assert cutoff_at_budget([0.0, 0.0], 0.5, floor=0.0) == math.inf


def test_cutoff_without_scores_is_infinite_and_budget_is_checked() -> None:
    assert cutoff_at_budget([None], 0.1) == math.inf
    with pytest.raises(ValueError, match="budget"):
        cutoff_at_budget([1.0], 0.0)
    with pytest.raises(ValueError, match="budget"):
        cutoff_at_budget([1.0], 1.5)


def test_same_budget_compares_two_scores_fairly() -> None:
    # Score B alerts on everything above 0, A only on the top: at a fixed
    # cutoff B "catches more"; at the same budget they catch the same.
    ordinary = [i / 100 for i in range(100)]
    landslides = [0.97, 0.99, 0.5]
    a = skill_at_budget(landslides, ordinary, budget=0.05)
    assert a.caught == 2 and a.alert_share == 0.05
    b = skill(landslides, ordinary, cutoff=0.01)
    assert b.caught == 3 and b.alert_share == 0.99


def test_auc_ties_count_half() -> None:
    assert auc([1.0, 2.0], [0.0, 0.5]) == 1.0
    assert auc([0.0], [1.0]) == 0.0
    assert auc([1.0], [1.0]) == 0.5
    assert auc([0.0, 0.0, 1.0], [0.0, 0.0]) == pytest.approx((0.5 * 4 + 2) / 6)
    assert auc([], [1.0]) is None
    assert auc([1.0], [None]) is None


def test_tss_is_hit_rate_minus_alert_share() -> None:
    s = skill([0.5, 0.2, -0.1, 0.0], [-1.0, -0.5, 0.0, 0.3, -0.2], cutoff=0.0)
    assert s.tss == pytest.approx(0.75 - 0.4)
    assert skill([], [1.0], cutoff=0.0).tss is None
    assert skill([1.0], [], cutoff=0.0).tss is None


def test_roc_runs_from_nothing_to_everything_on_alert() -> None:
    curve = roc([3.0, 2.0, None], [2.0, 1.0, 0.0, math.nan])
    assert [p.cutoff for p in curve] == [math.inf, 3.0, 2.0, 1.0, 0.0]
    assert [(p.caught, p.alerts) for p in curve] == [(0, 0), (1, 0), (2, 1), (2, 2), (2, 3)]
    assert {(p.landslides, p.ordinary, p.unmeasured) for p in curve} == {(2, 3, 2)}
    assert curve[0].hit_rate == 0.0 and curve[-1].alert_share == 1.0


def test_roc_matches_skill_at_every_cutoff() -> None:
    landslides = [0.9, 0.4, 0.4, -0.2, 1.3]
    ordinary = [-1.0, 0.4, 0.0, -0.3, 0.1, 0.9, -0.5]
    for point in roc(landslides, ordinary):
        assert point == skill(landslides, ordinary, point.cutoff)


def test_roc_is_empty_without_one_side() -> None:
    assert roc([], [1.0]) == []
    assert roc([1.0], [None]) == []


def test_best_cutoff_maximises_tss() -> None:
    landslides = [0.9, 0.4, 0.4, -0.2, 1.3]
    ordinary = [-1.0, 0.4, 0.0, -0.3, 0.1, 0.9, -0.5]
    best = best_cutoff(landslides, ordinary)
    assert best is not None
    tss_values = [p.tss for p in roc(landslides, ordinary) if p.tss is not None]
    assert best.tss == pytest.approx(max(tss_values))
    assert best.cutoff == 0.4  # 4 of 5 caught, 2 of 7 on alert


def test_best_cutoff_prefers_the_higher_cutoff_on_a_tie() -> None:
    # Perfect separation at 2.0 and at 1.0 alike: the higher one alerts no more.
    best = best_cutoff([2.0], [0.0])
    assert best is not None and best.cutoff == 2.0 and best.tss == 1.0


def test_best_cutoff_respects_the_floor_and_has_nothing_to_choose() -> None:
    best = best_cutoff([0.0, 0.0, 1.0], [0.0, 0.0, 0.0, 0.5], floor=0.0)
    assert best is not None and best.cutoff == 1.0
    assert best_cutoff([0.0], [0.0], floor=0.0) is None
    assert best_cutoff([], [1.0]) is None


def test_auc_is_the_area_under_roc() -> None:
    landslides = [0.9, 0.4, 0.4, -0.2, 1.3]
    ordinary = [-1.0, 0.4, 0.0, -0.3, 0.1, 0.9, -0.5]
    points = [(p.alert_share or 0.0, p.hit_rate or 0.0) for p in roc(landslides, ordinary)]
    trapezoid = sum((x1 - x0) * (y0 + y1) / 2 for (x0, y0), (x1, y1) in pairwise(points))
    assert trapezoid == pytest.approx(auc(landslides, ordinary))


def test_a_zero_tss_tie_keeps_the_higher_cutoff() -> None:
    # Every cutoff is at chance (TSS 0): the highest finite one is kept.
    best = best_cutoff([1.0, 0.0], [1.0, 0.0])
    assert best is not None and best.cutoff == 1.0 and best.tss == 0.0
