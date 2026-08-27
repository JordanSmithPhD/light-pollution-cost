"""Release-scope checks for clean notebooks and accidental sensitive output."""

from __future__ import annotations

import csv
import ipaddress
import re
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]

RELEASE_DIRECTORIES = ("src", "config", "tests", "outputs")
TEXT_SUFFIXES = frozenset(
    {
        ".cfg",
        ".cff",
        ".csv",
        ".ini",
        ".ipynb",
        ".json",
        ".lock",
        ".md",
        ".py",
        ".rst",
        ".toml",
        ".txt",
        ".yaml",
        ".yml",
    }
)
ROOT_METADATA_NAMES = frozenset(
    {
        ".gitignore",
        ".python-version",
        "CITATION.cff",
        "LICENSE",
        "Makefile",
        "README.md",
        "pyproject.toml",
        "uv.lock",
    }
)
DATA_DOCUMENTATION = (
    REPOSITORY_ROOT / "data" / "README.md",
    REPOSITORY_ROOT / "data" / "manifest.csv",
)
PUBLIC_VALIDATION_DERIVATIVE = (
    REPOSITORY_ROOT / "data" / "derived" / "gan_vs_proxy_matched.csv"
)
GITIGNORE = REPOSITORY_ROOT / ".gitignore"

GOOGLE_API_KEY = re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")
QUALTRICS_RESPONSE_ID = re.compile(r"\bR_[0-9A-Za-z]{10,}\b")
IPV4_CANDIDATE = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")
COLAB_DRIVE_ROOT = "/" + "content" + "/" + "drive"
COLAB_DRIVE_PATH = re.compile(re.escape(COLAB_DRIVE_ROOT), re.IGNORECASE)
PERSONAL_USERS_ROOT = "/" + "Users" + "/"
PERSONAL_ABSOLUTE_PATH = re.compile(
    re.escape(PERSONAL_USERS_ROOT) + r"[^/\s]+/"
)


def _release_scope_files() -> list[Path]:
    paths: set[Path] = set()

    for directory_name in RELEASE_DIRECTORIES:
        directory = REPOSITORY_ROOT / directory_name
        if not directory.is_dir():
            continue
        paths.update(
            path
            for path in directory.rglob("*")
            if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES
        )

    paths.update(
        path
        for path in REPOSITORY_ROOT.iterdir()
        if path.is_file()
        and (path.name in ROOT_METADATA_NAMES or path.suffix.lower() in TEXT_SUFFIXES)
    )
    paths.update(path for path in DATA_DOCUMENTATION if path.is_file())
    public_data = REPOSITORY_ROOT / "data" / "public"
    if public_data.is_dir():
        paths.update(
            path
            for path in public_data.rglob("*")
            if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES
        )
    return sorted(paths)


def _line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _privacy_findings(path: Path, text: str) -> list[tuple[str, int]]:
    findings: list[tuple[str, int]] = []
    named_patterns = (
        ("Google API key", GOOGLE_API_KEY),
        ("Qualtrics response ID", QUALTRICS_RESPONSE_ID),
        ("absolute Colab Drive path", COLAB_DRIVE_PATH),
        ("personal absolute filesystem path", PERSONAL_ABSOLUTE_PATH),
    )
    for label, pattern in named_patterns:
        findings.extend((label, _line_number(text, match.start())) for match in pattern.finditer(text))

    for match in IPV4_CANDIDATE.finditer(text):
        try:
            ipaddress.IPv4Address(match.group())
        except ipaddress.AddressValueError:
            continue
        findings.append(("IPv4 address", _line_number(text, match.start())))
    return findings


def test_release_scope_contains_no_obvious_credentials_or_respondent_output() -> None:
    files = _release_scope_files()
    assert files, "The release-scope privacy scan did not select any files"

    failures: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        relative_path = path.relative_to(REPOSITORY_ROOT)
        failures.extend(
            f"{relative_path}:{line}: {label}"
            for label, line in _privacy_findings(path, text)
        )

    assert not failures, "Sensitive material found in release scope:\n" + "\n".join(failures)


def test_public_validation_derivative_has_minimal_approved_schema() -> None:
    with PUBLIC_VALIDATION_DERIVATIVE.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader)

    assert header == ["bortle_observed_cont", "sqmreading", "limitingmag"]


def test_intended_release_boundary_ignores_known_restricted_artifacts() -> None:
    rules = {
        line.strip()
        for line in GITIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert {
        "analysis/",
        "data/processed/*",
        "data/raw/*",
        "outputs/tables/preflight.json",
        "outputs/tables/run_manifest.json",
    } <= rules
