# CLAUDE.md

Guidance for Claude when working in the `eudoxys/archive` repository.
General Eudoxys package conventions are in the `eudoxys-package` skill
([eudoxys/claude](https://github.com/eudoxys/claude)); this file records
only what is specific to this package.

## What this is

A data repository and its maintenance package. The repository holds hourly
county weather and load files for the contiguous US (WECC, Eastern, ERCOT)
under `archive/weather/` and `archive/loads/`, where `cache.Cache` finds
them; the package `archive` (Python 3.12, pre-alpha) builds them with the
`weather` and `loads` packages and reads and writes the repository through
the GitHub REST API. It is the US successor of `eudoxys/wecc`.

- Docs site: https://www.eudoxys.com/archive (pdoc from docstrings)
- Maintainer: David P. Chassin
- CLI entry point: `archive` -> `archive.cli:main`

## Where things are

- `MANIFEST.md`: map of every file, a task index, and what not to read.
  Read it first instead of listing folders.
- `DESIGN.md`: design, numbered decisions, and open questions. Follow its
  decisions; ask before departing from one.

Sibling Eudoxys dependencies: `fips` (county index and `SYSTEM`
interconnection), `weather` (NSRDB), `loads` (reference loads, estimator,
clustering), `cache` (the reader of this archive).

## Core conventions

- Every access to GitHub files goes through `archive.github.Repo` (REST
  API). No `raw.githubusercontent.com` URLs, no clones in code (decision 6).
- Writes never delete: `Repo.push()` builds trees on the branch head's tree
  with only the given files (decision 8). Never add a code path that sends
  a full tree or a `sha: null` entry. Pushes are committed in chunks of
  `github.CHUNK_FILES` files (decision 19); keep each tree that small.
- Uploads go to a branch (default `archive-update`), not `main` (decision 9).
- File layout `archive/{package}/{ST}/{COUNTY}/{name}` with spaces in
  county names replaced by underscores; file contracts in
  `archive/_validate/contracts.py` (decision 4). `archive.weather` and
  `archive.loads` keep the behavior of `wecc.weather` and `wecc.loads`.
- States come from `archive.regions` (fips `SYSTEM`); a state covers all
  its counties whatever their interconnection (decision 2).
- The GitHub token comes from `GITHUB_TOKEN` or `~/.github/token`; never
  log, print, or write it. NSRDB credentials: `~/.nsrdb/credentials.json`;
  EIA: `~/.eia/api_key`.

## Build, test, docs

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install --upgrade pip && pip install -e . pytest pytest-cov
pytest --cov
python3 .github/check_manifest.py
make docs
```

Tests take about a minute and need no credentials: GitHub calls go to the
`FakeGitHub` server in `archive/_test/conftest.py`; one `network` test reads
`eudoxys/wecc` through the real API. Building real data needs NSRDB
credentials and takes seconds (weather) to minutes (loads) per county.

## Working with the repository

- Check out without the data: `git clone --filter=blob:none --no-checkout`,
  then `git sparse-checkout set --no-cone '/*' '!/archive/weather/'
  '!/archive/loads/'`. Commits from a sparse checkout keep the data (they
  stay in the index); never push a tree built from the working copy alone.
- Change data with `archive push`/`update`/`import`, not with git commits.

## Known rough edges (don't "fix" silently; mention or ask)

- No data are archived yet; the MANIFEST data rows are "(optional)" until
  they are.
- EAST and ERCOT medoids use `loads.DEFAULT_HARMONICS` (assumption,
  decision 12) until their harmonics are chosen.
- Unauthenticated API reads are limited to 60/hour.
- `cache` still reads `eudoxys/wecc` through `raw.githubusercontent.com`
  until its change (decision 14) is merged.

## Working rules

- Don't commit generated output (`docs/`, `htmlcov/`, `.coverage`) or any
  local build of the data.
- `archive/clusters.csv` and `archive/clusters_harmonics.csv` are curated.
- When a contract, command, or column changes: update the module
  docstring, `archive/__init__.py`, `README.md`, `DESIGN.md`, and
  `archive/_validate/contracts.py`.
- Update `MANIFEST.md` when adding, moving, or deleting files.
- The conventional small case is Rhode Island (`RI`, 5 counties) or Nevada
  (`NV`, 17); avoid full-interconnection builds unprompted.
