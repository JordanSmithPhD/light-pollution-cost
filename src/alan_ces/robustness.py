"""Exports for robustness and sensitivity analyses."""

from __future__ import annotations

import numpy as np
import pandas as pd

from alan_ces.bortle import BORTLE_WEIGHT_SCENARIOS, add_bortle_weight_scenarios
from alan_ces.config import AnalysisConfig
from alan_ces.economics import equivalent_trip_cost_change, monetary_context, raw_coefficient
from alan_ces.io import DataContractError, read_csv, write_csv
from alan_ces.models import ModelFit, ModelSuite, RobustnessSuite


def _specified_change_wtp(
    fit: ModelFit, *, term: str, sigma_attribute: float, delta_attribute: float
) -> float:
    context = monetary_context(fit.frame)
    beta_cost = raw_coefficient(fit, "log_t_cost_z", context.sigma_log_cost)
    beta_attribute = raw_coefficient(fit, term, sigma_attribute)
    return equivalent_trip_cost_change(
        mean_cost=context.mean_chosen_cost,
        beta_attribute_raw=beta_attribute,
        beta_log_cost_raw=beta_cost,
        delta_attribute=delta_attribute,
    )


def _export_sample_robustness(
    config: AnalysisConfig, primary: ModelSuite, robustness: RobustnessSuite
) -> pd.DataFrame:
    specifications = [
        (
            primary["bortle_residual"],
            "full primary sample",
            "bortle_observed_cont_z",
            "bortle_observed_cont",
            -1.0,
        ),
        (
            robustness["bortle_residual_single_destination"],
            "single-destination trips only",
            "bortle_observed_cont_z",
            "bortle_observed_cont",
            -1.0,
        ),
        (
            primary["alr"],
            "full primary sample",
            "alr_mean_all_sky_calibrated_z",
            "alr_mean_all_sky_calibrated",
            -0.1,
        ),
        (
            robustness["alr_single_destination"],
            "single-destination trips only",
            "alr_mean_all_sky_calibrated_z",
            "alr_mean_all_sky_calibrated",
            -0.1,
        ),
    ]
    rows: list[dict[str, int | float | str]] = []
    for fit, sample, term, raw_column, delta in specifications:
        sigma = float(fit.frame[raw_column].std(ddof=1))
        rows.append(
            {
                "model": fit.name,
                "sample": sample,
                "n_choice_sets": fit.n_groups,
                "night_sky_term": term,
                "coefficient_standardized": float(fit.result.params[term]),
                "standard_error_clustered": float(fit.result.bse[term]),
                "p_value": float(fit.result.pvalues[term]),
                "attribute_change": delta,
                "specified_change_wtp_usd_per_chosen_trip": _specified_change_wtp(
                    fit,
                    term=term,
                    sigma_attribute=sigma,
                    delta_attribute=delta,
                ),
            }
        )
    result = pd.DataFrame(rows)
    write_csv(result, config.output_path("results_dir") / "multi_destination_robustness.csv")
    return result


def _export_categorical_values(
    config: AnalysisConfig, robustness: RobustnessSuite
) -> pd.DataFrame:
    fit = robustness["bortle_categorical_requested_bins"]
    context = monetary_context(fit.frame)
    beta_cost = raw_coefficient(fit, "log_t_cost_z", context.sigma_log_cost)
    rows: list[dict[str, int | float | str]] = []
    for term, destination in [
        ("bortle_cat_3_4", "3--4"),
        ("bortle_cat_5_6", "5--6"),
        ("bortle_cat_7_9", "7--9"),
    ]:
        coefficient = float(fit.result.params[term])
        signed_value = equivalent_trip_cost_change(
            mean_cost=context.mean_chosen_cost,
            beta_attribute_raw=coefficient,
            beta_log_cost_raw=beta_cost,
            delta_attribute=1.0,
        )
        rows.append(
            {
                "model": fit.name,
                "reference_category": "1--2",
                "destination_category": destination,
                "coefficient": coefficient,
                "standard_error_clustered": float(fit.result.bse[term]),
                "p_value": float(fit.result.pvalues[term]),
                "signed_specified_change_wtp_usd_per_chosen_trip": signed_value,
                "absolute_loss_usd_per_trip": abs(signed_value),
                "n_choice_sets": fit.n_groups,
            }
        )
    result = pd.DataFrame(rows)
    write_csv(result, config.output_path("results_dir") / "categorical_bortle_values.csv")
    return result


