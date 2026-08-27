"""Preflight, numerical regression, and machine-readable run reporting."""

from __future__ import annotations

import importlib.metadata
import platform
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from alan_ces.config import AnalysisConfig
from alan_ces.io import (
    DataContractError,
    assert_materialized,
    read_csv,
    sha256_file,
    write_csv,
    write_json,
)
from alan_ces.prepare import filter_affirmative_consent

if TYPE_CHECKING:
    from alan_ces.models import ModelSuite

INPUT_CONTRACTS = {
    "restricted_survey_panel": ["respondent_id", "consent", "park_unit", "trip"],
    "sky_panel": ["park_unit", "date_utc", "bortle_observed_cont"],
    "alr_panel": ["park_unit", "survey_date", "alr_mean_all_sky_calibrated"],
    "site_locations": ["park_name", "park_unit"],
    "nps_visitation": ["unit_label", "Year", "Month", "RecreationVisitors"],
    "state_visitation": ["park_name", "Year", "Month", "RecreationVisitors"],
    "validation_matches": ["bortle_observed_cont", "sqmreading", "limitingmag"],
}


def _benchmark(actual: int, expected: int | float | None, label: str) -> dict[str, Any]:
    passed = expected is None or actual == int(expected)
    if not passed:
        raise DataContractError(f"{label}: expected {int(expected):,}, observed {actual:,}")
    return {"label": label, "actual": actual, "expected": expected, "passed": passed}


def preflight(config: AnalysisConfig, *, write_report: bool = True) -> dict[str, Any]:
    """Verify that the frozen inputs are local, documented, and internally coherent."""
    input_hashes: dict[str, str] = {}
    for key, columns in INPUT_CONTRACTS.items():
        path = config.input_path(key)
        assert_materialized(path)
        read_csv(path, required_columns=columns, nrows=0)
        input_hashes[key] = sha256_file(path)

    manifest_path = config.root / "data" / "manifest.csv"
    manifest = read_csv(manifest_path, required_columns=["path", "access", "sha256"])
    documented_paths = set(manifest["path"].astype(str))
    undocumented = [
        str(config.input_path(key).relative_to(config.root))
        for key in INPUT_CONTRACTS
        if str(config.input_path(key).relative_to(config.root)) not in documented_paths
    ]
    if undocumented:
        raise DataContractError(f"Inputs absent from data/manifest.csv: {', '.join(undocumented)}")

    manifest_hashes = {
        str(row.path): str(row.sha256).strip().lower()
        for row in manifest.itertuples(index=False)
        if pd.notna(row.sha256) and str(row.sha256).strip()
    }
    checksum_checks: list[dict[str, Any]] = []
    for key, actual in input_hashes.items():
        relative = str(config.input_path(key).relative_to(config.root))
        expected = manifest_hashes.get(relative)
        passed = expected is None or actual == expected
        checksum_checks.append(
            {"input": key, "path": relative, "actual": actual, "expected": expected, "passed": passed}
        )
        if not passed:
            raise DataContractError(
                f"Checksum mismatch for {relative}: expected {expected}, observed {actual}"
            )

    source_panel = read_csv(
        config.input_path("restricted_survey_panel"),
        usecols=["respondent_id", "consent", "park_unit", "trip"],
    )
    panel, consent_summary = filter_affirmative_consent(source_panel)
    sky = read_csv(
        config.input_path("sky_panel"),
        usecols=["park_unit", "date_utc"],
    )
    sky_dates = pd.to_datetime(sky["date_utc"], errors="coerce")
    if sky_dates.isna().any():
        raise DataContractError("The night-visibility panel contains invalid dates")

    benchmarks = config.benchmarks
    invariants = [
        _benchmark(
            len(source_panel), benchmarks.get("source_panel_rows"), "source choice-panel rows"
        ),
        _benchmark(
            source_panel["respondent_id"].nunique(),
            benchmarks.get("source_panel_respondents"),
            "source choice-panel respondents",
        ),
        _benchmark(
            int(pd.to_numeric(source_panel["trip"], errors="coerce").sum()),
            benchmarks.get("source_panel_chosen_rows"),
            "source choice-panel chosen rows",
        ),
        _benchmark(len(panel), benchmarks.get("panel_rows"), "choice-panel rows"),
        _benchmark(
            panel["respondent_id"].nunique(),
            benchmarks.get("panel_respondents"),
            "choice-panel respondents",
        ),
        _benchmark(
            panel["park_unit"].nunique(),
            benchmarks.get("panel_alternatives"),
            "choice-panel alternatives",
        ),
        _benchmark(
            int(pd.to_numeric(panel["trip"], errors="coerce").sum()),
            benchmarks.get("panel_chosen_rows"),
            "choice-panel chosen rows",
        ),
        _benchmark(len(sky), benchmarks.get("environment_rows"), "environment rows"),
        _benchmark(
            sky["park_unit"].nunique(),
            benchmarks.get("environment_sites"),
            "environment sites",
        ),
        _benchmark(
            sky_dates.nunique(),
            benchmarks.get("environment_days"),
            "environment days",
        ),
    ]
    source_choice_counts = pd.to_numeric(source_panel["trip"], errors="coerce").groupby(
        source_panel["respondent_id"]
    ).sum()
    if not source_choice_counts.eq(1).all():
        raise DataContractError("The source panel does not contain exactly one choice per respondent")
    choice_counts = pd.to_numeric(panel["trip"], errors="coerce").groupby(
        panel["respondent_id"]
    ).sum()
    if not choice_counts.eq(1).all():
        raise DataContractError("The retained panel does not contain exactly one choice per respondent")

    payload = {
        "status": "passed",
        "analysis_version": config.analysis_version,
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "invariants": invariants,
        "checksums": checksum_checks,
        "privacy_boundary": {
            "restricted_input": str(
                config.input_path("restricted_survey_panel").relative_to(config.root)
            ),
            "generated_panel": str(config.output_path("model_panel").relative_to(config.root)),
            "generated_panel_is_ignored_pending_disclosure_review": True,
            "affirmative_consent_filter_applied": True,
            "excluded_nonaffirmative_rows": consent_summary[
                "excluded_nonaffirmative_rows"
            ],
            "excluded_nonaffirmative_respondents": consent_summary[
                "excluded_nonaffirmative_respondents"
            ],
        },
    }
    if write_report:
        write_json(payload, config.output_path("results_dir") / "preflight.json")
    return payload


