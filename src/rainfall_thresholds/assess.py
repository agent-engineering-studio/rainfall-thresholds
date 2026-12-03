"""A measured hourly series against a threshold: windows, the event, the excess.

The series is a mapping from the hour to its rain in mm, with ``None`` for an
hour **not measured**. Not measured is never read as zero:

* a window with an unmeasured hour has no total, and says how many are missing;
* an event with unmeasured hours inside, or bordered by them (the archive
  stops before the dry break closes it, or starts after it began), is a lower
  bound: :attr:`EventAssessment.at_least`.

A threshold is fitted on one rain (:attr:`PowerLawThreshold.rain`), and a
series measures one rain. :func:`event_against_threshold` refuses to compare
the two when they differ: take the line fitted on the rain of the series
(:func:`~rainfall_thresholds.calibrated.choose_threshold`). Where there is
none, and the gauge and radar rain were measured together, pass their ratio
as ``radar_gauge_factor`` and the gauge threshold is lowered by it. The factor
is a plain number of the caller's, with no default other than 1 (no
correction): it depends on the radar product, the place and the years
(``benchmarks/measures`` has one measure of it, 0.68 on triggering events,
2018-2025). ``allow_other_rain=True`` compares anyway, knowingly.

Moved from Limen (``core/pioggia_frane.py``, ``core/scoring/caine.py``);
parity tests keep the numbers the same.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from limen_common.record import Category, Fact, Flag, MadeBy, Quantity, Source, Time, Trust

from rainfall_thresholds.events import (
    DryGap,
    RainfallEvent,
    gap_at,
    latest_event,
    reconstruct_events,
    strongest_event,
)
from rainfall_thresholds.ladder import Ladder, LadderReading
from rainfall_thresholds.threshold import RAINS, PowerLawThreshold, Rain


@dataclass(frozen=True, slots=True)
class WindowTotal:
    """The rain of the last ``hours`` hours: ``None`` if any was not measured."""

    hours: int
    total_mm: float | None
    unmeasured_hours: int


def cumulate(
    hours: Mapping[datetime, float | None],
    end: datetime,
    *,
    windows_hours: Iterable[int],
) -> dict[int, WindowTotal]:
    """The totals of the windows that end at ``end``, by window length.

    A window is the ``n`` hours up to ``end`` included. One that starts
    before the first hour of the series is left out; an hour missing from the
    series counts as not measured, like one that is ``None``. Totals are not
    rounded.
    """
    first = min(hours, default=end)
    out: dict[int, WindowTotal] = {}
    for n in windows_hours:
        if n < 1:
            raise ValueError(f"windows_hours must be >= 1, got {n}")
        if end - timedelta(hours=n - 1) < first:
            continue
        window = [hours.get(end - timedelta(hours=k)) for k in range(n)]
        measured = [v for v in window if v is not None]
        missing = n - len(measured)
        out[n] = WindowTotal(n, None if missing else sum(measured), missing)
    return out


def caine_excess(
    event: RainfallEvent | None,
    threshold: PowerLawThreshold,
    *,
    radar_gauge_factor: float = 1.0,
) -> float:
    """``max(0, log10(I_event / I_threshold(D_event)))``: decades above the line.

    Zero with no event and for an event on or below the threshold. To lower
    or raise the threshold for another reason (after an earthquake, say),
    pass ``threshold.scaled(factor)``.
    """
    if event is None:
        return 0.0
    excess = _for_radar(threshold, radar_gauge_factor).exceedance(
        event.intensity_mm_h, event.duration_hours
    )
    # -inf (a dry event) goes to zero; +inf from a corrupt series stays.
    return excess if excess > 0.0 else 0.0


@dataclass(frozen=True, slots=True)
class EventAssessment:
    """A rainfall event and the threshold at its duration.

    ``threshold`` is the one applied, already lowered by the radar/gauge
    factor if one was given. ``borders_unmeasured`` says that an hour within
    the dry break before or after the event was not measured (or is not in
    the series): the event may have begun earlier or not be over.
    """

    event: RainfallEvent
    threshold: PowerLawThreshold
    borders_unmeasured: bool

    @property
    def threshold_mm_h(self) -> float:
        """The threshold mean intensity at the event's duration."""
        return self.threshold.intensity(self.event.duration_hours)

    @property
    def threshold_mm(self) -> float:
        """The threshold cumulated rainfall at the event's duration."""
        return self.threshold_mm_h * self.event.duration_hours

    @property
    def ratio(self) -> float:
        """Event intensity over threshold intensity: above 1 is above the line."""
        return self.event.intensity_mm_h / self.threshold_mm_h

    @property
    def excess_decades(self) -> float:
        """``log10`` of :attr:`ratio`, negative below the line."""
        return self.threshold.exceedance(self.event.intensity_mm_h, self.event.duration_hours)

    @property
    def at_least(self) -> bool:
        """``True`` when the measured rain is a lower bound of the real one."""
        return self.event.unmeasured_hours > 0 or self.borders_unmeasured

    def on(self, ladder: Ladder) -> LadderReading:
        """Where the event sits on ``ladder``: the rung passed, and the range of it.

        The ladder is used as given: it is not lowered by a radar/gauge
        factor. Pass the ladder fitted on the rain of the series
        (:attr:`~rainfall_thresholds.calibrated.ThresholdChoice.ladder`).
        """
        return ladder.reading(self.event.intensity_mm_h, self.event.duration_hours)

    def as_record(self, *, where: Mapping[str, Any] | None, licence: str) -> dict[str, Any]:
        """The assessment as a fact of ``opendata-record/v2``, a plain dict.

        The record format the libraries of the family exchange, built with
        :mod:`limen_common.record`. ``where`` is a GeoJSON geometry (or
        ``None``) and ``licence`` the licence of the rain: an assessment knows
        neither. The source of the record is the event's ``source`` label,
        which must be there. An hour is labelled by its end, so the record's
        time begins an hour before the event's first. No name in it says more
        than a measure against a line.
        """
        event = self.event
        if not event.source:
            raise ValueError("a record needs the source of the rain: give `source` to the event")
        from rainfall_thresholds import __version__

        values: dict[str, Quantity | Flag | Category] = {
            "duration": Quantity(event.duration_hours, "h"),
            "total": Quantity(event.total_mm, "mm"),
            "intensity": Quantity(event.intensity_mm_h, "mm/h"),
            "threshold_intensity": Quantity(self.threshold_mm_h, "mm/h"),
            "threshold_total": Quantity(self.threshold_mm, "mm"),
            "threshold_alpha": Quantity(self.threshold.alpha, "mm/h"),
            "threshold_beta": Quantity(self.threshold.beta, "1"),
            "ratio": Quantity(
                self.ratio,
                "1",
                "event intensity over threshold intensity; above 1 is above the line",
            ),
            "excess_decades": Quantity(self.excess_decades, "1", "log10 of ratio"),
            "unmeasured_hours": Quantity(event.unmeasured_hours, "h"),
            "borders_unmeasured": Flag(self.borders_unmeasured),
            "at_least": Flag(
                self.at_least, "true: the measured rain is a lower bound of the real one"
            ),
            "rain_source": Category(event.source, "label given by the caller"),
        }
        if self.threshold.rain is not None:
            values["threshold_rain"] = Category(
                self.threshold.rain,
                "rainfall_thresholds.Rain",
                meaning="rain the line was fitted on",
            )
        return Fact(
            source=Source(name=event.source, licence=licence),
            made_by=MadeBy("rainfall-thresholds", __version__),
            time=Time.window(event.start - timedelta(hours=1), event.end, exact=True),
            where=where,
            reliability=Trust(
                method="every hour of the event and of the dry break around it was measured",
                reliable=not self.at_least,
                reasons=(
                    *(["hours_not_measured"] if event.unmeasured_hours else []),
                    *(["borders_not_measured"] if self.borders_unmeasured else []),
                ),
            ),
            question="How does this rainfall event compare with the threshold at its duration?",
            headline="ratio",
            values=values,
            notes=(
                "A threshold exceeded is not an alert. The official alert is the criticality "
                "bulletin of the Dipartimento della Protezione Civile.",
            ),
        ).to_dict()


