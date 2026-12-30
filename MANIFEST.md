# MANIFEST

Map of the `eudoxys/archive` repository. Every tracked file is covered by
one row or glob below; check with `python .github/check_manifest.py`.
Rows marked "(optional)" may match no file. The data are not in the
repository; they are objects of the archive bucket (see Data).
Update this file in the same PR that adds, moves, or deletes a file.

## Start here

1. `CLAUDE.md` — conventions and working rules
2. `DESIGN.md` — design, numbered decisions, open questions
3. `archive/__init__.py` — package docs, CLI syntax, data contract
4. `archive/storage.py` — S3 bucket client (all data access)
5. `archive/remote.py` — status, push, upload, fix, import, update
6. `archive/README.md` — bucket setup, credentials, operation

## Task index

- Add or refresh weather files: `archive update -s ST -y YEAR` (build + upload), or `archive weather ST YEAR` then `archive push` (`archive/weather.py`, `archive/remote.py`)
- Add or refresh load files: `archive update -k loads -s ST -y YEAR` (`archive/loads.py`)
- Upload local cache data: `archive upload [-s ST] [-y YEAR] [-k KIND]` (`archive/remote.py` `upload()`)
- Repair cache files that fail the CRC check: `archive fix [-s ST] [-y YEAR] [-k KIND] [--rebuild]` (`archive/remote.py` `fix()`)
- Seed from `eudoxys/wecc`: `archive import [-s ST]` (`archive/remote.py` `copy()`)
- See what is missing: `archive status [-i IC] [-s ST] [-y YEAR] [--missing]`
- Cluster EAST/ERCOT counties: `archive clusters IC` (`archive/clusters.py`), then commit `archive/clusters.csv`
- Change a file contract: `archive/_validate/contracts.py`, `archive/weather.py` or `archive/loads.py`, `DESIGN.md` decision 4, `archive/__init__.py` Description
- Change bucket access: `archive/storage.py`, tested by `archive/_test/test_storage.py` with moto (`bucket` fixture in `archive/_test/conftest.py`); setup in `archive/README.md`
- Change GitHub access (reads of `eudoxys/wecc`): `archive/github.py`, tested by `archive/_test/test_github.py` with the fake API in `archive/_test/conftest.py`
- Look at the contents of archived files: `marimo run archive/_review/review.py` (`archive/_review/README.md`)
- Add a CLI option: `archive/cli.py`, `archive/__init__.py` Syntax section
- AWS Open Data onboarding (registry entry, documentation, tutorial, terms, account): `opendata/README.md`
- Release: `pyproject.toml` version; see the eudoxys-package skill checklist

## Package

| Path | Purpose | Notes |
|---|---|---|
| `archive/__init__.py` | package docs, re-exports | pdoc landing page |
| `archive/cli.py` | CLI `main()` | entry point `archive`; tested by `_test/test_cli.py` and the module tests |
| `archive/github.py` | GitHub REST API client `Repo` (contents, trees, blobs, commits, refs); reads `eudoxys/wecc` | tested by `_test/test_github.py` (fake API; one `network` test) |
| `archive/storage.py` | S3 client `Bucket` of the archive data (anonymous reads, credentialed writes, no deletes) | tested by `_test/test_storage.py` (moto) |
| `archive/README.md` | bucket setup and operation: Open Data application, bucket and IAM policies, credentials for the CLI and CI | |
| `s3/index.html` | landing page of the bucket (`index.html` at the bucket root): contents, direct access, `weather` and `loads` usage | published by hand, see `archive/README.md` section 5.5 |
| `s3/LICENSE.txt` | data license (CC BY 4.0) and source attributions, at the bucket root next to `index.html` | published by hand, see `opendata/README.md` |
| `archive/regions.py` | interconnections, states, counties (`fips` `SYSTEM`) | tested by `_test/test_regions.py` |
| `archive/weather.py` | build county weather files (`archive weather ST YEAR`) | from `eudoxys/wecc` `wecc/weather.py`; tested by `_test/test_weather.py`; needs NSRDB credentials to download |
| `archive/loads.py` | build county load files (`archive loads ST YEAR`) via `loads` | from `eudoxys/wecc` `wecc/loads.py`; tested by `_test/test_loads.py`; reads `clusters.csv`, `clusters_harmonics.csv` |
| `archive/remote.py` | `status`, `push`, `upload` and `fix` (cache), `copy` (import), `update` | tested by `_test/test_remote.py` |
| `archive/_checks.py` | hourly index and missing value diagnostics shared by `weather`, `loads` and the contracts | tested by `_test/test_checks.py` |
| `archive/clusters.py` | EAST/ERCOT clusters (`archive clusters IC`) via `loads.cluster` | merge tested by `_test/test_cli.py`; clustering itself needs `loads` data (hours) |
| `archive/clusters.csv` | county → medoid (`county_st,interconnection,medoid`) | curated; WECC rows from `eudoxys/wecc` `wecc/clusters.csv`; EAST/ERCOT rows from `archive clusters` |
| `archive/clusters_harmonics.csv` | TSGAM `[yearly,weekly,daily]` harmonics of each medoid | curated; copy of `eudoxys/wecc` `wecc/clusters_harmonics.csv` |
| `archive/.gitignore` | generated-output ignores | |

## AWS Open Data release

