"""Unit tests for the Bortle-weight sensitivity grid."""

from __future__ import annotations

import pandas as pd
import pytest

from alan_ces.bortle import (
    BASELINE_WEIGHT_COLUMN,
    BORTLE_WEIGHT_SCENARIOS,
    add_bortle_weight_scenarios,
    construct_bortle_scenario,
)


def _components() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "skyglow_bad": [0.2, 0.2, None],
            "moon_bad": [0.4, 0.4, 0.4],
            "aerosol_bad": [0.3, 0.3, 0.3],
            "humidity_bad": [0.7, 0.7, 0.7],
            "cloud_bad": [0.0, 0.67, 0.0],
            "bm_cloud_conf": [0, 2, 0],
        }
    )


def test_baseline_weights_match_documented_formula_and_preserve_missing_core() -> None:
    scenario = next(
        item for item in BORTLE_WEIGHT_SCENARIOS if item.column == BASELINE_WEIGHT_COLUMN
    )

    result = construct_bortle_scenario(_components(), scenario)

    expected_amplification = 1 + 0.5 * 0.3 + 0.5 * 0.7
    expected_badness = 0.6 * (0.2 * expected_amplification) + 0.4 * 0.4
    assert result.iloc[0] == pytest.approx(1 + 8 * expected_badness)
    assert result.iloc[1] == 9.0
    assert pd.isna(result.iloc[2])

    graded = construct_bortle_scenario(
        _components(), scenario, force_cloud_override=False
    )
    assert graded.iloc[1] < 9.0


def test_sensitivity_grid_contains_all_nine_complementary_weight_pairs() -> None:
    result = add_bortle_weight_scenarios(_components())

    assert len(BORTLE_WEIGHT_SCENARIOS) == 9
    assert {item.skyglow_weight for item in BORTLE_WEIGHT_SCENARIOS} == {0.5, 0.6, 0.7}
    assert {item.aerosol_weight for item in BORTLE_WEIGHT_SCENARIOS} == {0.3, 0.5, 0.7}
    assert all(item.skyglow_weight + item.moon_weight == 1 for item in BORTLE_WEIGHT_SCENARIOS)
    assert all(
        item.aerosol_weight + item.humidity_weight == 1
        for item in BORTLE_WEIGHT_SCENARIOS
    )
    assert {item.column for item in BORTLE_WEIGHT_SCENARIOS} <= set(result.columns)
