"""Geographic nested-logit diagnostics requested during peer review.

The canonical conditional-logit models remain unchanged.  This module keeps two
different questions separate:

* a common-dissimilarity diagnostic on the retained 36-alternative choice set;
* a nine-intercept-site availability sensitivity with estimable nest-specific
  dissimilarity parameters (singleton nests are fixed at one).

The second analysis is not presented as a like-for-like replacement for the
36-alternative model because changing the availability set and relaxing IIA are
distinct modeling decisions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.optimize import OptimizeResult, minimize
from scipy.spatial.distance import pdist
from scipy.special import logsumexp
from scipy.stats import chi2, norm

from alan_ces.config import AnalysisConfig
from alan_ces.economics import equivalent_trip_cost_change, monetary_context
from alan_ces.io import DataContractError, read_csv, write_csv, write_json
from alan_ces.models import ModelFit, ModelSuite

# These memberships freeze the outcome-blind complete-linkage result obtained
# from the site registry coordinates.  Every run independently reconstructs the
# clusters from the coordinates and fails if the frozen membership has changed.
FULL_K4_MEMBERS = (
    (1, 2, 3, 4, 6, 7, 8, 10, 13, 14, 15, 16, 17, 18, 19, 34, 35, 36),
    (5, 11, 12, 30, 31, 32, 33),
    (9, 25, 26, 27, 28),
    (20, 21, 22, 23, 24, 29),
)
AVAILABILITY_K4_MEMBERS = (
    (3, 6),
    (5,),
    (4, 8),
    (1, 2, 7, 10),
)

BORTLE_FEATURES = (
    "log_t_cost_z",
    "tmin_z",
    "prcp_z",
    "wspd_z",
    "bortle_observed_cont_z",
    "skyglow_bad_resid_z",
    "moon_bad_resid_z",
    "humidity_bad_resid_z",
)


class NestedLogitError(RuntimeError):
    """Raised rather than exporting an unidentified or non-converged fit."""


@dataclass(frozen=True)
class NestedChoiceData:
    """Long-form choice data and a prespecified dissimilarity structure."""

    frame: pd.DataFrame
    design: np.ndarray
    parameter_names: tuple[str, ...]
    chosen: np.ndarray
    park_units: np.ndarray
    nest_ids: np.ndarray
    group_indices: tuple[np.ndarray, ...]
    lambda_groups: tuple[tuple[int, ...], ...]
    lambda_names: tuple[str, ...]

    @property
    def n_beta(self) -> int:
        return self.design.shape[1]

    @property
    def n_groups(self) -> int:
        return len(self.group_indices)

    @property
    def n_parameters(self) -> int:
        return self.n_beta + len(self.lambda_groups)


@dataclass(frozen=True)
class NestedFit:
    """A nested-logit MLE with group-score sandwich inference."""

    name: str
    data: NestedChoiceData
    params: pd.Series
    standard_errors: pd.Series
    covariance: pd.DataFrame
    log_likelihood: float
    optimizer_result: dict[str, Any]
    max_abs_gradient: float
    information_diagnostics: dict[str, float | bool]

    @property
    def beta(self) -> pd.Series:
        return self.params.iloc[: self.data.n_beta]

    @property
    def lambdas(self) -> pd.Series:
        values = np.exp(self.params.iloc[self.data.n_beta :].to_numpy(dtype=float))
        return pd.Series(values, index=self.data.lambda_names, dtype=float)

    @property
    def lambda_standard_errors(self) -> pd.Series:
        tau_se = self.standard_errors.iloc[self.data.n_beta :].to_numpy(dtype=float)
        return pd.Series(
            self.lambdas.to_numpy(dtype=float) * tau_se,
            index=self.data.lambda_names,
            dtype=float,
        )


def _members_to_assignment(members: tuple[tuple[int, ...], ...]) -> dict[int, int]:
    assignment: dict[int, int] = {}
    for nest_id, park_units in enumerate(members, start=1):
        for park_unit in park_units:
            if park_unit in assignment:
                raise DataContractError(f"Park unit {park_unit} occurs in multiple nests")
            assignment[park_unit] = nest_id
    return assignment


def derive_geographic_nests(
    sites: pd.DataFrame, park_units: tuple[int, ...], *, nest_count: int
) -> dict[int, int]:
    """Cluster sites without using choices, outcomes, or environmental quality.

    Latitude/longitude are mapped to three-dimensional unit-sphere coordinates.
    Complete-linkage clustering on pairwise chord distances is ordering-equivalent
    to complete linkage on great-circle distance.  Cluster labels are then made
    deterministic by sorting centroids west-to-east and south-to-north.
    """
    required = {"park_unit", "survey_site_lat", "survey_site_lon"}
    missing = sorted(required - set(sites.columns))
    if missing:
        raise DataContractError(f"Site registry is missing columns: {', '.join(missing)}")
    if nest_count < 2 or nest_count >= len(park_units):
        raise DataContractError("Geographic nest count must be between 2 and J - 1")

    selected = sites.loc[sites["park_unit"].isin(park_units), list(required)].copy()
    selected["park_unit"] = pd.to_numeric(selected["park_unit"], errors="coerce")
    selected["survey_site_lat"] = pd.to_numeric(selected["survey_site_lat"], errors="coerce")
    selected["survey_site_lon"] = pd.to_numeric(selected["survey_site_lon"], errors="coerce")
    if selected.isna().any().any():
        raise DataContractError("Geographic nesting inputs contain missing/nonnumeric values")
    selected["park_unit"] = selected["park_unit"].astype(int)
    if selected["park_unit"].duplicated().any():
        raise DataContractError("Site registry has duplicate park units")
    observed = set(selected["park_unit"])
    expected = set(park_units)
    if observed != expected:
        raise DataContractError(
            "Site registry does not match the requested nesting choice set; "
            f"missing={sorted(expected - observed)}, extra={sorted(observed - expected)}"
        )
    selected = selected.sort_values("park_unit").reset_index(drop=True)

    latitude = np.radians(selected["survey_site_lat"].to_numpy(dtype=float))
    longitude = np.radians(selected["survey_site_lon"].to_numpy(dtype=float))
    unit_sphere = np.column_stack(
        [
            np.cos(latitude) * np.cos(longitude),
            np.cos(latitude) * np.sin(longitude),
            np.sin(latitude),
        ]
    )
    raw_labels = fcluster(
        linkage(pdist(unit_sphere, metric="euclidean"), method="complete"),
        nest_count,
        criterion="maxclust",
    )
    if np.unique(raw_labels).size != nest_count:
        raise DataContractError("Geographic clustering did not produce the requested nest count")
    selected["raw_nest"] = raw_labels
    centroids = (
        selected.groupby("raw_nest", observed=True)[["survey_site_lon", "survey_site_lat"]]
        .mean()
        .sort_values(["survey_site_lon", "survey_site_lat"])
    )
    relabel = {int(raw): index for index, raw in enumerate(centroids.index, start=1)}
    selected["nest_id"] = selected["raw_nest"].map(relabel).astype(int)
    return dict(
        zip(
            selected["park_unit"].astype(int),
            selected["nest_id"].astype(int),
            strict=True,
        )
    )


def _validated_frozen_assignment(
    sites: pd.DataFrame,
    members: tuple[tuple[int, ...], ...],
    *,
    nest_count: int,
) -> dict[int, int]:
    frozen = _members_to_assignment(members)
    derived = derive_geographic_nests(sites, tuple(sorted(frozen)), nest_count=nest_count)
    if derived != frozen:
        changed = sorted(park for park in frozen if derived.get(park) != frozen.get(park))
        raise DataContractError(
            "Site coordinates no longer reproduce the frozen geographic nests; "
            f"changed park units={changed}"
        )
    return frozen


def _validate_choice_data(data: NestedChoiceData) -> None:
    n_rows = len(data.frame)
    if data.design.shape[0] != n_rows:
        raise DataContractError("Nested-logit design and frame row counts differ")
    if len(data.chosen) != n_rows or len(data.park_units) != n_rows:
        raise DataContractError("Nested-logit vectors and frame row counts differ")
    if len(data.nest_ids) != n_rows:
        raise DataContractError("Nested-logit nest vector and frame row counts differ")
    if not np.isfinite(data.design).all():
        raise DataContractError("Nested-logit design contains nonfinite values")
    if set(np.unique(data.chosen)) - {0, 1}:
        raise DataContractError("Nested-logit choice indicator must be binary")
    assigned_nests = [nest for group in data.lambda_groups for nest in group]
    if len(assigned_nests) != len(set(assigned_nests)):
        raise DataContractError("A nest cannot use more than one lambda parameter")
    for indices in data.group_indices:
        if data.chosen[indices].sum() != 1:
            raise DataContractError("Every nested-logit choice set must contain one choice")
        if len(indices) < 2:
            raise DataContractError("Every nested-logit choice set needs two alternatives")


def _make_choice_data(
    frame: pd.DataFrame,
    *,
    feature_names: tuple[str, ...],
    alternative_constant_park_units: tuple[int, ...],
    nest_assignment: dict[int, int],
    lambda_groups: tuple[tuple[int, ...], ...],
    lambda_names: tuple[str, ...],
) -> NestedChoiceData:
    if len(lambda_groups) != len(lambda_names):
        raise DataContractError("Lambda groups and names differ in length")
    ordered = frame.sort_values(["choice_set_id", "park_unit"]).reset_index(drop=True)
    missing_features = sorted(set(feature_names) - set(ordered.columns))
    if missing_features:
        raise DataContractError("Nested-logit frame lacks features: " + ", ".join(missing_features))
    observed_parks = set(ordered["park_unit"].astype(int))
    if not observed_parks.issubset(nest_assignment):
        raise DataContractError(
            "No geographic nest for park units: "
            + ", ".join(map(str, sorted(observed_parks - set(nest_assignment))))
        )
    park_units = ordered["park_unit"].astype(int).to_numpy()
    park_effects = pd.DataFrame(
        {
            f"park_{park}": (park_units == park).astype(float)
            for park in alternative_constant_park_units
        }
    )
    design_frame = pd.concat(
        [ordered.loc[:, list(feature_names)].reset_index(drop=True), park_effects],
        axis=1,
    ).astype(float)
    group_indices = tuple(
        np.asarray(indices, dtype=int)
        for indices in ordered.groupby("choice_set_id", sort=True).indices.values()
    )
    data = NestedChoiceData(
        frame=ordered,
        design=design_frame.to_numpy(dtype=float),
        parameter_names=tuple(design_frame.columns.astype(str)),
        chosen=ordered["trip"].astype(int).to_numpy(),
        park_units=park_units,
        nest_ids=np.asarray([nest_assignment[park] for park in park_units], dtype=int),
        group_indices=group_indices,
        lambda_groups=lambda_groups,
        lambda_names=lambda_names,
    )
    _validate_choice_data(data)
    return data


def _lambda_values(data: NestedChoiceData, tau: np.ndarray) -> dict[int, float]:
    if len(tau) != len(data.lambda_groups):
        raise DataContractError("Wrong number of nested-logit lambda parameters")
    values = {int(nest): 1.0 for nest in np.unique(data.nest_ids)}
    for group, log_lambda in zip(data.lambda_groups, tau, strict=True):
        value = float(np.exp(log_lambda))
        for nest in group:
            values[nest] = value
    return values


def nested_probabilities(data: NestedChoiceData, params: np.ndarray) -> np.ndarray:
    """Return stable row probabilities for a nested-logit parameter vector."""
    params = np.asarray(params, dtype=float)
    if len(params) != data.n_parameters:
        raise DataContractError("Wrong nested-logit parameter-vector length")
    beta = params[: data.n_beta]
    lambdas = _lambda_values(data, params[data.n_beta :])
    utility = data.design @ beta
    probabilities = np.empty(len(data.frame), dtype=float)
    for indices in data.group_indices:
        group_utility = utility[indices]
        group_nests = data.nest_ids[indices]
        nest_ids = np.unique(group_nests)
        inclusive_values: dict[int, float] = {}
        for nest in nest_ids:
            lam = lambdas[int(nest)]
            inclusive_values[int(nest)] = float(logsumexp(group_utility[group_nests == nest] / lam))
        upper_logsum = float(
            logsumexp([lambdas[int(nest)] * inclusive_values[int(nest)] for nest in nest_ids])
        )
        for nest in nest_ids:
            mask = group_nests == nest
            lam = lambdas[int(nest)]
            log_probability = (
                group_utility[mask] / lam + (lam - 1.0) * inclusive_values[int(nest)] - upper_logsum
            )
            probabilities[indices[mask]] = np.exp(log_probability)
    return probabilities


def _loglike_and_group_scores(
    data: NestedChoiceData, params: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Evaluate independent choice-set log likelihoods and analytic scores."""
    params = np.asarray(params, dtype=float)
    if len(params) != data.n_parameters:
        raise DataContractError("Wrong nested-logit parameter-vector length")
    beta = params[: data.n_beta]
    lambdas = _lambda_values(data, params[data.n_beta :])
    utility = data.design @ beta
    log_likelihoods: list[float] = []
    scores: list[np.ndarray] = []

    for indices in data.group_indices:
        group_utility = utility[indices]
        group_design = data.design[indices]
        group_nests = data.nest_ids[indices]
        chosen_position = int(np.flatnonzero(data.chosen[indices] == 1)[0])
        chosen_nest = int(group_nests[chosen_position])
        nest_ids = np.unique(group_nests)
        inclusive_values: dict[int, float] = {}
        expected_utilities: dict[int, float] = {}
        conditional_probabilities: dict[int, np.ndarray] = {}
        upper_terms: list[float] = []

        for nest_value in nest_ids:
            nest = int(nest_value)
            lam = lambdas[nest]
            within_utility = group_utility[group_nests == nest]
            scaled = within_utility / lam
            inclusive_value = float(logsumexp(scaled))
            within_probability = np.exp(scaled - inclusive_value)
            inclusive_values[nest] = inclusive_value
            conditional_probabilities[nest] = within_probability
            expected_utilities[nest] = float(within_probability @ within_utility)
            upper_terms.append(lam * inclusive_value)

        upper_logsum = float(logsumexp(upper_terms))
        nest_probabilities = np.exp(np.asarray(upper_terms) - upper_logsum)
        nest_probability = {
            int(nest): float(nest_probabilities[index]) for index, nest in enumerate(nest_ids)
        }
        chosen_lambda = lambdas[chosen_nest]
        log_likelihoods.append(
            float(
                group_utility[chosen_position] / chosen_lambda
                + (chosen_lambda - 1.0) * inclusive_values[chosen_nest]
                - upper_logsum
            )
        )

        utility_score = np.zeros(len(indices), dtype=float)
        utility_score[chosen_position] += 1.0 / chosen_lambda
        for nest_value in nest_ids:
            nest = int(nest_value)
            mask = group_nests == nest
            lam = lambdas[nest]
            conditional = conditional_probabilities[nest]
            utility_score[mask] -= nest_probability[nest] * conditional
            if nest == chosen_nest:
                utility_score[mask] += (lam - 1.0) / lam * conditional

        score = np.zeros(data.n_parameters, dtype=float)
        score[: data.n_beta] = group_design.T @ utility_score
        for parameter_index, lambda_group in enumerate(data.lambda_groups):
            lambda_score = 0.0
            for nest in lambda_group:
                if nest not in inclusive_values:
                    continue
                lam = lambdas[nest]
                inclusive_value = inclusive_values[nest]
                expected_utility = expected_utilities[nest]
                derivative = -nest_probability[nest] * (inclusive_value - expected_utility / lam)
                if nest == chosen_nest:
                    derivative += (
                        -group_utility[chosen_position] / lam**2
                        + inclusive_value
                        - (lam - 1.0) * expected_utility / lam**2
                    )
                lambda_score += lam * derivative
            score[data.n_beta + parameter_index] = lambda_score
        scores.append(score)

    return np.asarray(log_likelihoods), np.vstack(scores)


