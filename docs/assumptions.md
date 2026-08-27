# Scientific assumptions and unresolved decisions

This register distinguishes faithful migration from scientific validation. `config/analysis.toml` contains inherited scientific choices together with regression targets for the newly identified pooled-reference implementation; neither category is automatically endorsed. Any resolution that changes an estimand, sample, or manuscript result requires a new analysis version, regenerated outputs, and a documented manuscript change.

## 1. Choice-set identity and park unit 37

**Observed state.** `analysis/Data/Survey/site_locations.csv` contains 37 alternatives, numbered 1--37. The controlled source contact panel has 28,712 rows for 776 contacts and 37 alternatives; the affirmative-consent panel has 23,458 rows for 634 respondents. Legacy file names and comments variously say “35 sites,” “35 panels,” or “37-panel.” The manuscript describes 36 alternatives. Park unit 37 maps to Monument Valley Navajo Tribal Park in the registry.

The notebooks repeatedly exclude park 37, but comments offer mutually incompatible, unsupported explanations: anomaly/outlier, data-quality issue, domain knowledge, or validation holdout. No dated decision memo, diagnostic, or author rationale was found.

**Migration treatment.** `config/analysis.toml` explicitly retains `excluded_park_units = [37]` only for benchmark continuity. The canonical terminology is:

- source registry/panel: 37 alternatives;
- legacy model universe after the provisional exclusion: at most 36 alternatives;
- realized final complete-case choice sets: 31--36 alternatives, not a balanced 36-alternative panel.

**Required decision.** Authors must document the scientific and governance rationale for excluding unit 37 and report an include/exclude sensitivity analysis. If its identity or tribal governance is relevant, consult the appropriate data owner/authority rather than inferring a rationale from code comments. Do not rename old `35sites` files as evidence of their content.

## 2. Sample construction and denominators

- The raw file contains 776 contacts; 634 satisfy the current completion/consent rule, supporting an 81.7% response rate.
- The current three-activity definition identifies 388 dark-sky-dependent completed respondents, or 61.2%, not the manuscript's 61.8%. The Table S1 caption says `n=383`; activity-specific percentages correspond to denominator 388.
- Complete-case filtering, one-choice validation, park-37 exclusion, and model-specific environmental availability yield 333 dark-sky groups: 11,970 rows for the canonical base and meteorological models, 11,831 for the simple-Bortle model, and 11,808 for the primary ALR and residual-Bortle models. The final non-dark sample is 202 groups/7,176 rows. Sample size must therefore be reported per specification.
- Final group sizes vary because rows are dropped for missing model-specific attributes. Conditional-logit interpretation assumes the remaining choice set was behaviorally available; this is not guaranteed by complete-case deletion.

**Required decision.** Define the completion denominator, dark-sky activity rule, availability set, and missing-data rule in one versioned sample-flow table. Explain whether alternative-level missingness makes an alternative unavailable or should instead be imputed. Generate Table S1 and the sample-flow counts from code.

## 3. Travel cost and multi-destination trips

The legacy construction assumes round-trip cost, a vehicle operating rate of 58.5 cents per mile, per-person allocation by group size, travel time valued at 0.33 of household-income-implied hourly wage (`income midpoint / 2,080`), and Google routing from home geography. Multi-destination distance/time is allocated across visited parks using shares derived from separate routes; selected routes may be optimized as a loop. A winter-road workaround queries a future summer date.

Unresolved points are the dollar year/inflation convention, use of an early-2022 mileage rate in results described as 2021 USD, treatment of missing/top-coded income, routing retrieval date, winter accessibility, vehicle occupancy, and whether optimized loop allocation represents the trip actually taken. Google Maps reacquisition also sends controlled home geography to a third party.

Current descriptive evidence supports mean `final_dist_km=887.55` km and `final_duration_min=505.10` minutes for 359 dark-sky records, and mean chosen-trip travel cost $614.03 for 333 records. The manuscript prose values 949.6 miles and 879.9 minutes are unsupported.

Version `0.2.0` defines `multi_destination` as any affirmative response among the 17 additional-destination fields in the controlled survey panel. After the affirmative-consent screen, it flags 370 of 634 completed-survey respondents. Restricting the final common complete-case dark-sky sample to respondents with no flagged additional destination leaves 149 choice sets/5,298 rows, compared with 333/11,808 in the primary sample. The residual-Bortle coefficient remains negative and statistically distinguishable from zero in that restriction (-0.5790, clustered SE 0.1620, `p=0.000351`); the ALR coefficient remains negative but is imprecise (-1.4155, SE 1.0005, `p=0.157`). This exclusion test does not reconstruct travel cost under a different routing rule and does not establish that an unflagged trip had only one destination.

