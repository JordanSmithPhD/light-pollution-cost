# Geographic nested-logit robustness

## Purpose and scope

Reviewer 2 requested a geographic nested-logit check of the conditional-logit
independence-of-irrelevant-alternatives assumption. The available sampling design
does not support a conventional four-to-six-nest model on the stated 36-site
choice set: in the primary complete-case sample, choices occur only at the nine
parks where intercept surveys were conducted. Twenty-seven alternatives are
never chosen.

The reproducibility workflow therefore keeps two analyses separate:

1. `full_retained_36_common_lambda_diagnostic` retains all 36 modeled
   alternatives and estimates one common dissimilarity parameter across four
   outcome-blind geographic nests. It is a low-power diagnostic, not a claim
   that four separate nest parameters are identified.
2. `nine_intercept_site_availability_sensitivity` restricts availability to the
   nine parks at which choices were sampled, re-estimates the conditional-logit
   null, and estimates a four-nest model with one parameter for each
   non-singleton nest. This is an availability-set sensitivity. It must be
   compared with its own nine-site conditional-logit null, not directly with
   the 36-site model.

Neither analysis replaces the canonical conditional-logit models.

## Outcome-blind nests

The site registry's latitude and longitude are transformed to three-dimensional
unit-sphere coordinates and clustered by complete linkage. This uses no choice,
night-sky, visitation, or welfare outcome. Cluster labels are stabilized by
sorting centroids west-to-east and then south-to-north. The resulting K=4
memberships are frozen in `src/alan_ces/nested_logit.py`; every run reconstructs
them from the checksummed registry and fails if they differ.

For the 36-alternative diagnostic, observed support is:

| Nest | Alternatives | Parks ever chosen | Choices |
|---:|---:|---:|---:|
| 1 | 18 | 8 | 321 |
| 2 | 7 | 1 | 12 |
| 3 | 5 | 0 | 0 |
| 4 | 6 | 0 | 0 |

Separate parameters for nests 2--4 would not provide credible evidence about
within-nest substitution. The full-set model therefore estimates a single
common parameter.

For the nine-site sensitivity, the nests are `{3,6}`, `{5}`, `{4,8}`, and
`{1,2,7,10}`. The singleton nest `{5}` has its dissimilarity fixed at one;
parameters for the other three nests are estimated.

## Likelihood and inference

For nest `m`, with dissimilarity `lambda_m`, the probability used by the code is

```text
P(j) = exp(V_j / lambda_m)
       * [sum(k in m) exp(V_k / lambda_m)]^(lambda_m - 1)
       / sum(r) [sum(k in r) exp(V_k / lambda_r)]^lambda_r.
```

Setting every `lambda_m` to one reproduces the conditional-logit likelihood and
probabilities. Dissimilarities are estimated as `lambda=exp(tau)`. The diagnostic
optimization permits `lambda>1` so an estimate that violates random-utility
consistency is reported rather than silently forced to the null boundary.

The code retains independent choice-set score contributions, numerically
differentiates the analytic score for the observed information, and reports the
choice-set sandwich covariance with finite correction `G/(G-K)`. Individual
Wald tests evaluate `tau=0` (equivalently `lambda=1`). The likelihood-ratio test
is joint across all free dissimilarities. Optimizer convergence, the maximum
absolute score, and information eigenvalues are exported.

## Verified results

Using the canonical frozen-panel Bortle lineage and the 333-choice-set primary
sample:

- the 36-site common parameter is `lambda=0.96038` (delta-method sandwich
  SE `0.12658`); Wald `p=0.7591`; LR statistic `0.1021`, `df=1`, `p=0.7493`.
  The data do not reject the conditional-logit restriction under this low-power
  common-parameter diagnostic;
- the 36-site implied WTP for a one-class improvement is effectively unchanged:
  `$61.34` under conditional logit and `$61.37` under the common-lambda model;
- within the nine-site availability sensitivity, the three free parameters are
  `0.31984`, `0.46209`, and `0.33447`. The joint LR statistic is `26.3793`
  (`df=3`, `p=0.00000794`), and each estimate lies in `(0,1]`;
- implied WTP for a one-class improvement is `$45.52` in the nine-site conditional
  logit and `$42.60` in the corresponding nested logit. The larger difference
  from the 36-site value is principally an availability-set effect, not a pure
  IIA effect.

All figures are generated outputs and should be regenerated after any change to
the panel, site registry, canonical Bortle construction, model covariates, or
alternative-specific-constant policy.

## Welfare limitation

The exported monetary comparison deliberately uses the same equivalent-trip-cost
expression as the migrated Figure 4 calculation. It reports implied WTP for the
specified one-class improvement and labels it as **not** a marginal WTP schedule
or log-sum welfare measure. The current park-by-park aggregation in
`src/alan_ces/welfare.py` contains no log-sum term, so it cannot measure how a
nested substitution structure changes system welfare.

A valid substitution-welfare comparison would have to define one coherent
market and counterfactual, compute the nested expected-maximum-utility log-sum
before and after the same system-level shock, and multiply the resulting
per-person change once by a documented market population. Computing isolated
park shocks and multiplying each ex-ante system log-sum by that park's observed
visitation would double-count or inconsistently redefine the market. That market
definition is not identified by the retained data and remains an author decision.

## Generated outputs

- `results/nested_logit_nest_assignments.csv`
- `results/nested_logit_nest_support.csv`
- `results/nested_logit_lambda_tests.csv`
- `results/nested_logit_model_comparison.csv`
- `results/nested_logit_coefficients.csv`
- `results/nested_logit_specified_change_wtp_comparison.csv`
- `results/nested_logit_diagnostics.json`
