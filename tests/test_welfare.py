"""Tests for bounded welfare policy-counterfactual sensitivities."""

from __future__ import annotations

import math

import pandas as pd
import pytest

from alan_ces.io import DataContractError
from alan_ces.welfare import calculate_quality_target_sensitivity


def _synthetic_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    target = pd.DataFrame(
        {
            "park_unit": [1, 2, 3, 4],
            "park_name": ["A", "B", "C", "D"],
            "month": [4, 4, 4, 4],
            "visitors": [100.0, 100.0, 100.0, 100.0],
            "bortle_observed_cont": [1.0, 2.0, 3.0, 4.0],
            "alr_mean_all_sky_calibrated": [10.0, 20.0, 30.0, 40.0],
        }
    )
    reference = target[["park_unit", "bortle_observed_cont", "alr_mean_all_sky_calibrated"]].copy()
    return target, reference


def test_quality_percentile_is_translated_to_inverse_badness_quantile() -> None:
    target, reference = _synthetic_frames()

    details, totals = calculate_quality_target_sensitivity(
        target,
        reference,
        quality_percentiles=[0.75],
        metric_coefficients={"bortle": (-1.0, -1.0), "alr": (-1.0, -1.0)},
        mean_cost=100.0,
        participation_share=0.5,
        reentry_rate_lower_loss=2.0,
        reentry_rate_upper_loss=1.0,
        year=2021,
        months=[4],
    )

    bortle = details.loc[details["metric"].eq("bortle")].reset_index(drop=True)
    assert bortle["corresponding_badness_quantile"].unique() == pytest.approx([0.25])
    assert bortle["target_badness_value"].unique() == pytest.approx([1.75])
    assert bortle["delta_badness_units"].tolist() == pytest.approx([0.0, -0.25, -1.25, -2.25])
    assert bortle["eligible_for_improvement"].tolist() == [False, True, True, True]

    expected_per_person = 100.0 * math.expm1(0.25)
    assert bortle.loc[1, "benefit_per_affected_visitor_usd"] == pytest.approx(expected_per_person)
    bortle_total = totals.loc[totals["metric"].eq("bortle")].iloc[0]
    assert bortle_total["eligible_park_month_rows"] == 3
    assert bortle_total["share_target_month_visits_eligible"] == pytest.approx(0.75)
    assert bortle_total["total_benefit_upper_usd"] == pytest.approx(
        2.0 * bortle_total["total_benefit_lower_usd"]
    )


@pytest.mark.parametrize("percentile", [0.0, 1.0, -0.1, 1.1])
def test_quality_target_rejects_endpoint_or_out_of_range_percentiles(
    percentile: float,
) -> None:
    target, reference = _synthetic_frames()

    with pytest.raises(DataContractError, match="must lie in"):
        calculate_quality_target_sensitivity(
            target,
            reference,
            quality_percentiles=[percentile],
            metric_coefficients={"bortle": (-1.0, -1.0), "alr": (-1.0, -1.0)},
            mean_cost=100.0,
            participation_share=0.5,
            reentry_rate_lower_loss=2.0,
            reentry_rate_upper_loss=1.0,
            year=2021,
            months=[4],
        )
