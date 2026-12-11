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

The archive holds several GB of data. Clone it without them:

    git clone --filter=blob:none --no-checkout https://github.com/eudoxys/archive
    cd archive
    git sparse-checkout set --no-cone '/*' '!/archive/weather/' '!/archive/loads/'
    git checkout main

The data are still in the index, so commits keep them; never commit with a
tool that rewrites the whole tree from the working copy.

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
