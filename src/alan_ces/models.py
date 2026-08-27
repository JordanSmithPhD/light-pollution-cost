"""Conditional-logit model specifications used by the manuscript."""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import norm
from statsmodels.base.model import LikelihoodModel
from statsmodels.discrete.conditional_models import ConditionalLogit

from alan_ces.bortle import (
    BORTLE_ROBUSTNESS_COLUMNS,
    BORTLE_WEIGHT_SCENARIOS,
    GRADED_CLOUD_COLUMN,
)
from alan_ces.config import AnalysisConfig
from alan_ces.io import DataContractError, read_csv, write_csv, write_json


class ModelConvergenceError(RuntimeError):
    """Raised rather than silently using a non-converged publication model."""


@dataclass
class ConditionalFitResult:
    """Named estimates with retained optimization and clustered covariance details."""

    params: pd.Series
    bse: pd.Series
    pvalues: pd.Series
    covariance: pd.DataFrame
    llf: float
    mle_retvals: dict[str, Any]
    mle_settings: dict[str, Any]
    cov_type: str

    def conf_int(self, alpha: float = 0.05) -> pd.DataFrame:
        critical_value = float(norm.ppf(1 - alpha / 2))
        return pd.DataFrame(
            {
                0: self.params - critical_value * self.bse,
                1: self.params + critical_value * self.bse,
            }
        )


PANEL_COLUMNS = [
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

ALIASES = {
    "travel_cost_usd": "t_cost",
    "minimum_temperature_c": "tmin",
    "precipitation_mm": "prcp",
    "wind_speed_kph": "wspd",
    "bortle_index": "bortle_observed_cont",
    "alr_mean_all_sky": "alr_mean_all_sky_calibrated",
    "skyglow_component": "skyglow_bad",
    "moon_component": "moon_bad",
    "humidity_component": "humidity_bad",
}


@dataclass
class ModelFit:
    name: str
    population: str
    result: Any
    frame: pd.DataFrame
    features: list[str]
    n_observations: int
    n_groups: int
    log_likelihood: float
    aic: float
    bic: float
    optimizer: str
    converged: bool
    warnings: list[str]
    alternative_constant_park_units: list[int]
    pooled_reference_park_units: list[int]
    max_abs_gradient: float
    information_diagnostics: dict[str, bool | float]


@dataclass
class ModelSuite:
    fits: dict[str, ModelFit]
    primary_sample: pd.DataFrame
    non_dark_sample: pd.DataFrame

    def __getitem__(self, name: str) -> ModelFit:
        return self.fits[name]


@dataclass
class RobustnessSuite:
    """Alternative specifications kept separate from primary models."""

    fits: dict[str, ModelFit]
    category_support: pd.DataFrame
    weight_sample: pd.DataFrame
    single_destination_sample: pd.DataFrame

    def __getitem__(self, name: str) -> ModelFit:
        return self.fits[name]


def _as_bool(series: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False)
    return series.astype(str).str.lower().isin({"true", "1", "yes"})


def _valid_sample(
    panel: pd.DataFrame,
    *,
    dark_sky_dependent: bool,
    required: list[str],
    excluded_park_units: tuple[int, ...],
) -> pd.DataFrame:
    frame = panel.loc[_as_bool(panel["dark_sky_dependent"]) == dark_sky_dependent].copy()
    numeric = sorted(set(required + ["chosen", "park_unit", "choice_set_id"]))
    for column in numeric:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=numeric)
    frame = frame.loc[frame["travel_cost_usd"] > 0]
    frame = frame.loc[~frame["park_unit"].astype(int).isin(excluded_park_units)]

    grouped = frame.groupby("choice_set_id", observed=True)["chosen"]
    good = grouped.sum().eq(1) & grouped.nunique().eq(2)
    frame = frame.loc[frame["choice_set_id"].isin(good[good].index)].copy()
    if frame.empty:
        raise DataContractError("No valid choice sets remain after complete-case filtering")
    if not frame.groupby("choice_set_id", observed=True)["chosen"].sum().eq(1).all():
        raise DataContractError("A model sample contains an invalid choice set")
    return frame