def _objective_and_gradient(data: NestedChoiceData, params: np.ndarray) -> tuple[float, np.ndarray]:
    log_likelihoods, group_scores = _loglike_and_group_scores(data, params)
    return -float(log_likelihoods.sum()), -group_scores.sum(axis=0)


def _observed_information(data: NestedChoiceData, params: np.ndarray) -> np.ndarray:
    """Differentiate the analytic score, avoiding a second likelihood fit."""
    parameter_count = len(params)
    information = np.empty((parameter_count, parameter_count), dtype=float)
    for column in range(parameter_count):
        step = 1e-5 * (1.0 + abs(float(params[column])))
        higher = params.copy()
        lower = params.copy()
        higher[column] += step
        lower[column] -= step
        higher_gradient = _objective_and_gradient(data, higher)[1]
        lower_gradient = _objective_and_gradient(data, lower)[1]
        information[:, column] = (higher_gradient - lower_gradient) / (2.0 * step)
    return (information + information.T) / 2.0


def _optimizer_payload(result: OptimizeResult) -> dict[str, Any]:
    return {
        "success": bool(result.success),
        "status": int(result.status),
        "message": str(result.message),
        "iterations": int(getattr(result, "nit", -1)),
        "function_evaluations": int(getattr(result, "nfev", -1)),
    }


