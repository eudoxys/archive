# eudoxys/archive — package design (draft 1)

Status: draft for review, 2026-12-10; data storage moved to AWS S3
(decision 20), 2026-12-11

## Purpose

`eudoxys/archive` is the US-wide successor of `eudoxys/wecc` as a data
archive for the Eudoxys `cache` package. It holds hourly **weather** and
**load** data for every county of the contiguous United States, in the
three interconnections, in a public AWS S3 bucket hosted under the AWS Open
Data Sponsorship Program (decision 20); this repository holds the code,
the curated cluster files, and the documentation:

| interconnection | `fips` `SYSTEM` | counties | states with at least one county |
|---|---|---|---|
| Western (WECC) | `WECC` | 407 | 13 (AZ CA CO ID MT NM NV OR SD TX UT WA WY) |
| Eastern | `EAST` | 2,502 | 39 and DC |
| Texas (ERCOT) | `ERCOT` | 199 | 1 (TX) |

and the package `archive` with a CLI (`archive`) to create, maintain, and
update those data. `cache.Cache` finds a file by package name and cache
path, e.g. `Cache(["NY","Albany","W_2023.csv.gz"],package="weather")` is
the archive path `archive/weather/NY/Albany/W_2023.csv.gz`, the object
`weather/NY/Albany/W_2023.csv.gz` of the bucket, downloaded anonymously
from `https://eudoxys-archive.s3.us-west-2.amazonaws.com/weather/NY/Albany/W_2023.csv.gz`.

Included: county weather files (NSRDB, through the `weather` package),
county load files (2018 reference loads and per-year load estimates,
through the `loads` package), the county index and the estimator clusters.

Excluded:

- Alaska and Hawaii (not part of any of the three interconnections; see
  Open questions).
- The raw ResStock/ComStock building-type files (`R??.csv.gz`,
  `C??.csv.gz`) that `eudoxys/wecc` holds: 17 GB for the WECC states
  alone, about 70 GB for the US (estimate). `loads` rebuilds them from
  NREL when needed (decision 5).
- Calibrated (EIA 861M-anchored) county and node estimates, the WECC240
  node model and rooftop PV, which stay in `eudoxys/wecc` and `eudoxys/loads`
  until an EIA-anchored US estimate is designed (planned, decision 17).

Coverage: weather and load estimates for 2018 through the last complete
NSRDB year (2025 at this writing), for all counties of every state in
scope; 2018 reference loads for all counties; earlier years on request
(decision 10).

## Decisions settled

Numbers are permanent: add `Nb` rows for related later decisions; edit a
reversed decision in place and note the date.

