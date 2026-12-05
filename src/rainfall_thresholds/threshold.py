"""The power-law rainfall intensity-duration threshold (Caine 1980).

    I(D) = alpha * D^(-beta)        I in mm/h, D in hours

A rainfall event of mean intensity ``I`` lasting ``D`` hours is above the
threshold when ``I > I(D)``. Equivalently, in cumulated rainfall,
``E(D) = alpha * D^(1 - beta)`` mm.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

#: The rain a threshold was fitted on, and the rain a series measures:
#: ``"gauges"`` (rain gauges), ``"radar_sri"`` (the DPC radar alone, SRI or
#: SRT1) and ``"merging"`` (the DPC «Merging» of gauges and radar).
Rain = Literal["gauges", "radar_sri", "merging"]
RAINS: tuple[Rain, ...] = ("gauges", "radar_sri", "merging")


@dataclass(frozen=True, slots=True)
class PowerLawThreshold:
    """``I(D) = alpha * D^(-beta)``, with ``alpha`` in mm/h and ``D`` in hours.

    ``rain`` is the rain the line was fitted on (:data:`Rain`), ``None`` when
    not said. It does not take part in equality: two lines with the same
    ``alpha`` and ``beta`` are the same line.
    """

    alpha: float
    beta: float
    rain: Rain | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        if not math.isfinite(self.alpha) or self.alpha <= 0:
            raise ValueError(f"alpha must be finite and > 0, got {self.alpha}")
        if not math.isfinite(self.beta):
            raise ValueError(f"beta must be finite, got {self.beta}")
        if self.rain is not None and self.rain not in RAINS:
            raise ValueError(f"rain must be one of {RAINS} or None, got {self.rain!r}")

    def intensity(self, duration_hours: float) -> float:
        """The threshold mean intensity for an event of this duration, in mm/h."""
        _check_duration(duration_hours)
        return float(self.alpha * duration_hours ** (-self.beta))

    def cumulated(self, duration_hours: float) -> float:
        """The threshold cumulated rainfall for an event of this duration, in mm."""
        _check_duration(duration_hours)
        return float(self.alpha * duration_hours ** (1.0 - self.beta))

    def exceedance(self, intensity_mm_h: float, duration_hours: float) -> float:
        """``log10(I / I(D))``: decades above (positive) or below (negative) the line.

        Negative infinity for a dry event (zero intensity).
        """
        _check_duration(duration_hours)
        if not math.isfinite(intensity_mm_h) or intensity_mm_h < 0:
            raise ValueError(f"intensity_mm_h must be finite and >= 0, got {intensity_mm_h}")
        if intensity_mm_h == 0:
            return -math.inf
        return math.log10(intensity_mm_h) - math.log10(self.intensity(duration_hours))

    def scaled(self, factor: float) -> PowerLawThreshold:
        """The same slope with ``alpha`` multiplied by ``factor``.

        A lower line (``factor < 1``) for rain that reads less than the rain
        the threshold was fitted on, or for ground that needs less of it.
        ``rain`` is kept: the line is still the one fitted on that rain.
        """
        if not math.isfinite(factor) or not factor > 0:
            raise ValueError(f"factor must be finite and > 0, got {factor}")
        return PowerLawThreshold(alpha=self.alpha * factor, beta=self.beta, rain=self.rain)


def _check_duration(duration_hours: float) -> None:
    if not math.isfinite(duration_hours) or duration_hours <= 0:
        raise ValueError(f"duration_hours must be finite and > 0, got {duration_hours}")
