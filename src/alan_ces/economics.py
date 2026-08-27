"""Transparent monetary translations of standardized choice-model coefficients."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from alan_ces.config import AnalysisConfig
from alan_ces.io import DataContractError, write_csv
from alan_ces.models import ModelFit, ModelSuite


@dataclass(frozen=True)
class MonetaryContext:
    mean_chosen_cost: float
    sigma_log_cost: float
    sigma_tmin: float
    sigma_precipitation: float
    sigma_wind: float
    sigma_bortle: float
    sigma_alr: float
    mean_precipitation: float


def monetary_context(frame: pd.DataFrame) -> MonetaryContext:
    chosen_cost = frame.loc[frame["trip"].eq(1), "t_cost"]
    if chosen_cost.empty:
        raise DataContractError("Monetary calculations require chosen alternatives")
    return MonetaryContext(
        mean_chosen_cost=float(chosen_cost.mean()),
        sigma_log_cost=float(frame["log_t_cost"].std(ddof=1)),
        sigma_tmin=float(frame["tmin"].std(ddof=1)),
        sigma_precipitation=float(frame["prcp"].std(ddof=1)),
        sigma_wind=float(frame["wspd"].std(ddof=1)),
        sigma_bortle=float(frame["bortle_observed_cont"].std(ddof=1)),
        sigma_alr=float(frame["alr_mean_all_sky_calibrated"].std(ddof=1)),
        mean_precipitation=float(frame["prcp"].mean()),
    )


def raw_coefficient(fit: ModelFit, term: str, sigma: float) -> float:
    if term not in fit.result.params:
        raise DataContractError(f"{fit.name} does not contain {term}")
    if not np.isfinite(sigma) or sigma <= 0:
        raise DataContractError(f"Invalid standard deviation for {term}: {sigma}")
    return float(fit.result.params[term]) / sigma


def equivalent_trip_cost_change(
    *,
    mean_cost: float,
    beta_attribute_raw: float,
    beta_log_cost_raw: float,
    delta_attribute: float,
) -> float:
    """Return the trip-cost change that offsets a specified attribute change.

    The expression holds the within-alternative deterministic utility index
    constant at ``mean_cost``. It is an equivalent change in the travel-cost
    attribute, not marginal WTP or a systemwide log-sum welfare measure.
    """
    if beta_log_cost_raw == 0:
        raise DataContractError("The travel-cost coefficient is zero")
    exponent = -(beta_attribute_raw / beta_log_cost_raw) * delta_attribute
    return float(mean_cost * np.expm1(exponent))


def _wtp_rows(fit: ModelFit, context: MonetaryContext, sky: str) -> list[dict[str, object]]:
    beta_cost = raw_coefficient(fit, "log_t_cost_z", context.sigma_log_cost)
    common = [
        ("minimum temperature +1 C", "tmin_z", context.sigma_tmin, 1.0),
        (
            "precipitation reduced to zero",
            "prcp_z",
            context.sigma_precipitation,
            -context.mean_precipitation,
        ),
        ("wind speed -5 km/h", "wspd_z", context.sigma_wind, -5.0),
    ]
    if sky == "bortle":
        common.append(
            (
                "Bortle index -1 class",
                "bortle_observed_cont_z",
                context.sigma_bortle,
                -1.0,
            )
        )
    elif sky == "alr":
        common.append(
            (
                "calibrated mean all-sky ALR -0.1",
                "alr_mean_all_sky_calibrated_z",
                context.sigma_alr,
                -0.1,
            )
        )
    else:  # pragma: no cover - internal API guard
        raise ValueError(sky)

    rows: list[dict[str, object]] = []
    for scenario, term, sigma, delta in common:
        beta_attribute = raw_coefficient(fit, term, sigma)
        rows.append(
            {
                "model": fit.name,
                "population": fit.population,
                "scenario": scenario,
                "delta_original_units": delta,
                "specified_change_wtp_usd_per_chosen_trip": equivalent_trip_cost_change(
                    mean_cost=context.mean_chosen_cost,
                    beta_attribute_raw=beta_attribute,
                    beta_log_cost_raw=beta_cost,
                    delta_attribute=delta,
                ),
                "mean_chosen_cost_usd": context.mean_chosen_cost,
                "method": (
                    "equivalent trip-cost change at mean chosen-trip cost for the "
                    "specified attribute change"
                ),
                "interpretation": (
                    "implied WTP for the specified improvement; not marginal WTP or "
                    "systemwide log-sum welfare"
                ),
            }
        )
    return rows


def legacy_consumer_surplus_diagnostic(
    fit: ModelFit, context: MonetaryContext
) -> dict[str, object]:
    """Reproduce the notebook's cost-coefficient diagnostic.

    This quantity is not the conditional-logit log-sum welfare measure described
    in the manuscript. It is retained, clearly labeled, only to audit Table S4.
    """
    beta_standardized = float(fit.result.params["log_t_cost_z"])
    standard_error_standardized = float(fit.result.bse["log_t_cost_z"])
    beta_raw = beta_standardized / context.sigma_log_cost
    standard_error_raw = standard_error_standardized / context.sigma_log_cost
    value = context.mean_chosen_cost / -beta_raw
    standard_error = abs(context.mean_chosen_cost * standard_error_raw / beta_raw**2)
    return {
        "model": fit.name,
        "population": fit.population,
        "mean_chosen_cost_usd": context.mean_chosen_cost,
        "sigma_log_cost": context.sigma_log_cost,
        "standardized_cost_coefficient": beta_standardized,
        "legacy_cs_diagnostic_usd": value,
        "legacy_cs_standard_error_usd": standard_error,
        "method": "mean chosen cost divided by negative raw log-cost coefficient; not log-sum CS",
    }


def export_monetary_results(config: AnalysisConfig, suite: ModelSuite) -> tuple[pd.DataFrame, pd.DataFrame]:
    primary_context = monetary_context(suite.primary_sample)
    non_dark_context = monetary_context(suite.non_dark_sample)

    wtp = pd.DataFrame(
        _wtp_rows(suite["alr"], primary_context, "alr")
        + _wtp_rows(suite["bortle_residual"], primary_context, "bortle")
    )
    diagnostics = pd.DataFrame(
        [
            legacy_consumer_surplus_diagnostic(suite["alr"], primary_context),
            legacy_consumer_surplus_diagnostic(suite["bortle_residual"], primary_context),
            legacy_consumer_surplus_diagnostic(suite["alr_non_dark"], non_dark_context),
            legacy_consumer_surplus_diagnostic(
                suite["bortle_residual_non_dark"], non_dark_context
            ),
        ]
    )
    result_dir = config.output_path("results_dir")
    write_csv(wtp, result_dir / "specified_change_wtp.csv")
    write_csv(diagnostics, result_dir / "legacy_consumer_surplus_diagnostic.csv")
    return wtp, diagnostics
