# Migration audit

Audit date: 2026-08-24

Path convention: all local paths below are exact and relative to the repository root.
Audited upstream: `https://github.com/JordanSmithPhD/alan-ces` at commit `a555143e52a423c72fd6f96cdae706ec7fa7f37a`

## Scope and source baseline

The inherited folder was not a Git working tree. It combined a stateful Colab analysis, respondent data, third-party spatial data, generated results, manuscript files, and presentations. The principal legacy sources were:

- `analysis/Ecosystem_Services_Dark_Skies.ipynb`
- `analysis/light-pollutoin-cost.ipynb`
- `analysis/alan_ces_public.ipynb`
- `analysis/Data/`
- `analysis/Figures/`
- `manuscript/cas-dc-sample.tex`

The audited upstream repository contained only `LICENSE`, a short `README.md`, and `alan_ces_public.ipynb`; it had three commits and no tagged release. It did not contain the data, an environment lock, tests, a pipeline entry point, or enough provenance to recreate the stored notebook outputs.

The two private notebooks have 51 code cells each and differ only in cells 0--2; their later source is the same. The public notebook also has 51 code cells, but its source was extensively rewritten. All three have 50 cells with outputs and 203 stored output objects. The stored outputs are byte-identical across notebooks even though the sources differ, so they are not evidence that the current public source was executed.

## Release-blocking privacy, security, and licensing findings

1. **Participant disclosure.** Files under `analysis/Data/Survey/` retain direct and quasi-identifiers, precise or approximate location fields, contact fields, response identifiers, home geography, demographics, and free text. The nominally final panel, `analysis/Data/Survey/utah_dark_skies_study_panel_35_final_skyquality_with_factor.csv`, is still respondent-level and retains those fields. It is controlled data, not a public artifact.

2. **Notebook output disclosure.** Stored outputs in all three notebooks display respondent-level records and runtime account metadata. The public notebook must not be published with those outputs. Removing cells from the latest revision is insufficient if prior public history remains accessible; repository history and incident-response obligations require owner/institutional review.

3. **Exposed credential.** Each private notebook contains the same recognizable Google API credential literal, repeated four times in source. Its value is deliberately omitted here. The credential must be revoked or rotated and restricted before release, and the notebooks must never enter public Git history. No recognizable Google API credential literal was found in the public notebook source.

4. **Third-party API disclosure.** The Google Maps stages transmit respondent home geography and destination coordinates to an external service. Reacquisition therefore requires consent/IRB/data-owner review in addition to possession of a credential. Frozen distance and duration derivatives are the default reproducibility input.

5. **Restricted spatial asset.** `analysis/Data/Spatial/World_Atlas_2015/README.txt` states that further distribution and commercial use of the World Atlas files were generally prohibited as of 2016. `World_Atlas_2015.tif`, `.tpk`, and archive files must not be copied into the public repository. Code licensing does not override that dataset license.

6. **Other rights to confirm.** Redistribution permission remains to be confirmed for `analysis/Data/Validation/nps_alr_calibration.csv`, `analysis/Data/Park_Visitation/usp_monthly_recreation_visits_2021_selected_units.csv`, several GIS layers, and editable figure assets. Globe at Night raw and legacy match files also contain exact observation coordinates, device identifiers, and comments; they remain under the ignored `analysis/` tree.

7. **Validation derivative disclosure (resolved).** An initial migrated copy of the Globe at Night match retained exact observation coordinates, a device-serial field, and free-text fields. It was replaced with `data/derived/gan_vs_proxy_matched.csv`, a 111-row analytical derivative containing only `bortle_observed_cont`, `sqmreading`, and `limitingmag`. Its SHA-256 (`2f83c5129e3ce03ba53202dac1bd532f5bad3f37a26c8045f3209e35a1a0d8cc`) is recorded in `data/manifest.csv`; the unminimized legacy source remains ignored and restricted.

8. **Machine-path metadata.** The local editorial workbook `word-count.xlsx` embeds a personal absolute Google Drive path in Office metadata. It is now explicitly ignored and must be omitted from the release; the user-owned workbook was not rewritten.

9. **No active Git boundary.** The inherited folder has no `.git` metadata. Its `.gitignore` therefore documents the intended boundary but cannot protect a folder/ZIP upload or produce a source commit for the run manifest. Create or use the intended Git worktree, inspect the exact staged files, and rerun after committing; see `docs/release-checklist.md`.

## Executability and reproducibility defects