## 4. Meteorological acquisition and imputation

Meteostat weather is selected from nearby stations. Legacy code combines stations to fill gaps, interpolates short gaps, and uses site-specific seasonal means for remaining missing observations. Those operations can smooth the site-night variation used for identification.

**Required decision.** Freeze and report station IDs, station priority, distance thresholds, variables/units, local-versus-UTC date mapping, interpolation limits, seasonal definitions, and the fraction imputed by site/variable. Add a no-imputation or complete-observation sensitivity analysis.

## 5. ALR construction and calibration

The Earth Engine ALR code uses VNP46A2 gap-filled BRDF-corrected nighttime lights, an equal-area EPSG:5070 grid at 500 m, a 0.5 nW cm^-2 sr^-1 radiance threshold, and annuli to 300 km. No exact ring-weight table was found. The fallback builds 38 equal-width rings and weights each midpoint by distance^-2.3, then fits an origin-constrained calibration to NPS observations. The public notebook cell containing this implementation is syntactically invalid.

The manuscript reports calibration `n=58`, `r=.910`, RMSE 1.168, and slope .05232, but these values lack one canonical exported table tied to the final figure.

**Required decision.** Confirm whether the fallback ring definition is the intended scientific method or replace it with the exact published/project ring table. Version the calibration sample, justify an origin-constrained fit, report uncertainty and out-of-sample diagnostics, and generate the calibration panel and statistics from one result file.

## 6. Bortle-like index construction

The migrated analysis uses a constructed continuous index, not a literal visual Bortle classification or SQM measurement. Version `0.2.0` makes `data/derived/night_visibility_bortle_panel_20210401_20220531.csv` the frozen full-system canonical lineage. For each site/date, it reconstructs the index from `skyglow_bad`, `moon_bad`, `aerosol_bad`, `humidity_bad`, `cloud_bad`, and `bm_cloud_conf`; it does not accept the different `bortle_observed_cont` field embedded in the legacy respondent panel as canonical.

For the baseline, effective skyglow is `clip(skyglow_bad * (1 + 0.5 * aerosol_bad + 0.5 * humidity_bad), 0, 1)`. Badness is 0.6 times effective skyglow plus 0.4 times moon badness; 0.25 times cloud badness is added and clipped to 0--1; the continuous index is `1 + 8 * badness`. Black Marble cloud-confidence classes 2 and 3 override that result to 9. Missing aerosol, humidity, and cloud badness are filled with zero, while a missing skyglow or moon component leaves the index missing. Preparation reconstructs all available canonical values and fails if the maximum absolute difference exceeds `1e-9`.

The frozen components themselves inherit study-wide 1st/99th percentile scaling and selected `log1p` transformations based on D'Agostino--Pearson/skew rules. Those upstream transformations are not reacquired or recomputed in the offline workflow. The baseline construction has material nonlinear behavior: the effective-skyglow cap binds for 396 of 14,371 component-complete frozen rows, and 4,359 of 15,762 site-dates are forced to 9 by cloud confidence. In the primary model sample, 2,935 of 11,808 alternatives round to class 9, including 58 of 333 chosen alternatives.

The lineage audit finds 23,064 comparable respondent-alternative rows between the canonical reconstructed value and the legacy embedded value in the affirmative-consent panel: Pearson `r=0.9588`, mean absolute difference 0.8242 index units, and maximum absolute difference 5.3271. High correlation is not interchangeability; this lineage change is why version `0.2.0` has new regression targets.

The prespecified 3-by-3 weight sensitivity crosses skyglow weights 0.5, 0.6, and 0.7 (with complementary moon weights) with aerosol amplification weights 0.3, 0.5, and 0.7 (with complementary humidity weights), holding transformations, clipping, cloud penalty, and forced-9 rule fixed. All nine standardized index coefficients are negative (-0.7607 to -0.5184) in the common 333-choice-set sample; implied WTP for a one-unit improvement ranges from $48.11 to $72.59 per chosen trip. These results show the tested grid, not an optimization or validation-based selection of the 0.6/0.4 and 0.5/0.5 baseline.

Two additional specification checks are exported. The graded-cloud model retains the 0.25 cloud penalty but removes the cloud-confidence override (LL -551.0473; standardized index coefficient -1.0981, clustered SE 0.2647); its $207.68 implied WTP for a one-unit improvement shows that the cloud rule materially changes the scale and interpretation. Categorical models round and clip the canonical index, then fit both the requested bins 1--2 (reference), 3--4, 5--6, and 7--9 and a sparse-pooled alternative with 5--9 combined. The requested-bin support is respectively 3,168/100, 4,820/172, 828/3, and 2,992/58 rows/chosen rows. Although every bin has a chosen observation, the three chosen rows in 5--6 make its separate estimate fragile; the pooled model is a stability diagnostic, not a claim that classes 5--9 are equivalent.