def _add_aliases(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    for source, target in ALIASES.items():
        frame[target] = frame[source]
    frame["trip"] = frame["chosen"].astype(int)
    frame["respondent_id"] = frame["choice_set_id"].astype(str)
    frame["log_t_cost"] = np.log(frame["t_cost"] + 1e-6)
    return frame


def _zscore(series: pd.Series) -> pd.Series:
    standard_deviation = series.std(ddof=1)
    if not np.isfinite(standard_deviation) or standard_deviation == 0:
        raise DataContractError(f"Cannot standardize constant/nonfinite column {series.name}")
    return (series - series.mean()) / standard_deviation


def _standardize(frame: pd.DataFrame, variables: list[str]) -> pd.DataFrame:
    frame = frame.copy()
    for variable in variables:
        frame[f"{variable}_z"] = _zscore(frame[variable])
    return frame


def _add_component_residuals(
    frame: pd.DataFrame, *, index_column: str = "bortle_observed_cont"
) -> pd.DataFrame:
    frame = frame.copy()
    design = sm.add_constant(frame[index_column])
    for component in ["skyglow_bad", "moon_bad", "humidity_bad"]:
        fit = sm.OLS(frame[component], design).fit()
        frame[f"{component}_resid"] = fit.resid
    return frame


def _converged(result: Any) -> bool:
    return bool(getattr(result, "mle_retvals", {}).get("converged", False))


def _cluster_covariance(
    model: ConditionalLogit, params: np.ndarray, *, n_observations: int
) -> tuple[np.ndarray, dict[str, bool | float]]:
    """One-way sandwich covariance using conditional-likelihood group scores."""
    hessian = np.asarray(model.hessian(params), dtype=float)
    information = -(hessian + hessian.T) / 2
    eigenvalues = np.linalg.eigvalsh(information)
    if not np.isfinite(eigenvalues).all() or eigenvalues.min() <= 0:
        raise ModelConvergenceError(
            "The observed information matrix is not positive definite at the optimum"
        )
    bread = np.linalg.inv(information)
    group_scores = np.vstack(
        [model.score_grp(index, params) for index in range(model._n_groups)]
    )
    meat = group_scores.T @ group_scores
    n_clusters = group_scores.shape[0]
    n_parameters = len(params)
    if n_clusters <= 1 or n_observations <= n_parameters:
        raise DataContractError("Insufficient groups/observations for clustered covariance")
    correction = (n_clusters / (n_clusters - 1)) * (
        (n_observations - 1) / (n_observations - n_parameters)
    )
    covariance = correction * (bread @ meat @ bread)
    diagnostics: dict[str, bool | float] = {
        "positive_definite": True,
        "minimum_eigenvalue": float(eigenvalues.min()),
        "maximum_eigenvalue": float(eigenvalues.max()),
        "condition_number": float(eigenvalues.max() / eigenvalues.min()),
    }
    return (covariance + covariance.T) / 2, diagnostics


def _fit_model(
    frame: pd.DataFrame,
    *,
    name: str,
    population: str,
    features: list[str],
    optimizer: str,
    max_iterations: int,
    gradient_tolerance: float,
) -> ModelFit:
    all_park_units = sorted(frame["park_unit"].astype(int).unique().tolist())
    chosen_park_units = sorted(
        frame.loc[frame["trip"].eq(1), "park_unit"].astype(int).unique().tolist()
    )
    if len(chosen_park_units) < 2:
        raise DataContractError(f"{name} has fewer than two chosen park alternatives")
    # An ASC for an alternative that is never chosen has no finite MLE. The
    # intercept parks therefore receive separate ASCs, while all never-chosen
    # parks share the reference ASC. This identifying constraint is versioned
    # and reported rather than hidden behind optimizer warnings.
    park_indicators = pd.get_dummies(
        frame["park_unit"].astype(int), prefix="park", drop_first=False, dtype=float
    )
    alternative_constant_park_units = chosen_park_units[1:]
    park_effects = park_indicators[
        [f"park_{park}" for park in alternative_constant_park_units]
    ]
    pooled_reference_park_units = sorted(
        set(all_park_units) - set(alternative_constant_park_units)
    )
    design = pd.concat([frame[features], park_effects], axis=1).astype(float)
    outcome = frame["trip"].astype(int)
    groups = frame["respondent_id"]
    if design.isna().any().any():
        raise DataContractError(f"{name} design matrix contains missing values")

    model = ConditionalLogit(outcome, design, groups=groups)
    attempted = list(dict.fromkeys([optimizer, "lbfgs", "bfgs"]))
    last_result: Any | None = None
    warning_messages: list[str] = []
    used_optimizer = attempted[0]
    start_params: np.ndarray | None = None

    for method in attempted:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            optimizer_kwargs: dict[str, Any]
            if method.lower() == "lbfgs":
                optimizer_kwargs = {"pgtol": gradient_tolerance, "factr": 1e7}
            else:
                optimizer_kwargs = {"gtol": gradient_tolerance}
            result = LikelihoodModel.fit(
                model,
                start_params=start_params,
                method=method,
                maxiter=max_iterations,
                full_output=True,
                disp=False,
                skip_hessian=True,
                warn_convergence=False,
                **optimizer_kwargs,
            )
        last_result = result
        start_params = np.asarray(result.params, dtype=float)
        used_optimizer = method
        warning_messages.extend(str(item.message) for item in caught)
        if _converged(result):
            break

    if last_result is None or not _converged(last_result):
        diagnostics = getattr(last_result, "mle_retvals", {}) if last_result is not None else {}
        raise ModelConvergenceError(
            f"{name} did not converge with {attempted}; diagnostics={diagnostics}"
        )

    raw_result = last_result
    parameter_values = np.asarray(raw_result.params, dtype=float)
    max_abs_gradient = float(np.max(np.abs(model.score(parameter_values))))
    permitted_gradient = gradient_tolerance * len(frame) * 1.05
    if max_abs_gradient > permitted_gradient:
        raise ModelConvergenceError(
            f"{name} optimizer reported convergence but max absolute score "
            f"{max_abs_gradient:.3g} exceeds {permitted_gradient:.3g}"
        )
    covariance_values, information_diagnostics = _cluster_covariance(
        model, parameter_values, n_observations=len(frame)
    )
    standard_errors = np.sqrt(np.diag(covariance_values))
    if not np.isfinite(standard_errors).all() or (standard_errors <= 0).any():
        raise ModelConvergenceError(f"{name} produced invalid clustered standard errors")
    parameter_names = design.columns
    params = pd.Series(parameter_values, index=parameter_names, name="coefficient")
    bse = pd.Series(standard_errors, index=parameter_names, name="standard_error")
    pvalues = pd.Series(
        2 * norm.sf(np.abs(parameter_values / standard_errors)),
        index=parameter_names,
        name="p_value",
    )
    result = ConditionalFitResult(
        params=params,
        bse=bse,
        pvalues=pvalues,
        covariance=pd.DataFrame(
            covariance_values, index=parameter_names, columns=parameter_names
        ),
        llf=float(model.loglike(parameter_values)),
        mle_retvals=dict(raw_result.mle_retvals),
        mle_settings=dict(raw_result.mle_settings),
        cov_type="one-way sandwich clustered by conditional-logit choice set",
    )
    parameter_count = len(result.params)
    n_observations = len(frame)
    log_likelihood = float(result.llf)
    return ModelFit(
        name=name,
        population=population,
        result=result,
        frame=frame,
        features=features,
        n_observations=n_observations,
        n_groups=frame["choice_set_id"].nunique(),
        log_likelihood=log_likelihood,
        aic=-2 * log_likelihood + 2 * parameter_count,
        bic=-2 * log_likelihood + parameter_count * np.log(n_observations),
        optimizer=used_optimizer,
        converged=True,
        warnings=warning_messages,
        alternative_constant_park_units=alternative_constant_park_units,
        pooled_reference_park_units=pooled_reference_park_units,
        max_abs_gradient=max_abs_gradient,
        information_diagnostics=information_diagnostics,
    )


def _compact_optimizer_diagnostics(values: dict[str, Any]) -> dict[str, Any]:
    compact: dict[str, Any] = {}
    for key, value in values.items():
        if isinstance(value, np.ndarray):
            if key.lower() in {"hinv", "hessian"}:
                compact[f"{key}_shape"] = list(value.shape)
            else:
                compact[f"{key}_max_abs"] = float(np.max(np.abs(value)))
                compact[f"{key}_l2_norm"] = float(np.linalg.norm(value))
        elif isinstance(value, np.generic):
            compact[key] = value.item()
        else:
            compact[key] = value
    return compact


def _prepare_spec_sample(
    panel: pd.DataFrame,
    *,
    dark: bool,
    required: list[str],
    excluded: tuple[int, ...],
    residuals: bool = False,
) -> pd.DataFrame:
    frame = _valid_sample(
        panel,
        dark_sky_dependent=dark,
        required=required,
        excluded_park_units=excluded,
    )
    frame = _add_aliases(frame)
    if residuals:
        frame = _add_component_residuals(frame)
    variables = ["log_t_cost", "tmin", "prcp", "wspd"]
    if "bortle_index" in required:
        variables.append("bortle_observed_cont")
    if "alr_mean_all_sky" in required:
        variables.append("alr_mean_all_sky_calibrated")
    if residuals:
        variables.extend(
            ["skyglow_bad_resid", "moon_bad_resid", "humidity_bad_resid"]
        )
    return _standardize(frame, list(dict.fromkeys(variables)))


def _export_suite(config: AnalysisConfig, suite: ModelSuite) -> None:
    result_dir = config.output_path("results_dir")
    comparison_rows: list[dict[str, Any]] = []
    coefficient_rows: list[dict[str, Any]] = []
    diagnostic_rows: dict[str, Any] = {}

    for fit in suite.fits.values():
        comparison_rows.append(
            {
                "model": fit.name,
                "population": fit.population,
                "n_observations": fit.n_observations,
                "n_groups": fit.n_groups,
                "log_likelihood": fit.log_likelihood,
                "aic": fit.aic,
                "bic": fit.bic,
                "optimizer": fit.optimizer,
                "converged": fit.converged,
                "max_abs_gradient": fit.max_abs_gradient,
                "alternative_constant_count": len(fit.alternative_constant_park_units),
                "pooled_reference_park_count": len(fit.pooled_reference_park_units),
                "information_minimum_eigenvalue": fit.information_diagnostics[
                    "minimum_eigenvalue"
                ],
            }
        )
        for term in fit.result.params.index:
            coefficient_rows.append(
                {
                    "model": fit.name,
                    "population": fit.population,
                    "term": term,
                    "coefficient": float(fit.result.params[term]),
                    "standard_error": float(fit.result.bse[term]),
                    "p_value": float(fit.result.pvalues[term]),
                    "ci_lower": float(fit.result.conf_int().loc[term, 0]),
                    "ci_upper": float(fit.result.conf_int().loc[term, 1]),
                }
            )
        diagnostic_rows[fit.name] = {
            "optimizer": fit.optimizer,
            "converged": fit.converged,
            "covariance": fit.result.cov_type,
            "max_abs_gradient": fit.max_abs_gradient,
            "observed_information": fit.information_diagnostics,
            "alternative_constant_park_units": fit.alternative_constant_park_units,
            "pooled_reference_park_units": fit.pooled_reference_park_units,
            "optimizer_diagnostics": _compact_optimizer_diagnostics(
                getattr(fit.result, "mle_retvals", {})
            ),
            "warnings": sorted(set(fit.warnings)),
        }

    write_csv(pd.DataFrame(comparison_rows), result_dir / "model_comparison.csv")
    write_csv(pd.DataFrame(coefficient_rows), result_dir / "model_coefficients.csv")
    write_json(diagnostic_rows, result_dir / "model_diagnostics.json")


def _export_robustness_suite(config: AnalysisConfig, suite: RobustnessSuite) -> None:
    result_dir = config.output_path("results_dir")
    comparison_rows: list[dict[str, Any]] = []
    coefficient_rows: list[dict[str, Any]] = []
    diagnostic_rows: dict[str, Any] = {}
    for fit in suite.fits.values():
        comparison_rows.append(
            {
                "model": fit.name,
                "population": fit.population,
                "n_observations": fit.n_observations,
                "n_groups": fit.n_groups,
                "log_likelihood": fit.log_likelihood,
                "aic": fit.aic,
                "bic": fit.bic,
                "optimizer": fit.optimizer,
                "converged": fit.converged,
                "max_abs_gradient": fit.max_abs_gradient,
            }
        )
        for term in fit.result.params.index:
            coefficient_rows.append(
                {
                    "model": fit.name,
                    "population": fit.population,
                    "term": term,
                    "coefficient": float(fit.result.params[term]),
                    "standard_error": float(fit.result.bse[term]),
                    "p_value": float(fit.result.pvalues[term]),
                    "ci_lower": float(fit.result.conf_int().loc[term, 0]),
                    "ci_upper": float(fit.result.conf_int().loc[term, 1]),
                }
            )
        diagnostic_rows[fit.name] = {
            "optimizer": fit.optimizer,
            "converged": fit.converged,
            "covariance": fit.result.cov_type,
            "max_abs_gradient": fit.max_abs_gradient,
            "observed_information": fit.information_diagnostics,
            "alternative_constant_park_units": fit.alternative_constant_park_units,
            "pooled_reference_park_units": fit.pooled_reference_park_units,
            "optimizer_diagnostics": _compact_optimizer_diagnostics(
                getattr(fit.result, "mle_retvals", {})
            ),
            "warnings": sorted(set(fit.warnings)),
        }
    write_csv(
        pd.DataFrame(comparison_rows), result_dir / "robustness_model_comparison.csv"
    )
    write_csv(
        pd.DataFrame(coefficient_rows), result_dir / "robustness_model_coefficients.csv"
    )
    write_csv(suite.category_support, result_dir / "bortle_category_support.csv")
    write_json(diagnostic_rows, result_dir / "robustness_model_diagnostics.json")


def fit_model_suite(config: AnalysisConfig) -> ModelSuite:
    panel = read_csv(
        config.output_path("model_panel"),
        required_columns=PANEL_COLUMNS,
        usecols=PANEL_COLUMNS,
    )
    excluded = config.excluded_park_units
    settings = config.raw["model"]
    policy = str(settings.get("alternative_constant_policy", ""))
    if policy != "chosen_alternatives_with_pooled_reference":
        raise DataContractError(
            "Unsupported alternative_constant_policy; expected "
            "chosen_alternatives_with_pooled_reference"
        )
    fit_kwargs = {
        "optimizer": str(settings["optimizer"]),
        "max_iterations": int(settings["max_iterations"]),
        "gradient_tolerance": float(settings["gradient_tolerance"]),
    }

    cost_required = ["travel_cost_usd"]
    weather_required = cost_required + [
        "minimum_temperature_c",
        "precipitation_mm",
        "wind_speed_kph",
    ]
    bortle_required = weather_required + ["bortle_index"]
    common_required = bortle_required + [
        "alr_mean_all_sky",
        "skyglow_component",
        "moon_component",
        "humidity_component",
    ]

    base = _prepare_spec_sample(panel, dark=True, required=cost_required, excluded=excluded)
    weather = _prepare_spec_sample(panel, dark=True, required=weather_required, excluded=excluded)
    bortle_simple = _prepare_spec_sample(
        panel, dark=True, required=bortle_required, excluded=excluded
    )
    primary = _prepare_spec_sample(
        panel, dark=True, required=common_required, excluded=excluded, residuals=True
    )
    non_dark = _prepare_spec_sample(
        panel, dark=False, required=common_required, excluded=excluded, residuals=True
    )

    benchmarks = config.benchmarks
    observed = {
        "primary_model_groups": primary["choice_set_id"].nunique(),
        "primary_model_rows": len(primary),
        "non_dark_model_groups": non_dark["choice_set_id"].nunique(),
        "non_dark_model_rows": len(non_dark),
    }
    for key, actual in observed.items():
        expected = benchmarks.get(key)
        if expected is not None and actual != expected:
            raise DataContractError(f"{key}: expected {expected:,}, observed {actual:,}")

    base_features = ["log_t_cost_z", "tmin_z", "prcp_z", "wspd_z"]
    residual_features = [
        "bortle_observed_cont_z",
        "skyglow_bad_resid_z",
        "moon_bad_resid_z",
        "humidity_bad_resid_z",
    ]
    specifications = [
        ("base", "dark_sky_dependent", base, ["log_t_cost_z"]),
        ("meteorological", "dark_sky_dependent", weather, base_features),
        (
            "bortle_simple",
            "dark_sky_dependent",
            bortle_simple,
            base_features + ["bortle_observed_cont_z"],
        ),
        (
            "bortle_residual",
            "dark_sky_dependent",
            primary,
            base_features + residual_features,
        ),
        (
            "alr",
            "dark_sky_dependent",
            primary,
            base_features + ["alr_mean_all_sky_calibrated_z"],
        ),
        (
            "bortle_residual_non_dark",
            "non_dark_sky_dependent",
            non_dark,
            base_features + residual_features,
        ),
        (
            "alr_non_dark",
            "non_dark_sky_dependent",
            non_dark,
            base_features + ["alr_mean_all_sky_calibrated_z"],
        ),
    ]

    fits = {
        name: _fit_model(
            frame,
            name=name,
            population=population,
            features=features,
            **fit_kwargs,
        )
        for name, population, frame, features in specifications
    }
    suite = ModelSuite(fits=fits, primary_sample=primary, non_dark_sample=non_dark)
    _export_suite(config, suite)
    return suite


def fit_robustness_suite(config: AnalysisConfig) -> RobustnessSuite:
    """Fit the categorical, weight, cloud-rule, and trip-scope tests."""
    panel = read_csv(
        config.output_path("model_panel"),
        required_columns=PANEL_COLUMNS,
        usecols=PANEL_COLUMNS,
    )
    excluded = config.excluded_park_units
    settings = config.raw["model"]
    fit_kwargs = {
        "optimizer": str(settings["optimizer"]),
        "max_iterations": int(settings["max_iterations"]),
        "gradient_tolerance": float(settings["gradient_tolerance"]),
    }
    weather_required = [
        "travel_cost_usd",
        "minimum_temperature_c",
        "precipitation_mm",
        "wind_speed_kph",
    ]
    common_required = weather_required + [
        "bortle_index",
        "alr_mean_all_sky",
        "skyglow_component",
        "moon_component",
        "humidity_component",
    ]
    base_features = ["log_t_cost_z", "tmin_z", "prcp_z", "wspd_z"]
    residual_features = [
        "skyglow_bad_resid_z",
        "moon_bad_resid_z",
        "humidity_bad_resid_z",
    ]

    weight_base = _valid_sample(
        panel,
        dark_sky_dependent=True,
        required=common_required + list(BORTLE_ROBUSTNESS_COLUMNS),
        excluded_park_units=excluded,
    )
    weight_base = _add_aliases(weight_base)
    weight_fits: dict[str, ModelFit] = {}
    for scenario in BORTLE_WEIGHT_SCENARIOS:
        frame = weight_base.copy()
        frame["bortle_sensitivity"] = frame[scenario.column]
        frame = _add_component_residuals(frame, index_column="bortle_sensitivity")
        frame = _standardize(
            frame,
            [
                "log_t_cost",
                "tmin",
                "prcp",
                "wspd",
                "bortle_sensitivity",
                "skyglow_bad_resid",
                "moon_bad_resid",
                "humidity_bad_resid",
            ],
        )
        name = f"bortle_weight_{scenario.column.removeprefix('bortle_')}"
        weight_fits[name] = _fit_model(
            frame,
            name=name,
            population="dark_sky_dependent_weight_sensitivity",
            features=base_features + ["bortle_sensitivity_z"] + residual_features,
            **fit_kwargs,
        )

    graded_frame = weight_base.copy()
    graded_frame["bortle_sensitivity"] = graded_frame[GRADED_CLOUD_COLUMN]
    graded_frame = _add_component_residuals(
        graded_frame, index_column="bortle_sensitivity"
    )
    graded_frame = _standardize(
        graded_frame,
        [
            "log_t_cost",
            "tmin",
            "prcp",
            "wspd",
            "bortle_sensitivity",
            "skyglow_bad_resid",
            "moon_bad_resid",
            "humidity_bad_resid",
        ],
    )
    graded_fit = _fit_model(
        graded_frame,
        name="bortle_graded_cloud",
        population="dark_sky_dependent_cloud_rule_sensitivity",
        features=base_features + ["bortle_sensitivity_z"] + residual_features,
        **fit_kwargs,
    )

    common = _prepare_spec_sample(
        panel, dark=True, required=common_required, excluded=excluded, residuals=True
    )
    rounded_class = common["bortle_observed_cont"].round().clip(1, 9)
    exact_categories = pd.cut(
        rounded_class,
        bins=[0.5, 2.5, 4.5, 6.5, 9.5],
        right=True,
        labels=["1--2", "3--4", "5--6", "7--9"],
    )
    category_support = (
        pd.DataFrame({"category": exact_categories, "chosen": common["trip"]})
        .groupby("category", observed=False)["chosen"]
        .agg(rows="size", chosen_rows="sum")
        .reset_index()
    )
    category_support["identified_as_separate_dummy"] = category_support["chosen_rows"].gt(0)

    categorical_requested = common.copy()
    categorical_requested["bortle_cat_3_4"] = exact_categories.eq("3--4").astype(float)
    categorical_requested["bortle_cat_5_6"] = exact_categories.eq("5--6").astype(float)
    categorical_requested["bortle_cat_7_9"] = exact_categories.eq("7--9").astype(float)
    categorical_requested_fit = _fit_model(
        categorical_requested,
        name="bortle_categorical_requested_bins",
        population="dark_sky_dependent",
        features=base_features
        + ["bortle_cat_3_4", "bortle_cat_5_6", "bortle_cat_7_9"],
        **fit_kwargs,
    )

    categorical_pooled = common.copy()
    collapsed = pd.cut(
        rounded_class,
        bins=[0.5, 2.5, 4.5, 9.5],
        right=True,
        labels=["1--2", "3--4", "5--9"],
    )
    categorical_pooled["bortle_cat_3_4"] = collapsed.eq("3--4").astype(float)
    categorical_pooled["bortle_cat_5_9"] = collapsed.eq("5--9").astype(float)
    categorical_pooled_fit = _fit_model(
        categorical_pooled,
        name="bortle_categorical_pooled_sparse_bins",
        population="dark_sky_dependent",
        features=base_features + ["bortle_cat_3_4", "bortle_cat_5_9"],
        **fit_kwargs,
    )
    continuous_common_fit = _fit_model(
        common,
        name="bortle_continuous_common_sample",
        population="dark_sky_dependent",
        features=base_features + ["bortle_observed_cont_z"],
        **fit_kwargs,
    )

    single_panel = panel.loc[~_as_bool(panel["multi_destination"])].copy()
    single = _prepare_spec_sample(
        single_panel,
        dark=True,
        required=common_required,
        excluded=excluded,
        residuals=True,
    )
    single_bortle_fit = _fit_model(
        single,
        name="bortle_residual_single_destination",
        population="dark_sky_dependent_single_destination",
        features=base_features + ["bortle_observed_cont_z"] + residual_features,
        **fit_kwargs,
    )
    single_alr_fit = _fit_model(
        single,
        name="alr_single_destination",
        population="dark_sky_dependent_single_destination",
        features=base_features + ["alr_mean_all_sky_calibrated_z"],
        **fit_kwargs,
    )

    fits = {
        **weight_fits,
        graded_fit.name: graded_fit,
        categorical_requested_fit.name: categorical_requested_fit,
        categorical_pooled_fit.name: categorical_pooled_fit,
        continuous_common_fit.name: continuous_common_fit,
        single_bortle_fit.name: single_bortle_fit,
        single_alr_fit.name: single_alr_fit,
    }
    suite = RobustnessSuite(
        fits=fits,
        category_support=category_support,
        weight_sample=weight_base,
        single_destination_sample=single,
    )
    _export_robustness_suite(config, suite)
    return suite