def _fit_nested_choice_model(
    data: NestedChoiceData,
    *,
    name: str,
    beta_start: np.ndarray,
    lambda_lower: float,
    lambda_upper: float,
    max_iterations: int,
    gradient_tolerance: float,
) -> NestedFit:
    if not (0.0 < lambda_lower < 1.0 < lambda_upper):
        raise DataContractError(
            "Nested diagnostic bounds must allow positive lambdas on both sides of one"
        )
    beta_start = np.asarray(beta_start, dtype=float)
    if len(beta_start) != data.n_beta:
        raise DataContractError("Nested-logit beta start has the wrong length")
    starts = [0.0, -0.5, 0.25] if data.lambda_groups else [0.0]
    candidates: list[OptimizeResult] = []
    for tau_start in starts:
        start = np.concatenate(
            [beta_start, np.full(len(data.lambda_groups), tau_start, dtype=float)]
        )
        bounds = [(None, None)] * data.n_beta + [
            (float(np.log(lambda_lower)), float(np.log(lambda_upper)))
        ] * len(data.lambda_groups)
        result = minimize(
            lambda values: _objective_and_gradient(data, values),
            start,
            jac=True,
            method="L-BFGS-B",
            bounds=bounds,
            options={
                "ftol": 1e-13,
                "gtol": gradient_tolerance,
                "maxiter": max_iterations,
                "maxls": 50,
            },
        )
        if np.isfinite(result.fun) and np.isfinite(result.x).all():
            candidates.append(result)
    if not candidates:
        raise NestedLogitError(f"{name} produced no finite optimizer result")
    result = min(candidates, key=lambda candidate: float(candidate.fun))
    _, gradient = _objective_and_gradient(data, np.asarray(result.x, dtype=float))
    max_abs_gradient = float(np.max(np.abs(gradient)))
    permitted_gradient = gradient_tolerance * len(data.frame) * 1.05
    if not result.success or max_abs_gradient > permitted_gradient:
        raise NestedLogitError(
            f"{name} did not converge cleanly: {_optimizer_payload(result)}, "
            f"max_abs_gradient={max_abs_gradient:.6g}, allowed={permitted_gradient:.6g}"
        )

    params = np.asarray(result.x, dtype=float)
    information = _observed_information(data, params)
    eigenvalues = np.linalg.eigvalsh(information)
    if not np.isfinite(eigenvalues).all() or eigenvalues.min() <= 0:
        raise NestedLogitError(f"{name} has a non-positive-definite observed information matrix")
    bread = np.linalg.inv(information)
    _, group_scores = _loglike_and_group_scores(data, params)
    if data.n_groups <= data.n_parameters:
        raise NestedLogitError(f"{name} has too few independent choice sets")
    correction = data.n_groups / (data.n_groups - data.n_parameters)
    covariance = correction * bread @ (group_scores.T @ group_scores) @ bread
    covariance = (covariance + covariance.T) / 2.0
    standard_errors = np.sqrt(np.diag(covariance))
    if not np.isfinite(standard_errors).all() or (standard_errors <= 0).any():
        raise NestedLogitError(f"{name} produced invalid sandwich standard errors")

    names = data.parameter_names + data.lambda_names
    return NestedFit(
        name=name,
        data=data,
        params=pd.Series(params, index=names, dtype=float),
        standard_errors=pd.Series(standard_errors, index=names, dtype=float),
        covariance=pd.DataFrame(covariance, index=names, columns=names),
        log_likelihood=-float(result.fun),
        optimizer_result=_optimizer_payload(result),
        max_abs_gradient=max_abs_gradient,
        information_diagnostics={
            "positive_definite": True,
            "minimum_eigenvalue": float(eigenvalues.min()),
            "maximum_eigenvalue": float(eigenvalues.max()),
            "condition_number": float(eigenvalues.max() / eigenvalues.min()),
        },
    )


