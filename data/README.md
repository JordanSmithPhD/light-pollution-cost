# Data

The analysis uses one survey input available by request and six frozen public
inputs distributed with this repository. All files are CSV. Exact paths,
versions, retrieval dates, and SHA-256 checksums are recorded in `manifest.csv`.

| File | Source and role |
|---|---|
| `raw/survey.csv` | Visitor-intercept survey and analysis-ready choice panel. Request from Jordan W. Smith at [jordan.smith@usu.edu](mailto:jordan.smith@usu.edu). |
| `derived/night_visibility_bortle_panel_20210401_20220531.csv` | Daily 2021-04-01–2022-05-31 night-visibility components derived from NASA VIIRS VNP46A2, NASA MERRA-2, and ERA5. |
| `derived/alr_predictions_20210401_20220531.csv` | Frozen artificial-light-ratio predictions derived from NASA VIIRS Black Marble imagery and the study calibration. |
| `derived/site_locations.csv` | Registry of the 37 modeled park alternatives and survey-site coordinates. |
| `derived/nps_monthly_recreation_visits_2021.csv` | 2021 monthly recreation visits retrieved from the NPS IRMA Visitor Use Statistics API. |
| `derived/utah_state_parks_monthly_visitation_2021.csv` | 2021 monthly visitation for modeled Utah state parks, from the Utah Division of State Parks. |
| `derived/gan_vs_proxy_matched.csv` | Field-minimized Globe at Night validation match containing only the modeled index and two validation measures. |

`public/survey_sample_flow.csv` and `public/survey_descriptives.csv` are
non-identifying aggregate summaries. They are provided for inspection but do not
replace `raw/survey.csv` for reproducing the models.

## Survey file

After receiving the data, place the analysis-ready file at exactly:

```text
data/raw/survey.csv
```

Do not commit this file. `make reproduce` checks its schema, consent codes, row
counts, and choice-set structure before fitting a model. Only affirmative-consent
records enter the analysis.

## Source attribution

- VIIRS Black Marble VNP46A2 Collection 2:
  [10.5067/VIIRS/VNP46A2.002](https://doi.org/10.5067/VIIRS/VNP46A2.002).
- MERRA-2 aerosol data: NASA Global Modeling and Assimilation Office and NASA
  Goddard Earth Sciences Data and Information Services Center.
- ERA5: contains modified Copernicus Climate Change Service information
  (2021–2022). Neither the European Commission nor ECMWF is responsible for any
  use made of the information.
- Globe at Night: NSF NOIRLab/Globe at Night, source data under CC BY 4.0. The
  released match is a selected and transformed derivative.
- NPS visitation: National Park Service IRMA Visitor Use Statistics API,
  calendar year 2021. No claim is made to original U.S. Government works.

The MIT License in the repository root applies to code, not to third-party data.