These weights, thresholds, missingness treatment, cloud override, category boundaries, and use of full-period scaling are scientific assumptions. Higher index values mix anthropogenic emissions with moonlight, humidity, aerosols, and clouds; a change in this index is not necessarily an ALAN change.

**Required decision.** State which rules were fixed a priori, provide physical or empirical justification, report missingness and cap/override impacts, and interpret the weight, cloud, and category results as sensitivity analyses. Do not relabel the index as a direct Bortle observation or select a preferred rule using the same validation records.

## 7. Validation leakage and independence

Legacy cell 21 explicitly optimizes component weights against the matched Globe at Night limiting-magnitude and SQM records. Later cells compare “optimized” and other scenarios on those same records. Performance of the optimized scenario is therefore in-sample fit, not independent validation. It is also unresolved whether the manuscript baseline weights were selected after inspecting these records.

The matching rule assigns each Globe at Night observation to the nearest study site within 50 km and joins the same calendar date. It does not model spatial/temporal mismatch, repeated measurements, site clustering, device effects, or observation-quality uncertainty.

Canonical `validate_bortle_proxy` in `src/alan_ces/validation.py` now reproduces the manuscript SQM statistic from the minimized derivative: `n=24`, `r=-0.511564`, two-sided `p=0.010615`, which rounds to `r=-.512`, `p=.011`. The secondary limiting-magnitude result is `n=101`, `r=-0.015153`, `p=0.880453` and should be treated as descriptive. This resolves numerical traceability, not validation independence. The legacy `n=24` scenario correlations (-.576 to -.717) and older `n=15`, `r=-.673` table remain evidence of alternative weight/sample definitions whose provenance should be named explicitly. Because weight selection and evaluation may use the same records, calling the reproduced SQM statistic “independent ground truth validation” is still not supported.

**Required decision.** Freeze a prespecified index before evaluation and use an untouched holdout, site-blocked cross-validation, or an external validation sample. Report cluster-aware uncertainty and all matching exclusions. Until then, label the association descriptive/convergent and do not select weights by the reported validation statistic.

## 8. Conditional-logit specification

The model assumes homogeneous preferences, independence of irrelevant alternatives, correctly measured availability, alternative-specific constants, and exogenous site-night attributes conditional on controls. Continuous variables are z-standardized within the model sample. Residualized Bortle-component models regress components on an index constructed partly from those components and then include residuals with the index; their causal or diagnostic interpretation requires care.

**Identification finding.** The legacy design assigns a separate ASC to every nonreference park even though 27 alternatives have no chosen observations. For each never-chosen alternative, the likelihood improves as its ASC approaches negative infinity; consequently those constants have no finite maximum-likelihood estimates. The archived coefficients and log likelihoods are premature points at which optimization stopped, not valid optima. They are retained only as historical manuscript provenance and are no longer canonical regression benchmarks.

**Canonical migration policy.** `config/analysis.toml` sets `alternative_constant_policy = "chosen_alternatives_with_pooled_reference"`. The model estimates separate ASCs for the eight nonreference parks that are observed as chosen (parks 2--8 and 10). Park 1 and the 27 never-chosen parks share the reference ASC, yielding a 28-alternative reference pool. This makes the specification finite and identified while retaining the documented choice rows. It is a modeling constraint, not a scientific claim that those 28 alternatives have equal baseline utility.

All seven canonical models now report convergence, positive-definite information matrices, no optimizer warnings, and one-way sandwich covariance clustered by respondent choice set. The primary canonical results are:

- residual-Bortle: LL -549.3216; standardized cost -2.4955, temperature 0.7155, precipitation -1.0970, wind -0.4837, Bortle -0.6457, skyglow residual -0.0890, moon residual -1.1777, and humidity residual -0.8601;
- ALR: LL -556.0333; standardized cost -2.7404, temperature 0.8217, precipitation -1.1373, wind -0.4414, and ALR -2.8727.

These values intentionally differ from the archived output and manuscript because the underlying identification changed. They must not be silently substituted into Tables S2--S4, Figures 4--5, WTP, or welfare totals.

