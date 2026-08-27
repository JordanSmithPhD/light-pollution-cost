"""Create an analysis-minimal choice panel from controlled source data."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from alan_ces.bortle import (
    BASELINE_WEIGHT_COLUMN,
    BORTLE_ROBUSTNESS_COLUMNS,
    add_bortle_weight_scenarios,
)
from alan_ces.config import AnalysisConfig
from alan_ces.io import DataContractError, assert_unique, read_csv, write_csv, write_json

ADDITIONAL_DESTINATION_COLUMNS = [
    "add_dest_ArchesNP",
    "add_dest_BryceCanyonNP",
    "add_dest_CanyonlandsNP",
    "add_dest_CapitolReefNP",
    "add_dest_DeadHorsePointSP",
    "add_dest_FremontIndianSP",
    "add_dest_GlenCanyonNRA",
    "add_dest_GoblinValleySP",
    "add_dest_GoosenecksSP",
    "add_dest_GrandCanyonNP",
    "add_dest_GrandParashantNM",
    "add_dest_HovenweepNM",
    "add_dest_MonumentValleyNavajoTP",
    "add_dest_NaturalBridgesNM",
    "add_dest_RainbowBridgeNM",
    "add_dest_ZionNP",
    "add_dest_Other",
]
SURVEY_COLUMNS = [
    "respondent_id",
    "consent",
    "park_unit",
    "startdate",
    "trip",
    "t_cost",
    "tmin",
    "prcp",
    "wspd",
    "bortle_observed_cont",
    "act_wildlife_observation_night",
    "act_night_sky_photography",
    "act_night_sky_viewing",
] + ADDITIONAL_DESTINATION_COLUMNS
SKY_COLUMNS = [
    "park_unit",
    "date_utc",
    "bortle_observed_cont",
    "skyglow_bad",
    "moon_bad",
    "aerosol_bad",
    "humidity_bad",
    "cloud_bad",
    "bm_cloud_conf",
]
ALR_COLUMNS = ["park_unit", "survey_date", "alr_mean_all_sky_calibrated"]

SENSITIVE_NAME_FRAGMENTS = {
    "consent",
    "email",
    "ipaddress",
    "responseid",
    "zip",
    "latitude",
    "longitude",
    "free_text",
    "other_text",
}


@dataclass(frozen=True)
class PreparationSummary:
    source_rows: int
    source_respondents: int
    excluded_nonaffirmative_rows: int
    excluded_nonaffirmative_respondents: int
    rows: int
    respondents: int
    alternatives: int
    chosen_rows: int
    dark_sky_respondents: int
    same_date_choice_sets: int
    multi_destination_respondents: int
    legacy_bortle_lineage_comparable_rows: int
    legacy_bortle_lineage_pearson_r: float
    legacy_bortle_lineage_mean_absolute_difference: float
    legacy_bortle_lineage_maximum_absolute_difference: float
    missing_skyglow_rows: int
    output_path: str


def _assert_benchmark(actual: int, expected: int | None, label: str) -> None:
    if expected is not None and actual != expected:
        raise DataContractError(f"{label}: expected {expected:,}, observed {actual:,}")


def filter_affirmative_consent(
    frame: pd.DataFrame,
    *,
    respondent_column: str = "respondent_id",
    consent_column: str = "consent",
    affirmative_codes: frozenset[int] = frozenset({1}),
    recognized_codes: frozenset[int] = frozenset({1, 2, 3}),
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Retain only affirmative-consent choice sets and fail on ambiguous coding."""
    if respondent_column not in frame or consent_column not in frame:
        raise DataContractError(
            f"The controlled survey panel must include {respondent_column} and {consent_column}"
        )
    if frame[respondent_column].isna().any():
        raise DataContractError("Respondent identifiers contain missing values")

    numeric = pd.to_numeric(frame[consent_column], errors="coerce")
    if numeric.isna().any():
        raise DataContractError("Consent contains missing or nonnumeric values")

    nonintegral = ~np.isclose(numeric, np.round(numeric))
    if nonintegral.any():
        raise DataContractError("Consent contains nonintegral codes")
    numeric = numeric.astype(int)

    unknown = sorted(set(numeric.unique()) - set(recognized_codes))
    if unknown:
        raise DataContractError(f"Consent contains unrecognized codes: {unknown}")
    if not affirmative_codes or not set(affirmative_codes) <= set(recognized_codes):
        raise DataContractError("Affirmative consent codes must be a nonempty recognized subset")

    audit = frame[[respondent_column]].copy()
    audit[consent_column] = numeric
    within_choice_set = audit.groupby(respondent_column, observed=True)[consent_column].nunique()
    inconsistent = within_choice_set[within_choice_set.ne(1)]
    if not inconsistent.empty:
        raise DataContractError(
            f"Consent varies within {len(inconsistent):,} respondent choice set(s)"
        )

    respondent_consent = audit.groupby(respondent_column, observed=True)[consent_column].first()
    eligible_ids = respondent_consent[respondent_consent.isin(affirmative_codes)].index
    retained = frame.loc[frame[respondent_column].isin(eligible_ids)].copy()
    if retained.empty:
        raise DataContractError("Consent screening retained no affirmative respondents")
    retained[consent_column] = numeric.loc[retained.index]
    summary = {
        "source_rows": len(frame),
        "source_respondents": frame[respondent_column].nunique(),
        "excluded_nonaffirmative_rows": len(frame) - len(retained),
        "excluded_nonaffirmative_respondents": int(
            frame[respondent_column].nunique() - retained[respondent_column].nunique()
        ),
    }
    return retained, summary


