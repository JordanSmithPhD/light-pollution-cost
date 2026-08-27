"""Tests for the geographic nested-logit robustness diagnostics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scipy.special import logsumexp

from alan_ces.nested_logit import (
    AVAILABILITY_K4_MEMBERS,
    FULL_K4_MEMBERS,
    NestedChoiceData,
    _nest_support,
    _objective_and_gradient,
    derive_geographic_nests,
    nested_probabilities,
)


def _choice_data(*, lambda_groups: tuple[tuple[int, ...], ...] = ((1, 2),)) -> NestedChoiceData:
    frame = pd.DataFrame(
        {
            "choice_set_id": [1, 1, 1, 1, 2, 2, 2, 2],
            "park_unit": [1, 2, 3, 4, 1, 2, 3, 4],
            "trip": [1, 0, 0, 0, 0, 0, 1, 0],
        }
    )
    design = np.array(
        [
            [0.2, 1.0],
            [-0.4, 0.0],
            [0.7, 1.0],
            [0.1, 0.0],
            [-0.2, 1.0],
            [0.3, 0.0],
            [0.9, 1.0],
            [-0.5, 0.0],
        ]
    )
    return NestedChoiceData(
        frame=frame,
        design=design,
        parameter_names=("attribute", "park_effect"),
        chosen=frame["trip"].to_numpy(dtype=int),
        park_units=frame["park_unit"].to_numpy(dtype=int),
        nest_ids=np.array([1, 1, 2, 2, 1, 1, 2, 2]),
        group_indices=(np.arange(0, 4), np.arange(4, 8)),
        lambda_groups=lambda_groups,
        lambda_names=tuple(f"log_lambda_{index}" for index in range(len(lambda_groups))),
    )


def test_lambda_one_reproduces_multinomial_logit_probabilities() -> None:
    data = _choice_data()
    beta = np.array([-0.6, 0.35])
    nested = nested_probabilities(data, np.r_[beta, 0.0])

    expected = np.empty(len(data.frame))
    utility = data.design @ beta
    for indices in data.group_indices:
        expected[indices] = np.exp(utility[indices] - logsumexp(utility[indices]))

    assert nested == pytest.approx(expected, abs=1e-12)
    objective, _ = _objective_and_gradient(data, np.r_[beta, 0.0])
    direct_log_likelihood = np.log(expected[data.chosen == 1]).sum()
    assert -objective == pytest.approx(direct_log_likelihood, abs=1e-12)


def test_nested_probabilities_sum_to_one_with_nest_specific_lambdas() -> None:
    data = _choice_data(lambda_groups=((1,), (2,)))
    probabilities = nested_probabilities(data, np.array([-0.6, 0.35, np.log(0.45), np.log(0.8)]))

    for indices in data.group_indices:
        assert probabilities[indices].sum() == pytest.approx(1.0, abs=1e-12)
        assert (probabilities[indices] > 0).all()


def test_nested_analytic_score_matches_central_difference() -> None:
    data = _choice_data(lambda_groups=((1,), (2,)))
    params = np.array([-0.6, 0.35, np.log(0.45), np.log(0.8)])
    _, analytic = _objective_and_gradient(data, params)
    numerical = np.empty_like(params)
    for index in range(len(params)):
        step = 1e-6
        higher = params.copy()
        lower = params.copy()
        higher[index] += step
        lower[index] -= step
        numerical[index] = (
            _objective_and_gradient(data, higher)[0] - _objective_and_gradient(data, lower)[0]
        ) / (2 * step)

    assert analytic == pytest.approx(numerical, rel=1e-6, abs=1e-7)


def test_frozen_nests_are_disjoint_and_cover_the_intended_choice_sets() -> None:
    full = [park for nest in FULL_K4_MEMBERS for park in nest]
    availability = [park for nest in AVAILABILITY_K4_MEMBERS for park in nest]

    assert len(FULL_K4_MEMBERS) == 4
    assert len(full) == len(set(full)) == 36
    assert set(full) == set(range(1, 37))
    assert len(AVAILABILITY_K4_MEMBERS) == 4
    assert len(availability) == len(set(availability)) == 9
    assert set(availability) == {1, 2, 3, 4, 5, 6, 7, 8, 10}


def test_geographic_nests_depend_only_on_coordinates() -> None:
    sites = pd.DataFrame(
        {
            "park_unit": [1, 2, 3, 4, 5, 6],
            "survey_site_lat": [40.0, 40.1, 39.9, 35.0, 35.1, 34.9],
            "survey_site_lon": [-115.0, -114.9, -115.1, -105.0, -105.1, -104.9],
            "chosen": [100, 0, 5, 0, 80, 2],
        }
    )

    first = derive_geographic_nests(sites, (1, 2, 3, 4, 5, 6), nest_count=2)
    sites["chosen"] = [0, 900, 0, 400, 0, 0]
    second = derive_geographic_nests(sites, (1, 2, 3, 4, 5, 6), nest_count=2)

    assert first == second
    assert {first[1], first[2], first[3]} == {first[1]}
    assert {first[4], first[5], first[6]} == {first[4]}
    assert first[1] != first[4]


def test_nest_support_flags_zero_choice_and_singleton_nests() -> None:
    frame = pd.DataFrame(
        {
            "choice_set_id": [1, 1, 1, 2, 2, 2],
            "park_unit": [1, 2, 3, 1, 2, 3],
            "trip": [1, 0, 0, 0, 1, 0],
        }
    )
    support = _nest_support(
        frame,
        {1: 1, 2: 1, 3: 2},
        analysis_scope="fixture",
        free_nests={1},
    ).set_index("nest_id")

    assert support.loc[1, "chosen_alternative_count"] == 2
    assert support.loc[1, "identification_status"] == "free_nest_specific_lambda"
    assert support.loc[2, "observed_choice_count"] == 0
    assert support.loc[2, "identification_status"] == "singleton_lambda_fixed_at_1"
