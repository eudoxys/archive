# CLAUDE.md

Guidance for Claude when working in the `eudoxys/archive` repository.
General Eudoxys package conventions are in the `eudoxys-package` skill
([eudoxys/claude](https://github.com/eudoxys/claude)); this file records
only what is specific to this package.

## What this is

The maintenance package of a data archive. Hourly county weather and load
files for the contiguous US (WECC, Eastern, ERCOT) are kept in a public
AWS S3 bucket sponsored by the AWS Open Data Sponsorship Program (default
`eudoxys-archive`, `us-west-2`; keys `{weather,loads}/ST/COUNTY/NAME`),
where `cache.Cache` finds them; the package `archive` (Python 3.12,
pre-alpha) builds them with the `weather` and `loads` packages, reads the
bucket anonymously, and writes it with AWS credentials (boto3). It is the
US successor of `eudoxys/wecc`, which it reads through the GitHub REST
API. Bucket setup and operation: `archive/README.md`.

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

- Every data access goes through `archive.storage.Bucket` (decision 20):
  anonymous reads, credentialed writes, no delete operation (decision 8);
  never add a delete or a call that changes bucket settings.
- Every access to GitHub files (`eudoxys/wecc`) goes through
  `archive.github.Repo` (REST API). No `raw.githubusercontent.com` URLs, no
  clones in code (decision 6). `Repo.push()` (chunked, decision 19) is no
  longer used for data.
- Uploads check each file's contract first and skip files whose MD5
  matches the object's ETag.
- File layout `archive/{package}/{ST}/{COUNTY}/{name}` with spaces in
  county names replaced by underscores; file contracts in
  `archive/_validate/contracts.py` (decision 4). `archive.weather` and
  `archive.loads` keep the behavior of `wecc.weather` and `wecc.loads`.
- States come from `archive.regions` (fips `SYSTEM`); a state covers all
  its counties whatever their interconnection (decision 2).
- AWS credentials come from the standard chain (env, `AWS_PROFILE`, role);
  the GitHub token from `GITHUB_TOKEN` or `~/.github/token`. Never log,
  print, or write either. NSRDB credentials: `~/.nsrdb/credentials.json`;
  EIA: `~/.eia/api_key`.

## Build, test, docs

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install --upgrade pip && pip install -e . pytest pytest-cov moto
pytest --cov
python3 .github/check_manifest.py
make docs
```

Tests take about a minute and need no credentials: GitHub calls go to the
`FakeGitHub` server and S3 calls to `moto` (`bucket` fixture) in
`archive/_test/conftest.py`; one `network` test reads
`eudoxys/wecc` through the real API. Building real data needs NSRDB
credentials and takes seconds (weather) to minutes (loads) per county.

## Working with the data

- The repository holds no data; a plain clone is small.
- Change data with `archive push`/`upload`/`update`/`import`; never with
  the AWS console or `aws s3 rm`.

## Known rough edges (don't "fix" silently; mention or ask)

- No data are archived yet; the MANIFEST data rows are "(optional)" until
  they are.
- EAST and ERCOT medoids use `loads.DEFAULT_HARMONICS` (assumption,
  decision 12) until their harmonics are chosen.
- The bucket does not exist until the Open Data application is accepted;
  the name and region are assumptions (DESIGN.md open question 4).
- Unauthenticated GitHub API reads (of `eudoxys/wecc`) are limited to 60/hour.
- `cache` still reads `eudoxys/wecc` through `raw.githubusercontent.com`
  until its change to read the bucket (decision 14) is merged.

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
