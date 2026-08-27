"""Release-scope checks for clean notebooks and accidental sensitive output."""

from __future__ import annotations

import csv
import ipaddress
import json
import re
from pathlib import Path

import nbformat
import pytest

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
REPRODUCTION_NOTEBOOK = REPOSITORY_ROOT / "notebooks" / "reproduce_manuscript.ipynb"

RELEASE_DIRECTORIES = ("src", "config", "docs", "tests", "notebooks")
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
        ".env.example",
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
PUBLIC_MANUSCRIPT_FILES = (
    REPOSITORY_ROOT / "manuscript" / "cas-dc-sample.tex",
    REPOSITORY_ROOT / "manuscript" / "cas-dc-sample-marked.tex",
    REPOSITORY_ROOT / "manuscript" / "gec-bibliography.bib",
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
    paths.update(path for path in PUBLIC_MANUSCRIPT_FILES if path.is_file())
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


def test_reproduction_notebook_is_valid_and_output_free() -> None:
    if not REPRODUCTION_NOTEBOOK.exists():
        pytest.skip("The public reproduction notebook has not been created yet")

    raw_notebook = REPRODUCTION_NOTEBOOK.read_text(encoding="utf-8")
    try:
        payload = json.loads(raw_notebook)
    except json.JSONDecodeError as exc:
        pytest.fail(f"Reproduction notebook is not valid JSON: {exc}")

    notebook = nbformat.from_dict(payload)
    nbformat.validate(notebook)

    for index, cell in enumerate(notebook.cells):
        if cell.cell_type != "code":
            continue
        assert cell.outputs == [], f"Code cell {index} contains stored output"
        assert cell.execution_count is None, f"Code cell {index} has an execution count"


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
        "results/*",
        "manuscript/build/",
        "manuscript/cas-dc-sample.pdf",
        "word-count.xlsx",
        "aas-2028-presentation/",
        "manuscript/Literature_Review.docx",
        "data/derived/alr_predictions_20210401_20220531.csv",
        "data/derived/site_locations.csv",
        "data/derived/utah_state_parks_monthly_visitation_2021.csv",
    } <= rules
