"""The same answers as data: what a tool, a report or a model can quote.

Every function returns a plain ``dict`` (JSON-ready) with the numbers, their
units in the key names (``_mm``, ``_mm_h``, ``_h``, ``_decades``), where the
threshold comes from, and the rule that goes with every answer:

    A threshold exceeded is not an alert.

A language model may word these facts; it never computes them. The numbers
come from here, and :func:`check_answer` (built on
:func:`rainfall_thresholds.check.check_text`) checks a text against them.
:data:`ANSWER_RULES` are the rules for whoever words an answer from them.

Each function is meant to be one call away from a tool of an assistant: the
arguments are plain JSON values (an hourly series may carry its times as ISO
8601 strings), the answer is a plain ``dict``, and what the library refuses
is a ``ValueError`` with a message that says what to pass instead.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any

from rainfall_thresholds.assess import rain_to_threshold
from rainfall_thresholds.calibrated import ThresholdChoice, choose_threshold
from rainfall_thresholds.check import check_text
from rainfall_thresholds.events import (
    DryGap,
    gap_at,
    latest_event,
    reconstruct_events,
    seasonal_dry_gap,
    strongest_event,
)
from rainfall_thresholds.fit import fit_threshold
from rainfall_thresholds.italy import ITALICA_T5, macroregion_of
from rainfall_thresholds.ladder import Ladder
from rainfall_thresholds.regional import load_regional_catalogue
from rainfall_thresholds.threshold import PowerLawThreshold, Rain
from rainfall_thresholds.trust import EXPECTED_BELOW, calibration_of

#: Where the official alert is. Every answer carries it.
ALERT_URL = "https://rischi.protezionecivile.gov.it/it/meteo-idro/allertamento/"

RULE = (
    "A threshold exceeded is not an alert: it says the rain is like the rain that "
    "triggered landslides before. The official alert in Italy is the criticality "
    f"bulletin of the Dipartimento della Protezione Civile ({ALERT_URL})."
)

#: How many e-ITALICA landslides each Italian threshold was fitted on.
ITALICA_EVENTS = {"italy": 5974, "northern": 2659, "central": 1890, "southern": 1425}

#: The rules for whoever words an answer from these facts.
#:
#: Meant for whoever builds an assistant or a tool server on these functions:
#: give it to the model as its instructions, next to the functions as tools.
ANSWER_RULES: str = f"""\
Rainfall thresholds for shallow landslides in Italy (Caine power law, a
ladder T1/T5/T10/T50 fitted on landslides: on rain gauges from e-ITALICA,
on the DPC radar from e-ITALICA and IdroGEO).

Rules for every answer:
- Quote numbers only from the facts functions (threshold_facts, assess_facts,
  fit_facts, trust_facts, margin_facts, published_facts), with their units.
  mm is a total, mm/h an intensity: a threshold asks for both, and they
  differ by the duration.
- Exceedance is in decades: +0.3 is twice the threshold intensity, +1 ten
  times, negative is below.
- Say which rain the series is (rain="gauges", "radar_sri", "merging"):
  each rain has its own line. A line that is not calibrated for the place
  or the rain says so in threshold.calibrated and threshold.reasons: repeat
  the reason.
- T5 is the line; the ladder says which rung an event passed (T1 lowest,
  T50 highest) and, from the uncertainty of the fit, the lowest and highest
  rung it may have passed. When they differ, say the answer is uncertain.
- An hour not measured is null, never 0. A total with hours not measured is
  a lower bound.
- A region with fewer than 100 landslides uses the line of its
  macroregion (Abruzzo and Molise are in central Italy).
- The threshold is not calibrated equally well everywhere: trust_facts says
  how it sits on the landslides of a region. Say it when the line is high or
  low there, or when the landslides are too few to tell.
- margin_facts is the rain still needed if the rain goes on. It is not a
  forecast: compare it with one, and say what it supposes.
- {RULE} For danger to people, point to the bulletin, the regional civil
  protection and 112.
