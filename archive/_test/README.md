Testing
-------

From the repository root (a sparse checkout without the data is enough):

	python3.12 -m venv .venv
	. .venv/bin/activate
	python3 -m pip install --upgrade pip
	pip install -e . pytest pytest-cov moto
	pytest --cov

No credentials are needed. Weather and load builds are replaced by
synthetic data, every S3 call goes to `moto` (an in-process fake of AWS
S3; `bucket` fixture, with the public read policy of `archive/README.md`
and fake write credentials), and every GitHub API call goes to `FakeGitHub`, a local
HTTP server in `conftest.py` that implements the refs, commits, trees,
blobs, contents and pull request files endpoints on an in-memory git
store. Only `test_github.py::test_wecc_through_api` (marker `network`)
reads `eudoxys/wecc` through the real GitHub API; skip it with
`pytest -m "not network"`. The suite runs in about a minute.

Environment variables:

  - `ARCHIVE_CACHEDIR`: `cache` folder (default: the `cache` package default)
  - `GITHUB_TOKEN`: token for the `network` test (optional; without it
    the test uses the unauthenticated rate of 60 requests/hour)

test_cli.py
-----------

Package import, version, `--help`, unknown commands, and every command's
output (`states`, `status`, `get`, `push`, `import`, `update`, `clusters`)
against the fake API:

	pytest archive/_test/test_cli.py

test_storage.py
---------------

`archive.storage.Bucket`: keys and public URLs, anonymous reads and
listings, uploads that skip unchanged files and keep every other object,
metadata and content types, missing credentials, a wrong bucket, and a
failure part way through an upload:

	pytest archive/_test/test_storage.py

test_github.py
--------------

`archive.github.Repo`: blob SHAs, token from environment or
`~/.github/token`, reads, listings, request headers (token and raw media
type), pushes that keep every other file, unchanged pushes that make no
commit, losing a race on the branch head, retries on server errors and
rate limits, truncated listings:

	pytest archive/_test/test_github.py

test_regions.py
---------------

Interconnections, aliases, states (split states in each of theirs),
counties, and the 3,108-county index:

	pytest archive/_test/test_regions.py

test_weather.py
---------------

`archive.weather` and `archive weather` (ported from `eudoxys/wecc`):
state and year validation, adding, skipping and refreshing files, atomic
writes, failed downloads leaving files intact, Eastern states, the
`--folder` option, and missing credentials:

	pytest archive/_test/test_weather.py

test_loads.py
-------------

`archive.loads` and `archive loads` (ported from `eudoxys/wecc`): medoid
and default harmonics, the clusters file, which files each county and year
requires, adding, skipping and refreshing files, no raw building type
files, counties without a medoid, invalid builds leaving files intact,
finding files in the `loads` cache, and missing credentials:

	pytest archive/_test/test_loads.py

test_remote.py
--------------

`archive.remote` against the fake bucket: required files, status, local files,
pushes grouped by kind and state, cache files (latest version, selection,
files not archived) and their upload (invalid files skipped), repair of
damaged cache files (archive, wecc, rebuilt, removed, unrepaired), importing selected `eudoxys/wecc` files
(and nothing on a second run), and `update` building only missing files:

	pytest archive/_test/test_remote.py

test_review.py
--------------

The notebook `archive/_review/review.py`: lists of states, counties and
files, time index detection, the column dropdown, and messages for files
that cannot be read or plotted (skipped without `marimo` and `plotly`):

	pytest archive/_test/test_review.py

test_validate.py
----------------

`archive._validate`: file contracts (good and bad files of every kind,
damaged gzip files named in the error),
bucket checks (paths, or states, kinds and years) and local checks, and
errors that stop the check:

	pytest archive/_test/test_validate.py
