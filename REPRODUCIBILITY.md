# Reproducibility protocol

This protocol reproduces analysis version `0.2.0` from frozen inputs. It is an offline statistical reproduction, not a byte-for-byte recreation of the stateful Colab session. The migration deliberately replaces a nonidentified, prematurely stopped legacy fixed-effect model with the explicit identifying constraint in `config/analysis.toml`; it also reconstructs the canonical Bortle-like index from the frozen full-system component panel rather than using the different lineage embedded in the legacy respondent panel. Canonical estimates consequently differ from the archived notebook and hard-coded manuscript values. See `docs/migration-audit.md` before interpreting or updating the article.

## 1. Environment

The verified environment is Python 3.12 with dependencies resolved by `uv.lock`. The completed verification run used Python 3.12.11 on arm64 macOS. No runtime network request is made.

```bash
uv sync --frozen
uv run alan-ces preflight
uv run alan-ces reproduce
```

For package-only verification, which does not require controlled study data:

```bash
uv sync --extra dev --frozen
uv run pytest
uv run ruff check src tests notebooks/reproduce_manuscript.ipynb
```

The completed version `0.2.0` end-to-end run took 180.6 seconds on the verified machine after the environment and frozen files were present. Environment installation time depends on the package cache and network.

## 2. Data prerequisites

`data/manifest.csv` is authoritative for paths, access classes, versions, and checksummed frozen-input SHA-256 values.

The full run requires:

- the controlled legacy choice panel at `analysis/Data/Survey/utah_dark_skies_study_panel_35_final_skyquality_with_factor.csv`;
- the checksummed night-visibility, ALR, site-registry, NPS-visitation, and minimized Globe at Night derivatives under `data/derived/` (including files held under `review-license` or `review-release` until their reviews are documented);
- the Utah State Parks visitation snapshot for the welfare stage, distributed only after its reuse terms are confirmed.

The participant panel is intentionally absent from public clones and CI. It contains direct and quasi-identifiers even though `alan-ces prepare` selects only analytical fields. Obtain it through the study's approved controlled-access process and place it at the configured path without adding it to Git. The generated `data/processed/model_panel.csv` remains respondent-level controlled data and is ignored pending affirmative disclosure review.

If the project is stored through a cloud file provider, make all required CSVs available offline. Preflight rejects a positive-size file with no allocated local blocks instead of waiting on an implicit download.

The retained NPS ALR observation table is not consumed by the default pipeline: the satellite-side calibration match needed to reproduce the reported calibration was not preserved as a canonical input. That stage remains a documented hold, not a synthetic fallback.

## 3. Pipeline stages

`alan-ces reproduce` performs these steps in order:

1. Verify materialization, schemas, documented inputs, public checksums, panel invariants, and one chosen alternative per respondent.
2. Validate the controlled consent field, retain only affirmative-consent choice sets, merge every retained alternative to the same trip date in the frozen night-sky and ALR panels, create a 27-field analysis-minimal model panel, remap the respondent key, and omit consent, dates, and source identifiers.
3. Reconstruct the canonical continuous Bortle-like index from frozen skyglow, moon, aerosol, humidity, cloud, and cloud-confidence components. The baseline uses 0.6 skyglow/0.4 moon weights, 0.5 aerosol/0.5 humidity amplification, a 0.25 cloud penalty, clipping to the 1--9 range, and a forced value of 9 for Black Marble cloud-confidence classes 2 or 3. Preparation fails unless this reconstruction equals the frozen canonical index to numerical precision and separately reports disagreement with the legacy survey-panel lineage.
4. Construct exact complete-case dark-sky and non-dark samples, derive an any-additional-destination indicator from the controlled survey fields, and apply the explicit park-37 exclusion.
5. Fit seven canonical conditional-logit specifications. Separate alternative-specific constants are estimated for the eight nonreference parks observed as chosen; park 1 and the 27 never-chosen alternatives share the reference constant. The optimizer return state, score tolerance, positive-definite information matrix, and one-way respondent-choice-set sandwich covariance are all checked and recorded.
6. Compare canonical coefficients and likelihoods with versioned numerical regression targets.
7. Fit 15 additional robustness models: the 3-by-3 light/atmosphere weight grid, a graded-cloud rule without the forced-9 override, exact categories (1--2, 3--4, 5--6, and 7--9), a sparse-pooled category model (1--2, 3--4, and 5--9), a common-sample continuous model, and Bortle/ALR models restricted to single-destination trips.
8. Run two outcome-blind, coordinate-derived, four-nest geographic substitution diagnostics: a common-lambda model on the retained 36-alternative universe and a nest-specific-lambda sensitivity on the nine intercept-survey alternatives. Each is compared only with its matching conditional-logit null.
9. Export implied WTP for specified attribute improvements, calculated as equivalent trip-cost changes at mean chosen-trip cost, and a clearly labeled legacy cost-coefficient diagnostic that is not represented as log-sum consumer surplus. The specified-change WTP output is neither a marginal WTP schedule nor a systemwide log-sum welfare measure.
10. Recalculate the two frozen Bortle-proxy correlations.
11. Calculate the configured 2021 park-month welfare-at-risk scenario, participation and geographic-scope sensitivities, and 75th/90th-percentile quality-target stress tests from frozen visitation and sky metrics. Because both metrics measure badness, quality percentiles map to the 25th/10th badness quantiles; only park-months worse than the target improve.
12. Generate five data-driven figures (model/value, welfare range, canonical spatiotemporal conditions, site-level Bortle-like distributions, and two-panel proxy checks) and a checksummed run manifest.

No production path creates dummy or synthetic research inputs. A missing input, changed checksum, failed merge, invalid choice set, optimizer failure, excessive score, or numerical-regression drift stops the run.

## 4. Expected verification results

