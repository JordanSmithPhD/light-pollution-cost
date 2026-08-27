"""Focused tests for frozen-input supplemental figure generation."""

from __future__ import annotations

import hashlib
from types import SimpleNamespace

import matplotlib.pyplot as plt
import pandas as pd
import pytest
from PIL import Image

from alan_ces.config import AnalysisConfig
from alan_ces.figures import (
    bortle_site_summary,
    plot_bortle_distribution_by_site,
    plot_bortle_validation_correlations,
    plot_model_and_values,
    plot_spatiotemporal_bortle_alr,
    spatiotemporal_bortle_alr_data,
)
from alan_ces.validation import compute_validation_correlations


def _figure_config(tmp_path) -> AnalysisConfig:
    return AnalysisConfig(
        root=tmp_path,
        raw={
            "inputs": {
                "sky_panel": "sky.csv",
                "alr_panel": "alr.csv",
                "site_locations": "sites.csv",
                "validation_matches": "validation.csv",
            },
            "outputs": {"figures_dir": "figures"},
            "model": {"excluded_park_units": [3]},
            "benchmarks": {"environment_sites": 3},
        },
    )


def _write_figure_inputs(
    tmp_path,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    sky = pd.DataFrame(
        {
            "park_unit": [1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3],
            "date_utc": pd.date_range("2021-04-01", periods=4).tolist() * 3,
            "bortle_observed_class": [1, 2, 3, 4, 4, 5, 6, 7, 8, 8, 9, 9],
            "bortle_observed_cont": [1.0, 2.0, 3.0, 4.0, 4.0, 5.0, 6.0, 7.0, 8.0, 8.0, 9.0, 9.0],
        }
    )
    sites = pd.DataFrame(
        {
            "park_unit": [1, 2, 3],
            "park_name": ["Dark_National_Park", "Bright_State_Park", "Excluded_Park"],
        }
    )
    validation = pd.DataFrame(
        {
            "bortle_observed_cont": [1, 2, 3, 4, 5, 6, 7, 8, 9],
            "sqmreading": [22.0, 21.8, 21.4, 21.0, 20.4, 19.9, 19.2, 18.4, 17.7],
            "limitingmag": [6.0, 4.0, 5.0, 3.0, 6.0, 2.0, 5.0, 4.0, 3.0],
        }
    )
    alr = pd.DataFrame(
        {
            "park_unit": [1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3],
            "survey_date": pd.date_range("2021-04-01", periods=4).tolist() * 3,
            "alr_mean_all_sky_calibrated": [
                0.1,
                0.2,
                0.3,
                0.4,
                1.0,
                1.1,
                1.2,
                1.3,
                2.0,
                2.1,
                2.2,
                2.3,
            ],
        }
    )
    sky.to_csv(tmp_path / "sky.csv", index=False)
    alr.to_csv(tmp_path / "alr.csv", index=False)
    sites.to_csv(tmp_path / "sites.csv", index=False)
    validation.to_csv(tmp_path / "validation.csv", index=False)
    return sky, alr, sites, validation


def test_bortle_site_summary_is_ordered_by_median_and_excludes_configured_site(
    tmp_path,
) -> None:
    sky, _, sites, _ = _write_figure_inputs(tmp_path)
    sky.loc[(sky["park_unit"].eq(1)) & (sky["bortle_observed_class"].eq(4)), [
        "bortle_observed_class",
        "bortle_observed_cont",
    ]] = [9, 9]

    summary = bortle_site_summary(sky, sites, excluded_park_units=(3,))

    assert summary["park_unit"].tolist() == [1, 2]
    assert summary["n"].tolist() == [3, 4]
    assert summary["median"].tolist() == pytest.approx([2.0, 5.5])
    assert summary["first_quartile"].tolist() == pytest.approx([1.5, 4.75])
    assert summary["third_quartile"].tolist() == pytest.approx([2.5, 6.25])
    assert summary["maximum"].tolist() == pytest.approx([3.0, 7.0])
    assert summary["site_label"].tolist() == ["Dark NP", "Bright SP"]


def test_model_figure_uses_bold_panel_titles_and_wrapped_y_labels(
    tmp_path, monkeypatch
) -> None:
    def fit(name: str, sky_term: str) -> SimpleNamespace:
        terms = ["log_t_cost_z", "tmin_z", "prcp_z", "wspd_z", sky_term]
        return SimpleNamespace(
            name=name,
            result=SimpleNamespace(
                params=pd.Series([-0.5, 0.1, -0.2, -0.3, -0.6], index=terms),
                bse=pd.Series([0.05, 0.04, 0.06, 0.07, 0.08], index=terms),
            ),
        )

    suite = {
        "alr": fit("alr", "alr_mean_all_sky_calibrated_z"),
        "bortle_residual": fit("bortle_residual", "bortle_observed_cont_z"),
    }
    scenarios = [
        "minimum temperature +1 C",
        "precipitation reduced to zero",
        "wind speed -5 km/h",
        "calibrated mean all-sky ALR -0.1",
        "Bortle index -1 class",
    ]
    specified_change_wtp = pd.DataFrame(
        [
            {
                "model": model,
                "scenario": scenario,
                "specified_change_wtp_usd_per_chosen_trip": value,
            }
            for model in suite
            for value, scenario in enumerate(scenarios, start=10)
        ]
    )
    config = AnalysisConfig(
        root=tmp_path,
        raw={"outputs": {"figures_dir": "figures"}},
    )
    captured: dict[str, object] = {}
    original_close = plt.close
    monkeypatch.setattr(plt, "close", lambda figure: captured.update(figure=figure))

    plot_model_and_values(config, suite, specified_change_wtp)

    figure = captured["figure"]
    axes = figure.axes
    assert [axis.get_title() for axis in axes] == [
        "A. ALR\nStandardized coefficients",
        "B. ALR\nWTP for specified changes",
        "C. Bortle\nStandardized coefficients",
        "D. Bortle\nWTP for specified changes",
    ]
    assert all(axis.title.get_fontweight() == "bold" for axis in axes)
    assert axes[1].get_xlabel() == "Implied WTP (2021 USD per chosen trip)"
    assert axes[3].get_xlabel() == "Implied WTP (2021 USD per chosen trip)"
    assert all(any("\n" in tick.get_text() for tick in axis.get_yticklabels()) for axis in axes)
    assert not any(
        text.get_text() in {"A", "B", "C", "D"}
        for axis in axes
        for text in axis.texts
    )
    original_close(figure)


def test_spatiotemporal_data_uses_non_class_9_site_medians(tmp_path) -> None:
    sky, alr, sites, _ = _write_figure_inputs(tmp_path)
    sky.loc[sky["park_unit"].eq(1), "bortle_observed_cont"] = [1.0, 2.0, 8.0, 9.0]
    sky.loc[sky["park_unit"].eq(1), "bortle_observed_class"] = [1, 2, 8, 9]
    sky.loc[sky["park_unit"].eq(2), "bortle_observed_cont"] = [4.0, 4.0, 4.0, 4.0]
    sky.loc[sky["park_unit"].eq(2), "bortle_observed_class"] = [4, 4, 4, 4]

    nightly, summary = spatiotemporal_bortle_alr_data(sky, alr, sites, excluded_park_units=(3,))

    assert summary["park_unit"].tolist() == [1, 2]
    assert summary["bortle_median"].tolist() == pytest.approx([2.0, 4.0])
    assert summary["bortle_non_class_9_n"].tolist() == [3, 4]
    assert summary["alr_median"].tolist() == pytest.approx([0.25, 1.15])
    site_1 = nightly.loc[nightly["park_unit"].eq(1)]
    site_2 = nightly.loc[nightly["park_unit"].eq(2)]
    assert site_1["bortle_observed_cont"].tolist() == pytest.approx([1.0, 2.0, 8.0, 9.0])
    assert site_1["bortle_plot_cont"].tolist() == pytest.approx([1.0, 2.0, 8.0, 2.0])
    assert site_2["bortle_plot_cont"].tolist() == pytest.approx([4.0, 4.0, 4.0, 4.0])
    assert nightly.groupby("park_unit").size().to_dict() == {1: 4, 2: 4}
    assert nightly["site_order"].tolist() == [0, 0, 0, 0, 1, 1, 1, 1]


def test_supplemental_figure_functions_write_readable_pngs(tmp_path) -> None:
    _, _, _, validation = _write_figure_inputs(tmp_path)
    config = _figure_config(tmp_path)
    statistics = compute_validation_correlations(validation)

    distribution = plot_bortle_distribution_by_site(config)
    diagnostic = plot_bortle_validation_correlations(config, statistics)
    spatiotemporal = plot_spatiotemporal_bortle_alr(config)

    assert distribution.name == "bortle_index_distribution_by_site.png"
    assert diagnostic.name == "bortle_proxy_validation_correlations.png"
    assert spatiotemporal.name == "spatiotemporal_bortle_alr.png"
    for output in [distribution, diagnostic, spatiotemporal]:
        assert output.is_file()
        with Image.open(output) as image:
            assert image.format == "PNG"
            assert image.height > 500
            assert image.width > 500


def test_spatiotemporal_figure_materializes_checksum_pinned_archive(tmp_path) -> None:
    archived_bytes = b"authoritative original Figure 3"
    archived = tmp_path / "original-figure-3.png"
    archived.write_bytes(archived_bytes)
    config = _figure_config(tmp_path)
    config.raw["figure3"] = {
        "archived_source": archived.name,
        "sha256": hashlib.sha256(archived_bytes).hexdigest(),
    }

    output = plot_spatiotemporal_bortle_alr(config)

    assert output.read_bytes() == archived_bytes