def _nest_support(
    frame: pd.DataFrame,
    assignment: dict[int, int],
    *,
    analysis_scope: str,
    free_nests: set[int],
) -> pd.DataFrame:
    chosen_by_park = frame.groupby("park_unit", observed=True)["trip"].sum().astype(int).to_dict()
    rows: list[dict[str, Any]] = []
    for nest_id in sorted(set(assignment.values())):
        park_units = sorted(park for park, nest in assignment.items() if nest == nest_id)
        observed_choices = {park: chosen_by_park.get(park, 0) for park in park_units}
        chosen_alternatives = sum(value > 0 for value in observed_choices.values())
        if len(park_units) == 1:
            status = "singleton_lambda_fixed_at_1"
        elif chosen_alternatives == 0:
            status = "no_observed_choices"
        elif chosen_alternatives == 1:
            status = "one_chosen_alternative_only"
        elif nest_id in free_nests:
            status = "free_nest_specific_lambda"
        else:
            status = "supports_common_lambda_only"
        rows.append(
            {
                "analysis_scope": analysis_scope,
                "nest_id": nest_id,
                "park_units": ",".join(map(str, park_units)),
                "alternative_count": len(park_units),
                "chosen_alternative_count": chosen_alternatives,
                "observed_choice_count": int(sum(observed_choices.values())),
                "choice_sets_with_available_nest": int(
                    frame.loc[frame["park_unit"].isin(park_units), "choice_set_id"].nunique()
                ),
                "identification_status": status,
            }
        )
    return pd.DataFrame(rows)


