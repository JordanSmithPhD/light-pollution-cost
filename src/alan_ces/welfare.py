"""Park-month welfare-at-risk scenario using frozen visitation inputs."""

from __future__ import annotations

import re
from dataclasses import asdict

import numpy as np
import pandas as pd

from alan_ces.config import AnalysisConfig
from alan_ces.economics import equivalent_trip_cost_change, monetary_context, raw_coefficient
from alan_ces.io import DataContractError, assert_unique, read_csv, write_csv
from alan_ces.models import ModelSuite


def normalize_park_name(name: object) -> str:
    normalized = re.sub(r"[^a-z0-9]", "", str(name).lower())
    replacements = {
        "nationalparkandreserve": "npr",
        "nationalhistoricalpark": "nhp",
        "nationalhistoricpark": "nhp",
        "nationalrecreationarea": "nra",
        "nationalconservationarea": "nca",
        "nationalwildliferefuge": "nwr",
        "nationalmonument": "nm",
        "nationalpreserve": "npr",
        "nationalpark": "np",
        "statepark": "sp",
    }
    for long_name, abbreviation in replacements.items():
        normalized = normalized.replace(long_name, abbreviation)
    return normalized


def _load_visitation(
    config: AnalysisConfig, name_to_id: dict[str, int]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    target_year = int(config.raw["welfare"]["year"])
    overrides = {
        str(label): int(park_unit)
        for label, park_unit in config.raw.get("visitation", {})
        .get("park_unit_overrides", {})
        .items()
    }
    nps = read_csv(
        config.input_path("nps_visitation"),
        required_columns=["unit_label", "Year", "Month", "RecreationVisitors"],
    )
    nps = nps.loc[pd.to_numeric(nps["Year"], errors="coerce").eq(target_year)].copy()
    normalized_nps = nps["unit_label"].map(lambda value: name_to_id.get(normalize_park_name(value)))
    nps["park_unit"] = nps["unit_label"].map(overrides).fillna(normalized_nps)
    nps_audit = (
        nps[["unit_label", "park_unit"]]
        .drop_duplicates()
        .rename(columns={"unit_label": "source_label"})
    )
    nps_audit.insert(0, "source", "NPS")
    nps = nps.rename(columns={"Month": "month", "RecreationVisitors": "visitors"})
    nps = nps.dropna(subset=["park_unit", "month", "visitors"])[["park_unit", "month", "visitors"]]

    state = read_csv(
        config.input_path("state_visitation"),
        required_columns=["park_name", "Year", "Month", "RecreationVisitors"],
    )
    state = state.loc[pd.to_numeric(state["Year"], errors="coerce").eq(target_year)].copy()
    normalized_state = state["park_name"].map(
        lambda value: name_to_id.get(normalize_park_name(value))
    )
    state["park_unit"] = state["park_name"].map(overrides).fillna(normalized_state)
    state_audit = (
        state[["park_name", "park_unit"]]
        .drop_duplicates()
        .rename(columns={"park_name": "source_label"})
    )
    state_audit.insert(0, "source", "Utah State Parks")
    state = state.rename(columns={"Month": "month", "RecreationVisitors": "visitors"})
    state = state.dropna(subset=["park_unit", "month", "visitors"])[
        ["park_unit", "month", "visitors"]
    ]

    combined = pd.concat([nps, state], ignore_index=True)
    for column in ["park_unit", "month", "visitors"]:
        combined[column] = pd.to_numeric(combined[column], errors="coerce")
    combined = (
        combined.dropna()
        .groupby(["park_unit", "month"], observed=True, as_index=False)["visitors"]
        .sum()
    )
    combined["park_unit"] = combined["park_unit"].astype(int)
    combined["month"] = combined["month"].astype(int)
    assert_unique(combined, ["park_unit", "month"], "combined visitation")
    if combined.empty:
        raise DataContractError("No visitation rows mapped to the site registry")
    source_audit = pd.concat([nps_audit, state_audit], ignore_index=True)
    source_audit["park_unit"] = source_audit["park_unit"].astype("Int64")
    source_audit["mapping_status"] = np.where(
        source_audit["park_unit"].notna(), "mapped", "not in site registry"
    )
    return combined, source_audit


_QUALITY_METRIC_COLUMNS = {
    "bortle": "bortle_observed_cont",
    "alr": "alr_mean_all_sky_calibrated",
}


def calculate_quality_target_sensitivity(
    target: pd.DataFrame,
    reference: pd.DataFrame,
    *,
    quality_percentiles: list[float],
    metric_coefficients: dict[str, tuple[float, float]],
    mean_cost: float,
    participation_share: float,
    reentry_rate_lower_loss: float,
    reentry_rate_upper_loss: float,
    year: int,
    months: list[int],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calculate bounded improvements to system quality-percentile targets.

    Both sky metrics are bad-condition measures, so a quality percentile ``q``
    is implemented as badness quantile ``1 - q``. Only park-months with a
    baseline value above the target improve; all others have a zero change.
    This is a non-primary policy sensitivity and does not alter the manuscript's
    park-specific 0.1-SD degradation scenario.
    """
    required_target = {"park_unit", "park_name", "month", "visitors"} | set(
        _QUALITY_METRIC_COLUMNS.values()
    )
    required_reference = {"park_unit"} | set(_QUALITY_METRIC_COLUMNS.values())
    missing_target = sorted(required_target - set(target.columns))
    missing_reference = sorted(required_reference - set(reference.columns))
    if missing_target:
        raise DataContractError(
            "Quality-target welfare frame is missing columns: " + ", ".join(missing_target)
        )
    if missing_reference:
        raise DataContractError(
            "Quality-target reference frame is missing columns: " + ", ".join(missing_reference)
        )
    if not quality_percentiles:
        raise DataContractError("At least one quality target percentile is required")
    if not 0 < participation_share <= 1:
        raise DataContractError("Quality-target participation share must lie in (0, 1]")
    if reentry_rate_lower_loss <= 0 or reentry_rate_upper_loss <= 0:
        raise DataContractError("Quality-target reentry rates must be positive")

    percentiles = sorted(set(float(value) for value in quality_percentiles))
    invalid_percentiles = [value for value in percentiles if not 0 < value < 1]
    if invalid_percentiles:
        raise DataContractError(
            "Quality target percentiles must lie in (0, 1): "
            + ", ".join(str(value) for value in invalid_percentiles)
        )

    missing_coefficients = sorted(set(_QUALITY_METRIC_COLUMNS) - set(metric_coefficients))
    if missing_coefficients:
        raise DataContractError(
            "Quality-target coefficients are missing metrics: " + ", ".join(missing_coefficients)
        )

    target_frame = target.copy()
    target_frame["visitors"] = pd.to_numeric(target_frame["visitors"], errors="coerce")
    if target_frame["visitors"].isna().any() or target_frame["visitors"].lt(0).any():
        raise DataContractError("Quality-target visitor counts must be finite and nonnegative")

    detail_frames: list[pd.DataFrame] = []
    reference_scope = "all retained sites; 2021 park-month means"
    intervention_rule = (
        "set badness to target only when baseline exceeds target; otherwise no change"
    )
    warning = "noncausal sensitivity; large condition changes may extend beyond local model support"
    for metric, metric_column in _QUALITY_METRIC_COLUMNS.items():
        beta_attribute_raw, beta_log_cost_raw = metric_coefficients[metric]
        reference_values = pd.to_numeric(reference[metric_column], errors="coerce").dropna()
        if reference_values.empty:
            raise DataContractError(f"Quality-target reference has no values for {metric}")
        baseline = pd.to_numeric(target_frame[metric_column], errors="coerce")
        if baseline.isna().any():
            raise DataContractError(f"Quality-target baseline has missing values for {metric}")

        for quality_percentile in percentiles:
            badness_quantile = 1.0 - quality_percentile
            target_badness = float(reference_values.quantile(badness_quantile))
            delta_badness = (target_badness - baseline).clip(upper=0.0)
            benefit_per_person = pd.Series(
                [
                    equivalent_trip_cost_change(
                        mean_cost=mean_cost,
                        beta_attribute_raw=beta_attribute_raw,
                        beta_log_cost_raw=beta_log_cost_raw,
                        delta_attribute=float(delta),
                    )
                    for delta in delta_badness
                ],
                index=delta_badness.index,
            )
            detail = target_frame[["park_unit", "park_name", "month", "visitors"]].copy()
            percentile_integer = int(round(quality_percentile * 100))
            detail.insert(0, "scenario", f"improve_to_quality_p{percentile_integer}")
            detail.insert(1, "metric", metric)
            detail["year"] = year
            detail["quality_percentile"] = quality_percentile
            detail["corresponding_badness_quantile"] = badness_quantile
            detail["higher_metric_values_mean"] = "worse conditions"
            detail["baseline_badness_value"] = baseline.to_numpy()
            detail["target_badness_value"] = target_badness
            detail["delta_badness_units"] = delta_badness.to_numpy()
            detail["improvement_magnitude_units"] = -delta_badness.to_numpy()
            detail["eligible_for_improvement"] = delta_badness.lt(0).to_numpy()
            detail["benefit_per_affected_visitor_usd"] = benefit_per_person.to_numpy()
            detail["participation_share"] = participation_share
            detail["affected_visitors_lower"] = (
                detail["visitors"] / reentry_rate_lower_loss * participation_share
            )
            detail["affected_visitors_upper"] = (
                detail["visitors"] / reentry_rate_upper_loss * participation_share
            )
            detail["benefit_lower_usd"] = (
                detail["affected_visitors_lower"] * detail["benefit_per_affected_visitor_usd"]
            )
            detail["benefit_upper_usd"] = (
                detail["affected_visitors_upper"] * detail["benefit_per_affected_visitor_usd"]
            )
            detail["reference_scope"] = reference_scope
            detail["intervention_rule"] = intervention_rule
            detail["interpretation_warning"] = warning
            detail_frames.append(detail)

    details = pd.concat(detail_frames, ignore_index=True)
    total_target_visits = float(target_frame["visitors"].sum())
    total_rows: list[dict[str, int | float | str]] = []
    for (scenario, metric), group in details.groupby(
        ["scenario", "metric"], observed=True, sort=True
    ):
        eligible = group.loc[group["eligible_for_improvement"]]
        total_rows.append(
            {
                "scenario": scenario,
                "metric": metric,
                "year": year,
                "months": ",".join(str(month) for month in months),
                "quality_percentile": float(group["quality_percentile"].iloc[0]),
                "corresponding_badness_quantile": float(
                    group["corresponding_badness_quantile"].iloc[0]
                ),
                "target_badness_value": float(group["target_badness_value"].iloc[0]),
                "reference_scope": reference_scope,
                "reference_park_count": int(reference["park_unit"].nunique()),
                "reference_park_month_rows": len(reference),
                "target_park_month_rows": len(group),
                "eligible_park_count": int(eligible["park_unit"].nunique()),
                "eligible_park_month_rows": len(eligible),
                "eligible_target_month_visits": float(eligible["visitors"].sum()),
                "share_target_month_visits_eligible": float(
                    eligible["visitors"].sum() / total_target_visits
                ),
                "mean_improvement_eligible_units": float(
                    eligible["improvement_magnitude_units"].mean()
                ),
                "maximum_improvement_units": float(group["improvement_magnitude_units"].max()),
                "participation_share": participation_share,
                "reentry_rate_lower_benefit": reentry_rate_lower_loss,
                "reentry_rate_upper_benefit": reentry_rate_upper_loss,
                "total_benefit_lower_usd": float(group["benefit_lower_usd"].sum()),
                "total_benefit_upper_usd": float(group["benefit_upper_usd"].sum()),
                "intervention_rule": intervention_rule,
                "interpretation_warning": warning,
            }
        )
    totals = pd.DataFrame(total_rows)
    return details, totals


def calculate_welfare(
    config: AnalysisConfig, suite: ModelSuite
) -> tuple[pd.DataFrame, pd.DataFrame]:
    sites = read_csv(
        config.input_path("site_locations"), required_columns=["park_name", "park_unit"]
    )[["park_name", "park_unit"]].drop_duplicates()
    assert_unique(sites, ["park_unit"], "site registry")
    sites["park_unit"] = pd.to_numeric(sites["park_unit"], errors="raise").astype(int)
    sites["normalized_name"] = sites["park_name"].map(normalize_park_name)
    assert_unique(sites, ["normalized_name"], "normalized site registry")
    name_to_id = dict(zip(sites["normalized_name"], sites["park_unit"], strict=True))

    sky = read_csv(
        config.input_path("sky_panel"),
        required_columns=["park_unit", "date_utc", "bortle_observed_cont"],
        usecols=["park_unit", "date_utc", "bortle_observed_cont"],
    )
    sky["date"] = pd.to_datetime(sky["date_utc"], errors="coerce")
    sky["year"] = sky["date"].dt.year
    sky["month"] = sky["date"].dt.month
    sky_monthly = (
        sky.loc[sky["year"].eq(2021)]
        .groupby(["park_unit", "month"], observed=True, as_index=False)["bortle_observed_cont"]
        .mean()
    )

    alr = read_csv(
        config.input_path("alr_panel"),
        required_columns=["park_unit", "survey_date", "alr_mean_all_sky_calibrated"],
        usecols=["park_unit", "survey_date", "alr_mean_all_sky_calibrated"],
    )
    alr["date"] = pd.to_datetime(alr["survey_date"], errors="coerce")
    alr["year"] = alr["date"].dt.year
    alr["month"] = alr["date"].dt.month
    alr_monthly = (
        alr.loc[alr["year"].eq(2021)]
        .groupby(["park_unit", "month"], observed=True, as_index=False)[
            "alr_mean_all_sky_calibrated"
        ]
        .mean()
    )
    sky_metrics = sky_monthly.merge(
        alr_monthly, on=["park_unit", "month"], how="inner", validate="one_to_one"
    )

    visitation, source_mapping = _load_visitation(config, name_to_id)
    coverage = sites[["park_unit", "park_name"]].copy()
    coverage["has_visitation"] = coverage["park_unit"].isin(visitation["park_unit"])
    coverage["has_2021_sky_metrics"] = coverage["park_unit"].isin(sky_metrics["park_unit"])
    coverage["included"] = coverage["has_visitation"] & coverage["has_2021_sky_metrics"]
    coverage["exclusion_reason"] = np.select(
        [
            ~coverage["has_visitation"],
            ~coverage["has_2021_sky_metrics"],
        ],
        ["no mapped frozen visitation", "no 2021 frozen sky metrics"],
        default="included",
    )
    expected_sites = config.benchmarks.get("welfare_mapped_sites")
    mapped_sites = int(coverage["included"].sum())
    if expected_sites is not None and mapped_sites != expected_sites:
        raise DataContractError(
            f"welfare mapped sites: expected {expected_sites}, observed {mapped_sites}"
        )
    merged = visitation.merge(
        sky_metrics, on=["park_unit", "month"], how="inner", validate="one_to_one"
    )
    if merged.empty:
        raise DataContractError("No park-months remain after joining visitation and sky metrics")

    primary = suite.primary_sample
    context = monetary_context(primary)
    park_sigmas = (
        primary.groupby("park_unit", observed=True)[
            ["bortle_observed_cont", "alr_mean_all_sky_calibrated"]
        ]
        .std(ddof=1)
        .rename(
            columns={
                "bortle_observed_cont": "park_sigma_bortle",
                "alr_mean_all_sky_calibrated": "park_sigma_alr",
            }
        )
        .reset_index()
    )
    merged = merged.merge(park_sigmas, on="park_unit", how="left", validate="many_to_one")
    merged["bortle_sigma_source"] = np.where(
        merged["park_sigma_bortle"].isna(), "global fallback", "park specific"
    )
    merged["alr_sigma_source"] = np.where(
        merged["park_sigma_alr"].isna(), "global fallback", "park specific"
    )
    merged["park_sigma_bortle"] = merged["park_sigma_bortle"].fillna(context.sigma_bortle)
    merged["park_sigma_alr"] = merged["park_sigma_alr"].fillna(context.sigma_alr)

    settings = config.raw["welfare"]
    participation = float(settings["dark_sky_participation_share"])
    reentry_lower = float(settings["reentry_rate_lower_loss"])
    reentry_upper = float(settings["reentry_rate_upper_loss"])
    shock = float(settings["shock_standard_deviations"])
    merged["affected_visitors_lower"] = merged["visitors"] / reentry_lower * participation
    merged["affected_visitors_upper"] = merged["visitors"] / reentry_upper * participation

    beta_cost_bortle = raw_coefficient(
        suite["bortle_residual"], "log_t_cost_z", context.sigma_log_cost
    )
    beta_bortle = raw_coefficient(
        suite["bortle_residual"], "bortle_observed_cont_z", context.sigma_bortle
    )
    beta_cost_alr = raw_coefficient(suite["alr"], "log_t_cost_z", context.sigma_log_cost)
    beta_alr = raw_coefficient(suite["alr"], "alr_mean_all_sky_calibrated_z", context.sigma_alr)

    merged["delta_bortle"] = shock * merged["park_sigma_bortle"]
    merged["delta_alr"] = shock * merged["park_sigma_alr"]
    merged["loss_per_person_bortle"] = abs(
        context.mean_chosen_cost
        * np.expm1(-(beta_bortle / beta_cost_bortle) * merged["delta_bortle"])
    )
    merged["loss_per_person_alr"] = abs(
        context.mean_chosen_cost * np.expm1(-(beta_alr / beta_cost_alr) * merged["delta_alr"])
    )
    for metric in ["bortle", "alr"]:
        merged[f"{metric}_loss_lower"] = (
            merged["affected_visitors_lower"] * merged[f"loss_per_person_{metric}"]
        )
        merged[f"{metric}_loss_upper"] = (
            merged["affected_visitors_upper"] * merged[f"loss_per_person_{metric}"]
        )

    id_to_name = dict(zip(sites["park_unit"], sites["park_name"], strict=True))
    merged["park_name"] = merged["park_unit"].map(id_to_name)
    if merged["park_name"].isna().any():
        raise DataContractError("A welfare row lacks a mapped park name")

    target_months = [int(month) for month in settings["months"]]
    target = merged.loc[merged["month"].isin(target_months)]
    expected_rows = config.benchmarks.get("welfare_park_month_rows")
    if expected_rows is not None and len(merged) != expected_rows:
        raise DataContractError(
            f"welfare park-month rows: expected {expected_rows}, observed {len(merged)}"
        )
    expected_target_rows = config.benchmarks.get("welfare_target_month_rows")
    if expected_target_rows is not None and len(target) != expected_target_rows:
        raise DataContractError(
            f"welfare target-month rows: expected {expected_target_rows}, observed {len(target)}"
        )
    context_columns = {f"context_{key}": value for key, value in asdict(context).items()}
    totals = pd.DataFrame(
        [
            {
                "metric": metric,
                "year": int(settings["year"]),
                "months": ",".join(str(month) for month in target_months),
                "shock_standard_deviations": shock,
                "participation_share": participation,
                "reentry_rate_lower_loss": reentry_lower,
                "reentry_rate_upper_loss": reentry_upper,
                "total_loss_lower_usd": float(target[f"{metric}_loss_lower"].sum()),
                "total_loss_upper_usd": float(target[f"{metric}_loss_upper"].sum()),
                "park_month_rows": len(target),
                **context_columns,
            }
            for metric in ["bortle", "alr"]
        ]
    )
    participation_rows: list[dict[str, int | float | str]] = []
    sensitivity_shares = [
        float(value)
        for value in settings.get("dark_sky_participation_sensitivity", [participation])
    ]
    for share in sensitivity_shares:
        if not 0 < share <= 1:
            raise DataContractError(
                f"Dark-sky participation sensitivity must lie in (0, 1], observed {share}"
            )
        for metric in ["bortle", "alr"]:
            participation_rows.append(
                {
                    "metric": metric,
                    "year": int(settings["year"]),
                    "months": ",".join(str(month) for month in target_months),
                    "shock_standard_deviations": shock,
                    "participation_share": share,
                    "reentry_rate_lower_loss": reentry_lower,
                    "reentry_rate_upper_loss": reentry_upper,
                    "total_loss_lower_usd": float(
                        (
                            target["visitors"]
                            / reentry_lower
                            * share
                            * target[f"loss_per_person_{metric}"]
                        ).sum()
                    ),
                    "total_loss_upper_usd": float(
                        (
                            target["visitors"]
                            / reentry_upper
                            * share
                            * target[f"loss_per_person_{metric}"]
                        ).sum()
                    ),
                    "park_month_rows": len(target),
                }
            )
    participation_sensitivity = pd.DataFrame(participation_rows)
    surveyed_park_units = {int(value) for value in settings.get("surveyed_park_units", [])}
    if not surveyed_park_units:
        raise DataContractError("Welfare scope sensitivity requires surveyed_park_units")
    total_target_visits = float(target["visitors"].sum())
    scope_rows: list[dict[str, int | float | str]] = []
    for scope, scoped in [
        ("all mapped welfare sites", target),
        (
            "nine intercept-survey sites only",
            target.loc[target["park_unit"].isin(surveyed_park_units)],
        ),
    ]:
        for metric in ["bortle", "alr"]:
            scope_rows.append(
                {
                    "scope": scope,
                    "metric": metric,
                    "park_count": int(scoped["park_unit"].nunique()),
                    "park_month_rows": len(scoped),
                    "target_month_visits": float(scoped["visitors"].sum()),
                    "share_of_all_target_month_visits": float(
                        scoped["visitors"].sum() / total_target_visits
                    ),
                    "participation_share": participation,
                    "total_loss_lower_usd": float(
                        (
                            scoped["visitors"]
                            / reentry_lower
                            * participation
                            * scoped[f"loss_per_person_{metric}"]
                        ).sum()
                    ),
                    "total_loss_upper_usd": float(
                        (
                            scoped["visitors"]
                            / reentry_upper
                            * participation
                            * scoped[f"loss_per_person_{metric}"]
                        ).sum()
                    ),
                }
            )
    scope_sensitivity = pd.DataFrame(scope_rows)

    quality_reference = sky_metrics.loc[
        ~sky_metrics["park_unit"].isin(config.excluded_park_units)
    ].copy()
    quality_details, quality_totals = calculate_quality_target_sensitivity(
        target,
        quality_reference,
        quality_percentiles=[
            float(value) for value in settings.get("quality_target_percentiles", [0.75, 0.90])
        ],
        metric_coefficients={
            "bortle": (beta_bortle, beta_cost_bortle),
            "alr": (beta_alr, beta_cost_alr),
        },
        mean_cost=context.mean_chosen_cost,
        participation_share=participation,
        reentry_rate_lower_loss=reentry_lower,
        reentry_rate_upper_loss=reentry_upper,
        year=int(settings["year"]),
        months=target_months,
    )

    result_dir = config.output_path("results_dir")
    write_csv(source_mapping, result_dir / "welfare_source_mapping.csv")
    write_csv(coverage, result_dir / "welfare_site_coverage.csv")
    write_csv(merged, result_dir / "welfare_loss_2021_monthly_sd_shock.csv")
    write_csv(totals, result_dir / "welfare_loss_2021_target_month_totals.csv")
    write_csv(
        participation_sensitivity,
        result_dir / "welfare_participation_sensitivity.csv",
    )
    write_csv(scope_sensitivity, result_dir / "welfare_scope_sensitivity.csv")
    write_csv(
        quality_details,
        result_dir / "welfare_quality_target_improvement_2021_monthly.csv",
    )
    write_csv(
        quality_totals,
        result_dir / "welfare_quality_target_improvement_2021_target_month_totals.csv",
    )
    return merged, totals
