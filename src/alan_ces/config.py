"""Project configuration and path discovery."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ConfigurationError(RuntimeError):
    """Raised when the versioned analysis configuration is invalid."""


def discover_root(start: Path | None = None) -> Path:
    """Find the repository root without relying on the current working directory."""
    configured = os.environ.get("ALAN_CES_ROOT")
    if configured:
        root = Path(configured).expanduser().resolve()
        if not (root / "pyproject.toml").is_file():
            raise ConfigurationError(f"ALAN_CES_ROOT is not a project root: {root}")
        return root

    cursor = (start or Path.cwd()).resolve()
    for candidate in (cursor, *cursor.parents):
        if (candidate / "pyproject.toml").is_file() and (
            candidate / "config" / "analysis.toml"
        ).is_file():
            return candidate
    raise ConfigurationError(
        "Could not locate pyproject.toml and config/analysis.toml. "
        "Run from the repository or set ALAN_CES_ROOT."
    )


@dataclass(frozen=True)
class AnalysisConfig:
    """Resolved versioned configuration."""

    root: Path
    raw: dict[str, Any]

    @property
    def analysis_version(self) -> str:
        return str(self.raw["project"]["analysis_version"])

    def input_path(self, key: str) -> Path:
        return self.root / self.raw["inputs"][key]

    def output_path(self, key: str) -> Path:
        return self.root / self.raw["outputs"][key]

    @property
    def excluded_park_units(self) -> tuple[int, ...]:
        return tuple(int(value) for value in self.raw["model"]["excluded_park_units"])

    @property
    def benchmarks(self) -> dict[str, int | float]:
        return dict(self.raw.get("benchmarks", {}))


def load_config(root: Path | None = None) -> AnalysisConfig:
    resolved_root = discover_root(root)
    config_path = resolved_root / "config" / "analysis.toml"
    with config_path.open("rb") as handle:
        raw = tomllib.load(handle)

    required_sections = {"project", "inputs", "outputs", "model", "welfare"}
    missing = sorted(required_sections - set(raw))
    if missing:
        raise ConfigurationError(f"Missing configuration sections: {', '.join(missing)}")
    return AnalysisConfig(root=resolved_root, raw=raw)