def _coefficient_rows(analysis_scope: str, model: str, fit: NestedFit) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for term in fit.params.index:
        coefficient = float(fit.params[term])
        standard_error = float(fit.standard_errors[term])
        rows.append(
            {
                "analysis_scope": analysis_scope,
                "model": model,
                "term": term,
                "coefficient": coefficient,
                "standard_error_group_sandwich": standard_error,
                "z_value": coefficient / standard_error,
                "p_value": float(2.0 * norm.sf(abs(coefficient / standard_error))),
            }
        )
    return rows


def _specified_change_wtp_row(
    analysis_scope: str,
    model: str,
    frame: pd.DataFrame,
    beta: pd.Series,
) -> dict[str, Any]:
    context = monetary_context(frame)
    sigma_bortle = float(frame["bortle_observed_cont"].std(ddof=1))
    beta_cost_raw = float(beta["log_t_cost_z"]) / context.sigma_log_cost
    beta_bortle_raw = float(beta["bortle_observed_cont_z"]) / sigma_bortle
    return {
        "analysis_scope": analysis_scope,
        "model": model,
        "n_choice_sets": int(frame["choice_set_id"].nunique()),
        "n_alternatives": int(frame["park_unit"].nunique()),
        "mean_chosen_cost_usd": context.mean_chosen_cost,
        "cost_coefficient_standardized": float(beta["log_t_cost_z"]),
        "bortle_coefficient_standardized": float(beta["bortle_observed_cont_z"]),
        "bortle_to_cost_ratio_raw": beta_bortle_raw / beta_cost_raw,
        "bortle_one_class_improvement_wtp_usd_per_chosen_trip": equivalent_trip_cost_change(
            mean_cost=context.mean_chosen_cost,
            beta_attribute_raw=beta_bortle_raw,
            beta_log_cost_raw=beta_cost_raw,
            delta_attribute=-1.0,
        ),
        "method": (
            "equivalent trip-cost change at mean chosen-trip cost for the specified "
            "attribute change; not marginal WTP or systemwide log-sum welfare"
        ),
    }


