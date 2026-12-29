# Eudoxys US County Load and Weather Archive

Hourly weather and electric load data for every county of the contiguous
United States, in the Western (WECC), Eastern and Texas (ERCOT)
interconnections, kept in the public AWS S3 bucket `eudoxys-archive`
(`us-west-2`) under the AWS Open Data Sponsorship Program. Anyone can read
the files anonymously, at no cost, over HTTPS or with any S3 client.

| | |
|---|---|
| Bucket | `s3://eudoxys-archive` (ARN `arn:aws:s3:::eudoxys-archive`), region `us-west-2` |
| Landing page | <https://eudoxys-archive.s3.us-west-2.amazonaws.com/index.html> |
| Tutorial | [get-to-know-a-dataset.ipynb](get-to-know-a-dataset.ipynb) |
| Coverage | 3,108 counties in 48 states and DC; Alaska and Hawaii are not covered |
| Years | weather and load estimates 2018 to the last complete year; reference loads 2018 |
| Format | gzipped CSV, one row per hour in UTC |
| Size | about 6.6 GB when complete |
| Update | monthly |
| License | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (see [License and attribution](#license-and-attribution)) |
| Maintainer | Eudoxys Sciences LLC; issues at <https://github.com/eudoxys/archive/issues> |
| Code | <https://github.com/eudoxys/archive> (builds and checks the data), <https://github.com/eudoxys/weather>, <https://github.com/eudoxys/loads> |

## Organization

```
index.html                                   landing page
weather/ST/COUNTY/W_YYYY.csv.gz              hourly weather of a county and year
loads/ST/COUNTY/R.csv.gz                     2018 residential load by end use
loads/ST/COUNTY/C.csv.gz                     2018 commercial load by end use
loads/ST/COUNTY/T_elec_1h_sectors.csv.gz     2018 load of each sector and the total
loads/ST/COUNTY/Estimate_YYYY.csv.gz         estimated total load of a year
```

- `ST` is the state's two-letter postal abbreviation (`DC` for the District
  of Columbia).
- `COUNTY` is the US Census county name without "County", "Parish" or
  "Borough", with spaces replaced by underscores, e.g., `weather/AZ/La_Paz/`,
  `loads/FL/Miami-Dade/`, `weather/VA/Virginia_Beach_City/` (names as in the
  Eudoxys [`fips`](https://github.com/eudoxys/fips) county index). Names with
  non-ASCII letters keep them, e.g., `weather/NM/Doña_Ana/`.
- A state covers all its counties, whatever their interconnection; the
  interconnection of each county is the `SYSTEM` column of the `fips`
  county index.
- The layout is the cache path of the Eudoxys
  [`cache`](https://github.com/eudoxys/cache) package
  (`{package}/{state}/{county}/{file}`), so the `weather` and `loads`
  packages read the files directly when they are not in a user's local
  cache.
- Some WECC counties also hold files imported from the earlier Eudoxys WECC
  archive (`eudoxys/wecc`), such as `T_elec_1h_training.csv.gz` (2018
  sector loads with weather) and `Estimate_2018-2022.csv.gz` (one file of
  five years of estimates). They follow the same conventions.

Object metadata `x-amz-meta-archive-message` records the update that wrote
each object (e.g., `Update weather NV 2025`). Every new or changed object
is announced on the SNS topic
`arn:aws:sns:us-west-2:065383236484:eudoxys-archive-object_created`, to
which an Amazon SQS queue or AWS Lambda function can subscribe to pick up
the monthly updates automatically. Bucket versioning keeps
overwritten versions for 90 days.

## File format

Every file is a gzip-compressed CSV table:

- One row per hour of its year: 8,760 rows, or 8,784 in a leap year.
- The first column, `timestamp`, is the beginning of the hour in UTC, written
  as `YYYY-MM-DD HH:MM:SS+00:00`. (In `C.csv.gz` the header of this column is
  empty; read the first column as the index, as below.)
- The other columns are floating-point values; each name ends with its unit.
- The gzip header has no timestamp, so identical data give identical bytes,
  and an object's ETag (its MD5) changes only when its data change.

```python
import pandas as pd
url = "https://eudoxys-archive.s3.us-west-2.amazonaws.com/weather/NV/Clark/W_2020.csv.gz"
data = pd.read_csv(url, index_col=0, parse_dates=[0])
```

## Data dictionary

### Weather: `weather/ST/COUNTY/W_YYYY.csv.gz`

| column | unit | meaning |
|---|---|---|
| `timestamp` | UTC | beginning of the hour |
| `temperature_degF` | °F | dry-bulb air temperature |
| `humidity_pc` | % | relative humidity |
| `global_Wpms` | W/m² | global horizontal irradiance (GHI) |
| `direct_Wpms` | W/m² | direct normal irradiance (DNI) |
| `diffuse_Wpms` | W/m² | diffuse horizontal irradiance (DHI) |
| `wind_mps` | m/s | wind speed 10 m above ground |

Source: NSRDB GOES aggregated (version 4) through the NSRDB API, read at the
grid cells of each county and averaged over the county by the Eudoxys
[`weather`](https://github.com/eudoxys/weather) package.

### Residential and commercial loads: `loads/ST/COUNTY/R.csv.gz`, `C.csv.gz`

Hourly 2018 load of the county's residential (`R`) or commercial (`C`)
buildings, in MW (average power over the hour), by end-use category.

| column | unit | meaning |
|---|---|---|
| `timestamp` | UTC | beginning of the hour |
| `elec_baseload_MW` | MW | electric load other than heating and cooling (lighting, appliances, plug loads, water heating, ...) |
| `elec_cooling_MW` | MW | electric space cooling |
| `elec_heating_MW` | MW | electric space heating |
| `elec_dg_MW` | MW | rooftop solar generation, as a negative load (≤ 0) |
| `elec_total_MW` | MW | `elec_baseload_MW + elec_cooling_MW + elec_heating_MW` |
| `nonelec_baseload_MW` | MW | non-electric fuel use (gas, propane, oil, wood, district) other than heating and cooling, as an energy rate |
| `nonelec_cooling_MW` | MW | non-electric space cooling |
| `nonelec_heating_MW` | MW | non-electric space heating |
| `nonelec_total_MW` | MW | sum of the three non-electric columns |
| `elec_net_MW` | MW | `elec_total_MW + elec_dg_MW` (load net of rooftop solar) |

Source: NREL ResStock and ComStock 2018 (AMY 2018) end-use load profiles
of the county's building types, from the
[OEDI building stock data](https://registry.opendata.aws/nrel-pds-building-stock/),
aggregated by the Eudoxys [`loads`](https://github.com/eudoxys/loads)
package (`loads.residential.Residential`, `loads.commercial.Commercial`).

A county with no buildings of a sector in ResStock or ComStock (e.g., no
ResStock homes in Loving County, TX) has every value of that file missing.

### Sector loads: `loads/ST/COUNTY/T_elec_1h_sectors.csv.gz`

| column | unit | meaning |
|---|---|---|
| `timestamp` | UTC | beginning of the hour |
| `elec_residential_MW` | MW | residential electric load (`elec_total_MW` of `R.csv.gz`) |
| `elec_commercial_MW` | MW | commercial electric load (`elec_total_MW` of `C.csv.gz`) |
| `elec_industrial_MW` | MW | industrial electric load, flat (annual energy / 8,760 h) |
| `elec_agricultural_MW` | MW | agricultural electric load, flat |
| `elec_transportation_MW` | MW | transportation electric load (0 in this version) |
| `elec_total_MW` | MW | sum of the sector columns |

Sources: as above for residential and commercial; NREL
[US County-Level Industrial Energy Use](https://data.nrel.gov/submissions/97)
for industrial and agricultural loads (`loads.total.Total`). Rooftop solar
is not subtracted, and large loads such as data centers are not included.

### Load estimates: `loads/ST/COUNTY/Estimate_YYYY.csv.gz`

| column | unit | meaning |
|---|---|---|
| `timestamp` | UTC | beginning of the hour |
| `elec_total_MW` | MW | estimated total electric load |

Computed by `loads.estimator.Estimator`, a time-series model (TSGAM) fitted
to the 2018 sector loads and weather of a representative county of the
county's cluster, and driven by the county's weather of the year. The
estimates are **not calibrated** to utility sales or to measured demand.
Counties of the Eastern and Texas interconnections get estimates once their
clusters are computed; until then only WECC counties have them.

## Coverage and completeness

The archive is filled state by state. A county may lack some years or files
while an update is in progress, and the weather of a year is added only
after NSRDB publishes it (some months after the year ends). List a county's
prefix to see which files it has:

```bash
aws s3 ls --no-sign-request s3://eudoxys-archive/loads/NV/Clark/
```

or run `archive status -s ST [-y YEAR] [-k weather,loads] -m` with the
`archive` package to list what is missing.

## Quality control

Before upload, every file is checked against its contract (columns, hourly
UTC index with one row per hour of its year, no missing values except as
noted above) by `archive/_validate/contracts.py`. A weekly workflow checks
the last year's files in the bucket again
(`archive/_validate/validate_files.py`).

## Limitations

- Load files are modeled, not measured. The 2018 reference loads reflect
  the NREL building stock models; the yearly estimates are not anchored to
  EIA sales or balancing authority demand.
- Industrial and agricultural loads are flat over the year.
- Transportation (electric vehicle) load is zero, and large loads such as
  data centers are not included.
- Weather is a county average and does not resolve differences within a
  county (e.g., mountains and valleys).
- Alaska and Hawaii are not covered.

## Access

```bash
# HTTPS
curl -O https://eudoxys-archive.s3.us-west-2.amazonaws.com/weather/NV/Clark/W_2020.csv.gz
# AWS CLI, no account needed
aws s3 ls --no-sign-request s3://eudoxys-archive/weather/NV/
aws s3 sync --no-sign-request s3://eudoxys-archive/weather/RI/ weather/RI/
```

```python
# Eudoxys packages (pip install --upgrade eudoxys; epm install weather loads)
from weather import Weather
from loads import Total
weather = Weather("NV", "Clark", 2020)
total = Total("NV", "Clark")
```

## License and attribution

The data in this bucket are licensed under the
[Creative Commons Attribution 4.0 International License (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).
The code that builds them is licensed under the MIT License
(<https://github.com/eudoxys/archive/blob/main/LICENSE>).

The data are derived from the following sources, whose licenses also
require attribution:

- NSRDB: Sengupta, M., Y. Xie, A. Lopez, A. Habte, G. Maclaurin, and
  J. Shelby (2018). "The National Solar Radiation Data Base (NSRDB)."
  *Renewable and Sustainable Energy Reviews* 89: 51-60. Data from
  <https://nsrdb.nrel.gov/>, licensed under CC BY 3.0 US.
- ResStock and ComStock: NREL, End-Use Load Profiles for the U.S. Building
  Stock, 2018 (AMY 2018), Open Energy Data Initiative,
  <https://registry.opendata.aws/nrel-pds-building-stock/>, licensed under
  CC BY 4.0.
- Industrial and agricultural energy use: McMillan, C., and V. Narwade
  (2018). "United States County-Level Industrial Energy Use." NREL Data
  Catalog. <https://doi.org/10.7799/1481899>, licensed under CC BY 4.0.

## Citation

Chassin, David P., "US load and weather data archive for Eudoxys packages"
(2026). Eudoxys Sciences LLC. <https://www.eudoxys.com/archive>.

Eudoxys US County Load and Weather Archive was accessed on DATE at
<https://registry.opendata.aws/eudoxys-archive>.

## Acknowledgments

This work was authored in part for the U.S. Department of Energy (DOE) by
the National Laboratory of the Rockies under Contract No. DE-AC36-08GO28308
through a grant from the Grid Controls and Communications Division and by
Lawrence Livermore National Laboratory under Contract DE-AC52-07NA27344
through a grant from the Advanced Grid Modeling Program.
