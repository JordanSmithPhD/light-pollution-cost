"""Consent and disclosure controls for public survey-derived artifacts."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd
import pytest

from alan_ces.io import DataContractError
from alan_ces.prepare import filter_affirmative_consent

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DATA = ROOT / "data" / "public"
SAMPLE_FLOW = PUBLIC_DATA / "survey_sample_flow_v0.2.0.csv"
DESCRIPTIVES = PUBLIC_DATA / "survey_descriptives_v0.2.0.csv"
MANIFEST = ROOT / "data" / "manifest.csv"


def _choice_frame(consent: list[object]) -> pd.DataFrame:
    respondent_id = [index // 2 + 1 for index in range(len(consent))]
    return pd.DataFrame(
        {
            "respondent_id": respondent_id,
            "consent": consent,
            "park_unit": [1, 2] * (len(consent) // 2),
            "trip": [1, 0] * (len(consent) // 2),
        }
    )


def test_nonaffirmative_choice_sets_are_excluded_before_preparation() -> None:
    frame = _choice_frame([1, 1, 2, 2, 3, 3])
    retained, summary = filter_affirmative_consent(frame)

    assert retained["respondent_id"].unique().tolist() == [1]
    assert summary == {
        "source_rows": 6,
        "source_respondents": 3,
        "excluded_nonaffirmative_rows": 4,
        "excluded_nonaffirmative_respondents": 2,
    }


@pytest.mark.parametrize(
    "consent",
    (
        [1, 1, None, None],
        [1, 1, 1.5, 1.5],
        [1, 1, 7, 7],
        [1, 2, 2, 2],
        [2, 2, 3, 3],
    ),
)
def test_consent_filter_fails_closed_for_ambiguous_codes(consent: list[object]) -> None:
    with pytest.raises(DataContractError):
        filter_affirmative_consent(_choice_frame(consent))


def test_consent_filter_rejects_missing_respondent_identifiers() -> None:
    frame = _choice_frame([1, 1, 2, 2])
    frame.loc[0, "respondent_id"] = None

    with pytest.raises(DataContractError, match="identifiers contain missing"):
        filter_affirmative_consent(frame)


def test_public_summary_has_aggregate_only_schema() -> None:
    descriptives = pd.read_csv(DESCRIPTIVES)
    assert descriptives.columns.tolist() == [
        "population",
        "measure",
        "statistic",
        "n_available",
        "numerator",
        "value",
        "unit",
        "suppressed",
        "suppression_reason",
    ]
    forbidden = {
        "respondent_id",
        "choice_set_id",
        "responseid",
        "ipaddress",
        "email",
        "date",
        "latitude",
        "longitude",
        "zip",
        "park_unit",
    }
    assert forbidden.isdisjoint({column.lower() for column in descriptives.columns})
    assert len(descriptives) < 50


def test_public_categorical_cells_and_complements_meet_k20() -> None:
    descriptives = pd.read_csv(DESCRIPTIVES)
    categorical = descriptives.loc[descriptives["statistic"].eq("proportion")]
    numerator = pd.to_numeric(categorical["numerator"], errors="raise")
    denominator = pd.to_numeric(categorical["n_available"], errors="raise")
    assert numerator.ge(20).all()
    assert (denominator - numerator).ge(20).all()


def test_public_continuous_statistics_require_n50_and_exclude_extrema() -> None:
    descriptives = pd.read_csv(DESCRIPTIVES)
    continuous = descriptives.loc[
        descriptives["statistic"].isin(["mean", "standard deviation"])
    ]
    assert pd.to_numeric(continuous["n_available"], errors="raise").ge(50).all()
    assert not descriptives["statistic"].isin(
        ["minimum", "maximum", "median", "quantile"]
    ).any()


def test_public_sample_flow_contains_only_safe_aggregate_counts() -> None:
    sample_flow = pd.read_csv(SAMPLE_FLOW)
    assert sample_flow.columns.tolist() == ["stage", "count", "unit", "notes"]
    assert pd.to_numeric(sample_flow["count"], errors="raise").ge(20).all()
    assert sample_flow.loc[
        sample_flow["stage"].eq("excluded before analysis"), "count"
    ].item() == 142


def test_controlled_input_checksum_is_absent_from_public_manifest() -> None:
    manifest = pd.read_csv(MANIFEST, keep_default_na=False)
    controlled = manifest.loc[manifest["access"].eq("controlled")]

    assert not controlled.empty
    assert controlled["sha256"].eq("").all()


def test_distributed_public_artifacts_match_manifest_hashes() -> None:
    manifest = pd.read_csv(MANIFEST, keep_default_na=False)
    released = manifest.loc[
        manifest["access"].isin({"public", "public-derived", "public-aggregate"})
    ]

    assert not released.empty
    for row in released.itertuples(index=False):
        path = ROOT / row.path
        assert path.is_file(), f"Missing released artifact: {row.path}"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row.sha256