**Geographic nested-logit diagnostics.** Version `0.2.0` derives four geographic nests from frozen site coordinates using complete-linkage clustering on unit-sphere chord distances. The clustering uses no choices, outcome, or environmental-quality variable; each run reproduces and verifies frozen memberships. On the retained 36-alternative universe, a common dissimilarity parameter is 0.9604 (Wald `p=0.759`; joint LR test against lambda 1, `p=0.749`). This is a low-power IIA diagnostic because only nine alternatives are ever chosen, one nest has only one chosen alternative, and two nests have no choices.

A separate nine-intercept-site availability sensitivity ensures every retained alternative is chosen. Its four nests have three free lambdas—0.3198, 0.4621, and 0.3345—while the singleton nest containing park 5 is fixed at 1; the joint LR test against its nine-site conditional-logit null is 26.379 on three degrees of freedom (`p=0.00000794`). All three estimates satisfy `0 < lambda <= 1`. The result diagnoses within-region substitution in a restricted availability set; it is not directly comparable with the 36-alternative likelihood, and the current park-by-park welfare accounting does not identify nested-logit log-sum welfare. All three fitted models underlying these diagnostics converge with positive-definite information and choice-set score-sandwich covariance.

AIC and BIC are exported for diagnostic completeness, but comparisons across the 11,970-, 11,831-, and 11,808-row samples are not valid model-selection tests. Only specifications fit to the same observations are directly comparable by those criteria; the primary residual-Bortle and ALR models share the 11,808-row sample.

**Required decision.** Authors must review and justify the pooled-reference constraint before manuscript update. At minimum, compare it with scientifically defensible alternatives such as redefining availability to exclude never-chosen parks or using a prespecified penalized/hierarchical ASC structure, and report sensitivity of the primary coefficients and welfare results. Decide whether the geographic nesting and nine-site availability definition have a behavioral basis before treating the diagnostics as a preferred substitution model. After approval, regenerate every dependent result and revise the methods, tables, figures, and prose together.

## 9. WTP and consumer-surplus estimands

Three monetary calculations existed in the legacy materials:

- the pre-review manuscript methods gave the local linear ratio `-beta_x / beta_cost * C`;
- the Figure 4 code used `C * (exp(-ratio * delta) - 1)` at mean chosen-trip cost $614.03;
- another legacy cell used mean cost over all alternatives ($1,025.32), producing materially different results.

The exponential expression exactly solves for the additional travel cost that offsets a specified attribute change while holding the chosen alternative's deterministic utility constant at the reference cost. It does not recompute expected maximum utility or substitution across the choice set. Accordingly, the canonical output reports **implied WTP for specified attribute improvements**, expressed as equivalent trip-cost changes at mean chosen-trip cost. These estimates are not marginal WTP schedules and are not systemwide log-sum compensating-variation measures.

**Author decision (2026-08-24).** Version `0.2.0` retains the Figure 4 numerical expression and the $614.03 mean chosen-trip reference cost but replaces the nonstandard label “finite-change value.” The canonical table is `results/specified_change_wtp.csv`; Figure 4 and the marked manuscript use that table and identify the reference cost and each attribute increment. The same expression is used for robustness comparisons and welfare-at-risk scenarios, where it is described neutrally as an equivalent trip-cost amount or loss when the direction is not an improvement.

The separate legacy Table S4 diagnostic computes mean chosen travel cost divided by the negative log-cost coefficient. That quantity is not log-sum consumer surplus, and its archived independent z-test does not account for covariance between estimates. It remains only as a clearly labeled provenance diagnostic. A systemwide log-sum estimand would require a coherent market and counterfactual over the documented choice set and remains unresolved.

## 10. Degradation shock, affected visitors, and re-entry

The current scenario applies a positive shock equal to 0.1 of each park's observed standard deviation in ALR or the Bortle-like index. Missing park-specific standard deviations are replaced by the global standard deviation. Per-person loss is evaluated at mean chosen travel cost, converted to an absolute magnitude, and multiplied by affected visitors.

This is a standardized sensitivity scenario, not an empirically forecast change in lighting. Across parks it represents different physical changes; for the Bortle-like index it may reflect moon/weather variability as well as ALAN. The absolute-value operation also hides sign errors rather than diagnosing them.

Affected visitors are estimated as administrative visits divided by 3.2 (lower loss) or 1.1 (upper loss), then multiplied by 0.50. The re-entry factors are external general assumptions, not measured by park/month. The 50% baseline equals 388 dark-sky-dependent respondents divided by all 776 survey contacts; it is a conservative all-contact proportion if every contact excluded before analysis is treated as not dark-sky dependent. The affirmative completed-survey proportion is 388/634 = 61.1987%. Neither proportion establishes population participation for an intercept sample with nonresponse. Version `0.2.0` therefore exports sensitivities at 0.30, 0.50, 0.611987, and 0.70. Multi-park trips may also be counted in more than one park's administrative total.

