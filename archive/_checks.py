"""@private Diagnostic descriptions shared by the file checks

The weather, load, and contract checks all require one row per hour of a
year in UTC; `hours_problem()` says what is wrong with an index in enough
detail to find the problem in the file (row count, range found, missing,
duplicate, and unexpected hours, and time zone).
"""

import pandas as pd

def hours(first:int,last:int|None=None) -> pd.DatetimeIndex:
    """Hour-beginning UTC index of the years `first` through `last`"""
    return pd.date_range(f"{first}-01-01",f"{(last or first)+1}-01-01",freq="1h",tz="UTC",inclusive="left")

def _sample(index:pd.DatetimeIndex,count:int=3) -> str:
    """@private First few timestamps of an index, as text"""
    text = ", ".join(str(x) for x in index[:count])
    return text + (", ..." if len(index) > count else "")

def hours_problem(index,first:int,last:int|None=None) -> str|None:
    """Describe how an index differs from the hours of the years `first` through `last`

    Arguments
    ---------

      - `index`: index of the data (timestamps, or text that parses as such)

      - `first`, `last`: years required (`last` defaults to `first`)

    Returns
    -------

      - `str|None`: `None` if the index is exactly the required hours,
        otherwise a description such as `expected 8784 hourly UTC rows
        from 2020-01-01 00:00:00+00:00 to 2020-12-31 23:00:00+00:00, got
        8783 rows from ... to ...; 1 hours missing (2020-12-31
        23:00:00+00:00)`
    """
    expected = hours(first,last)
    head = (f"expected {len(expected)} hourly UTC rows from {expected[0]} to {expected[-1]}")
    try:
        found = pd.DatetimeIndex(index)
        naive = found.tz is None
        found = pd.DatetimeIndex(pd.to_datetime(index,utc=True))
    except (ValueError,TypeError) as err:
        return f"{head}, but the index is not a timestamp ({err})"
    if not naive and len(found) == len(expected) and (found == expected).all():
        return None
    if not len(found):
        return f"{head}, got no rows"
    parts = [f"{head}, got {len(found)} rows from {found.min()} to {found.max()}"]
    if naive:
        parts.append("the timestamps have no time zone (UTC is required)")
    missing = expected.difference(found)
    extra = found.difference(expected)
    duplicate = found[found.duplicated()]
    if len(missing):
        parts.append(f"{len(missing)} hours missing ({_sample(missing)})")
    if len(extra):
        parts.append(f"{len(extra)} unexpected timestamps ({_sample(extra)})")
    if len(duplicate):
        parts.append(f"{len(duplicate)} duplicate timestamps ({_sample(duplicate)})")
    if len(parts) == 1 and not (found == expected).all():
        parts.append("the rows are not in time order")
    return "; ".join(parts)

SECTOR_FILES = {"R.csv.gz":"residential (ResStock)","C.csv.gz":"commercial (ComStock)"}
"""Reference files of one building sector, which `loads` writes with every
value missing when the county has no building of that sector in the stock
model (e.g., Loving TX, population about 60, has no ResStock buildings)"""

def no_buildings(name:str,data:pd.DataFrame,column:str) -> str|None:
    """Describe a sector file with no buildings (every `column` value missing)

    Returns
    -------

      - `str|None`: a note such as `R.csv.gz: no residential (ResStock)
        buildings in this county (every elec_total_MW value is missing)`,
        or `None` if `name` is not a sector file or has a value
    """
    if name in SECTOR_FILES and column in data.columns and len(data) and data[column].isna().all():
        return (f"{name}: no {SECTOR_FILES[name]} buildings in this county "
            f"(every {column} value is missing)")
    return None

def missing_values(data:pd.DataFrame,column:str) -> str|None:
    """Describe the missing values of a column

    Returns
    -------

      - `str|None`: `None` if the column has no missing value, otherwise
        their count and first timestamps
    """
    missing = data.index[data[column].isna()]
    if not len(missing):
        return None
    return f"{len(missing)} missing {column} values ({_sample(pd.Index(missing))})"
