"""Reproducible analysis for the ALAN cultural ecosystem services study."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("alan-ces")
except PackageNotFoundError:  # pragma: no cover - source-tree import
    __version__ = "0.3.0"

__all__ = ["__version__"]
