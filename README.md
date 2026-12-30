[![Validation](https://github.com/eudoxys/archive/actions/workflows/validate.yaml/badge.svg)](https://github.com/eudoxys/archive/actions/workflows/validate.yaml)
[![Documentation](https://github.com/eudoxys/archive/actions/workflows/deploy-pages.yaml/badge.svg)](https://github.com/eudoxys/archive/actions/workflows/deploy-pages.yaml)
[![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fwww.eudoxys.com%2Farchive%2Fcoverage%2Fbadge.json)](https://www.eudoxys.com/archive/coverage/)

US load and weather data archive for Eudoxys packages

[Eudoxys Archive](https://eudoxys-archive.s3.us-west-2.amazonaws.com/index.html) maintains hourly county weather (NSRDB) and load data
(2018 reference loads and yearly load estimates from the Eudoxys `loads`
package) for every county of the contiguous United States, in the WECC,
Eastern, and ERCOT interconnections, where the Eudoxys `cache` package can
find them. It extends `eudoxys/wecc`, which covers the WECC states only,
and keeps its file layout. The data are kept in a public AWS S3 bucket
sponsored by the AWS Open Data Sponsorship Program, not in this
repository, so anyone can download them anonymously at no cost:
`Cache(["NY","Albany","W_2023.csv.gz"],package="weather")` is
<https://eudoxys-archive.s3.us-west-2.amazonaws.com/weather/NY/Albany/W_2023.csv.gz>.
This repository holds the `archive` package and command, which create,
check, and update the data, the curated cluster files, and the
documentation. See [DESIGN.md](DESIGN.md) for the design and its open
questions, and [archive/README.md](archive/README.md) for the setup and
operation of the bucket.

> [!NOTE]
> The data are not in git, so cloning or forking this repository
> downloads only the code (a few MB), and Git LFS is not used. Download
> the data you need with the `cache` package, `archive get`, or any HTTPS
> or S3 client, e.g.,
> `aws s3 sync --no-sign-request s3://eudoxys-archive/weather/RI/ weather/RI/`.
> Syncing the whole archive downloads about 6.6 GB.

See [AWS Open Data Handbook](https://assets.opendata.aws/aws-onboarding-handbook-for-data-providers-en-US.pdf) for details on the deployment of the dataset. The dataset documentation, the "Get To Know A Dataset" tutorial, the Registry of Open Data entry and the onboarding checklist are in [opendata/](opendata/README.md). The data are licensed under [CC BY 4.0](s3/LICENSE.txt); the code under the MIT License.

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

  - Reading the archive needs none.

  - AWS credentials, to write the bucket (`push`, `upload`, `import`,
    `update`): the standard AWS sources, e.g., `aws sso login --profile
    archive` and `AWS_PROFILE=archive`, or `AWS_ACCESS_KEY_ID` and
    `AWS_SECRET_ACCESS_KEY`, allowed by the `archive-writer` policy. See
    [archive/README.md](archive/README.md), section 3.

  - GitHub token: `GITHUB_TOKEN`, or the first line of `~/.github/token`.
    Optional; it raises the GitHub API limit for reading `eudoxys/wecc`
    (`import`, and `fix` when the archive has no good copy) from 60 to 5,000
    requests per hour.

  - NSRDB key: `~/.nsrdb/credentials.json` (run `weather register`), to
    build weather and load files.

# Maintenance

## Update docs

    make docs

## Run tests

    pip install -e . pytest pytest-cov moto
    pytest --cov

The tests use a local fake of the GitHub API, `moto` for S3, and synthetic
data, so they need no credentials; one test
(marker `network`) reads `eudoxys/wecc` through the real API. See
[`archive/_test/README.md`](archive/_test/README.md).

## Update the data

See what is missing, e.g., for the 2024 weather of the ERCOT states:

    archive status -i ERCOT -y 2024 -k weather

Build the missing files and upload them to the bucket (AWS credentials
needed; each file is checked against its contract first, and nothing is
ever deleted):

    archive update -i ERCOT -y 2024 -k weather

Add `-v` (`--verbose`) to any command to see each file as it is listed,
read, built, and uploaded. Errors print one line,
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

## Review the data

Look at the contents of an archived file as a table and as a time-series
plot (see [`archive/_review/README.md`](archive/_review/README.md)):

    marimo run archive/_review/review.py

# Examples

## Command line

    archive --help             # every command with all its options
    archive update --help      # the options of one command
    archive states -i ERCOT
    archive status -s NV -y 2020 -k weather
    archive get weather/NV/Clark/W_2020.csv.gz

## Python

    from archive.storage import Bucket
    bucket = Bucket()
    data = bucket.get("archive/weather/NV/Clark/W_2020.csv.gz")

or, without the package,

    import pandas as pd
    data = pd.read_csv("https://eudoxys-archive.s3.us-west-2.amazonaws.com/weather/NV/Clark/W_2020.csv.gz",
        index_col=0, parse_dates=[0])

## Acknowledgments

- This work was authored in part for the U.S. Department of Energy (DOE) by the National Laboratory of the Rockies under Contract No. DE-AC36-08GO28308 through a grant from the Grid Controls and Communications Devision and by Lawrence Livermore National Laboratory under Contract DE-AC52-07NA27344 through a grant from the Advanced Grid Modeling Program.