def _model_comparison_rows(
    *,
    analysis_scope: str,
    null_name: str,
    null_log_likelihood: float,
    null_parameters: int,
    nested_fit: NestedFit,
) -> list[dict[str, Any]]:
    n_groups = nested_fit.data.n_groups
    rows = []
    for model, llf, parameters, parameterization in [
        (null_name, null_log_likelihood, null_parameters, "all lambdas fixed at 1"),
        (
            nested_fit.name,
            nested_fit.log_likelihood,
            nested_fit.data.n_parameters,
            ",".join(nested_fit.data.lambda_names),
        ),
    ]:
        rows.append(
            {
                "analysis_scope": analysis_scope,
                "model": model,
                "n_rows": len(nested_fit.data.frame),
                "n_choice_sets": n_groups,
                "n_alternatives": int(nested_fit.data.frame["park_unit"].nunique()),
                "parameter_count": parameters,
                "log_likelihood": llf,
                "aic": -2.0 * llf + 2.0 * parameters,
                "bic_choice_sets": -2.0 * llf + parameters * np.log(n_groups),
                "lambda_parameterization": parameterization,
            }
        )
    return rows


def _lambda_test_rows(
    *,
    analysis_scope: str,
    nested_fit: NestedFit,
    null_log_likelihood: float,
) -> list[dict[str, Any]]:
    lr_statistic = max(0.0, 2.0 * (nested_fit.log_likelihood - null_log_likelihood))
    degrees_of_freedom = len(nested_fit.data.lambda_groups)
    lr_p_value = float(chi2.sf(lr_statistic, degrees_of_freedom))
    rows: list[dict[str, Any]] = []
    for index, name in enumerate(nested_fit.data.lambda_names):
        tau = float(nested_fit.params[name])
        tau_se = float(nested_fit.standard_errors[name])
        lam = float(np.exp(tau))
        lam_se = lam * tau_se
        applies_to = nested_fit.data.lambda_groups[index]
        rows.append(
            {
                "analysis_scope": analysis_scope,
                "parameter": name,
                "applies_to_nests": ",".join(map(str, applies_to)),
                "lambda": lam,
                "lambda_standard_error_delta": lam_se,
                "log_lambda": tau,
                "log_lambda_standard_error": tau_se,
                "wald_z_vs_lambda_1": tau / tau_se,
                "wald_p_value_two_sided": float(2.0 * norm.sf(abs(tau / tau_se))),
                "joint_lr_statistic_vs_conditional_logit": lr_statistic,
                "joint_lr_degrees_of_freedom": degrees_of_freedom,
                "joint_lr_p_value": lr_p_value,
                "rum_consistent_0_lt_lambda_le_1": bool(0.0 < lam <= 1.0 + 1e-10),
                "test_parameter_space": "lambda > 0; values above 1 diagnose RUM inconsistency",
            }
        )
    return rows


