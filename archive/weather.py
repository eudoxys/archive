"""County weather data maintenance

Adds or refreshes the county weather files in `archive/weather/` for one
state (of the WECC, Eastern, or ERCOT interconnection) and year, using the
Eudoxys `weather` package (https://www.eudoxys.com/weather) to obtain NSRDB
actual weather.

Syntax
------

    archive weather STATE YEAR [-f|--folder FOLDER] [-r|--refresh] [-q|--quiet]
                    [-d|--debug] [-w|--warning]

Arguments
---------

  - `STATE`: two-letter abbreviation of a state in the archive (see
    `archive.regions.states()`)

  - `YEAR`: weather year, from `FIRST_YEAR` through last year; years NSRDB
    has not published yet fail per county

  - `-r|--refresh`: download and rewrite files that already exist (by default
    only missing files are added)

  - `-q|--quiet`: do not report progress per county

  - `-f|--folder`: weather data folder (default `WEATHERDIR`); use
    `archive push` to upload the files written there

Description
-----------

Given a state `ST` and a year `YYYY`, `update(ST,YYYY)` ensures that for
every county in that state the file

    archive/weather/ST/COUNTY/W_YYYY.csv.gz

exists in the local folder, where `COUNTY` is the `fips` county name with
spaces replaced by underscores. All counties of the state are covered,
whatever their interconnection (`DESIGN.md` decision 2). The files are the
same as those of `eudoxys/wecc` (decision 4), plus the wind speed column
(decision 4b).

Each file is expected to satisfy:

  1. **Columns.** `timestamp` (index), `temperature_degF`, `humidity_pc`,
     `global_Wpms`, `direct_Wpms`, `diffuse_Wpms`, `wind_mps`, as produced
     by `weather.Weather(state,county,year)`.

  2. **Shape.** One row per hour of the year, hour-beginning, in UTC
     (8760 rows, or 8784 in a leap year).

  3. **Integrity.** A file is only replaced after the new data passes checks 1
     and 2, and is written atomically, so an interrupted or failed run never
     leaves a partial file. Files are gzipped without a timestamp, so
     refreshing identical data leaves the file byte-for-byte unchanged.

A county whose download fails is reported and skipped; the remaining counties
are still processed.

Credentials
-----------

Downloading NSRDB data needs an NLR (formerly NREL) developer key stored in
`~/.nsrdb/credentials.json`. Run `weather register` to obtain one. No
credentials are needed when every requested file already exists and
`--refresh` is not given.

Examples
--------

Add any missing 2023 files for Nevada:

    archive weather NV 2023

Re-download all 2022 files for New York:

    archive weather NY 2022 --refresh

From Python:

    from archive.weather import update
    summary = update("NV",2023)

`summary` is a data frame indexed by county with the columns `status`
(`added`, `refreshed`, `unchanged`, or `failed`), `rows`, and `message`.
The status is about the local folder: `added` means the file was written
there for the first time, whatever its source. The message says where
the data came from (`the weather cache`, when the `weather` package already
had them locally, else `NSRDB`) and the folder written, e.g.,
`W_2018.csv.gz from the weather cache added in /tmp/archive-x1y2/weather/AZ/Graham`.

Caveats
-------

  - Downloads go through the `weather` package, which also keeps its own
    cached copy of each county-year in the `cache` package folder.

  - The `weather` package can return data without wind speed, from a file
    that an archive has held since before `wind_mps` was added. `update()`
    then downloads the county again from NSRDB. Local files that already
    exist are not checked; use `--refresh` to rebuild them.

  - NSRDB downloads take several seconds per county and are rate limited by
    NLR; a large state (TX) takes a long time.

  - Files are written locally; `archive push` (or `archive update`, which
    builds and pushes) uploads them to the archive through the GitHub API.

  - The files are not listed in `pyproject.toml` package-data, so they are
    never part of a `pip install`.

  - Run this module as `python3 -m archive.weather`, never as
    `python3 archive/weather.py`, which would shadow the `weather` package.

References
----------

  - NSRDB: https://nsrdb.nlr.gov/

  - Eudoxys `weather`: https://www.eudoxys.com/weather
"""

