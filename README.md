# Artificial Light at Night and Cultural Ecosystem Services

This repository contains the reproducible analysis supporting **“Artificial Light at Night Erodes Cultural Ecosystem Services at Scale.”**

The default workflow is offline: it uses immutable snapshots of API-derived environmental and visitation data and never contacts Google Maps, Google Earth Engine, Meteostat, or the NPS API. Refreshing those sources is a separate, explicit acquisition task because live responses can change and some services require credentials or incur cost.

## Important release status

The migration audit found that the legacy public notebook is not a trustworthy executable record: its source differs from its stored outputs, several code cells are syntactically invalid, synthetic fallbacks can masquerade as research output, and stored outputs expose respondent identifiers. The notebook and the two original Colab notebooks are therefore treated as restricted legacy material, not canonical source.

The controlled survey files contain direct and quasi-identifiers and are not part of the public repository. The preparation stage validates the consent field and retains only affirmative-consent choice sets before constructing the model panel. The public release includes only disclosure-minimized one-way survey aggregates under `data/public/`; the exact respondent-level panel remains controlled. See [DATA_AVAILABILITY.md](DATA_AVAILABILITY.md), [data/README.md](data/README.md), and [docs/migration-audit.md](docs/migration-audit.md).

The public repository is assembled from an explicit release allowlist. The restricted legacy `analysis/` workspace, model panel, local run manifest, review-held inputs, and editorial files are intentionally absent; see [docs/release-checklist.md](docs/release-checklist.md).

## Quick start

Requirements: Python 3.12 and [uv](https://docs.astral.sh/uv/).

The full run also requires the controlled survey panel and every `review-license` or `review-release` input at the exact paths in `data/manifest.csv`. They are retained locally here but intentionally absent from a public clone until access/reuse review is complete. See [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for provisioning and verification details.

```bash
uv sync --frozen
uv run alan-ces preflight
uv run alan-ces reproduce
```

`preflight` checks file materialization, schemas, manifest coverage, checksums, and core panel invariants before any model is fitted. The preparation stage enforces the analysis-minimal schema and sensitive-name denylist; the test suite scans the intended release surface for obvious credentials and respondent output. `reproduce` writes new artifacts under `data/processed/`, `results/`, and `figures/generated/`; it never overwrites source data.

For development:

```bash
uv sync --extra dev --frozen
uv run pytest
uv run ruff check src tests notebooks/reproduce_manuscript.ipynb
```

Analysis version `0.2.0` has an automated verification suite covering model calculations, figures, privacy controls, and repository hygiene. Its canonical Bortle-like index is reconstructed from the frozen component panel rather than accepted from the legacy respondent panel. The release workflow also fits a prespecified 3-by-3 component-weight grid, a graded-cloud alternative, exact and sparse-pooled Bortle categories, a single-destination sample, participation and geographic-scope welfare sensitivities, 75th/90th-percentile quality-target stress tests, and two geographic nested-logit diagnostics. These are sensitivity analyses, not automatic scientific endorsements of the inherited index or welfare scenario; exact definitions and interpretation limits are in [REPRODUCIBILITY.md](REPRODUCIBILITY.md) and [docs/assumptions.md](docs/assumptions.md).

## Repository layout

```text
src/alan_ces/          Tested analysis package and command-line interface
config/                Versioned analysis decisions and expected benchmarks
data/                  Data documentation and immutable non-sensitive snapshots
notebooks/             Thin, output-free public walkthrough
tests/                 Unit, integration, privacy, and regression checks
results/               Machine-generated tables and run manifests
figures/generated/     Machine-generated figures
analysis/              Restricted legacy workspace; deliberately absent publicly
manuscript/            Authoritative archived Figure 3 asset used by the pipeline
docs/                   Audit, provenance, assumptions, and reproducibility notes
```

## Reproduction levels

- **Core statistical reproduction**: prepare the analysis-minimal choice panel, reconstruct the canonical Bortle-like index, fit the conditional-logit specifications and prespecified robustness models, run geographic nested-logit diagnostics, export coefficients, calculate implied WTP for specified attribute improvements as equivalent trip-cost changes at mean chosen-trip cost, and export the explicitly legacy cost-coefficient diagnostic (not log-sum consumer surplus).
- **Welfare reproduction**: additionally uses frozen monthly visitation data to regenerate park-month welfare-loss estimates and participation-, scope-, weight-, cloud-rule, and 75th/90th-percentile quality-target sensitivity tables.
- **Validation reproduction**: additionally uses the field-minimized frozen Globe at Night match. The archived ALR calibration cannot yet be rerun from the retained observation table alone and remains an explicit migration hold.
- **Future data refresh (not implemented)**: would re-query authenticated/live services through a separately reviewed acquisition package. It is not part of the current CLI or default workflow.

Known scientific discrepancies discovered during migration are recorded in [docs/assumptions.md](docs/assumptions.md). The pipeline reports them; it does not silently force results to match hard-coded manuscript values.

## Citation and license

Use [CITATION.cff](CITATION.cff) to cite the software. Code is released under the MIT License; datasets and third-party assets retain their original licenses and access restrictions. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for source-specific attribution and terms.