- `analysis/alan_ces_public.ipynb` has syntax-invalid code cells 13, 16, 17, 21, and 38. Cell 13 begins with a Markdown code fence inside a code cell. Cell 14 contains an unrelated generic random-forest demonstration.
- The public notebook has no Markdown cells, nonsequential execution counts, null execution counts on cells that still contain output, and state shared implicitly between distant cells.
- The private notebooks contain roughly 110 hard-coded Colab/Google Drive path lines. The public notebook introduces dozens of inconsistently named environment variables and several incompatible relative-path conventions.
- Production paths can create dummy or synthetic inputs when expected research data are missing. A run can therefore appear successful without using the study data.
- Dependencies and Python were not comprehensively pinned. Only a few inline package constraints existed.
- Live Google Earth Engine, Google Maps, Meteostat, and NPS requests had no unified request manifest, immutable response archive, checksum policy, runtime/cost guidance, or offline route.
- Large spatial files exist both zipped and extracted. The inherited folder was about 67.5 GB logically, with many Google Drive placeholders; ordinary Git/GitHub is unsuitable for these assets.
- Archived model outputs include convergence warnings for final dark-sky and non-dark-sky conditional-logit fits. Diagnostics identified the cause: the legacy all-park alternative-specific-constant (ASC) design assigns separate constants to 27 alternatives with no chosen observations, for which no finite maximum-likelihood ASC estimates exist. The archived coefficients and likelihoods are premature optimizer stopping points, not a valid optimum.

## Scientific and manuscript traceability audit

The following are manuscript benchmarks or discrepancies, not values to be forced by code. An earlier migration draft treated the executable archived model values as numerical regression targets; that policy is superseded. The `[regression_benchmarks]` in `config/analysis.toml` now describe the converged, identified canonical specification, while archived values remain historical comparison points only.

| Item | Manuscript or archived claim | Audited evidence and status |
|---|---|---|
| Survey completion | Survey-data-collection paragraph: 634 of 776 contacts; 81.7% | Supported by `analysis/Data/Survey/utah_dark_skies_study.csv`. |
| Dark-sky activity sample | Results section 3.1: 61.8%; Table S1 caption: `n=383` | Current activity definition gives 388 of 634 completed respondents, 61.2%. The activity counts are 353 viewing (91.0%), 94 photography (24.2%), and 88 wildlife (22.7%), all using denominator 388. The marked manuscript corrects the prose and Table S1 caption. |
| Travel descriptives | Results section 3.1: 949.6 miles and 879.9 minutes | Current data give 887.55 km (about 551.5 miles) and 505.10 minutes for `n=359`; chosen-trip cost is $614.03 for `n=333`. The marked manuscript now reports the supported 887.6 km, 8.42 hours, and $614.03 values. |
| Choice set | Site-choice-model methods: fixed 36 alternatives | Registry has 37 alternatives; park 37 is removed in models; complete-case final groups contain 31--36 alternatives. Canonical model samples contain 11,970 rows for base/meteorological, 11,831 for simple Bortle, and 11,808 for the primary ALR/residual-Bortle specifications, all with 333 groups. |
| Non-dark model | `n=202` groups | Current source reproduces 202 groups and 7,176 rows. |
| ALR coefficient | Results section 3.3 and Table S2: -3.273, `p=.006`; archived cell 35: -3.2781 | Both legacy values come from the nonidentified, nonconverged all-park-ASC fit and are not valid canonical targets. The identified canonical estimate is -2.8727 with log likelihood -556.0333; the marked manuscript and generated Table S2 now report that result. |
| Model likelihood labels | Results section 3.3: residual Bortle -526.35 compared with “simpler meteorological + Bortle” -545.36 | Within the archived ledger, -545.36 is meteorological-only, not meteorological+Bortle (-538.56), and all of those likelihoods come from invalid full-ASC stopping points. The marked manuscript replaces them with the converged canonical likelihoods and correct model labels. |
| ASC identification | Separate ASC for every nonreference alternative | Twenty-seven alternatives have zero chosen observations, so their ASCs have no finite MLE. Canonical policy `chosen_alternatives_with_pooled_reference` in `config/analysis.toml` estimates separate ASCs for the eight nonreference chosen parks; park 1 and the 27 never-chosen parks share the reference ASC (28 pooled alternatives). This is an identifying constraint, not scientific endorsement. |
| Convergence/covariance | Tables S2--S3 estimates treated as final | The archived fits are premature/nonconverged and do not establish the requested covariance. All seven canonical models now converge with positive-definite information matrices, no optimizer warnings, and one-way sandwich covariance clustered by respondent choice set, as recorded in `results/model_diagnostics.json`. |
| Canonical primary estimates | Manuscript/archived coefficients and likelihoods | Under the pooled-reference ASC policy, the primary residual-Bortle model has LL -549.3216 and standardized coefficients: cost -2.4955, temperature 0.7155, precipitation -1.0970, wind -0.4837, Bortle -0.6457, skyglow residual -0.0890, moon residual -1.1777, and humidity residual -0.8601. The primary ALR model has LL -556.0333 and coefficients: cost -2.7404, temperature 0.8217, precipitation -1.1373, wind -0.4414, and ALR -2.8727. These are now the version 0.2.0 regression targets and the values reported in the marked manuscript. |
| WTP for specified changes | Methods section 2.6; legacy Figure 4 values: ALR $35 temperature, $79 precipitation, $97 wind, and $18 per 0.1 ALR; Bortle $44, $74, $131, and $45 respectively | Version 0.2.0 applies the exact equivalent-trip-cost expression at mean chosen-trip cost $614.03 using the converged coefficients. The marked manuscript and generated Figure 4 report ALR WTP of $33.81, $74.19, $82.53, and $15.53 and residual-Bortle WTP of $32.29, $78.86, $100.63, and $61.34 for the specified improvements. These are reference-cost-specific WTP estimates, not marginal WTP schedules or systemwide log-sum welfare changes. |
| Consumer surplus | Log-sum statement in methods section 2.6; legacy Table S4 | The archived values use invalid coefficient points, are not log-sum surplus, and use an independent z-test that ignores covariance. They are excluded from the marked manuscript. Version 0.2.0 reports specified-change WTP and equivalent-trip-cost comparisons and explicitly does not claim nested-logit substitution welfare; a valid system log-sum analysis remains unresolved item 8. |
| ALR calibration | `n=58`, `r=.910`, RMSE 1.168, slope .05232 | These archived diagnostics are preserved in prose with a provenance warning, but the precise satellite-side matched table was not retained. The marked manuscript omits the non-regenerable composite; independent recalibration remains unresolved item 15. |
| Bortle validation | Methods section 2.4: `n=24`, `r=-.512`, `p=.011` | Canonical `validate_bortle_proxy` in `src/alan_ces/validation.py` reproduces the SQM result from the minimized derivative: `n=24`, `r=-0.511564`, two-sided `p=0.010615`, supporting the manuscript values to rounding. It also reports limiting magnitude as a descriptive secondary target (`n=101`, `r=-0.015153`, `p=0.880453`). Numerical traceability is resolved; independence is not. Legacy scenario outputs (`r=-.576` to `-.717` at `n=24`) and `analysis/Data/Results/validation_correlations.csv` (`n=15`, `r=-.673`) reflect unresolved alternative samples/specifications. |
| ALR--Bortle association | `n=36`, `r=.752`, `p<.001` | Present in the composite; require one scripted source table and an explicit park-37 decision. |
| Shoulder-season welfare | Results section 3.4: Bortle $25.3m--$65.5m; ALR $23.0m--$58.3m | The archived CSV uses invalid legacy coefficient points. Version 0.2.0 recomputes the configured April/May/September/October scenarios over 31 mapped sites and reports Bortle $23.55m--$68.51m and ALR $11.84m--$34.43m. The marked manuscript uses these values and labels them indicative, plausibly upper-end, noncausal scenarios. |