import os
import sys
import gzip
import logging
import datetime as dt
import tempfile

import pandas as pd

from weather import weather as _weather # Eudoxys weather package, not this module

from archive import regions
from archive._checks import hours_problem

_logger = logging.getLogger(__file__)

WEATHERDIR = os.path.join(os.path.dirname(__file__),"weather")
"""Default folder of the county weather files (`archive/weather/` of a
working copy)"""

FIRST_YEAR = 1998
"""First year of the NSRDB GOES aggregated v4 record"""

COLUMNS = ["temperature_degF","humidity_pc","global_Wpms","direct_Wpms","diffuse_Wpms","wind_mps"]
"""Columns of every weather file (after the `timestamp` index)"""

STATUS = ["added","refreshed","unchanged","failed"]
"""Possible per-county outcomes reported by `update()`"""

def states() -> list[str]:
    """List the states in the archive

    Returns
    -------

      - `list[str]`: sorted state abbreviations (see `archive.regions.states()`)
    """
    return regions.states()

def counties(state:str) -> list[str]:
    """List all counties of a state

    Arguments
    ---------

      - `state`: state abbreviation

    Returns
    -------

      - `list[str]`: sorted `fips` county names (with spaces)

    Exceptions
    ----------

      - `ValueError`: `state` is not in the archive
    """
    return regions.counties(state)

def pathname(state:str,county:str,year:int,folder:str|None=None) -> str:
    """Get the path of a county weather file

    Arguments
    ---------

      - `state`: state abbreviation

      - `county`: `fips` county name (spaces allowed)

      - `year`: weather year

      - `folder`: weather data folder (default `WEATHERDIR`)

      - `only`: only these counties (`fips` names; default every county of
        the state); `archive update` passes the counties with missing files

    Returns
    -------

      - `str`: path name of the file `ST/COUNTY/W_YYYY.csv.gz` in `folder`
    """
    return os.path.join(folder or WEATHERDIR,state,county.replace(" ","_"),f"W_{year}.csv.gz")

def _check_year(year:int):
    """@private Raise `ValueError` if no year of data can exist for `year`"""
    last = dt.date.today().year - 1
    if not isinstance(year,int) or not FIRST_YEAR <= year <= last:
        raise ValueError(f"{year=} is not available (valid years are {FIRST_YEAR} to {last})")

def _check_credentials():
    """@private Raise `RuntimeError` if the NSRDB credentials file is missing

    The `weather` package opens a sign-up page in a browser and then fails
    obscurely when credentials are missing, so check before downloading.
    """
    path = _weather.CREDENTIALS.format(HOME=os.environ.get("HOME","~"))
    if not os.path.exists(path):
        raise RuntimeError(f"NSRDB credentials not found in {path} "
            "(run `weather register` to obtain an access token)")

def _check_data(data:pd.DataFrame,year:int):
    """@private Raise `ValueError` if the data does not satisfy the file contract"""
    if list(data.columns) != COLUMNS:
        raise ValueError(f"weather data has columns {list(data.columns)}, expected {COLUMNS}"
            + (" (the installed `weather` package is too old; reinstall it with `pip install --force-reinstall "
                "--no-deps git+https://github.com/eudoxys/weather`)" if "wind_mps" not in data.columns else ""))
    problem = hours_problem(data.index,year)
    if problem:
        raise ValueError(f"weather data for {year}: {problem}")

def _write(data:pd.DataFrame,path:str):
    """@private Write a weather file atomically, gzipped without a timestamp"""
    os.makedirs(os.path.dirname(path),exist_ok=True)
    data = data.copy()
    data.index.name = "timestamp"
    fd,tmp = tempfile.mkstemp(dir=os.path.dirname(path),suffix=".tmp")
    try:
        with os.fdopen(fd,"wb") as raw, gzip.GzipFile(fileobj=raw,mode="wb",mtime=0,filename="") as fh:
            fh.write(data.to_csv(index=True,header=True).encode())
        os.replace(tmp,path)
    except BaseException:
        os.remove(tmp)
        raise