def _weight_sensitivity_welfare(
    config: AnalysisConfig,
    robustness: RobustnessSuite,
    monthly_welfare: pd.DataFrame,
) -> pd.DataFrame:
    sky = read_csv(
        config.input_path("sky_panel"),
        required_columns=[
            "park_unit",
            "date_utc",
            "skyglow_bad",
            "moon_bad",
            "aerosol_bad",
            "humidity_bad",
            "cloud_bad",
            "bm_cloud_conf",
        ],
    )
    sky = add_bortle_weight_scenarios(sky)
    sky["date"] = pd.to_datetime(sky["date_utc"], errors="coerce")
    sky = sky.loc[sky["date"].dt.year.eq(int(config.raw["welfare"]["year"]))].copy()
    sky["month"] = sky["date"].dt.month

    settings = config.raw["welfare"]
    participation = float(settings["dark_sky_participation_share"])
    reentry_lower = float(settings["reentry_rate_lower_loss"])
    reentry_upper = float(settings["reentry_rate_upper_loss"])
    shock = float(settings["shock_standard_deviations"])
    months = [int(value) for value in settings["months"]]
    base_visitation = monthly_welfare[["park_unit", "month", "visitors"]].copy()
    rows: list[dict[str, int | float | str]] = []

    for scenario in BORTLE_WEIGHT_SCENARIOS:
        fit_name = f"bortle_weight_{scenario.column.removeprefix('bortle_')}"
        fit = robustness[fit_name]
        context = monetary_context(fit.frame)
        sigma_index = float(fit.frame["bortle_sensitivity"].std(ddof=1))
        beta_cost = raw_coefficient(fit, "log_t_cost_z", context.sigma_log_cost)
        beta_index = raw_coefficient(fit, "bortle_sensitivity_z", sigma_index)

        monthly_index = (
            sky.groupby(["park_unit", "month"], observed=True, as_index=False)[
                scenario.column
            ]
            .mean()
            .rename(columns={scenario.column: "monthly_index"})
        )
        park_sigmas = (
            fit.frame.groupby("park_unit", observed=True)["bortle_sensitivity"]
            .std(ddof=1)
            .rename("park_sigma")
            .reset_index()
        )
        scenario_frame = base_visitation.merge(
            monthly_index, on=["park_unit", "month"], how="inner", validate="one_to_one"
        ).merge(park_sigmas, on="park_unit", how="left", validate="many_to_one")
        scenario_frame["park_sigma"] = scenario_frame["park_sigma"].fillna(sigma_index)
        scenario_frame["loss_per_person"] = abs(
            context.mean_chosen_cost
            * np.expm1(
                -(beta_index / beta_cost) * shock * scenario_frame["park_sigma"]
            )
        )
        target = scenario_frame.loc[scenario_frame["month"].isin(months)]
        if len(target) != len(
            base_visitation.loc[base_visitation["month"].isin(months)]
        ):
            raise DataContractError(
                f"Weight scenario {scenario.column} changed welfare park-month coverage"
            )
        lower = float(
            (
                target["visitors"]
                / reentry_lower
                * participation
                * target["loss_per_person"]
            ).sum()
        )
        upper = float(
            (
                target["visitors"]
                / reentry_upper
                * participation
                * target["loss_per_person"]
            ).sum()
        )
        rows.append(
            {
                "model": fit.name,
                "skyglow_weight": scenario.skyglow_weight,
                "moon_weight": scenario.moon_weight,
                "aerosol_weight": scenario.aerosol_weight,
                "humidity_weight": scenario.humidity_weight,
                "n_choice_sets": fit.n_groups,
                "index_coefficient_standardized": float(
                    fit.result.params["bortle_sensitivity_z"]
                ),
                "index_standard_error_clustered": float(
                    fit.result.bse["bortle_sensitivity_z"]
                ),
                "index_p_value": float(fit.result.pvalues["bortle_sensitivity_z"]),
                "one_class_improvement_wtp_usd_per_chosen_trip": _specified_change_wtp(
                    fit,
                    term="bortle_sensitivity_z",
                    sigma_attribute=sigma_index,
                    delta_attribute=-1.0,
                ),
                "welfare_loss_lower_usd": lower,
                "welfare_loss_upper_usd": upper,
                "participation_share": participation,
                "shock_standard_deviations": shock,
            }
        )
    return pd.DataFrame(rows)


def _export_bortle_construction_diagnostics(
    config: AnalysisConfig, primary: ModelSuite
) -> pd.DataFrame:
    sky = read_csv(
        config.input_path("sky_panel"),
        required_columns=[
            "skyglow_bad",
            "moon_bad",
            "aerosol_bad",
            "humidity_bad",
            "bm_cloud_conf",
        ],
    )
    pre_cap = pd.to_numeric(sky["skyglow_bad"], errors="coerce") * (
        1.0
        + 0.5 * pd.to_numeric(sky["aerosol_bad"], errors="coerce")
        + 0.5 * pd.to_numeric(sky["humidity_bad"], errors="coerce")
    )
    cloud_confidence = pd.to_numeric(sky["bm_cloud_conf"], errors="coerce")
    primary_frame = primary["bortle_residual"].frame
    primary_class_nine = primary_frame["bortle_observed_cont"].round().eq(9)
    primary_cloudy = pd.to_numeric(
        primary_frame["cloud_confidence"], errors="coerce"
    ).isin([2, 3])

    def row(metric: str, count: int, denominator: int, detail: str) -> dict[str, object]:
        return {
            "metric": metric,
            "count": count,
            "denominator": denominator,
            "percent": 100.0 * count / denominator,
            "detail": detail,
        }

    rows = [
        row(
            "effective skyglow cap binds",
            int(pre_cap.gt(1.0).sum()),
            int(pre_cap.notna().sum()),
            "baseline 0.5 aerosol and 0.5 humidity amplification before clipping",
        ),
        row(
            "cloud-confidence override to index 9",
            int(cloud_confidence.isin([2, 3]).sum()),
            len(sky),
            "Black Marble cloud-confidence classes 2 or 3",
        ),
        row(
            "primary model rows rounded to class 9",
            int(primary_class_nine.sum()),
            len(primary_frame),
            "rounded canonical continuous index",
        ),
        row(
            "primary model class-9 rows also cloudy",
            int((primary_class_nine & primary_cloudy).sum()),
            int(primary_class_nine.sum()),
            "cloud-confidence class 2 or 3",
        ),
        row(
            "chosen primary model rows rounded to class 9",
            int((primary_class_nine & primary_frame["trip"].eq(1)).sum()),
            int(primary_frame["trip"].sum()),
            "chosen alternatives only",
        ),
    ]
    result = pd.DataFrame(rows)
    write_csv(
        result, config.output_path("results_dir") / "bortle_construction_diagnostics.csv"
    )
    return result


