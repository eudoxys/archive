# MANIFEST

Map of the `eudoxys/archive` repository. Every tracked file is covered by
one row or glob below; check with `python .github/check_manifest.py`.
Rows marked "(optional)" may match no file yet (data not archived yet).
Update this file in the same PR that adds, moves, or deletes a file.

## Start here

1. `CLAUDE.md` — conventions and working rules
2. `DESIGN.md` — design, numbered decisions, open questions
3. `archive/__init__.py` — package docs, CLI syntax, data contract
4. `archive/github.py` — GitHub REST API client (all GitHub file access)
5. `archive/remote.py` — status, push, import, update

## Task index

- Add or refresh weather files: `archive update -s ST -y YEAR` (build + push), or `archive weather ST YEAR` then `archive push` (`archive/weather.py`, `archive/remote.py`)
- Add or refresh load files: `archive update -k loads -s ST -y YEAR` (`archive/loads.py`)
- Upload local cache data: `archive upload [-s ST] [-y YEAR] [-k KIND]` (`archive/remote.py` `upload()`)
- Repair cache files that fail the CRC check: `archive fix [-s ST] [-y YEAR] [-k KIND] [--rebuild]` (`archive/remote.py` `fix()`)
- Seed from `eudoxys/wecc`: `archive import [-s ST]` (`archive/remote.py` `copy()`)
- See what is missing: `archive status [-i IC] [-s ST] [-y YEAR] [--missing]`
- Cluster EAST/ERCOT counties: `archive clusters IC` (`archive/clusters.py`), then commit `archive/clusters.csv`
- Change a file contract: `archive/_validate/contracts.py`, `archive/weather.py` or `archive/loads.py`, `DESIGN.md` decision 4, `archive/__init__.py` Description
- Change GitHub access: `archive/github.py`, tested by `archive/_test/test_github.py` with the fake API in `archive/_test/conftest.py`
- Add a CLI option: `archive/cli.py`, `archive/__init__.py` Syntax section
- Release: `pyproject.toml` version; see the eudoxys-package skill checklist

## Package

| Path | Purpose | Notes |
|---|---|---|
| `archive/__init__.py` | package docs, re-exports | pdoc landing page |
| `archive/cli.py` | CLI `main()` | entry point `archive`; tested by `_test/test_cli.py` and the module tests |
| `archive/github.py` | GitHub REST API client `Repo` (contents, trees, blobs, commits, refs) | tested by `_test/test_github.py` (fake API; one `network` test) |
| `archive/regions.py` | interconnections, states, counties (`fips` `SYSTEM`) | tested by `_test/test_regions.py` |
| `archive/weather.py` | build county weather files (`archive weather ST YEAR`) | from `eudoxys/wecc` `wecc/weather.py`; tested by `_test/test_weather.py`; needs NSRDB credentials to download |
| `archive/loads.py` | build county load files (`archive loads ST YEAR`) via `loads` | from `eudoxys/wecc` `wecc/loads.py`; tested by `_test/test_loads.py`; reads `clusters.csv`, `clusters_harmonics.csv` |
| `archive/remote.py` | `status`, `push`, `upload` and `fix` (cache), `copy` (import), `update` | tested by `_test/test_remote.py` |
| `archive/_checks.py` | hourly index and missing value diagnostics shared by `weather`, `loads` and the contracts | tested by `_test/test_checks.py` |
| `archive/clusters.py` | EAST/ERCOT clusters (`archive clusters IC`) via `loads.cluster` | merge tested by `_test/test_cli.py`; clustering itself needs `loads` data (hours) |
| `archive/clusters.csv` | county → medoid (`county_st,interconnection,medoid`) | curated; WECC rows from `eudoxys/wecc` `wecc/clusters.csv`; EAST/ERCOT rows from `archive clusters` |
| `archive/clusters_harmonics.csv` | TSGAM `[yearly,weekly,daily]` harmonics of each medoid | curated; copy of `eudoxys/wecc` `wecc/clusters_harmonics.csv` |
| `archive/.gitignore` | generated-output ignores | |

## Tests and validation

| Path | Purpose | Notes |
|---|---|---|
| `archive/_test/README.md` | how to run tests | |
| `archive/_test/conftest.py` | cache location from env; `FakeGitHub` API server and `github` fixture | used by every API test |
| `archive/_test/test_*.py` | tests | fast unless marked `network` |
| `archive/_validate/README.md` | validation: file contracts in CI, planned EIA-930 comparison | |
| `archive/_validate/__init__.py` | validation package docs | |
| `archive/_validate/contracts.py` | file contracts (`DESIGN.md` decision 4) | tested by `_test/test_validate.py` |
| `archive/_validate/validate_files.py` | checks a PR's, a branch's, or local data files | run by `validate-data.yaml`, `update-archive.yaml`; tested by `_test/test_validate.py` |

## Data

The archived data (none yet; see `DESIGN.md` for size estimates) are under
`archive/weather/` and `archive/loads/`, not in `pyproject.toml`
package-data, and never checked out by CI. Use a sparse checkout without
them (see `CLAUDE.md`). Don't read them; use `archive get` and `head`.

| Path | Purpose | Notes |
|---|---|---|
| `archive/weather/*/*/W_*.csv.gz` (optional) | `ST/COUNTY/W_YYYY.csv.gz`: hourly NSRDB weather of a county and year | `archive weather`, `archive import`; about 86 kB each |
| `archive/loads/*/*/R.csv.gz` (optional) | 2018 residential load | `archive loads ST 2018`, `archive import` |
| `archive/loads/*/*/C.csv.gz` (optional) | 2018 commercial load | as above |
| `archive/loads/*/*/T_elec_1h_training.csv.gz` (optional) | 2018 sector loads and weather | as above |
| `archive/loads/*/*/Estimate_*.csv.gz` (optional) | hourly uncalibrated `elec_total_MW` estimate of a year (`Estimate_2018-2022` from `eudoxys/wecc`) | `archive loads ST YEAR`, `archive import` |
| `archive/loads/*/units.csv.gz` (optional) | Census housing units by county | `archive import` (WECC states) |
| `archive/loads/*/MWH_*.csv` (optional) | monthly retail MWh by county | `archive import` (WECC states) |
| `archive/loads/*/CF_*.csv` (optional) | county share of state monthly energy | `archive import` (WECC states) |
| `archive/loads/*/T_*_None_1MS.csv.gz` (optional) | monthly county energy | `archive import` (WECC states) |
| `archive/loads/industry.csv.gz` (optional) | NREL county industrial energy, 2019 | `archive import` |
| `archive/loads/agriculture.csv.gz` (optional) | NREL county agricultural energy, 2019 | `archive import` |
| `archive/loads/floorarea*.csv.gz` (optional) | OpenEI commercial floor area | `archive import` |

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
| `.github/workflows/validate-data.yaml` | data file contracts and no deletions on data PRs | reads files through the API |
| `.github/workflows/update-archive.yaml` | monthly: missing weather of last year, per state, then one PR | needs secret `NSRDB_CREDENTIALS` |
| `.github/workflows/deploy-pages.yaml` | pdoc docs + coverage → GitHub Pages | |
| `.github/workflows/approved-issue*.yaml` | approved-issue check for new contributors' PRs | |
| `.github/workflows/assign-issues.yaml` | assigns unassigned issues | |
| `.github/check_manifest.py` | checks this file | |

## Don't read

`docs/` (generated), `htmlcov/`, `.venv/`, caches, and the archived data
under `archive/weather/` and `archive/loads/` (use `archive get` and `head`).
