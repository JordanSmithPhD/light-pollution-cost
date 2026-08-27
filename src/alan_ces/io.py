"""Fail-fast input contracts and immutable output helpers."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pandas as pd


class DataContractError(RuntimeError):
    """Raised when an input violates a documented data contract."""


def assert_materialized(path: Path) -> None:
    """Reject missing and cloud-placeholder files before a read can hang.

    Google Drive File Provider placeholders on macOS report a positive logical
    size but zero allocated blocks. Sparse files are not expected among the CSV
    inputs, so this is an intentional fail-safe for this project.
    """
    if not path.is_file():
        raise DataContractError(f"Required input is missing: {path}")
    stat_result = path.stat()
    if stat_result.st_size > 0 and getattr(stat_result, "st_blocks", 1) == 0:
        raise DataContractError(
            f"Required input is a cloud-only placeholder: {path}. "
            "Make it available offline before rerunning."
        )


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    assert_materialized(path)
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_csv(
    path: Path,
    *,
    required_columns: Iterable[str] = (),
    usecols: Iterable[str] | None = None,
    **kwargs: Any,
) -> pd.DataFrame:
    assert_materialized(path)
    try:
        frame = pd.read_csv(path, usecols=usecols, **kwargs)
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        raise DataContractError(f"Could not read {path}: {exc}") from exc
    missing = sorted(set(required_columns) - set(frame.columns))
    if missing:
        raise DataContractError(f"{path} is missing columns: {', '.join(missing)}")
    return frame


def assert_unique(frame: pd.DataFrame, columns: list[str], label: str) -> None:
    duplicates = frame.duplicated(columns, keep=False)
    if duplicates.any():
        sample = frame.loc[duplicates, columns].head(5).to_dict(orient="records")
        raise DataContractError(f"{label} has duplicate keys {columns}: {sample}")


def write_csv(frame: pd.DataFrame, path: Path, *, index: bool = False) -> None:
    """Atomically write a generated CSV without modifying source inputs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".csv", prefix=f".{path.name}.", dir=path.parent, delete=False
    ) as handle:
        temporary = Path(handle.name)
        frame.to_csv(handle, index=index)
    os.replace(temporary, path)


def write_json(payload: Mapping[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", prefix=f".{path.name}.", dir=path.parent, delete=False
    ) as handle:
        temporary = Path(handle.name)
        json.dump(payload, handle, indent=2, sort_keys=True, default=str)
        handle.write("\n")
    os.replace(temporary, path)
