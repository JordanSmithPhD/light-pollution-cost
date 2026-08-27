"""Sensitivity constructions for the Bortle-like index."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from alan_ces.io import DataContractError


@dataclass(frozen=True)
class BortleWeightScenario:
    """One transparent set of complementary light and atmosphere weights."""

    column: str
    skyglow_weight: float
    moon_weight: float
    aerosol_weight: float
    humidity_weight: float


def _scenario(*, skyglow: float, aerosol: float) -> BortleWeightScenario:
    sky_code = int(round(skyglow * 100))
    atmosphere_code = int(round(aerosol * 100))
    return BortleWeightScenario(
        column=f"bortle_sm{sky_code:02d}_ah{atmosphere_code:02d}",
        skyglow_weight=skyglow,
        moon_weight=1.0 - skyglow,
        aerosol_weight=aerosol,
        humidity_weight=1.0 - aerosol,
    )


BORTLE_WEIGHT_SCENARIOS = tuple(
    _scenario(skyglow=skyglow, aerosol=aerosol)
    for skyglow in (0.5, 0.6, 0.7)
    for aerosol in (0.3, 0.5, 0.7)
)
BORTLE_SENSITIVITY_COLUMNS = tuple(item.column for item in BORTLE_WEIGHT_SCENARIOS)
BASELINE_WEIGHT_COLUMN = "bortle_sm60_ah50"
GRADED_CLOUD_COLUMN = "bortle_graded_cloud"
BORTLE_ROBUSTNESS_COLUMNS = (*BORTLE_SENSITIVITY_COLUMNS, GRADED_CLOUD_COLUMN)

COMPONENT_COLUMNS = (
    "skyglow_bad",
    "moon_bad",
    "aerosol_bad",
    "humidity_bad",
    "cloud_bad",
    "bm_cloud_conf",
)


def construct_bortle_scenario(
    frame: pd.DataFrame,
    scenario: BortleWeightScenario,
    *,
    force_cloud_override: bool = True,
) -> pd.Series:
    """Reconstruct the 1--9 index while varying only the four reported weights.

    The transformation, clipping, cloud penalty, and cloud-confidence override are
    held fixed at the rules used by the archived construction. Black Marble cloud
    confidence classes 2 and 3 are treated as unusable viewing nights and set to 9.
    """
    missing = sorted(set(COMPONENT_COLUMNS) - set(frame.columns))
    if missing:
        raise DataContractError(
            "Cannot construct Bortle sensitivity scenario; missing columns: "
            + ", ".join(missing)
        )
    if not np.isclose(scenario.skyglow_weight + scenario.moon_weight, 1.0):
        raise DataContractError("Skyglow and moon weights must sum to one")
    if not np.isclose(scenario.aerosol_weight + scenario.humidity_weight, 1.0):
        raise DataContractError("Aerosol and humidity weights must sum to one")

    skyglow = pd.to_numeric(frame["skyglow_bad"], errors="coerce")
    moon = pd.to_numeric(frame["moon_bad"], errors="coerce")
    aerosol = pd.to_numeric(frame["aerosol_bad"], errors="coerce").fillna(0.0)
    humidity = pd.to_numeric(frame["humidity_bad"], errors="coerce").fillna(0.0)
    cloud = pd.to_numeric(frame["cloud_bad"], errors="coerce").fillna(0.0)
    cloud_confidence = pd.to_numeric(frame["bm_cloud_conf"], errors="coerce")

    amplification = (
        1.0
        + scenario.aerosol_weight * aerosol
        + scenario.humidity_weight * humidity
    )
    effective_skyglow = (skyglow.fillna(0.0) * amplification).clip(0.0, 1.0)
    badness = (
        scenario.skyglow_weight * effective_skyglow
        + scenario.moon_weight * moon.fillna(0.0)
    )
    badness = badness.where(skyglow.notna() & moon.notna())
    observed_badness = (badness + 0.25 * cloud).clip(0.0, 1.0)
    index = 1.0 + 8.0 * observed_badness
    if force_cloud_override:
        index = index.where(~cloud_confidence.isin([2, 3]), 9.0)
    return pd.Series(index, index=frame.index, name=scenario.column)


def add_bortle_weight_scenarios(frame: pd.DataFrame) -> pd.DataFrame:
    """Append the preregistered 3-by-3 reviewer sensitivity grid."""
    output = frame.copy()
    for scenario in BORTLE_WEIGHT_SCENARIOS:
        output[scenario.column] = construct_bortle_scenario(output, scenario)
    baseline = next(
        scenario
        for scenario in BORTLE_WEIGHT_SCENARIOS
        if scenario.column == BASELINE_WEIGHT_COLUMN
    )
    output[GRADED_CLOUD_COLUMN] = construct_bortle_scenario(
        output, baseline, force_cloud_override=False
    )
    return output