Aggregation is restricted to April, May, September, and October 2021 and must not be described as annual welfare loss. The version `0.2.0` baseline gives Bortle $23.55m--$68.51m and ALR $11.84m--$34.43m across 31 mapped sites. At the four participation shares, the Bortle range spans $14.13m--$95.91m and the ALR range spans $7.10m--$48.20m across the lower/upper re-entry bounds. A geographic-scope sensitivity restricts accounting to the nine intercept-survey sites, which represent 42.49% of target-month visits; at 50% participation it gives Bortle $10.46m--$30.43m and ALR $4.92m--$14.30m. The 75th/90th-percentile system-quality stress tests map quality to the inverse badness quantiles and improve only worse-condition park-months; their large changes and benefit totals may extend beyond local behavioral support. These scope and target results address maintained scenario assumptions, not sample representativeness or causal policy effects. The archived legacy and pre-review manuscript totals remain historical discrepancies documented in `docs/migration-audit.md`.

**Required decision.** Provide a causal/policy basis for each shock; run alternative absolute, percentage, and physically modeled scenarios; select and justify a population participation share; justify park/month re-entry rates; disclose the global-SD fallback; retain signed welfare changes; address inference beyond the nine intercept sites; and calculate manuscript totals directly from the plotted output.

## 11. Visitation aggregation

NPS counts are fetched from IRMA for 2021. Flagstaff-area monuments are summed into a composite destination. Non-NPS and Utah State Park records come from separate files and name-normalization joins. Administrative “visits” are not necessarily unique people or choice occasions and may differ across agencies in counting practice.

The migrated crosswalk explicitly maps the NPS Flagstaff roll-up to park 19 and does not also map its three component rows. Thirty-one of 37 registry sites have both frozen visitation and 2021 sky metrics, producing 279 park-month rows and 124 rows in the four target months. Six sites lack mapped frozen visitation: Gunnison Gorge NCA, Grand Canyon--Parashant NM, Chimney Rock NM, Valle de Oro NWR, Glen Canyon NRA, and Monument Valley Navajo Tribal Park. `results/welfare_source_mapping.csv` and `results/welfare_site_coverage.csv` make both the used crosswalk and omissions reviewable.

**Required decision.** Document every unit-code/name crosswalk, composite-unit rule, missing unit, counting definition, and source revision. Confirm Utah data reuse terms. Avoid summing an aggregate Flagstaff record together with its component records in the same analysis.

## 12. Manual figures and tables

Tables S1--S4 are manually transcribed in the unchanged pre-review source, `manuscript/cas-dc-sample.tex`, allowing results to drift from analysis files. Figure 4 and Figure 5 can be traced to generated PNGs, but that source's prose totals and coefficients already differ. Figure 1 is PowerPoint-authored; Figure 2 is a QGIS/Illustrator product without a complete export recipe. The marked reviewer version, `manuscript/cas-dc-sample-marked.tex`, replaces the statistical summaries with version 0.2.0 values, adds Tables S4--S6 for reviewer sensitivities, and uses generated Figures 3--5 and S1--S2. It remains a marked review artifact rather than a substitute for generating publication tables directly from machine-readable outputs.

The audited legacy LaTeX reversed the two supplementary image filenames relative to their captions. The unchanged pre-review source retains the corrected legacy assignment, but the marked source replaces both statistical panels with `figures/generated/bortle_proxy_validation_correlations.png` and `figures/generated/bortle_index_distribution_by_site.png`. Figure S2 computes every displayed statistic only after excluding observations with `bortle_observed_class == 9`; its minimum, quartiles, median, maximum, and sample count therefore describe the retained class-1--8 nights. The non-regenerable archived ALR calibration panel is omitted from the marked source and disclosed as a provenance hold.

**Migration treatment.** Generate all statistical tables and data-driven figures from machine-readable outputs and use those outputs in the manuscript build. For conceptual/cartographic assets, record editable source, layer versions, CRS, joins, styling, fonts, export size, checksum, and license. The marked build uses explicit S1/S2 caption blocks and canonical generated figures; retain that assembly when the final publication source is prepared.

## Resolution protocol

For each unresolved item, add a dated author decision containing: question, evidence reviewed, decision, scientific rationale, affected code/config paths, affected manuscript text, sensitivity analysis, approver, and analysis version. Regenerate every downstream artifact after a decision. Never alter a benchmark, checksum, or hard-coded manuscript number solely to make a discrepancy disappear.
