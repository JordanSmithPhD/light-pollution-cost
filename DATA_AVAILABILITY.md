# Data availability

## Public files

The repository distributes the analysis code, locked Python environment, tests,
an output-free reproduction notebook, and the inputs classified as `public` or
`public-derived` in `data/manifest.csv`. Public survey information is limited to
the disclosure-minimized one-way aggregates in `data/public/`.

## Controlled survey records

The raw visitor survey, full codebook, geocoded and routing intermediates,
respondent-by-alternative panels, and generated `data/processed/model_panel.csv`
are not publicly distributed. Removing direct identifiers is insufficient because
combinations of trip costs, destinations, daily environmental conditions, and
other attributes can permit linkage to dates or geography. The canonical workflow
therefore validates the consent field, retains only affirmative-consent choice
sets, and keeps the exact panel behind the study's applicable ethical,
institutional, and data-use controls.

Researchers seeking exact reproduction should contact the corresponding author
and follow the institutionally approved access process. An authorized copy must
be provisioned at the configured path without adding it to Git. Participation in
the original survey is not represented as consent to open microdata publication.

## Third-party and review-held inputs

Files marked `review-license` or `review-release` in `data/manifest.csv` are not
included in the public release until their redistribution and governance reviews
are documented. The public repository may therefore verify the package and all
data-independent tests while an exact end-to-end manuscript reproduction also
requires authorized access to the controlled and review-held inputs.

The MIT License applies to code only. Each dataset and third-party asset retains
its own source attribution, access conditions, and reuse terms.