def _export_cloud_rule_sensitivity(
    config: AnalysisConfig, primary: ModelSuite, robustness: RobustnessSuite
) -> pd.DataFrame:
    specifications = [
        (
            primary["bortle_residual"],
            "classes 2 and 3 forced to index 9",
            "bortle_observed_cont_z",
            "bortle_observed_cont",
        ),
        (
            robustness["bortle_graded_cloud"],
            "graded 0.25 cloud penalty only; no forced 9",
            "bortle_sensitivity_z",
            "bortle_sensitivity",
        ),
    ]
    rows: list[dict[str, int | float | str]] = []
    for fit, rule, term, raw_column in specifications:
        sigma = float(fit.frame[raw_column].std(ddof=1))
        rows.append(
            {
                "model": fit.name,
                "cloud_rule": rule,
                "n_choice_sets": fit.n_groups,
                "log_likelihood": fit.log_likelihood,
                "index_coefficient_standardized": float(fit.result.params[term]),
                "index_standard_error_clustered": float(fit.result.bse[term]),
                "index_p_value": float(fit.result.pvalues[term]),
                "one_index_unit_improvement_wtp_usd_per_chosen_trip": _specified_change_wtp(
                    fit,
                    term=term,
                    sigma_attribute=sigma,
                    delta_attribute=-1.0,
                ),
            }
        )
    result = pd.DataFrame(rows)
    write_csv(result, config.output_path("results_dir") / "cloud_rule_sensitivity.csv")
    return result


def export_robustness_results(
    config: AnalysisConfig,
    primary: ModelSuite,
    robustness: RobustnessSuite,
    monthly_welfare: pd.DataFrame,
) -> dict[str, int]:
    """Write compact, manuscript-facing robustness summaries."""
    sample = _export_sample_robustness(config, primary, robustness)
    categorical = _export_categorical_values(config, robustness)
    weights = _weight_sensitivity_welfare(config, robustness, monthly_welfare)
    construction = _export_bortle_construction_diagnostics(config, primary)
    cloud_rule = _export_cloud_rule_sensitivity(config, primary, robustness)
    write_csv(weights, config.output_path("results_dir") / "bortle_weight_sensitivity.csv")
    sample_flow = pd.DataFrame(
        [
            {
                "stage": "all survey contacts before consent eligibility screen",
                "respondents_or_choice_sets": int(
                    config.benchmarks["source_panel_respondents"]
                ),
                "rows": int(config.benchmarks["source_panel_rows"]),
            },
            {
                "stage": "affirmative-consent respondent-by-alternative panel",
                "respondents_or_choice_sets": int(config.benchmarks["panel_respondents"]),
                "rows": int(config.benchmarks["panel_rows"]),
            },
            {
                "stage": "dark-sky-dependent activity flag before model filtering",
                "respondents_or_choice_sets": int(
                    config.benchmarks["dark_sky_respondents"]
                ),
                "rows": "not applicable",
            },
            {
                "stage": "primary common complete-case choice sample",
                "respondents_or_choice_sets": primary["bortle_residual"].n_groups,
                "rows": primary["bortle_residual"].n_observations,
            },
            {
                "stage": "primary sample excluding any additional destination",
                "respondents_or_choice_sets": robustness[
                    "bortle_residual_single_destination"
                ].n_groups,
                "rows": robustness["bortle_residual_single_destination"].n_observations,
            },
            {
                "stage": "non-dark-sky-dependent common complete-case sample",
                "respondents_or_choice_sets": primary["bortle_residual_non_dark"].n_groups,
                "rows": primary["bortle_residual_non_dark"].n_observations,
            },
        ]
    )
    write_csv(sample_flow, config.output_path("results_dir") / "sample_flow.csv")
    return {
        "weight_scenarios": len(weights),
        "sample_robustness_rows": len(sample),
        "categorical_transitions": len(categorical),
        "sample_flow_stages": len(sample_flow),
        "construction_diagnostics": len(construction),
        "cloud_rule_scenarios": len(cloud_rule),
    }
