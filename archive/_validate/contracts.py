"""File contracts of the archived data

`check(path,data)` raises `ValueError` when an archived file breaks the
contract of `DESIGN.md` decision 4 for its name:

| file | contract |
|---|---|
| `archive/weather/ST/COUNTY/W_YYYY.csv.gz` | `WEATHER_COLUMNS`, one UTC row per hour of `YYYY` |
| `archive/loads/ST/COUNTY/{R,C,T_elec_1h_sectors,T_elec_1h_training}.csv.gz` | `elec_total_MW` with no missing value (R and C may have every value missing: no buildings of the sector), one UTC row per hour of 2018 |
| `archive/loads/ST/COUNTY/Estimate_YYYY.csv.gz` | only `elec_total_MW`, no missing value, one UTC row per hour of `YYYY` |
| `archive/loads/ST/COUNTY/Estimate_YYYY-ZZZZ.csv.gz` | `elec_total_MW`, one UTC row per hour of `YYYY` through `ZZZZ` |
| other `archive/loads/**.csv[.gz]` (state and package files) | a CSV with at least one row |

In addition, `ST` must be a state in the archive and `COUNTY` one of its
counties (`archive.regions`), `.gz` files must be gzip, and any other file
under `archive/weather/` or `archive/loads/` is rejected.
"""

import io
import re
import gzip
import zlib

import pandas as pd

from archive import regions
from archive._checks import hours, hours_problem, missing_values, no_buildings

WEATHER_COLUMNS = ["temperature_degF","humidity_pc","global_Wpms","direct_Wpms","diffuse_Wpms","wind_mps"]
"""Columns of a weather file after the `timestamp` index"""

ENDUSE = "elec_total_MW"
"""Load column of every county load file"""

REFERENCE_YEAR = 2018
"""Year of the reference load files"""

def _frame(path:str,data:bytes) -> pd.DataFrame:
    """@private Read a CSV file, gunzipping `.gz` files"""
    if path.endswith(".gz"):
        if data[:2] != b"\x1f\x8b":
            raise ValueError(f"{path} is not a gzip file (it starts with {data[:16]!r})")
        try:
            data = gzip.decompress(data)
        except (OSError,EOFError,zlib.error) as err: # CRC check failed, truncated, corrupt
            raise ValueError(f"{path} is a damaged gzip file ({err})") from None
    try:
        return pd.read_csv(io.BytesIO(data),index_col=[0])
    except (ValueError,UnicodeDecodeError,pd.errors.ParserError) as err:
        raise ValueError(f"{path} is not a readable CSV file ({err})") from None

def _check_hours(path:str,data:pd.DataFrame,index:pd.DatetimeIndex):
    """@private Raise unless the frame has exactly the hours of `index`"""
    problem = hours_problem(data.index,index[0].year,index[-1].year)
    if problem:
        raise ValueError(f"{path}: {problem}")

def _check_enduse(path:str,data:pd.DataFrame):
    """@private Raise unless the frame has a complete `elec_total_MW` column
    (or, for a sector file, one with every value missing: no buildings)"""
    if ENDUSE not in data.columns:
        raise ValueError(f"{path} has no {ENDUSE} column (columns are {list(data.columns)})")
    if no_buildings(path.rsplit("/",1)[-1],data,ENDUSE):
        return
    problem = missing_values(data,ENDUSE)
    if problem:
        raise ValueError(f"{path} has {problem}")

def check(path:str,data:bytes) -> str:
    """Check an archived file against its contract

    Arguments
    ---------

      - `path`: path in the repository, `archive/{package}/...`

      - `data`: file contents

    Returns
    -------

      - `str`: the contract checked (`weather`, `reference`, `estimate`,
        `estimates`, or `table`)

    Exceptions
    ----------

      - `ValueError`: the file breaks its contract
    """
    parts = path.split("/")
    if len(parts) < 3 or parts[0] != "archive" or parts[1] not in ("weather","loads"):
        raise ValueError(f"{path} is not an archived data file (expected archive/weather/... or archive/loads/...)")
    if len(parts) == 5:
        state,county,name = parts[2:]
        if county.replace("_"," ") not in regions.counties(state):
            raise ValueError(f"{path}: {county} is not a county of {state} (see `archive states -c`)")
    else:
        name = parts[-1]
    if parts[1] == "weather":
        match = re.fullmatch(r"W_(\d{4})\.csv\.gz",name)
        if len(parts) != 5 or not match:
            raise ValueError(f"{path} is not a weather file name (ST/COUNTY/W_YYYY.csv.gz)")
        frame = _frame(path,data)
        if list(frame.columns) != WEATHER_COLUMNS:
            raise ValueError(f"{path} has columns {list(frame.columns)}, expected {WEATHER_COLUMNS}")
        _check_hours(path,frame,hours(int(match[1])))
        return "weather"
    if not re.search(r"\.csv(\.gz)?$",name):
        raise ValueError(f"{path} is not a CSV file (expected a .csv or .csv.gz name)")
    frame = _frame(path,data)
    if len(parts) == 5 and name in ("R.csv.gz","C.csv.gz","T_elec_1h_sectors.csv.gz","T_elec_1h_training.csv.gz"):
        _check_enduse(path,frame)
        _check_hours(path,frame,hours(REFERENCE_YEAR))
        return "reference"
    if len(parts) == 5 and (match := re.fullmatch(r"Estimate_(\d{4})(?:-(\d{4}))?\.csv\.gz",name)):
        _check_enduse(path,frame)
        first,last = int(match[1]),int(match[2] or match[1])
        if match[2] is None and list(frame.columns) != [ENDUSE]:
            raise ValueError(f"{path} has columns {list(frame.columns)}, expected [{ENDUSE!r}]")
        _check_hours(path,frame,hours(first,last))
        return "estimate" if match[2] is None else "estimates"
    if len(parts) == 5:
        raise ValueError(f"{path} is not an archived county load file (expected R.csv.gz, C.csv.gz, "
            "T_elec_1h_sectors.csv.gz, T_elec_1h_training.csv.gz (from eudoxys/wecc), or Estimate_YYYY.csv.gz)")
    if frame.empty:
        raise ValueError(f"{path} has no rows")
    return "table"