| Path | Purpose | Notes |
|---|---|---|
| `opendata/README.md` | onboarding handbook sections 2–4: what each file is for, release checklist, draft emails and registry pull request text | |
| `opendata/DATASET.md` | dataset documentation: organization, data dictionary, coverage, limitations, license and attribution | `Documentation` link of the registry entry |
| `opendata/eudoxys-archive.yaml` | Registry of Open Data entry | copied to `awslabs/open-data-registry` `datasets/` by pull request |
| `opendata/get-to-know-a-dataset.ipynb` | "Get To Know A Dataset" tutorial from AWS's template | committed with outputs cleared; reads the bucket anonymously |

## Tests and validation

| Path | Purpose | Notes |
|---|---|---|
| `archive/_test/README.md` | how to run tests | |
| `archive/_test/conftest.py` | cache location from env; `FakeGitHub` API server and `github` fixture; moto `bucket` fixture | used by every API test |
| `archive/_test/test_*.py` | tests | fast unless marked `network` |
| `archive/_validate/README.md` | validation: file contracts in CI, planned EIA-930 comparison | |
| `archive/_validate/__init__.py` | validation package docs | |
| `archive/_validate/contracts.py` | file contracts (`DESIGN.md` decision 4) | tested by `_test/test_validate.py` |
| `archive/_validate/validate_files.py` | checks archived files in the bucket, or local files | run by `validate-data.yaml`, `update-archive.yaml`; tested by `_test/test_validate.py` |

## Review

| Path | Purpose | Notes |
|---|---|---|
| `archive/_review/README.md` | how to run the review notebook | |
| `archive/_review/review.py` | table and time-series plot of one archived file, by state, county and file | `marimo run`; reads the bucket anonymously; tested by `_test/test_review.py` |

## Data

The archived data (none yet; see `DESIGN.md` for size estimates) are
objects of the public S3 bucket (default eudoxys-archive in us-west-2;
`DESIGN.md` decision 20), not files of this repository. Keys are the
archive paths without the leading archive/ folder. Don't download them to
read the code; use `archive get` and `head`.

| Key | Purpose | Notes |
|---|---|---|
| weather/ST/COUNTY/W_YYYY.csv.gz | hourly NSRDB weather of a county and year | `archive update`, `archive import`; about 86 kB each |
| loads/ST/COUNTY/R.csv.gz | 2018 residential load | `archive update -k loads -y 2018`, `archive import` |
| loads/ST/COUNTY/C.csv.gz | 2018 commercial load | as above |
| loads/ST/COUNTY/T_elec_1h_sectors.csv.gz | 2018 sector loads and their sum | as above |
| loads/ST/COUNTY/T_elec_1h_training.csv.gz | 2018 sector loads and weather (older `loads`; WECC only) | `archive import` |
| loads/ST/COUNTY/Estimate_YYYY.csv.gz | hourly uncalibrated `elec_total_MW` estimate of a year (Estimate_2018-2022 from eudoxys/wecc) | `archive update -k loads`, `archive import` |
| loads/ST/units.csv.gz | Census housing units by county | `archive import` (WECC states) |
| loads/ST/MWH_*.csv | monthly retail MWh by county | `archive import` (WECC states) |
| loads/ST/CF_*.csv | county share of state monthly energy | `archive import` (WECC states) |
| loads/ST/T_*_None_1MS.csv.gz | monthly county energy | `archive import` (WECC states) |
| loads/industry.csv.gz | NREL county industrial energy, 2019 | `archive import` |
| loads/agriculture.csv.gz | NREL county agricultural energy, 2019 | `archive import` |
| loads/floorarea*.csv.gz | OpenEI commercial floor area | `archive import` |

## Repository

| Path | Purpose | Notes |
|---|---|---|
| `README.md` | user overview | |
| `CLAUDE.md` | assistant guidance | |
| `DESIGN.md` | package design | |
| `MANIFEST.md` | this file | |
| `CONTRIBUTING.md` | contributor guide | approved-issue rule |
| `TODO.md` | roadmap | |
| `COPYRIGHT.md` | copyright notice | |
| `pyproject.toml` | packaging | version here |
| `requirements.txt` | dependencies | |
| `Makefile` | `make docs`, `make test`, `make manifest` | |
| `LICENSE` | MIT | |
| `.gitignore` | | |
| `.gitattributes` | | |
| `.github/workflows/validate.yaml` | pylint, tests, coverage, manifest on code changes | sparse checkout without data |
| `.github/workflows/validate-data.yaml` | weekly and on demand: contracts of archived files in the bucket | anonymous reads |
| `.github/workflows/update-archive.yaml` | monthly: missing weather of last year, per state, uploaded to the bucket and checked | needs secrets `NSRDB_CREDENTIALS`, `AWS_ROLE_ARN` (OIDC role) |
| `.github/workflows/deploy-pages.yaml` | pdoc docs + coverage → GitHub Pages | |
| `.github/workflows/approved-issue*.yaml` | approved-issue check for new contributors' PRs | |
| `.github/workflows/assign-issues.yaml` | assigns unassigned issues | |
| `.github/check_manifest.py` | checks this file | |

## Don't read

`docs/` (generated), `htmlcov/`, `.venv/`, caches, and the archived data
under `archive/weather/` and `archive/loads/` (use `archive get` and `head`).