A passing version `0.2.0` run has:

| Check | Expected result |
|---|---:|
| Source contact panel | 28,712 rows; 776 contacts; 37 alternatives; 776 chosen rows |
| Affirmative-consent panel | 23,458 rows; 634 respondents; 37 alternatives; 634 chosen rows |
| Environmental panel | 15,762 rows; 37 sites; 426 dates |
| Dark-sky activity classification | 388 respondents before model complete-case filtering |
| Primary model sample | 333 choice sets; 11,808 rows |
| Single-destination primary sensitivity | 149 choice sets; 5,298 rows |
| Non-dark model sample | 202 choice sets; 7,176 rows |
| Primary residual-Bortle model | log likelihood -549.3216; Bortle coefficient -0.6457 |
| Primary ALR model | log likelihood -556.0333; ALR coefficient -2.8727 |
| Full-set geographic nested-logit diagnostic | common lambda 0.960380; joint LR `p=0.749330` |
| Nine-site geographic nested-logit sensitivity | free lambdas 0.319843, 0.462091, and 0.334474; joint LR `p=0.00000794` |
| SQM validation | `n=24`, `r=-0.511564`, two-sided `p=0.010615` |
| Limiting-magnitude diagnostic | `n=101`, `r=-0.015153`, two-sided `p=0.880453` |
| Shoulder-season Bortle scenario | $23.55 million--$68.51 million |
| Shoulder-season ALR scenario | $11.84 million--$34.43 million |
| Bortle quality-target stress tests | 75th: $40.41 million--$117.56 million; 90th: $67.69 million--$196.90 million |
| ALR quality-target stress tests | 75th: $271.82 million--$790.75 million; 90th: $290.51 million--$845.13 million |
| Automated package verification | All tests and lint checks pass |

The model targets are continuity checks for this identified migration specification, not scientific approval of the exclusion, pooling constraint, covariates, Bortle construction, or welfare assumptions. The Bortle weight grid crosses skyglow weights 0.5/0.6/0.7 (with complementary moon weights) with aerosol weights 0.3/0.5/0.7 (with complementary humidity weights); the baseline is 0.6/0.4 and 0.5/0.5. The welfare values are configured sensitivity scenarios for April, May, September, and October 2021—not annual causal damage estimates. The percentile-target outputs are noncausal stress tests; their large condition changes may extend beyond local behavioral support and are not replacements for the primary 0.1-SD degradation scenario.

The full-set nested-logit estimate is intentionally only a low-power IIA diagnostic: only nine alternatives are ever chosen and two geographic nests have no observed choices. The nine-site model changes the availability set; its strong likelihood-ratio result and three random-utility-consistent lambdas cannot be compared directly with the 36-alternative likelihood or converted into the existing park-level welfare accounting. `results/nested_logit_diagnostics.json` records these warnings.

## 5. Outputs and disclosure boundary

Generated files are written only under:

- `data/processed/model_panel.csv`;
- `results/` for tables, diagnostics, checks, welfare records, and `run_manifest.json`;
- `figures/generated/` for data-driven PNGs.

The version `0.2.0` output inventory includes:

- canonical models and checks: `model_coefficients.csv`, `model_comparison.csv`, `model_diagnostics.json`, and `numerical_regression_checks.csv`;
- construction and specification sensitivity: `bortle_construction_diagnostics.csv`, `bortle_weight_sensitivity.csv`, `cloud_rule_sensitivity.csv`, `bortle_category_support.csv`, `categorical_bortle_values.csv`, and the `robustness_model_*` files;
- trip-scope sensitivity: `multi_destination_robustness.csv` and `sample_flow.csv`;
- geographic substitution diagnostics: the `nested_logit_*` tables and `nested_logit_diagnostics.json`;
- welfare support and sensitivity: `welfare_site_coverage.csv`, `welfare_participation_sensitivity.csv`, `welfare_scope_sensitivity.csv`, `welfare_quality_target_improvement_2021_monthly.csv`, `welfare_quality_target_improvement_2021_target_month_totals.csv`, primary monthly records and target-month totals, and the source mapping;
- validation, monetary-value, figure, preparation, preflight, and run-manifest artifacts documented by their own machine-readable files.

These paths are ignored so a run cannot accidentally replace source artifacts or commit controlled derivatives. `results/run_manifest.json` records the controlled input and generated controlled-panel fingerprints, start/completion times, duration, environment, explicit v0.2.0 nested-logit and welfare assumptions, model convergence/information diagnostics, and output checksums. It should itself remain non-public unless disclosure review authorizes release. Disclosure-minimized one-way survey summaries are frozen separately under `data/public/`; they contain no respondent-level model records and cannot reproduce the exact estimates by themselves.

This inherited working folder is not currently a Git working tree, so local manifests record `repository_commit: null` and `repository_commit_status: unavailable_not_a_git_working_tree`. Before a public release, place or initialize the migrated files in the intended version-controlled repository, commit them, and rerun so the release manifest identifies the exact source revision.

## 6. Manuscript linkage

The public analysis release does not include editorial, review, or manuscript-build files. Machine-readable statistical outputs and generated figures are intended to support the separately maintained article source. The authoritative submitted Figure 3 is retained as the one archived source asset required by the configured pipeline because its exact original input snapshot and rendering environment are unavailable.

## 7. Provenance-sensitive refreshes

Google Maps, Google Earth Engine, Meteostat, and NPS acquisition are excluded from the default workflow. Live queries change over time; Maps reacquisition can incur cost and transmit controlled home geography; Earth Engine requires an authenticated project; and the legacy code did not preserve a complete request manifest. A future acquisition package must be separately reviewed, version all query parameters and source identifiers, freeze raw responses, record retrieval timestamps and hashes, and never expose credentials or controlled request payloads.
