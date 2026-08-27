# Third-party data notices

The MIT License applies to the software in this repository, not to third-party
data or assets. The following notices cover the frozen public inputs distributed
with analysis version `0.2.0`. Redistribution of a project derivative does not
imply endorsement by a source organization.

## Night-visibility panel

`data/derived/night_visibility_bortle_panel_20210401_20220531.csv` is a modified
analytical derivative of:

- NASA VIIRS Black Marble VNP46A2, Collection 2, DOI
  [10.5067/VIIRS/VNP46A2.002](https://doi.org/10.5067/VIIRS/VNP46A2.002). Cite
  Román et al. (2018), *Remote Sensing of Environment* 210:113–143,
  DOI [10.1016/j.rse.2018.03.017](https://doi.org/10.1016/j.rse.2018.03.017).
- NASA Global Modeling and Assimilation Office MERRA-2 aerosol data,
  Google Earth Engine collection `NASA/GSFC/MERRA/aer/2`. NASA/GMAO and the
  NASA Goddard Earth Sciences Data and Information Services Center are
  acknowledged as the source and distributor.
- ERA5 hourly data from the Copernicus Climate Change Service. Contains
  modified Copernicus Climate Change Service information (2021–2022). Neither
  the European Commission nor the European Centre for Medium-Range Weather
  Forecasts is responsible for any use that may be made of the Copernicus
  information or data it contains. See the
  [Copernicus Products licence](https://cds.climate.copernicus.eu/licences/licence-to-use-copernicus-products).

The released panel combines and transforms source variables. Its project-specific
construction and scientific limitations are documented in
`docs/data-provenance.md` and `docs/assumptions.md`.

## Globe at Night derivative

`data/derived/gan_vs_proxy_matched.csv` contains selected, transformed, and
matched fields from 2021–2022 Globe at Night observations. Credit: Globe at
Night, a program of NSF NOIRLab. Source data are provided under the
[Creative Commons Attribution 4.0 International licence](https://creativecommons.org/licenses/by/4.0/).
The public derivative removes observation identifiers, coordinates, dates,
device serials, and comments. A small number of remaining measurement pairs may
still be linkable to intentionally public source observations; they are not
visitor-survey records.

## National Park Service visitation statistics

`data/derived/nps_monthly_recreation_visits_2021.csv` is a frozen, normalized
response from the National Park Service IRMA Visitor Use Statistics API for
calendar year 2021, retrieved on 2026-04-07. The API documentation is available
at <https://irmaservices.nps.gov/v3/rest/Stats/help>, and the Visitor Use
Statistics portal is available at <https://irma.nps.gov/Stats/>. No claim is made
to original U.S. Government works.

## Archived Figure 3

`manuscript/Figure3.png` is the checksummed submitted figure retained because its
exact historical rendering environment is unavailable. It is an author-created
visualization of project derivatives; the underlying third-party data notices
above continue to apply.
