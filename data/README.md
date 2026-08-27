# Data organization and access

The repository uses an immutable staged-data convention:

- `raw/`: original participant or vendor/API responses; never modified and never committed.
- `interim/`: deterministic transformations that still may contain sensitive fields; never committed.
- `processed/`: analysis-minimal participant-level model input; generated locally and ignored pending disclosure review.
- `derived/`: frozen non-participant environmental, validation, site, and visitation snapshots used by the offline workflow. Their distribution status still varies; consult the manifest rather than assuming every file is public.
- `public/`: disclosure-minimized, one-way survey aggregates approved for the public release. These are not respondent-level data and do not replace the controlled model panel.

The legacy `analysis/Data/Survey/` files contain IP addresses, email fields, Qualtrics response identifiers, ZIP codes, exact coordinates, and free text. Do not publish them. `alan-ces prepare` first validates the controlled consent field and retains only the affirmative participation-consent code. It then reads only named analytical columns, merges environmental attributes, remaps the internal respondent key to a sequential choice-set identifier, drops consent, dates, and source identifiers, and refuses to write any column on the sensitive-name denylist.

The generated `data/processed/model_panel.csv` remains respondent-level data. Its public release requires an affirmative review under the study consent, IRB, data-use agreements, and institutional policy. Code can be fully public while this artifact is distributed through a controlled-access repository.

The files under `data/public/` contain static aggregate summaries only. Categorical cells and their inferable complements must each contain at least 20 respondents; continuous statistics require at least 50 observations and are restricted to rounded means and standard deviations. These are project disclosure rules, not a claim that the original participation consent authorized open microdata release.

`manifest.csv` records source, access status, retrieval/version information, and SHA-256 hashes for frozen inputs. Hash changes are treated as a new data version, never silently accepted.

Source-specific attribution and reuse notices for the distributed public inputs
are in `../THIRD_PARTY_NOTICES.md`.

Rows marked `review-license` or `review-release` are local reproducibility inputs, not approved public artifacts. The Utah State Parks visitation snapshot and calibrated ALR prediction derivative remain held for reuse-rights review. The site registry remains held for Indigenous/tribal-location, source-attribution, and governance review. The NPS ALR calibration observation table is retained for provenance review but is not consumed by the canonical pipeline because the complete satellite-side calibration match was not preserved.