- Before answering in words, pass your text and the facts to check_answer.
"""


def resolve(region: str) -> str:
    """``"italy"``, a macroregion, or an Italian region name -> the key of ITALICA_T5."""
    if region in ITALICA_T5:
        return region
    found = macroregion_of(region)
    if found is None:
        raise ValueError(
            f"unknown region {region!r}: use an Italian region as e-ITALICA spells it "
            f"(for example 'Calabria', 'Emilia-Romagna'), or one of {sorted(ITALICA_T5)}"
        )
    return found


def _choose(region: str, rain: Rain) -> ThresholdChoice:
    resolve(region)  # the same message for an unknown region as before
    return choose_threshold(region, rain=rain)


def _dry_gap(no_rain_break_hours: int | str) -> DryGap:
    """``6`` or ``"seasonal"`` (48 h April-October, 96 h otherwise) -> the dry break."""
    if no_rain_break_hours == "seasonal":
        return seasonal_dry_gap
    if isinstance(no_rain_break_hours, int) and not isinstance(no_rain_break_hours, bool):
        return no_rain_break_hours
    raise ValueError(
        f"no_rain_break_hours must be a number of hours or 'seasonal', got {no_rain_break_hours!r}"
    )


def parse_series(
    series: Iterable[tuple[datetime | str, float | None]],
) -> list[tuple[datetime, float | None]]:
    """An hourly series with its times as ``datetime`` or ISO 8601 strings -> ``datetime``.

    ``"2026-10-10T00:00Z"`` and ``"2026-10-10T00:00+00:00"`` are the same hour.
    ``None`` stays ``None``: an hour not measured, never 0. A time that is not
    ISO 8601 is a ``ValueError``.
    """
    return [
        (t if isinstance(t, datetime) else datetime.fromisoformat(t.replace("Z", "+00:00")), mm)
        for t, mm in series
    ]


def _threshold(c: ThresholdChoice) -> dict[str, Any]:
    f = c.fitted
    t5 = f.ladder["T5"]
    return {
        "name": f"T5, {f.rain}, {f.area}",
        "area": f.area,
        "level": f.level,
        "rain": f.rain,
        "alpha": t5.threshold.alpha,
        "beta": t5.threshold.beta,
        "alpha_range": list(t5.alpha_range),
        "beta_range": list(t5.beta_range),
        "percentile": 5,
        "fitted_on": f.catalogue,
        "period": f.period,
        "landslides": f.n_events,
        "calibrated": c.calibrated,
        "reasons": list(c.reasons),
    }


def _rungs(ladder: Ladder, duration_h: float) -> list[dict[str, Any]]:
    out = []
    for r in ladder.rungs:
        low, high = r.intensity_range(duration_h)
        out.append(
            {
                "rung": r.name,
                "intensity_mm_h": round(r.threshold.intensity(duration_h), 2),
                "cumulated_mm": round(r.threshold.cumulated(duration_h), 1),
                "cumulated_low_mm": round(low * duration_h, 1),
                "cumulated_high_mm": round(high * duration_h, 1),
            }
        )
    return out


def threshold_facts(region: str, duration_h: float, *, rain: Rain = "gauges") -> dict[str, Any]:
    """The rain the T5 threshold asks for over ``duration_h`` hours, and the ladder.

    The line is the one of :func:`~rainfall_thresholds.calibrated.choose_threshold`
    for ``region`` and ``rain``: the region's own where it has enough
    landslides, else its macroregion's, marked not calibrated.
    """
    c = _choose(region, rain)
    t = c.threshold
    return {
        "region": region,
        "threshold": _threshold(c),
        "duration_h": duration_h,
        "intensity_mm_h": round(t.intensity(duration_h), 2),
        "cumulated_mm": round(t.cumulated(duration_h), 1),
        "ladder": _rungs(c.ladder, duration_h),
        "rule": RULE,
    }


def _event(e: Any, t: PowerLawThreshold, ladder: Ladder | None = None) -> dict[str, Any]:
    found = {
        "start": e.start.isoformat(),
        "end": e.end.isoformat(),
        "duration_h": e.duration_hours,
        "total_mm": round(e.total_mm, 1),
        "intensity_mm_h": round(e.intensity_mm_h, 2),
        "needed_mm": round(t.cumulated(e.duration_hours), 1),
        "exceedance_decades": round(t.exceedance(e.intensity_mm_h, e.duration_hours), 2),
        "unmeasured_h": e.unmeasured_hours,
    }
    if ladder is not None:
        reading = ladder.reading(e.intensity_mm_h, e.duration_hours)
        found["ladder"] = {
            "passed": reading.passed,
            "at_least": reading.sure,
            "at_most": reading.possible,
            "certain": reading.certain,
        }
    return found


def _rain_notes(c: ThresholdChoice, source: str | None) -> list[str]:
    notes = list(c.reasons)
    if c.rain == "gauges" and (source is None or "gauge" not in source.lower()):
        notes.append(_NOT_GAUGE)
    if c.rain == "radar_sri":
        notes.append(
            "The radar line is flat and uncertain: the radar loses intense short rain. "
            "Read it as a measure on radar rain, not as the gauge line moved down."
        )
    return notes


def assess_facts(
    series: Iterable[tuple[datetime | str, float | None]],
    region: str,
    *,
    source: str | None = None,
    rain: Rain = "gauges",
    no_rain_break_hours: int | str = 6,
    min_event_mm: float = 2.0,
) -> dict[str, Any]:
    """The rainfall events of an hourly series, and where the strongest stands.

    ``None`` in the series is an hour not measured; times are ``datetime`` or
    ISO 8601 strings (:func:`parse_series`). ``rain`` is the rain the series
    measures, and picks the line fitted on it; ``source`` is a free label of
    where it comes from. ``no_rain_break_hours`` is a number of hours or
    ``"seasonal"`` (:func:`~rainfall_thresholds.events.seasonal_dry_gap`).
    The strongest event is placed on the ladder.
    """
    c = _choose(region, rain)
    t = c.threshold
    events = reconstruct_events(
        parse_series(series),
        no_rain_break_hours=_dry_gap(no_rain_break_hours),
        min_event_mm=min_event_mm,
        source=source,
    )
    strongest = strongest_event(events, t)
    found: dict[str, Any] = {
        "region": region,
        "threshold": _threshold(c),
        "source": source,
        "rain": rain,
        "events": [_event(e, t) for e in events],
        "strongest": None if strongest is None else _event(strongest, t, c.ladder),
        "above_threshold": None
        if strongest is None
        else t.exceedance(strongest.intensity_mm_h, strongest.duration_hours) > 0,
        "rule": RULE,
    }
    notes = _rain_notes(c, source)
    if strongest is not None and strongest.unmeasured_hours:
        notes.append(
            f"{strongest.unmeasured_hours} hours of the event were not measured: its total "
            "is a lower bound."
        )
    found["notes"] = notes
    return found


def fit_facts(events: Iterable[tuple[float, float]], *, percentile: float = 5.0) -> dict[str, Any]:
    """A threshold fitted on ``(duration_h, total_mm)`` of landslide-triggering rain."""
    pairs = [(d, mm / d) for d, mm in events if d > 0]
    fit = fit_threshold(pairs, percentile=percentile)
    t = fit.threshold
    return {
        "alpha": round(t.alpha, 3),
        "beta": round(t.beta, 4),
        "percentile": percentile,
        "landslides": fit.n_events,
        "needed": [{"duration_h": d, "cumulated_mm": round(t.cumulated(d), 1)} for d in (24, 72)],
        "rule": RULE,
    }


_NOT_GAUGE = (
    "The threshold is fitted on rain gauges. Rain from a radar or a model is not "
    "gauge rain: the comparison is not validated."
)

_READING = {
    "high": (
        "More of this region's landslides are below the line than the 5 % it was fitted "
        "for: the line is high here, and misses more landslides than elsewhere."
    ),
    "low": (
        "Fewer of this region's landslides are below the line than the 5 % it was fitted "
        "for: the line is low here, and rain crosses it more easily than elsewhere."
    ),
}


def trust_facts(region: str) -> dict[str, Any]:
    """How well the threshold is calibrated in an Italian region.

    ``region`` is a region name (e-ITALICA spelling) or its ISTAT code. The
    facts are those of :func:`rainfall_thresholds.trust.calibration_of`: the
    landslides the threshold was fitted on in the region, how many are below
    it, and the range the real share can be in.
    """
    c = calibration_of(region)
    if c is None:
        raise ValueError(
            f"unknown region {region!r}: use an Italian region as e-ITALICA spells it "
            "(for example 'Calabria', 'Emilia-Romagna') or its ISTAT region code"
        )
    low, high = c.interval()
    reading = _READING.get(
        c.position,
        f"With {c.events} landslides the 5 % is within what chance gives: nothing says "
        "the line sits differently here"
        + (", but so few landslides would not show it." if c.events < 100 else "."),
    )
    own = choose_threshold(c.region)
    return {
        "region": c.region,
        "threshold": _threshold(choose_threshold(c.macroregion)),
        "regional_line": own.calibrated,
        "landslides": c.events,
        "below_threshold": c.below,
        "below_share_pct": round(100 * c.below_share, 1),
        "expected_pct": 100 * EXPECTED_BELOW,
        "interval_pct": [round(100 * low, 1), round(100 * high, 1)],
        "interval": "Wilson score interval, 95 %",
        "fitted_from_h": c.duration_hours[0],
        "fitted_to_h": c.duration_hours[1],
        "position": c.position,
        "reading": reading,
        "reliability": c.reliability().as_dict(),
        "notes": [
            "This is how the line sits on the landslides of the past, at rain gauges. How "
            "often it is crossed with no landslide is not here: measure it on your own rain.",
            "Outside the durations it was fitted on, the line is extrapolated.",
            *(
                [
                    f"{c.region} has a line of its own (threshold_facts): this is how the "
                    f"line of {c.macroregion} Italy sits there."
                ]
                if own.calibrated
                else []
            ),
        ],
        "rule": RULE,
    }


def margin_facts(
    series: Iterable[tuple[datetime | str, float | None]],
    region: str,
    *,
    more_hours: Iterable[int] = (1, 3, 6),
    source: str | None = None,
    rain: Rain = "gauges",
    no_rain_break_hours: int | str = 6,
    min_event_mm: float = 2.0,
) -> dict[str, Any]:
    """The rain still needed to reach the threshold if the rain goes on.

    The event still going at the end of the series (its last wet hour is less
    than ``no_rain_break_hours`` before the last hour), or none: then the
    count starts from nothing. For each of ``more_hours``, what the threshold
    asks of the longer event and how much of it is still missing. Compare it
    with a forecast; it is not one. Times are ``datetime`` or ISO 8601
    strings (:func:`parse_series`); ``rain`` and ``no_rain_break_hours`` as
    in :func:`assess_facts`.
    """
    c = _choose(region, rain)
    t = c.threshold
    gap = _dry_gap(no_rain_break_hours)
    samples = sorted(parse_series(series), key=lambda sample: sample[0])
    last = latest_event(
        reconstruct_events(
            samples,
            no_rain_break_hours=gap,
            min_event_mm=min_event_mm,
            source=source,
        )
    )
    going_on = (
        last is not None
        and bool(samples)
        and samples[-1][0] - last.end < timedelta(hours=gap_at(gap, samples[-1][0]))
    )
    event = last if going_on else None
    duration = 0.0 if event is None else event.duration_hours
    needed = rain_to_threshold(event, t, more_hours=more_hours)
    dry = gap_at(gap, samples[-1][0]) if samples else gap_at(gap, datetime.min)
    notes = [
        f"It supposes the rain does not stop: after {dry} dry hours the "
        "event is over and the count starts again."
    ]
    if event is not None and event.unmeasured_hours:
        notes.append(
            f"{event.unmeasured_hours} hours of the event were not measured: its total is a "
            "lower bound, and the rain still needed may be less."
        )
    notes += _rain_notes(c, source)
    return {
        "region": region,
        "threshold": _threshold(c),
        "source": source,
        "rain": rain,
        "event": None if event is None else _event(event, t),
        "going_on": going_on,
        "needed": [
            {
                "more_h": h,
                "duration_h": duration + h,
                "threshold_mm": round(t.cumulated(duration + h), 1),
                "needed_mm": round(mm, 1),
            }
            for h, mm in needed.items()
        ],
        "notes": notes,
        "rule": RULE,
    }


def _at_24_h(t: PowerLawThreshold) -> dict[str, Any]:
    return {"cumulated_mm": round(t.cumulated(24), 1), "intensity_mm_h": round(t.intensity(24), 2)}


def published_facts(region: str) -> dict[str, Any]:
    """The thresholds the literature published for a region, next to this package's.

    From :func:`rainfall_thresholds.regional.load_regional_catalogue`: only
    thresholds for the whole region, each with its citation and licence, and
    the rain each asks for in 24 hours.
    """
    c = calibration_of(region)
    if c is None:
        raise ValueError(
            f"unknown region {region!r}: use an Italian region as e-ITALICA spells it "
            "or its ISTAT region code"
        )
    catalogue = load_regional_catalogue()
    published = []
    for entry in catalogue.thresholds:
        if c.region not in entry.regions:
            continue
        line = entry.as_intensity()
        origin = catalogue.sources[entry.source]
        published.append(
            {
                "id": entry.id,
                "level": entry.level,
                "alpha": line.alpha,
                "beta": round(line.beta, 4),
                "at_24_h": _at_24_h(line),
                "citation": origin.citation,
                "url": origin.url,
                "license": origin.license,
            }
        )
    ours = choose_threshold(c.region)
    return {
        "region": c.region,
        "published": published,
        "this_package": {**_threshold(ours), "at_24_h": _at_24_h(ours.threshold)},
        "notes": [
            "Different landslides, years and methods: two thresholds for the same region "
            "are not expected to be the same."
            if published
            else f"The catalogue has no published threshold for the whole of {c.region}: "
            "either none is published in numbers, or its licence is not declared."
        ],
        "rule": RULE,
    }


def check_answer(text: str, facts: Any, *, question: str = "") -> dict[str, Any]:
    """Check a text against the facts of a function of this module.

    The numbers of ``text`` that are invented, in the wrong unit or rounded
    the wrong way, from :func:`rainfall_thresholds.check.check_text`, as a
    JSON-ready dict: ``misquotes`` (each a dict of
    :class:`~rainfall_thresholds.check.Misquote`) and ``faithful``, true when
    there are none. ``question`` is the question asked: a number it already
    has is not a misquote. Empty ``misquotes`` means every number is a fact of
    its unit; it does not prove the number is said of the right thing.
    """
    found = check_text(text, facts, question=question)
    return {
        "misquotes": [{**asdict(m), "message": str(m)} for m in found],
        "faithful": not found,
    }