def event_against_threshold(
    hours: Mapping[datetime, float | None],
    threshold: PowerLawThreshold,
    *,
    no_rain_break_hours: DryGap,
    min_event_mm: float,
    choice: Literal["latest", "strongest"] = "latest",
    source: str | None = None,
    radar_gauge_factor: float = 1.0,
    rain: Rain | None = None,
    allow_other_rain: bool = False,
) -> EventAssessment | None:
    """The rainfall event of an hourly series, against the threshold at its duration.

    The events are those of :func:`~rainfall_thresholds.events.reconstruct_events`
    with the same ``no_rain_break_hours``, ``min_event_mm`` and ``source``;
    ``choice`` takes the one that ended last or the one furthest above the
    threshold (:func:`~rainfall_thresholds.events.strongest_event`). ``None``
    when the series has no event.

    ``rain`` is the rain the series measures. When both it and
    ``threshold.rain`` are given and differ, the comparison is refused
    (``ValueError``), unless ``allow_other_rain=True`` or a
    ``radar_gauge_factor`` bridges a gauge threshold to radar or Merging rain.
    """
    if choice not in ("latest", "strongest"):
        raise ValueError(f"choice must be 'latest' or 'strongest', got {choice!r}")
    _check_rain(threshold, rain, radar_gauge_factor, allow_other_rain)
    applied = _for_radar(threshold, radar_gauge_factor)
    events = reconstruct_events(
        hours.items(),
        no_rain_break_hours=no_rain_break_hours,
        min_event_mm=min_event_mm,
        source=source,
    )
    event = strongest_event(events, applied) if choice == "strongest" else latest_event(events)
    if event is None:
        return None
    before = gap_at(no_rain_break_hours, event.start)
    after = gap_at(no_rain_break_hours, event.end)
    borders = [event.start - timedelta(hours=k) for k in range(1, before + 1)] + [
        event.end + timedelta(hours=k) for k in range(1, after + 1)
    ]
    return EventAssessment(event, applied, any(hours.get(t) is None for t in borders))


