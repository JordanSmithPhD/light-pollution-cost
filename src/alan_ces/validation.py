"""Frozen association check for the Bortle proxy and Globe at Night data."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import pearsonr

from alan_ces.config import AnalysisConfig
from alan_ces.io import DataContractError, read_csv, write_csv

PROXY_COLUMN = "bortle_observed_cont"
TARGET_COLUMNS = ("sqmreading", "limitingmag")
REQUIRED_COLUMNS = (PROXY_COLUMN, *TARGET_COLUMNS)
TARGET_SENTINELS = frozenset({-9999.0})


@dataclass(frozen=True)
class TargetContract:
    """Plausible open interval for a Globe at Night validation target."""

    minimum_exclusive: float
    maximum_inclusive: float


TARGET_CONTRACTS = {
    # Sky Quality Meter readings are magnitudes per square arcsecond. Values at
    # or below zero and values above 30 are not physically plausible here.
    "sqmreading": TargetContract(minimum_exclusive=0.0, maximum_inclusive=30.0),
    # Globe at Night naked-eye limiting-magnitude categories occupy the positive
    # 1--7 range. Nine is a deliberately generous upper contract boundary.
    "limitingmag": TargetContract(minimum_exclusive=0.0, maximum_inclusive=9.0),
}


def _numeric_proxy(frame: pd.DataFrame) -> pd.Series:
    source = frame[PROXY_COLUMN]
    proxy = pd.to_numeric(source, errors="coerce")
    malformed = source.notna() & proxy.isna()
    if malformed.any():
        examples = source.loc[malformed].astype(str).head(5).tolist()
        raise DataContractError(f"{PROXY_COLUMN} contains nonnumeric values: {examples}")

    finite = proxy.dropna()
    if finite.empty:
        raise DataContractError(f"{PROXY_COLUMN} contains no numeric observations")
    if not np.isfinite(finite).all():
        raise DataContractError(f"{PROXY_COLUMN} contains nonfinite observations")
    outside = ~finite.between(1.0, 9.0, inclusive="both")
    if outside.any():
        examples = finite.loc[outside].head(5).tolist()
        raise DataContractError(f"{PROXY_COLUMN} must lie on the 1--9 scale; observed {examples}")
    return proxy


def _valid_pairs(proxy: pd.Series, target_source: pd.Series, target_name: str) -> pd.DataFrame:
    """Coerce a target and retain finite, physically plausible paired values."""
    target = pd.to_numeric(target_source, errors="coerce")
    contract = TARGET_CONTRACTS[target_name]
    valid_target = (
        target.notna()
        & np.isfinite(target)
        & ~target.isin(TARGET_SENTINELS)
        & target.gt(contract.minimum_exclusive)
        & target.le(contract.maximum_inclusive)
    )
    pairs = pd.DataFrame({"proxy": proxy, "target": target}).loc[valid_target]
    pairs = pairs.dropna(subset=["proxy", "target"])

    if len(pairs) < 3:
        raise DataContractError(
            f"Validation target {target_name} has only {len(pairs)} valid paired "
            "observations; at least 3 are required"
        )
    if pairs["proxy"].nunique(dropna=True) < 2:
        raise DataContractError(f"Validation proxy is constant for target {target_name}")
    if pairs["target"].nunique(dropna=True) < 2:
        raise DataContractError(f"Validation target {target_name} is constant")
    return pairs


def validation_pairs(frame: pd.DataFrame, target_name: str) -> pd.DataFrame:
    """Return the exact filtered pairs consumed by a named validation target."""
    if target_name not in TARGET_COLUMNS:
        raise DataContractError(f"Unsupported validation target: {target_name}")
    missing = sorted({PROXY_COLUMN, target_name} - set(frame.columns))
    if missing:
        raise DataContractError(f"Validation data is missing columns: {', '.join(missing)}")
    return _valid_pairs(_numeric_proxy(frame), frame[target_name], target_name)


def compute_validation_correlations(frame: pd.DataFrame) -> pd.DataFrame:
    """Compute two-sided Pearson correlations for the two approved targets only."""
    missing = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing:
        raise DataContractError(f"Validation data is missing columns: {', '.join(missing)}")
    if frame.empty:
        raise DataContractError("Validation data contains no observations")

    proxy = _numeric_proxy(frame)
    rows: list[dict[str, int | float | str]] = []
    for target_name in TARGET_COLUMNS:
        pairs = _valid_pairs(proxy, frame[target_name], target_name)
        result = pearsonr(
            pairs["proxy"].to_numpy(),
            pairs["target"].to_numpy(),
            alternative="two-sided",
        )
        rows.append(
            {
                "proxy": PROXY_COLUMN,
                "target": target_name,
                "n": int(len(pairs)),
                "pearson_r": float(result.statistic),
                "p_value_two_sided": float(result.pvalue),
            }
        )

    return pd.DataFrame(
        rows,
        columns=["proxy", "target", "n", "pearson_r", "p_value_two_sided"],
    )


def validate_bortle_proxy(config: AnalysisConfig) -> pd.DataFrame:
    """Read the frozen match, compute correlations, and export the result table."""
    frame = read_csv(
        config.input_path("validation_matches"),
        required_columns=REQUIRED_COLUMNS,
        usecols=REQUIRED_COLUMNS,
        low_memory=False,
    )
    results = compute_validation_correlations(frame)
    output_path = config.output_path("results_dir") / "validation_correlations.csv"
    write_csv(results, output_path)
    return results
