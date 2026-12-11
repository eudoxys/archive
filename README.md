[![Validation](https://github.com/eudoxys/archive/actions/workflows/validate.yaml/badge.svg)](https://github.com/eudoxys/archive/actions/workflows/validate.yaml)
[![Documentation](https://github.com/eudoxys/archive/actions/workflows/deploy-pages.yaml/badge.svg)](https://github.com/eudoxys/archive/actions/workflows/deploy-pages.yaml)
[![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fwww.eudoxys.com%2Farchive%2Fcoverage%2Fbadge.json)](https://www.eudoxys.com/archive/coverage/)

US load and weather data archive for Eudoxys packages

`eudoxys/archive` holds hourly county weather (NSRDB) and load data (2018
reference loads and yearly load estimates from the Eudoxys `loads` package)
for every county of the contiguous United States, in the WECC, Eastern, and
ERCOT interconnections, where the Eudoxys `cache` package can find them.
It extends `eudoxys/wecc`, which covers the WECC states only, and keeps
its file layout, so `Cache(["NY","Albany","W_2023.csv.gz"],package="weather")`
is the archived file `archive/weather/NY/Albany/W_2023.csv.gz`. The
`archive` command creates, checks, and updates the data, reading and
writing the repository through the GitHub REST API only, so maintainers
never need to clone the data. See [DESIGN.md](DESIGN.md) for the design and
its open questions.

> [!CAUTION]
> **Do not clone or fork this repository without reading this first.**
> The data under `archive/weather/` and `archive/loads/` will grow to
> about 6.6 GB in tens of thousands of files (about 3,100 counties, with
> 10 or more files each), and the git history grows further each time a
> file is revised. A plain `git clone` downloads all of it, history
> included. At 50 Mbit/s that takes about 20 minutes before the checkout
> even starts. You do not need a clone to use the data or to maintain it.

# Large data: cloning, forking, and Git LFS

**To use the data**, don't clone. The `cache` package downloads only the
files it needs, and `archive get weather/NV/Clark/W_2020.csv.gz` fetches
one file through the GitHub API.

**To maintain the data**, don't clone either. `archive update`, `upload`,
`push`, `import` and `fix` read and write the repository through the
GitHub REST API (DESIGN.md decision 6), and a push never deletes files it
did not send (decision 8).

**To work on the code**, clone without the data. A blobless partial clone
downloads file contents only when they are checked out, and the sparse
checkout excludes the data folders:

    git clone --filter=blob:none --no-checkout https://github.com/eudoxys/archive.git
    cd archive
    git sparse-checkout set --no-cone '/*' '!/archive/weather/' '!/archive/loads/'
    git checkout main

Add `--depth 1` to the clone if you don't need the history. Commits made
from this checkout keep the data, because the data entries stay in the
index. Never build a tree from the working copy alone, or delete the data
folders and commit, because that removes the data from the branch.

**To fork**, use the GitHub *Fork* button. GitHub copies the repository on
its servers, so the fork costs you no download. Then clone your fork in the
same way, without the data. Keep a fork up to date with *Sync fork* on
GitHub, not by pulling and pushing the data through your computer.

**Git LFS.** The archive does not use Git LFS. The data files are ordinary
gzipped git blobs, each well under GitHub's 100 MB file limit, so cloning
it uses no LFS bandwidth or storage quota and runs no LFS smudge filter.
Keep it that way in a fork:

- Don't add LFS tracking (`git lfs track`) for `archive/`. The `archive`
  tools write ordinary blobs through the API and never upload LFS objects,
  and `cache` would read LFS pointer files in place of the data.
- If your git configuration installs LFS filters globally, or you clone a
  copy that does use LFS, turn off the smudge step so a checkout doesn't
  download every large file: run `GIT_LFS_SKIP_SMUDGE=1 git clone ...`, or
  `git lfs install --skip-smudge` once. Then fetch only the files you need
  with `git lfs pull --include="archive/weather/NV/*"`.
- On GitHub, LFS downloads count against the bandwidth quota of the
  repository owner. LFS files pushed to a fork count against the quota of
  the parent repository, not of the fork's owner. One full checkout of a
  multi-gigabyte LFS archive can use up a monthly quota.

# Documentation

See https://www.eudoxys.com/archive

# Installation

Install using Eudoxys Package Manager:

    pip install --upgrade eudoxys
    epm install archive

Install using `pip`:

    pip install git+https://github.com/eudoxys/archive

The package needs Python 3.12. Installing it never installs the archived
data.

# Credentials

  - GitHub token: `GITHUB_TOKEN`, or the first line of `~/.github/token`.
    Optional for reading (60 requests/hour without one), required for
    `push`, `upload`, `import` and `update`, which write to a branch: a
    fine-grained token needs Contents read and write access to
    `eudoxys/archive` (a classic token, the `repo` scope). A 401 error means
    the token was rejected; the message says which source it came from.

  - NSRDB key: `~/.nsrdb/credentials.json` (run `weather register`), to
    build weather and load files.

# Maintenance

## Work on the code without the data

Clone without the data as shown in
[Large data: cloning, forking, and Git LFS](#large-data-cloning-forking-and-git-lfs).

## Update docs

    make docs

## Run tests

    pip install -e . pytest pytest-cov
    pytest --cov

The tests use a local fake of the GitHub API and synthetic data; one test
(marker `network`) reads `eudoxys/wecc` through the real API. See
[`archive/_test/README.md`](archive/_test/README.md).

## Update the data

See what is missing, e.g., for the 2024 weather of the ERCOT states:

    archive status -i ERCOT -y 2024 -k weather

Build and upload the missing files to the branch `archive-update`, then
open a pull request to `main`:

    archive update -i ERCOT -y 2024 -k weather

Add `-v` (`--verbose`) to any command to see each file as it is listed,
read, built, uploaded, and committed. Errors print one line,
`ERROR [archive]: MESSAGE`; add `-d` (`--debug`) to see the traceback.

Upload what is already in your local `cache` folder (e.g., after running
other Eudoxys packages), for one state, year and kind, or everything found:

    archive upload -s NV -y 2025 -k weather
    archive upload

States, years and kinds take comma-separated lists, and states and years
take ranges (states alphabetically among those in scope), e.g.,

    archive status -s RI,ME-NH -y 2018-2020,2024 -k weather,loads

Repair cache files that fail their gzip CRC check from the archive (or
`eudoxys/wecc`; add `--rebuild` to rebuild from the sources when neither
has a good copy):

    archive fix -n     # list damaged files
    archive fix

The *Update archive* workflow does this monthly for the weather of the last
complete year. Seed the WECC states from `eudoxys/wecc` with

    archive import

# Examples

## Command line

    archive states -i ERCOT
    archive status -s NV -y 2020 -k weather
    archive get weather/NV/Clark/W_2020.csv.gz

## Python

    from archive.github import Repo
    repo = Repo()
    data = repo.get("archive/weather/NV/Clark/W_2020.csv.gz")

## Acknowledgments

- This work was authored in part for the U.S. Department of Energy (DOE) by the National Laboratory of the Rockies under Contract No. DE-AC36-08GO28308 through a grant from the Grid Controls and Communications Devision and by Lawrence Livermore National Laboratory under Contract DE-AC52-07NA27344 through a grant from the Advanced Grid Modeling Program.
