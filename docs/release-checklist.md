# Public-release checklist

This folder is a migration workspace, not an active Git working tree. Never publish or ZIP the directory itself: it contains controlled participant data, restricted legacy notebooks, machine-local artifacts, and review-held datasets. A release is an explicitly staged Git tree, not a copy of the working folder.

## Security and incident review

1. Revoke or rotate the Google API credential embedded in the two restricted private notebooks, restrict the replacement credential, and review its use and billing with the credential owner.
2. Inspect the current public `JordanSmithPhD/alan-ces` repository and all reachable history for stored notebook output containing respondent records. Preserve any required authorized forensic copy, then follow institutional privacy/incident procedures before rewriting or deleting history.
3. Never stage the legacy `analysis/` tree, editorial workbook or literature-review document, presentation folder, stale specimen PDF, notebook build products, local environments, caches, or any generated controlled panel/run manifest.

## Data and scientific approvals

1. Confirm the affirmative consent-code mapping with the study record and preserve consent/IRB/data-owner/institutional approval or the controlled-access deposit route for every survey-derived row-level artifact. Verify that preparation excludes nonaffirmative choice sets before panel construction.
2. Resolve every `review-license` and `review-release` row in `data/manifest.csv`. Record the reviewer, evidence, decision, date, attribution, and approved distribution route; keep held files ignored until approval.
3. Resolve the author decisions in `docs/assumptions.md`, especially park 37, alternative-constant identification, the canonical Bortle construction/cloud/category rules, validation independence, multi-destination routing, the behavioral basis for geographic nests and availability, welfare estimands, participation/site-scope extrapolation, and shock/re-entry assumptions.
4. Review all version `0.2.0` sensitivity outputs before selecting a manuscript specification: the 3-by-3 Bortle weights, graded-cloud rule, requested and sparse-pooled categories, single-destination restriction, participation shares, all-site versus nine-site scope, and both geographic nested-logit diagnostics. Do not treat robustness-table coverage as scientific approval.
5. Regenerate the manuscript tables, Figures 4--5, coefficients, monetary values, and welfare prose only after those decisions. The current hand-entered manuscript values are not canonical migrated results.

## Versioned release procedure

1. Create or use the intended Git worktree and copy only the migrated release candidates into it. Do not initialize and publish this mixed forensic workspace without first separating controlled material.
2. Inspect `git status --short`, `git ls-files`, and `git check-ignore -v` for every sensitive or review-held path. Confirm that no staged file contains a credential, respondent record, personal absolute path, notebook output, or unapproved dataset.
3. Confirm that `data/public/` contains only the two versioned aggregate survey summaries and their README; every categorical cell and inferable complement meets k=20, every continuous statistic has at least 50 observations, and no respondent-level key, date, location, route, or exact environmental/travel vector is present.
4. Run:

   ```bash
   uv sync --extra dev --frozen
   uv run pytest
   uv run ruff check src tests notebooks/reproduce_manuscript.ipynb
   uv run alan-ces preflight
   uv run alan-ces reproduce
   ```

5. Confirm that `pyproject.toml`, `config/analysis.toml`, `results/preflight.json`, and the local `results/run_manifest.json` all identify analysis/package version `0.2.0`; the complete test suite and lint checks pass; and every numerical regression check passes.
6. Review the machine-readable outputs, not only the PNGs. At minimum inspect `results/sample_flow.csv`, `results/bortle_construction_diagnostics.csv`, `results/bortle_weight_sensitivity.csv`, `results/cloud_rule_sensitivity.csv`, `results/bortle_category_support.csv`, `results/multi_destination_robustness.csv`, `results/nested_logit_diagnostics.json`, `results/nested_logit_lambda_tests.csv`, `results/welfare_participation_sensitivity.csv`, `results/welfare_scope_sensitivity.csv`, and `results/welfare_site_coverage.csv`. Confirm that sparse categories, lineage differences, low-power/full-set warnings, changed availability, and excluded/unmapped sites are disclosed wherever their results are used.
7. Visually inspect every generated figure and review every generated aggregate for scientific accuracy and disclosure risk. Do not copy the nine-site nested-logit likelihood into a comparison with the full 36-alternative model, and do not describe its specified-change WTP table as systemwide nested-logit welfare.
8. Commit the approved source tree, rerun the analysis from that commit, and verify that the local non-public `results/run_manifest.json` records the exact commit, inputs, controlled model-panel fingerprint, environment, timings, explicit assumptions, model and nested-logit diagnostics, and generated-artifact checksums.
9. Create the public release from the committed/staged tree only. Do not attach the ignored local run manifest or controlled/review-held inputs unless their specific approval permits it.
