"""Deterministic, offline orchestration for the manuscript analysis."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from alan_ces.config import AnalysisConfig
from alan_ces.economics import export_monetary_results
from alan_ces.figures import (
    plot_bortle_distribution_by_site,
    plot_bortle_validation_correlations,
    plot_model_and_values,
    plot_spatiotemporal_bortle_alr,
    plot_welfare_ranges,
)
from alan_ces.models import fit_model_suite, fit_robustness_suite
from alan_ces.nested_logit import run_nested_logit_robustness
from alan_ces.prepare import prepare_model_panel
from alan_ces.report import check_model_regression, preflight, write_run_manifest
from alan_ces.robustness import export_robustness_results
from alan_ces.validation import validate_bortle_proxy
from alan_ces.welfare import calculate_welfare


def reproduce(config: AnalysisConfig) -> dict[str, Any]:
    """Run all frozen-input analyses without contacting external services."""
    started_at_utc = datetime.now(UTC)
    preflight_report = preflight(config)
    preparation = prepare_model_panel(config)
    suite = fit_model_suite(config)
    regression = check_model_regression(config, suite)
    nested_logit = run_nested_logit_robustness(config, suite)
    robustness_suite = fit_robustness_suite(config)
    specified_change_wtp, legacy_diagnostics = export_monetary_results(config, suite)
    validation = validate_bortle_proxy(config)
    monthly_welfare, welfare_totals = calculate_welfare(config, suite)
    robustness = export_robustness_results(
        config, suite, robustness_suite, monthly_welfare
    )
    model_figure = plot_model_and_values(config, suite, specified_change_wtp)
    welfare_figure = plot_welfare_ranges(config, monthly_welfare)
    bortle_distribution_figure = plot_bortle_distribution_by_site(config)
    bortle_validation_figure = plot_bortle_validation_correlations(config, validation)
    spatiotemporal_figure = plot_spatiotemporal_bortle_alr(config)

    result_dir = config.output_path("results_dir")
    output_paths: list[Path] = [
        config.output_path("model_panel"),
        result_dir / "preflight.json",
        result_dir / "preparation_summary.json",
        result_dir / "model_comparison.csv",
        result_dir / "model_coefficients.csv",
        result_dir / "model_diagnostics.json",
        result_dir / "numerical_regression_checks.csv",
        result_dir / "nested_logit_nest_assignments.csv",
        result_dir / "nested_logit_nest_support.csv",
        result_dir / "nested_logit_lambda_tests.csv",
        result_dir / "nested_logit_model_comparison.csv",
        result_dir / "nested_logit_coefficients.csv",
        result_dir / "nested_logit_specified_change_wtp_comparison.csv",
        result_dir / "nested_logit_diagnostics.json",
        result_dir / "specified_change_wtp.csv",
        result_dir / "legacy_consumer_surplus_diagnostic.csv",
        result_dir / "validation_correlations.csv",
        result_dir / "welfare_source_mapping.csv",
        result_dir / "welfare_site_coverage.csv",
        result_dir / "welfare_loss_2021_monthly_sd_shock.csv",
        result_dir / "welfare_loss_2021_target_month_totals.csv",
        result_dir / "welfare_participation_sensitivity.csv",
        result_dir / "welfare_scope_sensitivity.csv",
        result_dir / "welfare_quality_target_improvement_2021_monthly.csv",
        result_dir / "welfare_quality_target_improvement_2021_target_month_totals.csv",
        result_dir / "robustness_model_comparison.csv",
        result_dir / "robustness_model_coefficients.csv",
        result_dir / "robustness_model_diagnostics.json",
        result_dir / "bortle_category_support.csv",
        result_dir / "categorical_bortle_values.csv",
        result_dir / "multi_destination_robustness.csv",
        result_dir / "bortle_weight_sensitivity.csv",
        result_dir / "bortle_construction_diagnostics.csv",
        result_dir / "cloud_rule_sensitivity.csv",
        result_dir / "sample_flow.csv",
        model_figure,
        welfare_figure,
        bortle_distribution_figure,
        bortle_validation_figure,
        spatiotemporal_figure,
    ]
    manifest = write_run_manifest(
        config,
        preflight_report=preflight_report,
        output_paths=output_paths,
        suite=suite,
        started_at_utc=started_at_utc,
    )
    return {
        "status": "completed",
        "analysis_version": config.analysis_version,
        "prepared_rows": preparation.rows,
        "model_count": len(suite.fits),
        "robustness_model_count": len(robustness_suite.fits),
        "robustness": robustness,
        "regression_checks_passed": bool(regression["passed"].all()),
        "nested_logit": nested_logit,
        "monetary_scenarios": len(specified_change_wtp),
        "legacy_diagnostics": len(legacy_diagnostics),
        "validation_targets": len(validation),
        "welfare_park_months": len(monthly_welfare),
        "welfare_totals": welfare_totals.to_dict(orient="records"),
        "figures": [
            str(model_figure.relative_to(config.root)),
            str(welfare_figure.relative_to(config.root)),
            str(bortle_distribution_figure.relative_to(config.root)),
            str(bortle_validation_figure.relative_to(config.root)),
            str(spatiotemporal_figure.relative_to(config.root)),
        ],
        "run_manifest": str(manifest.relative_to(config.root)),
    }
