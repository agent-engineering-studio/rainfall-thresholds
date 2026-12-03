"""A ladder of thresholds (T1, T5, T10, T50) with the uncertainty of alpha and beta.

One line at the 5th percentile turns a rainfall event into yes or no. The
frequentist method of Brunetti et al. (2010) and Peruccacci et al. (2012)
gives more: the same least-squares fit, lowered to several percentiles of the
residuals, is a ladder of lines. ``T1`` leaves 1 % of the triggering events
below it, ``T50`` half of them. An event above ``T50`` is wetter than half of
the rain that set landslides off; an event between ``T1`` and ``T5`` is in
the tail.

Each rung carries the range of ``alpha`` and ``beta`` over bootstrap
resamples of the events (Peruccacci et al. 2012 do the same): the events are
drawn again with replacement, the ladder is fitted again, and the range is
the central ``confidence`` share of what comes out. The resamples are drawn
from a seeded generator, so the same events give the same ranges.

:meth:`Ladder.reading` places an event on the ladder: the highest rung it is
above, and the highest it is above *for sure* and *possibly* within the
ranges. The two bounds of a rung combine the extremes of ``alpha`` and of
``beta`` independently, which is wider than the joint range: an honest
"we cannot tell" more often than strictly needed, never less.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Iterable
from dataclasses import dataclass

from rainfall_thresholds.fit import percentile_of
from rainfall_thresholds.threshold import PowerLawThreshold, Rain

#: The percentiles of the ladder.
RUNGS: tuple[float, ...] = (1.0, 5.0, 10.0, 50.0)
#: Bootstrap resamples, unless asked otherwise.
RESAMPLES = 1000


def rung_name(percentile: float) -> str:
    """``5.0`` -> ``"T5"``, ``2.5`` -> ``"T2.5"``."""
    return f"T{percentile:g}"


@dataclass(frozen=True, slots=True)
class Rung:
    """One line of the ladder, with the range of its parameters."""

    percentile: float
    threshold: PowerLawThreshold
    alpha_range: tuple[float, float]
    beta_range: tuple[float, float]

    @property
    def name(self) -> str:
        """``"T5"`` for the 5th percentile."""
        return rung_name(self.percentile)

    def intensity_range(self, duration_hours: float) -> tuple[float, float]:
        """The lowest and highest intensity the line can ask at this duration, in mm/h.

        Over the four corners of :attr:`alpha_range` x :attr:`beta_range`.
        """
        values = [
            PowerLawThreshold(alpha=a, beta=b).intensity(duration_hours)
            for a in self.alpha_range
            for b in self.beta_range
        ]
        return min(values), max(values)


@dataclass(frozen=True, slots=True)
class LadderReading:
    """Where an event sits on a ladder.

    ``passed`` is the highest rung whose line the event is above (``None``:
    below them all). ``sure`` is the highest rung the event is above even at
    the top of the rung's range, ``possible`` the highest it is above at the
    bottom of it: the answer is ``passed``, and it may be anything from
    ``sure`` to ``possible``. ``excess_decades`` is ``log10(I / I_rung(D))``
    for every rung, by name.
    """

    passed: str | None
    sure: str | None
    possible: str | None
    excess_decades: dict[str, float]

    @property
    def certain(self) -> bool:
        """``True`` when the ranges do not change the answer."""
        return self.sure == self.passed == self.possible


@dataclass(frozen=True, slots=True)
class Ladder:
    """The rungs, lowest first, and what they were fitted on.

    ``confidence`` is the share of resamples inside each range (0.95: from
    the 2.5th to the 97.5th percentile), ``resamples`` how many there were
    and ``seed`` the seed that drew them.
    """

    rungs: tuple[Rung, ...]
    n_events: int
    resamples: int
    confidence: float
    seed: int
    rain: Rain | None = None

    def __getitem__(self, name: str) -> Rung:
        for r in self.rungs:
            if r.name == name:
                return r
        raise KeyError(f"no rung {name!r}: the ladder has {[r.name for r in self.rungs]}")

    def names(self) -> list[str]:
        """The names of the rungs, lowest first."""
        return [r.name for r in self.rungs]

    def reading(self, intensity_mm_h: float, duration_hours: float) -> LadderReading:
        """Where an event of this mean intensity and duration sits on the ladder."""
        if intensity_mm_h < 0:
            raise ValueError(f"intensity_mm_h must be >= 0, got {intensity_mm_h}")
        passed = sure = possible = None
        excess: dict[str, float] = {}
        for r in self.rungs:
            line = r.threshold.intensity(duration_hours)
            low, high = r.intensity_range(duration_hours)
            excess[r.name] = r.threshold.exceedance(intensity_mm_h, duration_hours)
            if intensity_mm_h > line:
                passed = r.name
            if intensity_mm_h > high:
                sure = r.name
            if intensity_mm_h > low:
                possible = r.name
        return LadderReading(passed, sure, possible, excess)


def fit_ladder(
    events: Iterable[tuple[float, float]],
    *,
    percentiles: Iterable[float] = RUNGS,
    resamples: int = RESAMPLES,
    confidence: float = 0.95,
    seed: int = 0,
    rain: Rain | None = None,
) -> Ladder:
    """Fit a ladder of thresholds to ``(duration_h, intensity_mm_h)`` pairs.

    Every rung is :func:`~rainfall_thresholds.fit.fit_threshold` at its
    percentile: the T5 rung is the same line. Then ``resamples`` bootstrap
    resamples give the range of ``alpha`` and ``beta`` of each rung.
    ``resamples=0`` gives no range: each range is the fitted value itself.
    Pairs with a non-positive duration or intensity are skipped; at least
    three usable pairs are needed. ``rain`` labels the lines.
    """
    wanted = sorted(set(percentiles))
    if not wanted or not all(0 < p < 100 for p in wanted):
        raise ValueError(f"percentiles must be in (0, 100), got {wanted}")
    if not 0 < confidence < 1:
        raise ValueError(f"confidence must be in (0, 1), got {confidence}")
    if resamples < 0:
        raise ValueError(f"resamples must be >= 0, got {resamples}")
    pairs = [(d, i) for d, i in events if d > 0 and i > 0]
    if len(pairs) < 3:
        raise ValueError(f"need at least 3 events with D > 0 and I > 0, got {len(pairs)}")
    x = [math.log10(d) for d, _ in pairs]
    y = [math.log10(i) for _, i in pairs]
    if len(set(x)) < 2:
        raise ValueError("all events have the same duration: the slope is undefined")

    central = _fit(x, y, wanted)
    draws: list[list[tuple[float, float]]] = [[] for _ in wanted]
    rng = random.Random(seed)
    n = len(x)
    done = 0
    while done < resamples:
        pick = rng.choices(range(n), k=n)
        xs = [x[k] for k in pick]
        if len(set(xs)) < 2:
            continue  # a resample with a single duration has no slope: draw again
        for slot, line in zip(draws, _fit(xs, [y[k] for k in pick], wanted), strict=True):
            slot.append(line)
        done += 1

    tail = 100 * (1 - confidence) / 2
    rungs = []
    for p, (alpha, beta), drawn in zip(wanted, central, draws, strict=True):
        if drawn:
            alphas = [a for a, _ in drawn]
            betas = [b for _, b in drawn]
            a_range = (percentile_of(alphas, tail), percentile_of(alphas, 100 - tail))
            b_range = (percentile_of(betas, tail), percentile_of(betas, 100 - tail))
        else:
            a_range, b_range = (alpha, alpha), (beta, beta)
        rungs.append(
            Rung(p, PowerLawThreshold(alpha=alpha, beta=beta, rain=rain), a_range, b_range)
        )
    return Ladder(tuple(rungs), n, resamples, confidence, seed, rain)


def _fit(x: list[float], y: list[float], percentiles: list[float]) -> list[tuple[float, float]]:
    """``(alpha, beta)`` at each percentile: least squares, then lowered to it."""
    slope, intercept = statistics.linear_regression(x, y)  # as fit_threshold
    residuals = [yi - (intercept + slope * xi) for xi, yi in zip(x, y, strict=True)]
    return [(10 ** (intercept + percentile_of(residuals, p)), -slope) for p in percentiles]
