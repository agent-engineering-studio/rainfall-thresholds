"""Rainfall intensity-duration thresholds for shallow landslides."""

from importlib.metadata import version

from rainfall_thresholds.antecedent import api_factor, api_kohler_linsley
from rainfall_thresholds.assess import (
    EventAssessment,
    WindowTotal,
    caine_excess,
    cumulate,
    event_against_threshold,
    rain_to_threshold,
    relative_total,
)
from rainfall_thresholds.calibrated import (
    MIN_EVENTS,
    FittedThreshold,
    ThresholdChoice,
    choose_threshold,
    load_fitted,
)
from rainfall_thresholds.events import (
    RainfallEvent,
    latest_event,
    reconstruct_events,
    seasonal_dry_gap,
    strongest_event,
)
from rainfall_thresholds.facts import ANSWER_RULES, check_answer, parse_series
from rainfall_thresholds.fit import ThresholdFit, fit_threshold, percentile_of
from rainfall_thresholds.italy import (
    ISTAT_REGIONS,
    ITALICA_T5,
    MACROREGIONS,
    macroregion_of,
    threshold_for,
)
from rainfall_thresholds.ladder import Ladder, LadderReading, Rung, fit_ladder
from rainfall_thresholds.measure import (
    Skill,
    auc,
    best_cutoff,
    cutoff_at_budget,
    roc,
    skill,
    skill_at_budget,
)
from rainfall_thresholds.regional import (
    RegionalCatalogue,
    RegionalThreshold,
    Source,
    load_regional_catalogue,
)
from rainfall_thresholds.sources import RainSource, point_series
from rainfall_thresholds.threshold import RAINS, PowerLawThreshold, Rain
from rainfall_thresholds.trust import CALIBRATION, EXPECTED_BELOW, Calibration, calibration_of

__version__ = version("rainfall-thresholds")

__all__ = [
    "ANSWER_RULES",
    "CALIBRATION",
    "EXPECTED_BELOW",
    "ISTAT_REGIONS",
    "ITALICA_T5",
    "MACROREGIONS",
    "MIN_EVENTS",
    "RAINS",
    "Calibration",
    "EventAssessment",
    "FittedThreshold",
    "Ladder",
    "LadderReading",
    "PowerLawThreshold",
    "Rain",
    "RainSource",
    "RainfallEvent",
    "RegionalCatalogue",
    "RegionalThreshold",
    "Rung",
    "Skill",
    "Source",
    "ThresholdChoice",
    "ThresholdFit",
    "WindowTotal",
    "__version__",
    "api_factor",
    "api_kohler_linsley",
    "auc",
    "best_cutoff",
    "caine_excess",
    "calibration_of",
    "check_answer",
    "choose_threshold",
    "cumulate",
    "cutoff_at_budget",
    "event_against_threshold",
    "fit_ladder",
    "fit_threshold",
    "latest_event",
    "load_fitted",
    "load_regional_catalogue",
    "macroregion_of",
    "parse_series",
    "percentile_of",
    "point_series",
    "rain_to_threshold",
    "reconstruct_events",
    "relative_total",
    "roc",
    "seasonal_dry_gap",
    "skill",
    "skill_at_budget",
    "strongest_event",
    "threshold_for",
]
