"""Unit tests for monetary translations used by the migrated analysis."""

from __future__ import annotations

import math

import pytest

from alan_ces.economics import equivalent_trip_cost_change
from alan_ces.io import DataContractError


@pytest.mark.parametrize(
    ("mean_cost", "beta_attribute", "beta_log_cost", "delta"),
    [
        (614.0296, -1.5, -2.5, -0.1),
        (100.0, 2.0, -4.0, 1.0),
        (100.0, -2.0, -4.0, 1.0),
        (725.0, 1.25, -3.5, 0.0),
    ],
)
def test_equivalent_trip_cost_change_matches_exponential_expression(
    mean_cost: float,
    beta_attribute: float,
    beta_log_cost: float,
    delta: float,
) -> None:
    expected = mean_cost * math.expm1(-(beta_attribute / beta_log_cost) * delta)

    actual = equivalent_trip_cost_change(
        mean_cost=mean_cost,
        beta_attribute_raw=beta_attribute,
        beta_log_cost_raw=beta_log_cost,
        delta_attribute=delta,
    )

    assert actual == pytest.approx(expected)


def test_equivalent_trip_cost_change_rejects_zero_cost_coefficient() -> None:
    with pytest.raises(DataContractError, match="travel-cost coefficient is zero"):
        equivalent_trip_cost_change(
            mean_cost=614.0296,
            beta_attribute_raw=-1.5,
            beta_log_cost_raw=0.0,
            delta_attribute=-0.1,
        )
