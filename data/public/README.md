# Public survey summaries

This directory contains disclosure-minimized, one-way aggregate summaries of the
visitor survey. It does not contain respondent-level microdata and cannot be used
to reproduce the exact choice models without separately authorized access to the
controlled analysis panel.

The release rules are deliberately conservative:

- only records with the study's affirmative participation-consent code are
  eligible for aggregation;
- no respondent or choice-set identifiers, dates, parks, locations, routes,
  destination patterns, free text, or record-level environmental/travel values
  are distributed;
- displayed categorical cells and their complements must each contain at least
  20 respondents;
- continuous summaries require at least 50 observations and are limited to a
  mean or standard deviation rounded to one decimal place; and
- detailed gender, race/ethnicity, education, and income categories are omitted
  when their release would expose small cells. Education and income appear only
  as broad, manuscript-relevant binary summaries whose cells and complements
  exceed the release threshold.

These thresholds are project disclosure controls, not a legal safe harbor or a
claim that participation consent authorized open microdata release. Exact survey
records, the expanded choice panel, the full codebook, and generated model panel
remain controlled. See `data/README.md` for the access boundary.