def check_model_regression(config: AnalysisConfig, suite: ModelSuite) -> pd.DataFrame:
    """Compare current estimates with versioned legacy numerical targets."""
    settings = config.raw.get("regression_benchmarks", {})
    tolerance = float(settings.get("coefficient_tolerance", 0.02))
    likelihood_tolerance = float(settings.get("log_likelihood_tolerance", 0.15))
    strict = bool(settings.get("strict", True))
    rows: list[dict[str, Any]] = []

    for model_name, targets in settings.get("models", {}).items():
        if model_name not in suite.fits:
            raise DataContractError(f"Regression benchmark references unknown model {model_name}")
        fit = suite[model_name]
        expected_ll = float(targets["log_likelihood"])
        ll_difference = abs(fit.log_likelihood - expected_ll)
        rows.append(
            {
                "model": model_name,
                "quantity": "log_likelihood",
                "expected": expected_ll,
                "actual": fit.log_likelihood,
                "absolute_difference": ll_difference,
                "tolerance": likelihood_tolerance,
                "passed": ll_difference <= likelihood_tolerance,
            }
        )
        for term, expected in targets.get("coefficients", {}).items():
            if term not in fit.result.params:
                raise DataContractError(f"{model_name} benchmark term is absent: {term}")
            actual = float(fit.result.params[term])
            difference = abs(actual - float(expected))
            rows.append(
                {
                    "model": model_name,
                    "quantity": term,
                    "expected": float(expected),
                    "actual": actual,
                    "absolute_difference": difference,
                    "tolerance": tolerance,
                    "passed": difference <= tolerance,
                }
            )

    frame = pd.DataFrame(rows)
    write_csv(frame, config.output_path("results_dir") / "numerical_regression_checks.csv")
    failures = frame.loc[~frame["passed"]] if not frame.empty else frame
    if strict and not failures.empty:
        summary = "; ".join(
            f"{row.model}/{row.quantity}: {row.actual:.4f} vs {row.expected:.4f}"
            for row in failures.itertuples(index=False)
        )
        raise DataContractError(f"Numerical regression checks failed: {summary}")
    return frame


def write_run_manifest(
    config: AnalysisConfig,
    *,
    preflight_report: dict[str, Any],
    output_paths: list[Path],
    suite: ModelSuite,
    started_at_utc: datetime,
) -> Path:
    """Record exact inputs, software versions, assumptions, and output hashes."""
    packages = {}
    for package in ["alan-ces", "numpy", "pandas", "scipy", "statsmodels", "matplotlib"]:
        try:
            packages[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            packages[package] = "not installed"

    input_records = []
    for key in INPUT_CONTRACTS:
        path = config.input_path(key)
        input_records.append(
            {
                "key": key,
                "path": str(path.relative_to(config.root)),
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
        )
    output_records = []
    for path in sorted(set(output_paths)):
        if path.is_file():
            output_records.append(
                {
                    "path": str(path.relative_to(config.root)),
                    "sha256": sha256_file(path),
                    "bytes": path.stat().st_size,
                }
            )

    commit_process = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=config.root,
        check=False,
        capture_output=True,
        text=True,
    )
    repository_commit = commit_process.stdout.strip() if commit_process.returncode == 0 else None
    completed_at_utc = datetime.now(UTC)
    payload = {
        "analysis_version": config.analysis_version,
        "started_at_utc": started_at_utc.isoformat(),
        "completed_at_utc": completed_at_utc.isoformat(),
        "duration_seconds": (completed_at_utc - started_at_utc).total_seconds(),
        "upstream_repository": config.raw["project"]["upstream_repository"],
        "upstream_audit_commit": config.raw["project"]["upstream_audit_commit"],
        "repository_commit": repository_commit,
        "repository_commit_status": (
            "recorded" if repository_commit is not None else "unavailable_not_a_git_working_tree"
        ),
        "command": "uv run alan-ces reproduce",
        "python": sys.version,
        "platform": platform.platform(),
        "packages": packages,
        "config_sha256": sha256_file(config.root / "config" / "analysis.toml"),
        "uv_lock_sha256": sha256_file(config.root / "uv.lock"),
        "explicit_assumptions": {
            "excluded_park_units": list(config.excluded_park_units),
            "figure3": config.raw.get("figure3", {}),
            "alternative_constant_policy": config.raw["model"][
                "alternative_constant_policy"
            ],
            "nested_logit": config.raw.get("nested_logit", {}),
            "welfare": config.raw["welfare"],
        },
        "preflight_status": preflight_report["status"],
        "model_diagnostics": {
            name: {
                "converged": fit.converged,
                "optimizer": fit.optimizer,
                "max_abs_gradient": fit.max_abs_gradient,
                "observed_information": fit.information_diagnostics,
                "warnings": sorted(set(fit.warnings)),
            }
            for name, fit in suite.fits.items()
        },
        "inputs": input_records,
        "outputs": output_records,
    }
    path = config.output_path("results_dir") / "run_manifest.json"
    write_json(payload, path)
    return path
