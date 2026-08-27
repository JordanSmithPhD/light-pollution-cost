"""Unit tests for the public validation analysis."""

from __future__ import annotations

import pandas as pd
import pytest

from alan_ces.io import DataContractError
from alan_ces.validation import compute_validation_correlations


def test_validation_uses_only_approved_targets_and_filters_sentinels() -> None:
    frame = pd.DataFrame(
        {
            "bortle_observed_cont": [1.0, 2.0, 3.0, 4.0],
            "sqmreading": [22.0, 21.0, 20.0, None],
            "limitingmag": [7.0, 6.0, -9999.0, 4.0],
            "sqmserial": ["private-a", "private-b", "private-c", "private-d"],
        }
    )

    result = compute_validation_correlations(frame).set_index("target")

    assert set(result.index) == {"sqmreading", "limitingmag"}
    assert result.loc["sqmreading", "n"] == 3
    assert result.loc["sqmreading", "pearson_r"] == pytest.approx(-1.0)
    assert result.loc["limitingmag", "n"] == 3
    assert result.loc["limitingmag", "pearson_r"] == pytest.approx(-1.0)


def test_validation_requires_both_approved_targets() -> None:
    frame = pd.DataFrame(
        {
            "bortle_observed_cont": [1.0, 2.0, 3.0],
            "sqmreading": [22.0, 21.0, 20.0],
        }
    )

    with pytest.raises(DataContractError, match="missing columns: limitingmag"):
        compute_validation_correlations(frame)