def rain_to_threshold(
    event: RainfallEvent | None,
    threshold: PowerLawThreshold,
    *,
    more_hours: Iterable[float],
    radar_gauge_factor: float = 1.0,
) -> dict[float, float]:
    """The rain still needed to reach the threshold if the event goes on, in mm.

    For each ``h`` of ``more_hours``: what the threshold asks of an event
    ``h`` hours longer, less what has already fallen; zero when the event is
    already there. It supposes the event does not stop: a dry break closes it
    and the count starts again. With no event (``None``) it is the rain a new
    event of ``h`` hours needs. Compare it with a forecast, or read it as the
    margin left.

    The line asks more of a longer event, so an event above it now can be
    below it later if it goes on with little rain.
    """
    applied = _for_radar(threshold, radar_gauge_factor)
    duration = 0.0 if event is None else event.duration_hours
    fallen = 0.0 if event is None else event.total_mm
    out: dict[float, float] = {}
    for h in more_hours:
        if h < 0 or duration + h <= 0:
            raise ValueError(f"more_hours must be >= 0, and > 0 with no event, got {h}")
        out[h] = max(0.0, applied.cumulated(duration + h) - fallen)
    return out


def relative_total(
    hours: Mapping[datetime, float | None],
    end: datetime,
    *,
    window_hours: int,
    reference_mm: float,
    saturation: float,
    reduction: float = 0.0,
    longer_references_mm: Mapping[int, float] | None = None,
) -> float | None:
    """The rain of the last hours against the place's own climate, from 0 to 1.

    A threshold in millimetres is not the same everywhere: 60 mm in a day are
    ordinary in Liguria and rare in Sardegna. Here the total of the
    ``window_hours`` up to ``end`` is divided by ``reference_mm``, a high
    quantile of that same total **at that place** (the caller's climatology),
    and is 1 at ``saturation`` times the reference. ``reduction`` (0 to 1,
    excluded) lowers the bar, for ground that needs less rain.
    ``longer_references_mm`` adds longer windows, each with its reference: the
    answer is the highest of all.

    The window is ``(end - window_hours, end]``. Only measured hours are
    summed, so with hours missing the answer is a lower bound; with no
    measured hour in the first window it is ``None``: rain not read is not no
    rain. Moved from Limen's engine (limen#243), with a parity test.
    """
    if reference_mm <= 0 or saturation <= 0:
        raise ValueError(
            f"reference_mm and saturation must be > 0, got {reference_mm} and {saturation}"
        )
    if not 0.0 <= reduction < 1.0:
        raise ValueError(f"reduction must be in [0, 1), got {reduction}")

    def window(n: int) -> list[float]:
        start = end - timedelta(hours=n)
        return [mm for when, mm in hours.items() if mm is not None and start < when <= end]

    first = window(window_hours)
    if not first:
        return None
    bar = saturation * (1.0 - reduction)
    found = _clamp01(sum(first) / (bar * reference_mm))
    for n, reference in (longer_references_mm or {}).items():
        found = max(found, _clamp01(sum(window(n)) / (bar * reference)))
    return found


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def _check_rain(
    threshold: PowerLawThreshold,
    rain: Rain | None,
    radar_gauge_factor: float,
    allow_other_rain: bool,
) -> None:
    if rain is not None and rain not in RAINS:
        raise ValueError(f"rain must be one of {RAINS} or None, got {rain!r}")
    if rain is None or threshold.rain is None or threshold.rain == rain or allow_other_rain:
        return
    if threshold.rain == "gauges" and radar_gauge_factor != 1.0:
        return  # the caller's factor is the bridge from gauge rain to this rain
    raise ValueError(
        f"the threshold is fitted on {threshold.rain!r} rain and the series is {rain!r}: "
        f"take the line fitted on {rain!r} (choose_threshold(region, rain={rain!r})), "
        "pass radar_gauge_factor to bridge a gauge line, or allow_other_rain=True"
    )


def _for_radar(threshold: PowerLawThreshold, radar_gauge_factor: float) -> PowerLawThreshold:
    if not (math.isfinite(radar_gauge_factor) and radar_gauge_factor > 0):
        raise ValueError(f"radar_gauge_factor must be a number > 0, got {radar_gauge_factor}")
    return threshold if radar_gauge_factor == 1.0 else threshold.scaled(radar_gauge_factor)
