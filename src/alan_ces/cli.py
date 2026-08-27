"""Command-line interface for the manuscript analysis."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from alan_ces.config import load_config


def _print(payload: Any) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="alan-ces",
        description="Offline reproducibility pipeline for the ALAN/CES article",
    )
    parser.add_argument(
        "--root",
        type=Path,
        help="Repository root (normally discovered from the current directory)",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preflight", help="Check inputs, hashes, schemas, and invariants")
    commands.add_parser("prepare", help="Create the analysis-minimal controlled panel")
    commands.add_parser("fit", help="Fit and regression-check the model suite")
    commands.add_parser("validate", help="Recalculate frozen proxy validation statistics")
    commands.add_parser("reproduce", help="Run the complete frozen-input analysis")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        config = load_config(args.root)
        if args.command == "preflight":
            from alan_ces.report import preflight

            report = preflight(config)
            _print(
                {
                    "status": report["status"],
                    "analysis_version": report["analysis_version"],
                    "invariants": report["invariants"],
                    "report": "outputs/tables/preflight.json",
                }
            )
        elif args.command == "prepare":
            from alan_ces.prepare import prepare_model_panel

            _print(asdict(prepare_model_panel(config)))
        elif args.command == "fit":
            from alan_ces.models import fit_model_suite
            from alan_ces.report import check_model_regression

            suite = fit_model_suite(config)
            checks = check_model_regression(config, suite)
            _print(
                {
                    "status": "completed",
                    "models": len(suite.fits),
                    "regression_checks_passed": bool(checks["passed"].all()),
                }
            )
        elif args.command == "validate":
            from alan_ces.validation import validate_bortle_proxy

            _print(validate_bortle_proxy(config).to_dict(orient="records"))
        elif args.command == "reproduce":
            from alan_ces.pipeline import reproduce

            _print(reproduce(config))
        return 0
    except Exception as exc:
        print(f"alan-ces: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
