"""US load and weather data archive for Eudoxys packages

Syntax
------

    archive COMMAND [-h] [--version] [-d] [-v] [-w] [OPTIONS ...]
    archive states [-i IC] [-c|--counties] [--write FILE]
    archive status [-i IC] [-s ST ...] [-y YEAR ...] [-k KIND ...] [-b BRANCH] [-m|--missing]
    archive weather ST YEAR [-r|--refresh] [-q|--quiet] [-f|--folder FOLDER]
    archive loads ST YEAR [-r|--refresh] [-q|--quiet] [-f|--folder FOLDER]
    archive clusters IC [-K K] [-r|--refresh] [--output FILE]
    archive push [PATH ...] [-f|--folder FOLDER] [-b BRANCH] [-m MESSAGE] [-n|--dry-run]
    archive upload [-i IC] [-s ST ...] [-y YEAR ...] [-k KIND ...] [-b BRANCH] [-C CACHEDIR] [-n|--dry-run]
    archive fix [-i IC] [-s ST ...] [-y YEAR ...] [-k KIND ...] [-b BRANCH] [-C CACHEDIR] [--rebuild] [--remove] [-n|--dry-run]
    archive import [-i IC] [-s ST ...] [-k KIND ...] [-b BRANCH] [--no-package-files] [-n|--dry-run]
    archive update [-i IC] [-s ST ...] [-y YEAR ...] [-k KIND ...] [-b BRANCH] [-r] [-f FOLDER] [-n|--dry-run]
    archive get PACKAGE/PATH [-b BRANCH] [-o FILE]

Positional arguments
--------------------

  - `COMMAND`: one of

    - `states`: list the states of an interconnection (all by default),
      with `--counties` the counties too, or with `--write` save the county
      index (`ST,COUNTY,FIPS,interconnection`) as CSV (see
      `archive.regions`)

    - `status`: count the files each selected state, kind and year
      requires and how many are missing from a branch of the archive, or
      with `--missing` list the missing files (see `archive.remote.status`)

    - `weather`: build the county weather files of a state and year in a
      local folder, from NSRDB (see `archive.weather`)

    - `loads`: build the county load files of a state and year in a local
      folder, with the `loads` package (see `archive.loads`)

    - `clusters`: compute the estimator clusters of the EAST or ERCOT
      counties and update `archive/clusters.csv` (see `archive.clusters`)

    - `push`: upload local files to a branch of the archive through the
      GitHub API, one commit per kind and state (and per 200 files),
      never deleting a file
      (see `archive.remote.push`)

    - `upload`: upload the weather and load files found in the local `cache`
      folder (`CACHEDIR/{kind}/{version}/ST/COUNTY/NAME`, latest version) to
      a branch of the archive through the GitHub API, for the selected
      states, years and kinds, or everything found when none are given;
      each file is checked against its contract first, and files that
      break it are reported and not uploaded (see `archive.remote.upload`)

    - `fix`: find the files of the local `cache` folder (every cache
      version) that fail their gzip CRC check, for the selected states,
      years and kinds, or everything found, and replace each, atomically,
      with the first good copy: the archive's (branch `main` by default),
      then `eudoxys/wecc`'s, then with `--rebuild` one rebuilt from NSRDB or
      `loads`; with `--remove` a file that cannot be repaired is deleted so
      it is built again when next needed (see `archive.remote.fix`)

    - `import`: copy the archived files of `eudoxys/wecc` to a branch of the
      archive through the GitHub API (see `archive.remote.copy`)

    - `update`: for each selected state, find the missing files, build
      them, and push them (see `archive.remote.update`)

    - `get`: download one archived file through the GitHub API

Optional arguments
------------------

  - `-b|--branch BRANCH`: branch read (`status`, `get`; default `main`) or
    written (`push`, `import`, `update`; default `archive-update`)

  - `-C|--cachedir CACHEDIR`: `cache` folder `upload` reads (default the
    `cache` package folder)

  - `-d|--debug`: show the traceback of an exception (and log the traceback
    of each county that fails to build) with debug logging, including every
    API request; without it, an exception prints only its message, as
    `ERROR [archive]: MESSAGE` on standard error, and the command exits
    with code 1 (130 when interrupted)

  - `-f|--folder FOLDER`: local data folder (default the `archive/` folder
    of the working copy; `update` uses a temporary folder)

  - `-h|--help`: show this help message and exit

  - `-i|--interconnection IC`: `WECC`, `EAST` (`EASTERN`), or `ERCOT`
    (`TEXAS`)

  - `-k|--kind KIND`: `weather`, `loads`, or the list `weather,loads`
    (repeatable)

  - `-n|--dry-run`: report what would be done without building or uploading

  - `-r|--refresh`: rebuild files that already exist

  - `-s|--state ST`: state abbreviation, a comma-separated list such as
    `CA,NV`, or an alphabetical range of the states in scope such as
    `AL-GA` (repeatable; ranges and lists combine, e.g., `RI,ME-NH`)

  - `-v|--verbose`: show progress on standard error as files are listed,
    read, built, uploaded, and committed (one line per file or step)

  - `--version`: show the package version and exit

  - `-w|--warning`: enable warning messages from python

  - `-y|--year YEAR`: data year, a comma-separated list, or an inclusive
    range, e.g., `2018-2020,2024` (repeatable; default 2018 through last
    year)

Description
-----------

`eudoxys/archive` holds hourly county weather and load data for the
contiguous United States, in the WECC, Eastern, and ERCOT interconnections,
for the Eudoxys `cache` package. A file is archived at

    archive/{package}/{path}

where `package` is the `cache` package name (`weather` or `loads`) and
`path` is the cache path, so that

    Cache(["NY","Albany","W_2023.csv.gz"],package="weather")

is the archived file `archive/weather/NY/Albany/W_2023.csv.gz`.

Given a state `ST` of any of the three interconnections, a county `COUNTY`
of that state (the `fips` name with spaces replaced by underscores), and a
year `YYYY`, the archive is expected to hold, once updated:

  1. **Weather.** `archive/weather/ST/COUNTY/W_YYYY.csv.gz` for every
     maintained year (2018 through the last year NSRDB has published), with
     the columns `temperature_degF`, `humidity_pc`, `global_Wpms`,
     `direct_Wpms`, `diffuse_Wpms`.

  2. **Reference loads.** `R.csv.gz`, `C.csv.gz` and
     `T_elec_1h_training.csv.gz` in `archive/loads/ST/COUNTY/`: the 2018
     residential, commercial and total loads of `loads`.

  3. **Load estimates.** `archive/loads/ST/COUNTY/Estimate_YYYY.csv.gz`
     (`elec_total_MW`, uncalibrated) for every county with a cluster medoid
     in `archive/clusters.csv`.

  4. **Shape.** Every file has one row per hour of its year, hour-beginning,
     indexed by a UTC `timestamp` (8760 or 8784 rows), and is gzipped
     without a timestamp, so rebuilding identical data gives identical
     bytes.

  5. **Additivity.** Updates add or replace files; no update deletes a file,
     including files outside the local working copy.

  6. **Compatibility.** Files that also exist in `eudoxys/wecc` have the
     same names and contents there and here.

All access to the archive's files in GitHub goes through the GitHub REST
API (see `archive.github`), with the token in `GITHUB_TOKEN` or
`~/.github/token`; reads work without a token at a low rate. Building
weather and loads needs NSRDB credentials in `~/.nsrdb/credentials.json`.

What is not promised
--------------------

  - Alaska and Hawaii are not covered.

  - Load estimates are not calibrated to EIA energy, and the EAST and ERCOT
    estimates use default harmonics until their medoids' harmonics are
    chosen (see `archive.loads.DEFAULT_HARMONICS`).

  - The raw ResStock and ComStock building type files that `eudoxys/wecc`
    holds are not archived.

  - A year NSRDB has not published yet cannot be built.

  - The archived data are not part of a `pip install` of the package.

Data
----

  - `temperature_degF`: dry-bulb temperature, °F

  - `humidity_pc`: relative humidity, %

  - `global_Wpms`, `direct_Wpms`, `diffuse_Wpms`: global horizontal, direct
    normal, and diffuse horizontal irradiance, W/m²

  - `elec_total_MW`: total electric load, MW (positive is consumption)

```mermaid
flowchart LR
    nsrdb[(NSRDB)] --> weather[weather package] --> W[archive/weather/ST/COUNTY/W_YYYY]
    stock[(ResStock/ComStock)] --> loads[loads package] --> R[archive/loads/ST/COUNTY/R, C, T]
    W --> estimator[loads.estimator] --> E[archive/loads/ST/COUNTY/Estimate_YYYY]
    clusters[clusters.csv] --> estimator
    W & R & E -->|GitHub API| cache[cache.Cache]
```

Citation
--------

To cite this dataset or package use the following:

  - Chassin, David P., "US load and weather data archive for Eudoxys
    packages" (2026). URL: https://www.eudoxys.com/archive.
"""

try:
    import importlib.metadata
    __version__ = importlib.metadata.version("archive")
except Exception: # pylint: disable=broad-exception-caught
    __version__ = "dev"

from archive.cli import main