| # | Decision |
|---|---|
| 1 | Scope is every county of the contiguous US and DC (3,108 counties). A county's interconnection is the `fips.counties.Counties` `SYSTEM` column (`WECC`, `EAST`, `ERCOT`). CLI names are `WECC`, `EAST` (alias `EASTERN`), and `ERCOT` (alias `TEXAS`). |
| 2 | Files are kept by state, not by interconnection. A state is in an interconnection when at least one of its counties is, and selecting a state covers all its counties (as `eudoxys/wecc` covers all 254 TX counties). Interconnection selects which states (and, for load estimates, which cluster set) a command works on. |
| 3 | The archive layout is `archive/{package}/{path}` (the object key `{package}/{path}` in the bucket, decision 20), the same as `wecc/{package}/{path}` in `eudoxys/wecc`, with `package` in `weather` and `loads` and `path` the `cache.Cache` path (`ST/COUNTY/NAME`, `COUNTY` with spaces replaced by underscores). Files that exist in `eudoxys/wecc` keep their names and contents here. |
| 4 | File contracts are those of `wecc.weather` and `wecc.loads`: weather columns `temperature_degF`, `humidity_pc`, `global_Wpms`, `direct_Wpms`, `diffuse_Wpms`; loads `R.csv.gz`, `C.csv.gz`, `T_elec_1h_training.csv.gz` (2018 reference) and `Estimate_YYYY.csv.gz` (`elec_total_MW`); one row per hour, hour-beginning, UTC `timestamp` index; gzip without a timestamp, so identical data gives identical bytes. Changed 2026-12-12: the third reference file is `T_elec_1h_sectors.csv.gz`, the name under which current `loads` (`loads.total.Total`) writes and reads the 2018 sector loads; `T_elec_1h_training.csv.gz` (sector loads with weather, from older `loads`) is still imported from `eudoxys/wecc` and accepted, but no longer required or built. Added 2026-12-12: `R.csv.gz` or `C.csv.gz` may have every `elec_total_MW` value missing when ResStock or ComStock has no building of that sector in the county (e.g., Loving TX); it is archived as `loads` wrote it, so `cache` users get the same file, and the update reports it. A partly missing column still fails. |
| 4b | Weather files have a sixth column, `wind_mps` (wind speed, m/s), after `diffuse_Wpms`, as `weather` provides it since eudoxys/weather#26 (decided 2026-12-29). The column is required: files with only the five columns of decision 4 are obsolete and fail their check, so `upload`, `import` and `fix` do not use them. When `weather` returns data without wind speed, read from an older archived file (e.g., in `eudoxys/wecc`), `archive weather` and `archive update` download the county again from NSRDB. The bucket was emptied of `weather/` and `loads/` before this change, to be rebuilt from scratch. |
| 5 | The raw ResStock/ComStock building-type files are not archived (size; see Purpose). `archive loads` builds them in the `loads` cache and archives only the files in decision 4. |
| 6 | Every access to GitHub files goes through the GitHub REST API (`https://api.github.com`): reads through the contents API with the raw media type, listings through the git trees API, writes through the git data API (blobs, trees, commits, refs). No `raw.githubusercontent.com` URLs and no `git clone` of the data are needed to read, check, or update the archive. Since decision 20 (2026-12-11) this covers only the GitHub repositories (`eudoxys/wecc` for `import` and `fix`); the data are read and written through the S3 API. |
| 7 | The GitHub token is read from the `GITHUB_TOKEN` environment variable, else from the file `~/.github/token`. Reads work without a token at GitHub's unauthenticated rate (60 requests/hour); writes need one with contents write access. The token is never logged, printed, or written to a file by the package. |
| 8 | Writes never delete. Each push creates one tree on the `base_tree` of the branch head holding only added or changed blobs, then one commit, then moves the branch ref (non-forced). Files that are not present locally, such as everything outside a sparse checkout, are therefore always kept. A ref update that loses a race is retried on the new head. In the bucket (decision 20, 2026-12-11): `archive.storage.Bucket` has no delete operation, only objects whose MD5 differs from the stored ETag are put, and the writer policy denies `s3:DeleteObject`. |
| 9 | Pushes go to a branch (default `archive-update`), never to `main` unless `--branch main` is given explicitly; data reach `main` by pull request so `validate-data.yaml` checks them. Reversed 2026-12-11 by decision 20: data are uploaded straight to the bucket after each file passes its contract check, bucket versioning keeps every earlier version for recovery, and `validate-data.yaml` checks the bucket afterwards. |
| 10 | Weather comes from NSRDB through the `weather` package (`weather.Weather(state,county,year)`), with NSRDB credentials in `~/.nsrdb/credentials.json`. The maintained years are 2018 through last year (`archive update` default); any NSRDB year from 1998 can be added with `archive weather ST YEAR`. |
| 11 | Loads come from the `loads` package, as in `wecc.loads`: the 2018 reference files for every county, and `Estimate_YYYY.csv.gz` for every county with a cluster medoid in `archive/clusters.csv` (columns `county_st,interconnection,medoid`), predicted by `loads.estimator.Estimator` with the medoid's harmonics in `archive/clusters_harmonics.csv`. The WECC rows are copied from `eudoxys/wecc`. |
| 12 | EAST and ERCOT clusters are computed by `archive clusters INTERCONNECTION`, with `loads.cluster.Cluster(...).kmeans(n_clusters=K)` on `elec_total_MW`, `K=6` by default as for WECC (assumption; override with `--clusters K`). Medoids without selected harmonics use `DEFAULT_HARMONICS = [3,2,5]`, the median of the six WECC medoids (assumption; override by adding the medoid to `clusters_harmonics.csv`). |
| 13 | `archive import` seeds the archive from `eudoxys/wecc` through the API (download from `wecc`, upload to `archive`), state by state, for the files in decision 4 and the state and package-wide `loads` files (`units.csv.gz`, `MWH_*`, `CF_*`, `T_*_1MS*`, `industry.csv.gz`, `agriculture.csv.gz`, `floorarea*`). |
| 13b | `archive upload` copies the files already built in a local `cache` folder (`CACHEDIR/{kind}/{version}/ST/COUNTY/NAME`, highest version when a file is in several) to the archive (the bucket since decision 20), for the selected states, years and kinds, or all found; only the county files of decision 4 are uploaded, each after passing its contract check (decided 2026-12-11). |
| 13c | `archive fix` repairs the local `cache` files (every cache version) that fail their gzip CRC check, with the same selection options as `upload`: each is replaced atomically by the first copy that passes its contract, from the archive (the bucket since decision 20), then `eudoxys/wecc`, then, with `--rebuild`, rebuilt from the sources; with `--remove`, a file that cannot be repaired is deleted (decided 2026-12-11). |
| 14 | `cache` scans `eudoxys/archive` first and `eudoxys/wecc` second, both through the API (eudoxys/cache change; see Dependencies). `wecc` stays a fallback until the archive holds all its decision 4 files. Changed 2026-12-11 by decision 20: `cache` reads the archive anonymously over HTTPS from the bucket (`https://{bucket}.s3.{region}.amazonaws.com/{package}/{path}`, no AWS library or credentials needed), and `eudoxys/wecc` second. Done 2026-12-13 (eudoxys/cache#3): the `eudoxys/wecc` fallback is deprecated, and a file found there issues `cache.ArchiveDeprecationWarning`. |
| 15 | A scheduled workflow (`update-archive.yaml`, monthly and on demand) adds missing **weather** files for the last complete year, one job per state, uploading them to the bucket with an AWS role assumed through GitHub OIDC and then checking them (decision 20; before 2026-12-11 it opened one pull request). Load files are updated by hand (`archive update --kind loads`), because a county takes minutes and a large state hours on an empty cache. |
| 16 | CI: `validate.yaml` runs pylint, the fast tests, and the manifest check on a sparse checkout without the data; `validate-data.yaml` runs on pull requests that change `archive/weather/**` or `archive/loads/**` and checks the contract (decision 4) of each changed file, read through the API, without checking out the data. Since decision 20 (2026-12-11), `validate-data.yaml` runs on demand and weekly and checks the bucket's files of the selected states, kinds and years, read anonymously. |
| 17 | Planned: an EIA-anchored US estimate (EIA 861M monthly retail sales, as `wecc_estimate.py` does for WECC) and a validation of the county estimates summed to balancing authorities against EIA-930 hourly demand (`archive/_validate/validate_eia930.py`, EIA key in `~/.eia/api_key`). |
| 18 | Python 3.12 only, because `loads` requires it. |
| 19 | A push of many files is committed in chunks of at most `CHUNK_FILES` (200) changed files, in path order, each chunk a tree on the branch head, a commit (`MESSAGE (part I of N)`), and a ref update as in decision 8, because GitHub refuses (422 "timed out") trees too large to build in time, as for TX weather 2018–2025. A chunk that still times out is split in half and retried. Chunks already committed stay when a later one fails, and running the command again pushes only the rest (decided 2026-12-11). Data no longer go through `Repo.push()` since decision 20; the bucket has no tree limit, and `Bucket.push()` puts one object per file. |
| 20 | The data are kept in a public S3 bucket (default `eudoxys-archive` in `us-west-2`, overridden by `ARCHIVE_BUCKET`, `ARCHIVE_REGION`, `ARCHIVE_ENDPOINT` or `-B|--bucket`) in an AWS account dedicated to it and sponsored by the AWS Open Data Sponsorship Program, which pays storage and downloads; GitHub LFS was rejected for its 10 GiB storage and bandwidth quotas, and Requester Pays because every reader would need an AWS account. Object keys are the archive paths without `archive/`. Reads (status, get, fix, validation, `cache`) are anonymous, by bucket policy (`s3:GetObject`, `s3:ListBucket` for `*`). Writes (push, upload, import, update) use boto3 with the standard AWS credential chain: `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY`, `AWS_PROFILE` (including SSO), or a role (GitHub OIDC in CI); the IAM writer policy allows `s3:PutObject` and `s3:ListBucket` only. Bucket versioning is on, so an overwritten object can be restored. Setup and operation are in `archive/README.md` (decided 2026-12-11). |

## Conventions inherited

From `eudoxys/wecc` (the code of `wecc.weather` and `wecc.loads` is the
starting point of `archive.weather` and `archive.loads`):

- `update(state,year,refresh=False,folder=None)` returns a frame indexed by
  county with `status` (`added`, `refreshed`, `unchanged`, `skipped`,
  `failed`); a county failure is reported, not raised.
- Files are validated before they replace anything and are written
  atomically.
- Credentials are checked before the first download, not discovered by a
  failure halfway through a state.

From the `eudoxys-package` skill: package layout, `cli.py` conventions
(`-d|--debug`, `-w|--warning`, exit codes), pdoc docstrings, `_test` and
`_validate` folders, MANIFEST, CI workflows, approved-issue rule, releases
`YEAR.MONTH.SEQUENCE`.

## Module layout

```
archive/
  __init__.py       package docs, re-exports
  cli.py            main(): archive COMMAND ...
  regions.py        interconnections(), states(ic), counties(st), county index
  github.py         GitHub REST client: Repo(owner,name,token).get/exists/list_files/push (eudoxys/wecc reads)
  storage.py        S3 bucket client: Bucket(name,region).get/exists/list_files/list_folders/push (decision 20)
  weather.py        update(state,year,...): county weather files (weather package)
  loads.py          update(state,year,...): county load files (loads package)
  remote.py         status(), push(), upload() and fix() (cache), copy() (import), update()
  clusters.py       clusters(interconnection,k): EAST/ERCOT medoids (loads package)
  clusters.csv      county -> medoid (county_st,interconnection,medoid)
  clusters_harmonics.csv  medoid -> [yearly,weekly,daily] harmonics
  README.md         bucket setup and operation (Open Data application, policies, credentials)
  _test/            fast tests (synthetic data, fake GitHub API, moto S3)
  _review/          marimo notebook to look at archived files (review.py)
  _validate/        contract checks used by CI, EIA-930 validation
  # planned
  estimate.py       EIA 861M-anchored county estimate (decision 17)
```

### CLI

```
archive states [-i IC]                       list states (and counties) in scope
archive status [-i IC] [-s ST] [-y YEAR] [-k KIND] [-B BUCKET]
                                             compare the archive with the required files
archive weather ST YEAR [-r] [-q] [-f DIR]   build county weather files locally
archive loads ST YEAR [-r] [-q] [-f DIR]     build county load files locally
archive clusters IC [-K K]                   compute EAST or ERCOT clusters
archive push [-f DIR] [-B BUCKET] [-m MSG] [PATH ...]
                                             upload local files to the bucket (no deletes)
archive upload [-i IC] [-s ST] [-y YEAR] [-k KIND] [-B BUCKET] [-C CACHEDIR] [-n]
                                             upload local cache files (decision 13b)
archive fix [-i IC] [-s ST] [-y YEAR] [-k KIND] [-B BUCKET] [-C CACHEDIR] [--rebuild] [--remove] [-n]
                                             repair cache files that fail the CRC check (13c)
archive import [-s ST] [-B BUCKET] [-r]      copy decision 13 files from eudoxys/wecc
archive update [-i IC] [-s ST] [-y YEAR] [-k KIND] [-B BUCKET] [--dry-run]
                                             status + build missing + upload, state by state
archive get PACKAGE/PATH [-B BUCKET] [-o FILE]
                                             download one archived file (anonymous)
```

Reads need no credentials; push, upload, import and update need AWS
credentials allowed to write the bucket (decision 20, `archive/README.md`).

`archive --help` lists every command with all its arguments and options;
`archive COMMAND --help` lists those of one command.

Every command accepts `-v|--verbose`, which prints one progress line per
step on standard error (folder listed, file read, built, uploaded), `-d|--debug`, which shows the traceback of an exception (otherwise
only its message is printed, `ERROR [archive]: MESSAGE`, with exit code 1),
and `-w|--warning`. The selection options `-s`, `-y` and `-k` take one
value, a comma-separated list, or (for `-s` and `-y`) an inclusive range:
`-s RI,ME-NH` selects RI and the states in scope from ME to NH
alphabetically, `-y 2018-2020,2024` four years, and `-k weather,loads`
both kinds. They can also be repeated; repeated items count once.

### Contracts

`weather.update` and `loads.update` behave as their `wecc` counterparts
(decision 4 and Conventions), with any state of decision 1 in place of a
WECC state. `remote.status(...)` returns one row per required file:
`state`, `county`, `kind`, `year`, `path`, `exists` (in the bucket).

## Sources

| output | primary source | fallback | anchor/reconciliation |
|---|---|---|---|
| `W_YYYY.csv.gz` | NSRDB GOES aggregated v4 via `weather` | none (county reported `failed`) | none |
| `R`, `C`, `T_elec_1h_sectors` (2018) | ResStock/ComStock 2018 via `loads` | none | none |
| `Estimate_YYYY.csv.gz` | `loads.estimator.Estimator` with county weather | none | not calibrated (decision 17) |
| `clusters.csv` | WECC: `eudoxys/wecc`; EAST/ERCOT: `archive clusters` | none | none |

## Method

1. **Status.** List the bucket under `{package}/{ST}/` (one S3 listing
   per state and package, 1,000 objects per request) and compare it with
   the required files of each county and year (decision 4, 11).
2. **Build.** For missing (or, with `--refresh`, all) files, run
   `weather.update` or `loads.update` into a local work folder (default
   `archive/` of the working copy, ignored when not a clone). The report
   gives the number of these files as `to_build`, also with `--dry-run`.
3. **Check.** Each file passes its contract check before it is written.
4. **Upload.** As soon as a county is built, put its new or changed files
   into the bucket (so an interrupted update keeps every finished county),
   one object per file, skipping files whose MD5 matches the stored ETag
   and never deleting (decisions 8 and 20); the upload's description
   (`Update weather NV 2025`) is stored as object metadata.
5. **Check.** `validate-data.yaml` checks the bucket's files of the
   updated states; bucket versioning allows a bad upload to be rolled back.

Differences from reference totals are not computed in this version.

## Outputs

### `archive/weather/ST/COUNTY/W_YYYY.csv.gz`

Key: `timestamp` (UTC, hour-beginning).

| column | dtype | notes |
|---|---|---|
| `timestamp` | datetime (UTC) | index |
| `temperature_degF` | float | dry-bulb |
| `humidity_pc` | float | relative humidity, % |
| `global_Wpms` | float | GHI, W/m² |
| `direct_Wpms` | float | DNI, W/m² |
| `diffuse_Wpms` | float | DHI, W/m² |
| `wind_mps` | float | wind speed 10 m above ground, m/s (decision 4b) |

### `archive/loads/ST/COUNTY/Estimate_YYYY.csv.gz`

| column | dtype | notes |
|---|---|---|
| `timestamp` | datetime (UTC) | index |
| `elec_total_MW` | float | uncalibrated estimate, MW |

Example rows (values are illustrative only):

```
timestamp,elec_total_MW
2025-01-01 00:00:00+00:00,412.7
2025-01-01 01:00:00+00:00,398.2
```

The 2018 reference files have the columns `loads` writes (see
`loads.residential`, `loads.commercial`, `loads.total`).

### `archive/counties.csv`

The county index (`ST,COUNTY,FIPS,interconnection`), written by
`archive states --write` from `fips` so readers without `fips` can map
states to interconnections.

## Files and formats

Gzipped CSV as in decision 4. Size estimates (from the `eudoxys/wecc`
averages; to confirm on real data):

| part | per county | US (3,108 counties) |
|---|---|---|
| weather, one year | 86 kB | 0.27 GB |
| weather, 2018–2025 | 0.7 MB | 2.1 GB |
| 2018 reference loads (R, C, T) | 0.7 MB | 2.1 GB |
| load estimate, one year | 0.1 MB | 0.3 GB |
| total, 2018–2025 | | about 6.6 GB |

S3 has no practical size limit for this archive (objects up to 5 TB; one
`PutObject` up to 5 GB, so every file here is a one-part upload whose ETag
is its MD5). Under the sponsorship, storage and downloads cost the
maintainers nothing; with versioning on, overwritten versions also count
toward storage (see Known issues).

## Dependencies and gaps in sibling packages

| need | status |
|---|---|
| county index with interconnection | `fips.counties.Counties` `SYSTEM` ✔ |
| NSRDB county weather | `weather.Weather` ✔ |
| 2018 reference loads, estimator | `loads.residential`, `loads.commercial`, `loads.total`, `loads.estimator` ✔ |
| clustering | `loads.cluster.Cluster` ✔ (WECC clusters only computed so far) |
| harmonics for EAST/ERCOT medoids | none; `loads/_explore/explore_estimator.py` to be run (decision 12 default until then) |
| `cache` reading this archive | eudoxys/cache: read `https://{bucket}.s3.{region}.amazonaws.com/{package}/{path}` anonymously, then `eudoxys/wecc`, which issues `cache.ArchiveDeprecationWarning` ✔ (eudoxys/cache#3; decision 14) |
| S3 access | `boto3` (PyPI), for the package; tests use `moto` (PyPI) |
| EIA-930 demand for validation | `eia.form930` ✔ |

## Known issues to handle

- Until the Open Data application is accepted, the bucket (if created)
  is paid by its account owner, including downloads; keep it private or
  small until then (see `archive/README.md`).
- Versioning keeps every overwritten object; a lifecycle rule expiring
  noncurrent versions after 90 days bounds the storage (in the setup).
- Unauthenticated GitHub API reads (`import`, `fix` fallback to
  `eudoxys/wecc`) are limited to 60 requests/hour per IP; set a token.
- `fips` county names with non-ASCII characters (`Doña Ana NM`) are used
  as-is in paths; git quotes them in `git ls-files` unless
  `core.quotepath=off`.
- Three stray `20??/C.csv.gz` files in `eudoxys/wecc` are not imported.
- NSRDB publishes a year some months after it ends; until then
  `archive update` reports that year's files `failed`, not missing data.

## Open questions

1. Alaska and Hawaii: exclude (current), or add as `AK` and `HI` systems
   with weather only (NSRDB covers HI fully and AK partially; `loads`
   reference data do not cover them).
2. Seed from `eudoxys/wecc` (decision 13) or rebuild WECC from sources so
   the whole archive comes from one code version.
3. Years before 2018: keep on request only (current), or maintain a fixed
   range such as 2015–present.
4. Bucket name and region: `eudoxys-archive` in `us-west-2` (assumption,
   the region of most Open Data datasets); to confirm when the Open Data
   account is created.
5. Should `cache` keep reading `eudoxys/wecc` through GitHub, or should the
   WECC data be imported into the bucket (`archive import`) and `wecc`
   retired as a data source?