## Manuscript assembly findings and migration resolutions

- The supplementary portion of `manuscript/cas-dc-sample.tex` hard-codes Tables S1--S4. No generated table is included with `\input{}` or a comparable mechanism.
- `manuscript/Figure4.png` is byte-identical to `analysis/Figures/model_results_combined_alr_bortle.png`; `manuscript/Figure5.png` is byte-identical to `analysis/Figures/welfare_loss_combined_range_plot_sd_shock.png`. Their reported numbers nevertheless drift from hard-coded prose and tables.
- Figure 1 is manually authored, with likely editable sources at `analysis/Figures/DPSIR_framework*.pptx`. Figure 2 is a manual GIS/Illustrator product associated with `analysis/Figures/cost-paper_map.ai` and `analysis/Data/Spatial/Map.qgs`/`Map.qgz`; its exact layer/version/export recipe was not recorded.
- Figure 3 derives from the legacy sky-quality workflow, but its exact producing input snapshot and Matplotlib version are no longer present. The submitted `manuscript/Figure3.png` predates the retained sky panel and is not byte-identical to the later notebook output `analysis/Figures/sky-quality-horizon.png`. To preserve the requested original figure exactly, version 0.2.0 pins the submitted asset at SHA-256 `dbc98fc2de1abeb9438f873d67bbab3afd8578963270c51c334ba34f084fb37b` and materializes it byte-for-byte; the ported notebook generator remains a documented reconstruction fallback rather than a claim of pixel-identical regeneration.
- In the audited legacy source, the supplementary image filenames were reversed relative to their captions, and the Figure S1 prose reference had an unmatched closing brace. The pre-review migration corrected that assembly. The August 2026 marked source goes further: it uses canonical generated two-panel proxy-check and Bortle-distribution figures, omits the non-regenerable archived ALR calibration composite, and retains plain supplementary caption blocks so the CAS class displays `Figure S1` followed by `Figure S2` without an erroneous `Figure S0` prefix.
- The audited legacy source requested missing `cas-sc.cls` while only `cas-dc.cls` was present and loaded `babel` twice. Migration now uses the bundled `cas-dc` class and one `babel` declaration.
- The legacy reproducibility note implied broader public data availability than the disclosure and licensing review supports. The migrated title-note disclosure now distinguishes public code/approved derivatives from controlled participant data and third-party reuse terms.
- The existing `manuscript/cas-dc-sample.pdf` remains the stock 2024 Elsevier specimen rather than a rendering of the article source. `make manuscript` was verified on 2026-08-24 and produced a 25-page article at `manuscript/build/cas-dc-sample.pdf`; all pages were rendered and inspected, including a correction for the clipped Table S2 note. The build has no undefined citations, undefined references, or LaTeX errors. Nonfatal CAS duplicate-anchor and box-spacing warnings remain, and the scientifically stale hand-entered results still prevent submission use.
- `make manuscript-marked` was verified on 2026-08-24 and produced a 26-page reviewer-facing article at `manuscript/build/cas-dc-sample-marked.pdf`. All pages were rendered and inspected; the supplementary heading, table bounds, and S1/S2 order were verified. The marked build has no undefined citations, undefined references, or LaTeX errors; only the same nonfatal CAS class warnings remain.