def update(
        state:str,
        year:int,
        refresh:bool=False,
        folder:str|None=None,
        only:list[str]|None=None,
        ) -> pd.DataFrame:
    """Add or refresh the weather files of every county in a state

    Arguments
    ---------

      - `state`: state abbreviation

      - `year`: weather year

      - `refresh`: download and rewrite files that already exist

      - `folder`: weather data folder (default `WEATHERDIR`)

    Returns
    -------

      - `pandas.DataFrame`: one row per county (index `county`) with
        columns `status` (one of `STATUS`), `rows`, and `message`

    Exceptions
    ----------

      - `ValueError`: `state` is not in the archive or `year` is out of range

      - `RuntimeError`: downloads are needed and NSRDB credentials are missing

    Per-county download failures do not raise; they are reported with status
    `failed`.
    """
    state = str(state).upper()
    names = counties(state)
    _check_year(year)
    if only is not None:
        unknown = sorted(set(only) - set(names))
        if unknown:
            raise ValueError(f"{', '.join(unknown)} not counties of {state} "
                "(see `archive states -c` for the fips county names)")
        names = [x for x in names if x in set(only)]

    todo = [x for x in names if refresh or not os.path.exists(pathname(state,x,year,folder))]
    if todo:
        _check_credentials()

    result = []
    for n,county in enumerate(names,1):
        path = pathname(state,county,year,folder)
        existed = os.path.exists(path)
        if county not in todo:
            result.append([county,"unchanged",None,"file exists"])
            _logger.debug(f"{path} exists")
            continue
        try:
            source = "the weather cache" if not refresh and _cached(state,county,year) else "NSRDB"
            data = _weather.Weather(state,county,year,refresh=refresh)
            if not refresh and list(data.columns) == COLUMNS[:-1]: # archived before wind speed was added
                _logger.info(f"{state} {county} {year} was read from an older file without wind speed, downloading it from NSRDB")
                source = "NSRDB"
                data = _weather.Weather(state,county,year,refresh=True)
            _check_data(data,year)
            _write(pd.DataFrame(data),path)
            status = "refreshed" if existed else "added"
            message = f"{os.path.basename(path)} from {source} {status} in {os.path.dirname(path)}"
            result.append([county,status,len(data),message])
            _logger.info(f"[{n}/{len(names)}] {state} {county} {year} {status} ({message})")
        except Exception as err: # pylint: disable=broad-exception-caught
            result.append([county,"failed",None,str(err) or type(err).__name__])
            _logger.warning(f"[{n}/{len(names)}] {state} {county} {year} failed ({err})",
                exc_info=_logger.isEnabledFor(logging.DEBUG))

    return pd.DataFrame(result,columns=["county","status","rows","message"]).set_index("county")

def _cached(state:str,county:str,year:int) -> bool:
    """@private Whether the `weather` package has the county's year in its
    local cache (otherwise `weather.Weather` downloads it, from the `cache`
    archives or NSRDB)"""
    from cache import Cache # pylint: disable=import-outside-toplevel
    try:
        version = _weather._version # pylint: disable=protected-access
    except AttributeError: # pragma: no cover
        return False
    folder = os.path.join(Cache.CACHEDIR,"weather",str(version),state,county.replace(" ","_"))
    return os.path.exists(os.path.join(folder,f"W_{year}.csv.gz"))

if __name__ == "__main__":

    # maintenance usage: python3 -m archive.weather STATE YEAR [--refresh] [--debug]
    logging.basicConfig(level=logging.DEBUG if "--debug" in sys.argv else logging.INFO)
    _args = [x for x in sys.argv[1:] if not x.startswith("--")]
    print(update(_args[0],int(_args[1]),refresh="--refresh" in sys.argv).to_string())
