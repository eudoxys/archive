"""US load and weather data archive for Eudoxys packages

Syntax
------

    archive COMMAND [-h] [--version] [-d] [-v] [-w] [OPTIONS ...]
    archive states [-i IC] [-c|--counties] [--write FILE]
    archive status [-i IC] [-s ST ...] [-y YEAR ...] [-k KIND ...] [-B BUCKET] [-m|--missing]
    archive weather ST YEAR [-r|--refresh] [-q|--quiet] [-f|--folder FOLDER]
    archive loads ST YEAR [-r|--refresh] [-q|--quiet] [-f|--folder FOLDER]
    archive clusters IC [-K K] [-r|--refresh] [--output FILE]
    archive push [PATH ...] [-f|--folder FOLDER] [-B BUCKET] [-m MESSAGE] [-n|--dry-run]
    archive upload [-i IC] [-s ST ...] [-y YEAR ...] [-k KIND ...] [-B BUCKET] [-C CACHEDIR] [-n|--dry-run]
    archive fix [-i IC] [-s ST ...] [-y YEAR ...] [-k KIND ...] [-B BUCKET] [-C CACHEDIR] [--rebuild] [--remove] [-n|--dry-run]
    archive import [-i IC] [-s ST ...] [-k KIND ...] [-B BUCKET] [-r|--refresh] [--no-package-files] [-n|--dry-run]
    archive update [-i IC] [-s ST ...] [-y YEAR ...] [-k KIND ...] [-B BUCKET] [-r] [-f FOLDER] [-n|--dry-run]
    archive get PACKAGE/PATH [-B BUCKET] [-o FILE]

Positional arguments
--------------------

  - `COMMAND`: one of

    - `states`: list the states of an interconnection (all by default),
      with `--counties` the counties too, or with `--write` save the county
      index (`ST,COUNTY,FIPS,interconnection`) as CSV (see
      `archive.regions`)

    - `status`: count the files each selected state, kind and year
      requires and how many are missing from the archive, or
      with `--missing` list the missing files (see `archive.remote.status`)

    - `weather`: build the county weather files of a state and year in a
      local folder, from NSRDB (see `archive.weather`)

    - `loads`: build the county load files of a state and year in a local
      folder, with the `loads` package (see `archive.loads`)

    - `clusters`: compute the estimator clusters of the EAST or ERCOT
      counties and update `archive/clusters.csv` (see `archive.clusters`)

    - `push`: upload local files to the archive bucket, by kind and
      state, never deleting a file (see `archive.remote.push`)

    - `upload`: upload the weather and load files found in the local `cache`
      folder (`CACHEDIR/{kind}/{version}/ST/COUNTY/NAME`, latest version) to
      the archive bucket, for the selected
      states, years and kinds, or everything found when none are given;
      each file is checked against its contract first, and files that
      break it are reported and not uploaded (see `archive.remote.upload`)

    - `fix`: find the files of the local `cache` folder (every cache
      version) that fail their gzip CRC check, for the selected states,
      years and kinds, or everything found, and replace each, atomically,
      with the first good copy: the archive's,
      then `eudoxys/wecc`'s, then with `--rebuild` one rebuilt from NSRDB or
      `loads`; with `--remove` a file that cannot be repaired is deleted so
      it is built again when next needed (see `archive.remote.fix`)

    - `import`: copy the archived files of `eudoxys/wecc` (read through the
      GitHub API) to the archive bucket, those missing from it, or with
      `--refresh` all of them (see `archive.remote.copy`)

    - `update`: for each selected state, find the missing files, build
      them, and upload them (see `archive.remote.update`); with
      `--refresh`, build and upload every required file. `--dry-run` only
      reports the numbers of files `missing` and `to_build`

    - `get`: download one archived file from the bucket (anonymous)

`push`, `upload`, `import` and `update` write the bucket and need AWS
credentials (see `archive.storage` and `archive/README.md`); the other
commands need none.

Optional arguments
------------------

  - `-B|--bucket BUCKET`: archive S3 bucket (default `ARCHIVE_BUCKET`,
    else `eudoxys-archive`; region `ARCHIVE_REGION`, else `us-west-2`)

  - `-C|--cachedir CACHEDIR`: `cache` folder `upload` reads and `fix`
    repairs (default the `cache` package folder)

  - `-c|--counties`: `states` lists the counties too

  - `-d|--debug`: show the traceback of an exception (and log the traceback
    of each county that fails to build) with debug logging, including every
    API request; without it, an exception prints only its message, as
    `ERROR [archive]: MESSAGE` on standard error, and the command exits
    with code 1 (130 when interrupted)

  - `-f|--folder FOLDER`: local data folder (default the `archive/` folder
    of the working copy; `update` uses a temporary folder)

  - `-h|--help`: show the help message and exit; `archive --help` lists
    every command with all its options, `archive COMMAND --help` those of
    one command

  - `-i|--interconnection IC`: `WECC`, `EAST` (`EASTERN`), or `ERCOT`
    (`TEXAS`)

  - `-K|--clusters K`: number of clusters `clusters` makes (default 6)

  - `-k|--kind KIND`: `weather`, `loads`, or the list `weather,loads`
    (repeatable)

  - `-m|--message MESSAGE`: description `push` stores with the objects
    (default `Update KIND ST`)

  - `-m|--missing`: `status` lists the missing files

  - `-n|--dry-run`: report what would be done without building or uploading

  - `--no-package-files`: `import` skips the package-wide `loads` files

  - `-o|--output FILE`: file `get` writes (default the file name); for
    `clusters` (`--output` only), the clusters file to update (default
    `archive/clusters.csv`)

  - `-q|--quiet`: `weather` and `loads` do not report progress per county

  - `--rebuild`: `fix` rebuilds a file from its sources (NSRDB, `loads`)
    when no good copy is archived

  - `-r|--refresh`: rebuild files that already exist (`import`: copy every
    selected file, not only the missing ones)

  - `--remove`: `fix` deletes the files it could not repair

  - `-s|--state ST`: state abbreviation, a comma-separated list such as
    `CA,NV`, or an alphabetical range of the states in scope such as
    `AL-GA` (repeatable; ranges and lists combine, e.g., `RI,ME-NH`)

  - `-v|--verbose`: show progress on standard error as files are listed,
    read, built, and uploaded (one line per file or step)

  - `--version`: show the package version and exit

  - `-w|--warning`: enable warning messages from python

  - `--write FILE`: `states` writes the county index CSV to `FILE`

  - `-y|--year YEAR`: data year, a comma-separated list, or an inclusive
    range, e.g., `2018-2020,2024` (repeatable; default 2018 through last
    year)

Description
-----------

`eudoxys/archive` holds hourly county weather and load data for the
contiguous United States, in the WECC, Eastern, and ERCOT interconnections,
for the Eudoxys `cache` package, in a public AWS S3 bucket sponsored by the
AWS Open Data Sponsorship Program. A file has the archive path

    archive/{package}/{path}

and the object key `{package}/{path}`, where `package` is the `cache`
package name (`weather` or `loads`) and `path` is the cache path, so that

    Cache(["NY","Albany","W_2023.csv.gz"],package="weather")

is the archived file `archive/weather/NY/Albany/W_2023.csv.gz`, downloaded
from `https://eudoxys-archive.s3.us-west-2.amazonaws.com/weather/NY/Albany/W_2023.csv.gz`.

Given a state `ST` of any of the three interconnections, a county `COUNTY`
of that state (the `fips` name with spaces replaced by underscores), and a
year `YYYY`, the archive is expected to hold, once updated:

  1. **Weather.** `archive/weather/ST/COUNTY/W_YYYY.csv.gz` for every
     maintained year (2018 through the last year NSRDB has published), with
     the columns `temperature_degF`, `humidity_pc`, `global_Wpms`,
     `direct_Wpms`, `diffuse_Wpms`, `wind_mps`.

  2. **Reference loads.** `R.csv.gz`, `C.csv.gz` and
     `T_elec_1h_sectors.csv.gz` in `archive/loads/ST/COUNTY/`: the 2018
     residential, commercial and sector loads of `loads` (with
     `T_elec_1h_training.csv.gz` from `eudoxys/wecc` where imported).

  3. **Load estimates.** `archive/loads/ST/COUNTY/Estimate_YYYY.csv.gz`
     (`elec_total_MW`, uncalibrated) for every county with a cluster medoid
     in `archive/clusters.csv`.

  4. **Shape.** Every file has one row per hour of its year, hour-beginning,
     indexed by a UTC `timestamp` (8760 or 8784 rows), and is gzipped
     without a timestamp, so rebuilding identical data gives identical
     bytes.

  5. **Additivity.** Updates add or replace files; no update deletes a file,
     and the bucket keeps earlier versions of replaced files for 90 days.

  6. **Compatibility.** Files that also exist in `eudoxys/wecc` have the
     same names and contents there and here, except that weather files
     built here also have wind speed.

The archive is read anonymously and written with AWS credentials (see
`archive.storage`). `eudoxys/wecc` is read through the GitHub REST API (see
`archive.github`), with the optional token in `GITHUB_TOKEN` or
`~/.github/token`. Building
weather and loads needs NSRDB credentials in `~/.nsrdb/credentials.json`.

What is not promised
--------------------

  - Alaska and Hawaii are not covered.

  - Load estimates are not calibrated to EIA energy, and the EAST and ERCOT
    estimates use default harmonics until their medoids' harmonics are
    chosen (see `archive.loads.DEFAULT_HARMONICS`).

  - The raw ResStock and ComStock building type files that `eudoxys/wecc`
    holds are not archived.

  - The weather files of `eudoxys/wecc` made before wind speed was added
    have no `wind_mps` column, so they are not imported; build those counties
    with `archive update -k weather`.

  - A year NSRDB has not published yet cannot be built.

  - The archived data are not part of a `pip install` of the package.

Data
----

  - `temperature_degF`: dry-bulb temperature, °F

  - `humidity_pc`: relative humidity, %

  - `global_Wpms`, `direct_Wpms`, `diffuse_Wpms`: global horizontal, direct
    normal, and diffuse horizontal irradiance, W/m²

  - `wind_mps`: wind speed 10 m above ground, m/s

  - `elec_total_MW`: total electric load, MW (positive is consumption)

```mermaid
flowchart LR
    nsrdb[(NSRDB)] --> weather[weather package] --> W[archive/weather/ST/COUNTY/W_YYYY]
    stock[(ResStock/ComStock)] --> loads[loads package] --> R[archive/loads/ST/COUNTY/R, C, T]
    W --> estimator[loads.estimator] --> E[archive/loads/ST/COUNTY/Estimate_YYYY]
    clusters[clusters.csv] --> estimator
    W & R & E -->|S3 bucket, HTTPS| cache[cache.Cache]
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