## Migration decisions

1. **Canonical implementation.** No notebook is canonical. Analysis logic is migrated into the importable `src/alan_ces/` package, controlled by `config/analysis.toml` and exposed through one `alan-ces` command. The public notebook is a thin, output-free walkthrough only.

2. **Pinned environment.** Python 3.12, `pyproject.toml`, and `uv.lock` define the environment. Inline installation and Colab mounts are removed from the canonical path.

3. **Offline default.** `alan-ces reproduce` consumes frozen, checksummed derivatives. Live acquisition is optional, separately authenticated, and never required for statistical reproduction.

4. **Staged data boundary.** Data live under `data/{raw,interim,processed,derived}`. Raw/interim survey data and the analysis-minimal respondent panel remain ignored and controlled. Non-sensitive frozen inputs may be distributed only when their rights and checksums are recorded in `data/manifest.csv`.

5. **Fail-fast behavior.** Missing files, cloud-only placeholders, schema changes, duplicate keys, privacy-denylisted columns, invalid choice sets, checksum changes, nonidentified ASC designs, and model nonconvergence are errors. Synthetic fallbacks are not permitted in the production workflow.

6. **ASC identification.** The canonical `chosen_alternatives_with_pooled_reference` policy estimates eight nonreference chosen-park ASCs and pools park 1 with 27 never-chosen alternatives as the reference. It produces a finite, diagnosable model while preserving the documented choice rows. Pooling is a transparent identifying constraint pending author review, not evidence that the pooled parks have equal baseline utility.

7. **Immutable outputs.** Source inputs are never overwritten. Generated tables, figures, diagnostics, and run manifests go to `results/` and `figures/generated/`.

8. **Explicit unresolved decisions.** Park 37 exclusion, choice-set naming, the pooled-reference ASC constraint, validation leakage, index weights, welfare shocks, affected-visitor assumptions, and welfare estimands remain versioned assumptions. Archived model continuity is not a criterion because those points are not valid optima; see `docs/assumptions.md`.

9. **Manuscript linkage.** Statistical tables and data-driven figures must be generated from machine-readable outputs. Conceptual and cartographic figures may remain manual only with an asset manifest and reproducible export instructions. Canonical model results intentionally differ from current manuscript numbers and must not replace them without author review and regeneration of every dependent welfare artifact.

10. **License separation.** The MIT license covers code only. Each dataset and third-party asset retains its own access and reuse terms.

11. **Consent enforcement and public survey boundary.** The controlled source contains 776 intercept contacts, of whom 634 carry the verified affirmative participation-consent code. Preparation now validates consent coding and consistency, rejects missing or unknown values, and excludes all nonaffirmative choice sets before dates, environmental attributes, or pseudonymous analysis keys are constructed. The public release contains only disclosure-minimized one-way aggregates under `data/public/`; no respondent-level survey or exact model-panel record is distributed. The canonical primary and supplementary model samples were independently checked against the controlled consent mapping and contain only affirmative-consent records.

The ignored `analysis/` materials remain in this working folder for forensic comparison. Their presence on disk is not authorization to add them to Git, a release archive, or a public data deposit.