def run_nested_logit_robustness(config: AnalysisConfig, suite: ModelSuite) -> dict[str, Any]:
    """Fit and export the full-set diagnostic and nine-site sensitivity."""
    settings = config.raw.get("nested_logit", {})
    nest_count = int(settings.get("nest_count", 4))
    if nest_count != 4:
        raise DataContractError("Only the frozen K=4 geographic nesting is supported")
    lambda_lower = float(settings.get("lambda_lower", 0.02))
    lambda_upper = float(settings.get("lambda_upper", 3.0))
    availability_units = tuple(
        int(value)
        for value in settings.get("availability_park_units", [1, 2, 3, 4, 5, 6, 7, 8, 10])
    )
    if set(availability_units) != set(_members_to_assignment(AVAILABILITY_K4_MEMBERS)):
        raise DataContractError(
            "Configured availability parks do not match the frozen nine-site sensitivity"
        )
    model_settings = config.raw["model"]
    max_iterations = int(model_settings["max_iterations"])
    gradient_tolerance = float(model_settings["gradient_tolerance"])

    sites = read_csv(
        config.input_path("site_locations"),
        required_columns=[
            "park_unit",
            "park_name",
            "survey_site_lat",
            "survey_site_lon",
        ],
    )
    full_assignment = _validated_frozen_assignment(sites, FULL_K4_MEMBERS, nest_count=nest_count)
    availability_assignment = _validated_frozen_assignment(
        sites, AVAILABILITY_K4_MEMBERS, nest_count=nest_count
    )

    primary: ModelFit = suite["bortle_residual"]
    feature_names = tuple(primary.features)
    if feature_names != BORTLE_FEATURES:
        raise DataContractError(
            "Nested-logit diagnostic requires the canonical Bortle-residual feature set"
        )
    full_asc = tuple(primary.alternative_constant_park_units)
    full_data = _make_choice_data(
        primary.frame,
        feature_names=feature_names,
        alternative_constant_park_units=full_asc,
        nest_assignment=full_assignment,
        lambda_groups=(tuple(sorted(set(full_assignment.values()))),),
        lambda_names=("log_lambda_common",),
    )
    full_beta = primary.result.params.reindex(full_data.parameter_names)
    if full_beta.isna().any():
        raise DataContractError("Canonical Bortle fit cannot initialize nested logit")
    full_null_params = np.concatenate([full_beta.to_numpy(dtype=float), [0.0]])
    full_null_log_likelihood = -_objective_and_gradient(full_data, full_null_params)[0]
    if abs(full_null_log_likelihood - primary.log_likelihood) > 1e-7:
        raise NestedLogitError(
            "Lambda=1 nested likelihood does not reproduce the canonical conditional logit"
        )
    full_nested = _fit_nested_choice_model(
        full_data,
        name="nested_logit_full36_common_lambda",
        beta_start=full_beta.to_numpy(dtype=float),
        lambda_lower=lambda_lower,
        lambda_upper=lambda_upper,
        max_iterations=max_iterations,
        gradient_tolerance=gradient_tolerance,
    )

    availability_frame = primary.frame.loc[
        primary.frame["park_unit"].astype(int).isin(availability_units)
    ].copy()
    availability_chosen = sorted(
        availability_frame.loc[availability_frame["trip"].eq(1), "park_unit"]
        .astype(int)
        .unique()
        .tolist()
    )
    if set(availability_chosen) != set(availability_units):
        raise DataContractError(
            "Every park in the nine-site sensitivity must have an observed choice"
        )
    availability_asc = tuple(availability_chosen[1:])
    free_availability_nests = tuple(
        nest_id
        for nest_id in sorted(set(availability_assignment.values()))
        if sum(nest == nest_id for nest in availability_assignment.values()) > 1
    )
    availability_mnl_data = _make_choice_data(
        availability_frame,
        feature_names=feature_names,
        alternative_constant_park_units=availability_asc,
        nest_assignment=availability_assignment,
        lambda_groups=(),
        lambda_names=(),
    )
    availability_start = primary.result.params.reindex(availability_mnl_data.parameter_names)
    if availability_start.isna().any():
        availability_start = pd.Series(
            np.zeros(availability_mnl_data.n_beta),
            index=availability_mnl_data.parameter_names,
        )
    availability_mnl = _fit_nested_choice_model(
        availability_mnl_data,
        name="conditional_logit_availability9",
        beta_start=availability_start.to_numpy(dtype=float),
        lambda_lower=lambda_lower,
        lambda_upper=lambda_upper,
        max_iterations=max_iterations,
        gradient_tolerance=gradient_tolerance,
    )
    availability_nested_data = _make_choice_data(
        availability_frame,
        feature_names=feature_names,
        alternative_constant_park_units=availability_asc,
        nest_assignment=availability_assignment,
        lambda_groups=tuple((nest,) for nest in free_availability_nests),
        lambda_names=tuple(f"log_lambda_nest_{nest}" for nest in free_availability_nests),
    )
    availability_nested = _fit_nested_choice_model(
        availability_nested_data,
        name="nested_logit_availability9_geographic_k4",
        beta_start=availability_mnl.beta.to_numpy(dtype=float),
        lambda_lower=lambda_lower,
        lambda_upper=lambda_upper,
        max_iterations=max_iterations,
        gradient_tolerance=gradient_tolerance,
    )

    full_support = _nest_support(
        primary.frame,
        full_assignment,
        analysis_scope="full_retained_36_common_lambda_diagnostic",
        free_nests=set(),
    )
    availability_support = _nest_support(
        availability_frame,
        availability_assignment,
        analysis_scope="nine_intercept_site_availability_sensitivity",
        free_nests=set(free_availability_nests),
    )
    support = pd.concat([full_support, availability_support], ignore_index=True)

    site_details = sites[["park_unit", "park_name", "survey_site_lat", "survey_site_lon"]].copy()
    assignment_rows: list[dict[str, Any]] = []
    for scope, assignment in [
        ("full_retained_36_common_lambda_diagnostic", full_assignment),
        ("nine_intercept_site_availability_sensitivity", availability_assignment),
    ]:
        for park_unit, nest_id in sorted(assignment.items()):
            detail = site_details.loc[site_details["park_unit"].eq(park_unit)].iloc[0]
            assignment_rows.append(
                {
                    "analysis_scope": scope,
                    "park_unit": park_unit,
                    "park_name": str(detail["park_name"]),
                    "nest_id": nest_id,
                    "latitude": float(detail["survey_site_lat"]),
                    "longitude": float(detail["survey_site_lon"]),
                    "clustering_rule": "complete linkage on unit-sphere chord distance; K=4",
                }
            )
    assignments = pd.DataFrame(assignment_rows)

    lambda_tests = pd.DataFrame(
        _lambda_test_rows(
            analysis_scope="full_retained_36_common_lambda_diagnostic",
            nested_fit=full_nested,
            null_log_likelihood=full_null_log_likelihood,
        )
        + _lambda_test_rows(
            analysis_scope="nine_intercept_site_availability_sensitivity",
            nested_fit=availability_nested,
            null_log_likelihood=availability_mnl.log_likelihood,
        )
    )
    comparisons = pd.DataFrame(
        _model_comparison_rows(
            analysis_scope="full_retained_36_common_lambda_diagnostic",
            null_name="canonical_conditional_logit_full36",
            null_log_likelihood=full_null_log_likelihood,
            null_parameters=full_data.n_beta,
            nested_fit=full_nested,
        )
        + _model_comparison_rows(
            analysis_scope="nine_intercept_site_availability_sensitivity",
            null_name=availability_mnl.name,
            null_log_likelihood=availability_mnl.log_likelihood,
            null_parameters=availability_mnl.data.n_parameters,
            nested_fit=availability_nested,
        )
    )
    coefficients = pd.DataFrame(
        _coefficient_rows("full_retained_36_common_lambda_diagnostic", "nested_logit", full_nested)
        + _coefficient_rows(
            "nine_intercept_site_availability_sensitivity",
            "conditional_logit",
            availability_mnl,
        )
        + _coefficient_rows(
            "nine_intercept_site_availability_sensitivity",
            "nested_logit",
            availability_nested,
        )
    )
    specified_change_wtp = pd.DataFrame(
        [
            _specified_change_wtp_row(
                "full_retained_36_common_lambda_diagnostic",
                "canonical_conditional_logit",
                primary.frame,
                primary.result.params,
            ),
            _specified_change_wtp_row(
                "full_retained_36_common_lambda_diagnostic",
                "nested_logit_common_lambda",
                full_nested.data.frame,
                full_nested.beta,
            ),
            _specified_change_wtp_row(
                "nine_intercept_site_availability_sensitivity",
                "conditional_logit",
                availability_mnl.data.frame,
                availability_mnl.beta,
            ),
            _specified_change_wtp_row(
                "nine_intercept_site_availability_sensitivity",
                "nested_logit",
                availability_nested.data.frame,
                availability_nested.beta,
            ),
        ]
    )

    result_dir = config.output_path("results_dir")
    write_csv(assignments, result_dir / "nested_logit_nest_assignments.csv")
    write_csv(support, result_dir / "nested_logit_nest_support.csv")
    write_csv(lambda_tests, result_dir / "nested_logit_lambda_tests.csv")
    write_csv(comparisons, result_dir / "nested_logit_model_comparison.csv")
    write_csv(coefficients, result_dir / "nested_logit_coefficients.csv")
    write_csv(
        specified_change_wtp,
        result_dir / "nested_logit_specified_change_wtp_comparison.csv",
    )
    diagnostics = {
        "scope_warning": (
            "The nine-site nested model changes the availability set and must be compared "
            "with its nine-site conditional-logit null, not directly with the 36-site model."
        ),
        "full_choice_support_warning": (
            "Only nine alternatives are ever chosen; the common-lambda full-set fit is a "
            "low-power diagnostic and does not identify separate lambdas for four nests."
        ),
        "welfare_warning": (
            "Specified-change WTP amounts are within-alternative trip-cost-equivalent "
            "comparisons, not systemwide log-sum welfare. "
            "The existing park-by-park accounting does not identify a nested-logit "
            "substitution welfare effect."
        ),
        "full_lambda_equals_one_log_likelihood_difference": abs(
            full_null_log_likelihood - primary.log_likelihood
        ),
        "fits": {
            fit.name: {
                "optimizer": fit.optimizer_result,
                "max_abs_gradient": fit.max_abs_gradient,
                "observed_information": fit.information_diagnostics,
                "covariance": ("choice-set score sandwich with finite correction G/(G-K)"),
            }
            for fit in [full_nested, availability_mnl, availability_nested]
        },
    }
    write_json(diagnostics, result_dir / "nested_logit_diagnostics.json")
    return {
        "full_common_lambda": float(full_nested.lambdas.iloc[0]),
        "full_common_lambda_rum_consistent": bool(full_nested.lambdas.iloc[0] <= 1.0 + 1e-10),
        "availability_free_lambda_count": len(availability_nested.data.lambda_groups),
        "availability_lambdas": {
            name: float(value) for name, value in availability_nested.lambdas.items()
        },
        "output_count": 7,
    }
