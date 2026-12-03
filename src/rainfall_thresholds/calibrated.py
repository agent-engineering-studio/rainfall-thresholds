"""The thresholds fitted by this package, by rain and by area, and which one to use.

A threshold is fitted on one rain. The Italian ``T5`` is fitted on rain
gauges; on radar rain the same law gives a line ten times lower (alpha 0.55
against 7.19), because the radar reads less rain than a gauge, and reads it
spread over the pixel. So the lines are fitted and shipped **per rain**
(:data:`~rainfall_thresholds.threshold.Rain`):

- ``gauges``: e-ITALICA v4, 1996-2021, the rain of the nearest gauge;
- ``radar_sri``: the DPC radar alone (IT-DPC-SRI), 2018-2025, read at the
  landslides of e-ITALICA and at the IdroGEO landslides set off by rain;
- ``merging``: none. Nine landslides (the 2026 pilot) do not make a fit. The
  gauge lines are given in their place, marked not calibrated.

Each rain is fitted for Italy, its three macroregions and every region with
at least :data:`MIN_EVENTS` landslides, as a ladder (T1, T5, T10, T50) with
the bootstrap range of alpha and beta (:mod:`rainfall_thresholds.ladder`).
The numbers live in ``fitted_thresholds.toml``, written by
``benchmarks/fitted.py`` and fitted again by the tests.

:func:`choose_threshold` gives the line of a region for a rain. A region
with too few landslides gets the line of its macroregion, and the choice says
so: ``calibrated=False`` with the reason. Nothing is hidden behind a default.

On radar rain, the line still separates the rain of landslides from ordinary
rain (AUC 0.85 on e-ITALICA, 0.73 on IdroGEO: ``benchmarks/measures``), but
it is flat (beta about 0.2): the radar events of the landslides were read in
a window of 48 hours, and the radar loses intense short rain. Read a radar
line as the measure it is, not as a gauge line moved down.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from types import MappingProxyType
from typing import Any, Literal

from rainfall_thresholds.italy import ISTAT_REGIONS, MACROREGIONS, macroregion_of
from rainfall_thresholds.ladder import Ladder, Rung
from rainfall_thresholds.threshold import RAINS, PowerLawThreshold, Rain
from rainfall_thresholds.trust import calibration_of

#: The fewest landslides an area needs for a fit of its own. A choice, not a
#: law: at about a hundred and forty landslides the 95 % range of alpha at T5
#: is already as wide as two thirds of alpha (Abruzzo, Lazio, Puglia, Veneto
#: on gauges), and with fewer a line of its own would say less than the line
#: of its macroregion. The ranges travel with every line: read them.
MIN_EVENTS = 100

#: The file of the fitted lines, in the package.
FITTED_FILE = "fitted_thresholds.toml"

Level = Literal["italy", "macroregion", "region"]

#: The rains that have fits of their own.
FITTED_RAINS: tuple[Rain, ...] = ("gauges", "radar_sri")

_RAIN_WORDS: dict[Rain, str] = {
    "gauges": "rain gauges",
    "radar_sri": "radar rain (IT-DPC-SRI)",
    "merging": "Merging rain (gauges and radar)",
}


@dataclass(frozen=True, slots=True)
class FittedThreshold:
    """A ladder fitted on one rain in one area, and what it was fitted on."""

    rain: Rain
    area: str
    level: Level
    ladder: Ladder
    catalogue: str
    period: str

    @property
    def n_events(self) -> int:
        """The landslides it was fitted on."""
        return self.ladder.n_events

    @property
    def t5(self) -> PowerLawThreshold:
        """The T5 line."""
        return self.ladder["T5"].threshold


@dataclass(frozen=True, slots=True)
class Fitted:
    """Every fitted line, and the landslides each region has for each rain."""

    lines: MappingProxyType[tuple[Rain, str], FittedThreshold]
    counts: MappingProxyType[Rain, MappingProxyType[str, int]]
    min_events: int
    resamples: int
    confidence: float
    seed: int

    def get(self, rain: Rain, area: str) -> FittedThreshold | None:
        """The line of an area for a rain, or ``None`` when it has none."""
        return self.lines.get((rain, area))


@cache
def load_fitted() -> Fitted:
    """The fitted lines shipped with the package (read once, immutable)."""
    data = tomllib.loads(
        files("rainfall_thresholds").joinpath(FITTED_FILE).read_text(encoding="utf-8")
    )
    lines: dict[tuple[Rain, str], FittedThreshold] = {}
    for f in data["fits"]:
        rain: Rain = f["rain"]
        ladder = Ladder(
            rungs=tuple(_rung(r, rain) for r in f["rungs"]),
            n_events=f["n_events"],
            resamples=data["resamples"],
            confidence=data["confidence"],
            seed=data["seed"],
            rain=rain,
        )
        lines[(rain, f["area"])] = FittedThreshold(
            rain, f["area"], f["level"], ladder, f["catalogue"], f["period"]
        )
    return Fitted(
        lines=MappingProxyType(lines),
        counts=MappingProxyType(
            {rain: MappingProxyType(dict(c)) for rain, c in data["counts"].items()}
        ),
        min_events=data["min_events"],
        resamples=data["resamples"],
        confidence=data["confidence"],
        seed=data["seed"],
    )


def _rung(r: dict[str, Any], rain: Rain) -> Rung:
    return Rung(
        percentile=r["percentile"],
        threshold=PowerLawThreshold(alpha=r["alpha"], beta=r["beta"], rain=rain),
        alpha_range=(r["alpha_range"][0], r["alpha_range"][1]),
        beta_range=(r["beta_range"][0], r["beta_range"][1]),
    )


@dataclass(frozen=True, slots=True)
class ThresholdChoice:
    """The line to use in an area for a rain, and whether it was fitted there.

    ``calibrated`` is ``True`` when ``fitted`` was fitted on this rain in the
    area asked; otherwise it is the nearest line that was (the macroregion,
    Italy, or the gauge line for a rain with no fit) and ``reasons`` say why.
    """

    area: str
    rain: Rain
    fitted: FittedThreshold
    calibrated: bool
    reasons: tuple[str, ...] = ()

    @property
    def threshold(self) -> PowerLawThreshold:
        """The T5 line of :attr:`fitted`."""
        return self.fitted.t5

    @property
    def ladder(self) -> Ladder:
        """The ladder of :attr:`fitted`."""
        return self.fitted.ladder


def resolve_area(region: str | int | None) -> tuple[str, Level]:
    """``None``, ``"italy"``, a macroregion, a region name or ISTAT code -> ``(area, level)``."""
    if region is None or region == "italy":
        return "italy", "italy"
    if isinstance(region, str) and region in MACROREGIONS:
        return region, "macroregion"
    if isinstance(region, bool):
        raise ValueError(f"unknown region {region!r}")
    if isinstance(region, int) or (region.isascii() and region.isdigit()):
        name = ISTAT_REGIONS.get(int(region))
    else:
        name = region if macroregion_of(region) is not None else None
    if name is None:
        raise ValueError(
            f"unknown region {region!r}: use an Italian region as e-ITALICA spells it "
            f"(for example 'Calabria', 'Emilia-Romagna'), its ISTAT code, 'italy' or one "
            f"of {sorted(MACROREGIONS)}"
        )
    return name, "region"


def choose_threshold(region: str | int | None = None, *, rain: Rain = "gauges") -> ThresholdChoice:
    """The line for rain of kind ``rain`` in ``region``, calibrated there or not.

    ``region`` is ``None`` or ``"italy"``, a macroregion (``"northern"``), an
    Italian region as e-ITALICA spells it or its ISTAT code. A region with at
    least :data:`MIN_EVENTS` landslides for this rain has a line of its own;
    one with fewer gets the line of its macroregion (``calibrated=False``).
    ``"merging"`` has no fit: it gets the gauge line, not calibrated.
    """
    if rain not in RAINS:
        raise ValueError(f"rain must be one of {RAINS}, got {rain!r}")
    area, level = resolve_area(region)
    fitted = load_fitted()
    fit_rain: Rain = rain if rain in FITTED_RAINS else "gauges"
    reasons: list[str] = []
    if fit_rain != rain:
        reasons.append(
            f"No threshold is fitted on {_RAIN_WORDS[rain]}: nine landslides (the 2026 pilot) "
            "are too few. This is the line fitted on rain gauges."
        )
    own = fitted.get(fit_rain, area)
    if own is not None:
        return ThresholdChoice(area, rain, own, not reasons, tuple(reasons))
    macro = macroregion_of(area) if level == "region" else None
    fallback = (fitted.get(fit_rain, macro) if macro else None) or fitted.get(fit_rain, "italy")
    if fallback is None:  # pragma: no cover - every fitted rain has a line for Italy
        raise RuntimeError(f"no line for Italy on {fit_rain}")
    n = fitted.counts[fit_rain].get(area, 0)
    where = "Italy" if fallback.area == "italy" else f"{fallback.area} Italy"
    reasons.append(
        f"{area} has {n} landslides with {_RAIN_WORDS[fit_rain]}, fewer than the "
        f"{fitted.min_events} a line of its own needs: this is the line of {where}."
    )
    trust = calibration_of(area) if fit_rain == "gauges" else None
    if trust is not None and trust.position != "as fitted":
        reasons.append(
            f"On rain gauges {100 * trust.below_share:.1f} % of its landslides are below that "
            f"line, against 5 % where it was fitted: the line is {trust.position} there."
        )
    return ThresholdChoice(area, rain, fallback, False, tuple(reasons))