def _activity_indicator(frame: pd.DataFrame) -> pd.Series:
    columns = [
        "act_wildlife_observation_night",
        "act_night_sky_photography",
        "act_night_sky_viewing",
    ]
    numeric = frame[columns].apply(pd.to_numeric, errors="coerce")
    return numeric.eq(1).any(axis=1)


def _multi_destination_indicator(frame: pd.DataFrame) -> pd.Series:
    numeric = frame[ADDITIONAL_DESTINATION_COLUMNS].apply(pd.to_numeric, errors="coerce")
    return numeric.eq(1).any(axis=1)


def prepare_model_panel(config: AnalysisConfig) -> PreparationSummary:
    """Build the controlled analysis-minimal input without copying identifiers."""
    survey_path = config.input_path("restricted_survey_panel")
    sky_path = config.input_path("sky_panel")
    alr_path = config.input_path("alr_panel")
    output_path = config.output_path("model_panel")

    survey = read_csv(
        survey_path,
        required_columns=SURVEY_COLUMNS,
        usecols=SURVEY_COLUMNS,
        low_memory=False,
    )
    survey = survey.rename(
        columns={"bortle_observed_cont": "bortle_observed_cont_legacy"}
    )
    sky = read_csv(sky_path, required_columns=SKY_COLUMNS, usecols=SKY_COLUMNS)
    alr = read_csv(alr_path, required_columns=ALR_COLUMNS, usecols=ALR_COLUMNS)

    benchmarks = config.benchmarks
    _assert_benchmark(
        len(survey), benchmarks.get("source_panel_rows"), "source choice-panel rows"
    )
    _assert_benchmark(
        survey["respondent_id"].nunique(),
        benchmarks.get("source_panel_respondents"),
        "source choice-panel respondents",
    )
    _assert_benchmark(
        int(pd.to_numeric(survey["trip"], errors="coerce").sum()),
        benchmarks.get("source_panel_chosen_rows"),
        "source choice-panel chosen rows",
    )
    source_chosen = pd.to_numeric(survey["trip"], errors="coerce")
    source_choice_counts = source_chosen.groupby(survey["respondent_id"], observed=True).sum()
    if not source_choice_counts.eq(1).all():
        raise DataContractError("Every source respondent must have exactly one chosen alternative")
    survey, consent_summary = filter_affirmative_consent(survey)
    _assert_benchmark(len(survey), benchmarks.get("panel_rows"), "choice-panel rows")
    _assert_benchmark(
        survey["respondent_id"].nunique(),
        benchmarks.get("panel_respondents"),
        "choice-panel respondents",
    )
    _assert_benchmark(
        survey["park_unit"].nunique(),
        benchmarks.get("panel_alternatives"),
        "choice-panel alternatives",
    )

    survey["chosen"] = pd.to_numeric(survey["trip"], errors="coerce")
    _assert_benchmark(
        int(survey["chosen"].sum()), benchmarks.get("panel_chosen_rows"), "chosen rows"
    )
    choice_counts = survey.groupby("respondent_id", observed=True)["chosen"].sum()
    if not choice_counts.eq(1).all():
        raise DataContractError("Every retained respondent must have exactly one chosen alternative")

    survey["date_key"] = pd.to_datetime(survey["startdate"], errors="coerce").dt.normalize()
    sky["date_key"] = pd.to_datetime(sky["date_utc"], errors="coerce").dt.normalize()
    alr["date_key"] = pd.to_datetime(alr["survey_date"], errors="coerce").dt.normalize()
    if survey["date_key"].isna().any():
        raise DataContractError("The survey panel contains unparseable start dates")
    choice_set_date_counts = survey.groupby("respondent_id", observed=True)["date_key"].nunique()
    if not choice_set_date_counts.eq(1).all():
        raise DataContractError(
            "Environmental alternatives must all use the same trip date within a choice set"
        )

    sky = sky.drop(columns="date_utc")
    alr = alr.drop(columns="survey_date")
    assert_unique(sky, ["park_unit", "date_key"], "night-visibility panel")
    assert_unique(alr, ["park_unit", "date_key"], "ALR panel")

    original_rows = len(survey)
    merged = survey.merge(
        sky, on=["park_unit", "date_key"], how="left", validate="many_to_one"
    ).merge(alr, on=["park_unit", "date_key"], how="left", validate="many_to_one")
    if len(merged) != original_rows:
        raise DataContractError("Environmental merges changed choice-panel cardinality")
    merged = add_bortle_weight_scenarios(merged)
    reconstructed_difference = (
        merged[BASELINE_WEIGHT_COLUMN] - pd.to_numeric(merged["bortle_observed_cont"])
    ).abs()
    if reconstructed_difference.dropna().empty or reconstructed_difference.max() > 1e-9:
        raise DataContractError(
            "The canonical Bortle panel does not reproduce from its frozen components"
        )
    legacy_difference = (
        merged["bortle_observed_cont"]
        - pd.to_numeric(merged["bortle_observed_cont_legacy"])
    ).abs()
    baseline_comparable = merged[
        ["bortle_observed_cont", "bortle_observed_cont_legacy"]
    ].dropna()
    if len(baseline_comparable) < 3:
        raise DataContractError("Too few rows to audit the two frozen Bortle lineages")
    baseline_correlation = float(
        baseline_comparable["bortle_observed_cont"].corr(
            baseline_comparable["bortle_observed_cont_legacy"]
        )
    )

    for column in ["moon_bad", "humidity_bad", "alr_mean_all_sky_calibrated"]:
        missing = int(merged[column].isna().sum())
        if missing:
            raise DataContractError(f"Environmental merge left {missing} missing values in {column}")

    merged["dark_sky_dependent"] = _activity_indicator(merged)
    merged["multi_destination"] = _multi_destination_indicator(merged)
    group_dark_counts = merged.groupby("respondent_id", observed=True)[
        "dark_sky_dependent"
    ].nunique()
    if not group_dark_counts.eq(1).all():
        raise DataContractError("Activity classification varies within a respondent choice set")
    group_multi_counts = merged.groupby("respondent_id", observed=True)[
        "multi_destination"
    ].nunique()
    if not group_multi_counts.eq(1).all():
        raise DataContractError("Multi-destination status varies within a respondent choice set")

    respondent_order = sorted(merged["respondent_id"].dropna().unique(), key=str)
    identifier_map = {value: index + 1 for index, value in enumerate(respondent_order)}
    merged["choice_set_id"] = merged["respondent_id"].map(identifier_map).astype(int)

    output = merged.rename(
        columns={
            "t_cost": "travel_cost_usd",
            "tmin": "minimum_temperature_c",
            "prcp": "precipitation_mm",
            "wspd": "wind_speed_kph",
            "bortle_observed_cont": "bortle_index",
            "alr_mean_all_sky_calibrated": "alr_mean_all_sky",
            "skyglow_bad": "skyglow_component",
            "moon_bad": "moon_component",
            "aerosol_bad": "aerosol_component",
            "humidity_bad": "humidity_component",
            "cloud_bad": "cloud_component",
            "bm_cloud_conf": "cloud_confidence",
        }
    )[
        [
            "choice_set_id",
            "park_unit",
            "chosen",
            "dark_sky_dependent",
            "multi_destination",
            "travel_cost_usd",
            "minimum_temperature_c",
            "precipitation_mm",
            "wind_speed_kph",
            "bortle_index",
            "alr_mean_all_sky",
            "skyglow_component",
            "moon_component",
            "aerosol_component",
            "humidity_component",
            "cloud_component",
            "cloud_confidence",
            *BORTLE_ROBUSTNESS_COLUMNS,
        ]
    ]

    unsafe = sorted(
        column
        for column in output.columns
        if any(fragment in column.lower() for fragment in SENSITIVE_NAME_FRAGMENTS)
    )
    if unsafe:
        raise DataContractError(f"Refusing to write sensitive columns: {', '.join(unsafe)}")
    if not np.isfinite(pd.to_numeric(output["chosen"], errors="coerce")).all():
        raise DataContractError("Choice indicator contains nonnumeric values")

    dark_sky_respondents = int(
        output.groupby("choice_set_id", observed=True)["dark_sky_dependent"].first().sum()
    )
    _assert_benchmark(
        dark_sky_respondents,
        benchmarks.get("dark_sky_respondents"),
        "dark-sky-dependent respondents",
    )

    write_csv(output, output_path)
    summary = PreparationSummary(
        source_rows=consent_summary["source_rows"],
        source_respondents=consent_summary["source_respondents"],
        excluded_nonaffirmative_rows=consent_summary["excluded_nonaffirmative_rows"],
        excluded_nonaffirmative_respondents=consent_summary[
            "excluded_nonaffirmative_respondents"
        ],
        rows=len(output),
        respondents=output["choice_set_id"].nunique(),
        alternatives=output["park_unit"].nunique(),
        chosen_rows=int(output["chosen"].sum()),
        dark_sky_respondents=dark_sky_respondents,
        same_date_choice_sets=int(choice_set_date_counts.eq(1).sum()),
        multi_destination_respondents=int(
            output.groupby("choice_set_id", observed=True)["multi_destination"].first().sum()
        ),
        legacy_bortle_lineage_comparable_rows=len(baseline_comparable),
        legacy_bortle_lineage_pearson_r=baseline_correlation,
        legacy_bortle_lineage_mean_absolute_difference=float(legacy_difference.mean()),
        legacy_bortle_lineage_maximum_absolute_difference=float(legacy_difference.max()),
        missing_skyglow_rows=int(output["skyglow_component"].isna().sum()),
        output_path=str(output_path.relative_to(config.root)),
    )
    write_json(summary.__dict__, config.output_path("results_dir") / "preparation_summary.json")
    return summary
