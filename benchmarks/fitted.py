"""The thresholds the package ships, fitted again from the data in this repository.

    uv run python -m benchmarks.fitted            # what would be written
    uv run python -m benchmarks.fitted --write    # writes the file in the package

Two rains, each fitted for Italy, its three macroregions and every region
with at least :data:`~rainfall_thresholds.calibrated.MIN_EVENTS` landslides:

- ``gauges``: e-ITALICA v4 (``tests/fixtures/italica_v4_dur_rain.csv``), the
  duration and cumulated rain of the triggering event at the nearest gauge.
- ``radar_sri``: the radar history IT-DPC-SRI at the landslide
  (``benchmarks/measures/radar-2018-2025-landslides.csv``): the e-ITALICA
  landslides of 2018-2021 with a radar event, and the IdroGEO landslides of
  2018-2025 with a radar event whose stated trigger is rain
  (``benchmarks/measures/idrogeo-triggers.csv``). The other IdroGEO
  landslides (no trigger stated, or another one) are left out.

No threshold is fitted on «Merging» rain: the 2026 pilot has 9 landslides.

``tests/test_calibrated.py`` refits every line from the same files.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from rainfall_thresholds.calibrated import FITTED_FILE, MIN_EVENTS
from rainfall_thresholds.italy import MACROREGIONS, macroregion_of
from rainfall_thresholds.ladder import RESAMPLES, Ladder, fit_ladder
from rainfall_thresholds.threshold import Rain

ROOT = Path(__file__).resolve().parent.parent
ITALICA = ROOT / "tests" / "fixtures" / "italica_v4_dur_rain.csv"
RADAR = ROOT / "benchmarks" / "measures" / "radar-2018-2025-landslides.csv"
TRIGGERS = ROOT / "benchmarks" / "measures" / "idrogeo-triggers.csv"
OUT = ROOT / "src" / "rainfall_thresholds" / FITTED_FILE

SEED = 0
CONFIDENCE = 0.95

#: rain -> (catalogue, period)
ORIGIN: dict[Rain, tuple[str, str]] = {
    "gauges": (
        "e-ITALICA v4 (Brunetti et al. 2024, doi:10.5281/zenodo.14204473): the triggering "
        "event at the nearest rain gauge",
        "1996-2021",
    ),
    "radar_sri": (
        "IT-DPC-SRI radar history at the landslide: e-ITALICA v4 landslides and IdroGEO "
        "landslides dated to the day whose stated trigger is rain",
        "2018-2025",
    ),
}

Event = tuple[str, float, float]  # region, duration h, intensity mm/h


def gauge_events() -> list[Event]:
    """e-ITALICA v4: every event with a positive duration and rain."""
    with ITALICA.open(encoding="utf-8") as f:
        return [
            (
                r["region"],
                float(r["duration_h"]),
                float(r["cumulated_rainfall_mm"]) / float(r["duration_h"]),
            )
            for r in csv.DictReader(f)
        ]


def radar_events() -> list[Event]:
    """The radar events at e-ITALICA landslides and at IdroGEO landslides set off by rain."""
    with TRIGGERS.open(encoding="utf-8") as f:
        trigger = {r["id"]: r["trigger"] for r in csv.DictReader(f)}
    with RADAR.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [
        (
            r["region"],
            float(r["radar_duration_h"]),
            float(r["radar_mm"]) / float(r["radar_duration_h"]),
        )
        for r in rows
        if r["radar_duration_h"]
        and float(r["radar_mm"]) > 0
        and (r["set"] == "e-italica" or trigger.get(r["id"]) == "rain")
    ]


def events_of(rain: Rain) -> list[Event]:
    """The events a rain is fitted on."""
    if rain == "gauges":
        return gauge_events()
    if rain == "radar_sri":
        return radar_events()
    raise ValueError(f"no threshold is fitted on {rain!r} rain")


def areas(events: Iterable[Event]) -> list[tuple[str, str, list[tuple[float, float]]]]:
    """``(area, level, pairs)`` for Italy, the macroregions and the regions with enough events."""
    rows = list(events)
    out = [("italy", "italy", [(d, i) for _, d, i in rows])]
    for macro, regions in MACROREGIONS.items():
        out.append((macro, "macroregion", [(d, i) for r, d, i in rows if r in regions]))
    counts = Counter(r for r, _, _ in rows)
    for region in sorted(counts, key=lambda r: (macroregion_of(r) or "", r)):
        if counts[region] >= MIN_EVENTS:
            out.append((region, "region", [(d, i) for r, d, i in rows if r == region]))
    return [a for a in out if len(a[2]) >= MIN_EVENTS]


def fit(pairs: list[tuple[float, float]], rain: Rain, resamples: int = RESAMPLES) -> Ladder:
    """The ladder of an area, with the seed and confidence of the shipped file."""
    return fit_ladder(pairs, resamples=resamples, confidence=CONFIDENCE, seed=SEED, rain=rain)


def build(resamples: int = RESAMPLES) -> dict[str, Any]:
    """Everything the file holds, as data."""
    fits: list[dict[str, Any]] = []
    counts: dict[str, dict[str, int]] = {}
    for rain in ORIGIN:
        rows = events_of(rain)
        counts[rain] = dict(sorted(Counter(r for r, _, _ in rows).items()))
        catalogue, period = ORIGIN[rain]
        for area, level, pairs in areas(rows):
            ladder = fit(pairs, rain, resamples)
            fits.append(
                {
                    "rain": rain,
                    "area": area,
                    "level": level,
                    "n_events": ladder.n_events,
                    "catalogue": catalogue,
                    "period": period,
                    "rungs": [
                        {
                            "percentile": r.percentile,
                            "alpha": r.threshold.alpha,
                            "beta": r.threshold.beta,
                            "alpha_range": list(r.alpha_range),
                            "beta_range": list(r.beta_range),
                        }
                        for r in ladder.rungs
                    ],
                }
            )
    return {
        "min_events": MIN_EVENTS,
        "resamples": resamples,
        "confidence": CONFIDENCE,
        "seed": SEED,
        "counts": counts,
        "fits": fits,
    }


def _value(v: Any) -> str:
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, list):
        return "[" + ", ".join(_value(x) for x in v) + "]"
    return repr(v)


def to_toml(data: dict[str, Any]) -> str:
    """The file, written by hand: the package reads it with tomllib only."""
    lines = [
        "# Thresholds fitted by this package, by rain and area. Generated by",
        "# `uv run python -m benchmarks.fitted --write`: do not edit by hand.",
        "# tests/test_calibrated.py fits them again from the data in the repository.",
        "",
        f"min_events = {data['min_events']}",
        f"resamples = {data['resamples']}",
        f"confidence = {data['confidence']}",
        f"seed = {data['seed']}",
        "",
    ]
    for rain, by_region in data["counts"].items():
        lines.append(f"[counts.{rain}]")
        lines += [f"{_value(region)} = {n}" for region, n in by_region.items()]
        lines.append("")
    for f in data["fits"]:
        lines.append("[[fits]]")
        for key in ("rain", "area", "level", "n_events", "catalogue", "period"):
            lines.append(f"{key} = {_value(f[key])}")
        for r in f["rungs"]:
            lines.append("[[fits.rungs]]")
            lines += [f"{k} = {_value(v)}" for k, v in r.items()]
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--write", action="store_true", help=f"write {OUT.relative_to(ROOT)}")
    args = parser.parse_args(argv)
    data = build()
    text = to_toml(data)
    if args.write:
        OUT.write_text(text, encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)}: {len(data['fits'])} fits")
    else:
        for f in data["fits"]:
            t5 = next(r for r in f["rungs"] if r["percentile"] == 5.0)
            print(
                f"{f['rain']:10} {f['area']:22} n={f['n_events']:5}  "
                f"T5 alpha={t5['alpha']:.3f} beta={t5['beta']:.4f}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
