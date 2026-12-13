"""Interconnections, states and counties in scope

The archive covers every county of the contiguous US and DC (`DESIGN.md`
decision 1). A county's interconnection is the `SYSTEM` column of
`fips.counties.Counties`: `WECC`, `EAST`, or `ERCOT`. Files are kept by
state (decision 2): a state is in an interconnection when at least one of
its counties is, and all its counties are then covered.

Examples
--------

    >>> from archive import regions
    >>> regions.interconnections()
    ['EAST', 'ERCOT', 'WECC']
    >>> regions.states("ERCOT")
    ['TX']
    >>> len(regions.counties("TX"))
    254
    >>> regions.interconnection("TX","El Paso")
    'WECC'

Caveats
-------

  - Alaska (`AK`) and Hawaii (`HI`) are not in any interconnection and are
    out of scope (see `DESIGN.md` Open questions).
"""

import functools

import pandas as pd

from fips.counties import Counties

INTERCONNECTIONS = {
    "WECC": "WECC",
    "WESTERN": "WECC",
    "EAST": "EAST",
    "EASTERN": "EAST",
    "ERCOT": "ERCOT",
    "TEXAS": "ERCOT",
    }
"""Accepted interconnection names (and aliases) and their `fips` `SYSTEM`"""

@functools.cache
def _counties() -> pd.DataFrame:
    """@private County index of the counties in scope"""
    data = Counties()
    data = data[data.SYSTEM.isin(set(INTERCONNECTIONS.values()))]
    return data[["ST","COUNTY","FIPS","SYSTEM"]].rename(
        columns={"SYSTEM":"interconnection"}).reset_index(drop=True)

def interconnection_name(name:str) -> str:
    """Normalize an interconnection name

    Arguments
    ---------

      - `name`: interconnection name or alias (any case), see
        `INTERCONNECTIONS`

    Returns
    -------

      - `str`: `WECC`, `EAST`, or `ERCOT`

    Exceptions
    ----------

      - `ValueError`: `name` is not an interconnection
    """
    key = str(name).upper()
    if key not in INTERCONNECTIONS:
        raise ValueError(f"{name=} is not an interconnection (valid names are {', '.join(INTERCONNECTIONS)})")
    return INTERCONNECTIONS[key]

def interconnections() -> list[str]:
    """List the interconnections

    Returns
    -------

      - `list[str]`: sorted interconnection names
    """
    return sorted(set(INTERCONNECTIONS.values()))

def states(interconnection:str|None=None) -> list[str]:
    """List the states in scope

    Arguments
    ---------

      - `interconnection`: only the states with at least one county in this
        interconnection (default all)

    Returns
    -------

      - `list[str]`: sorted state abbreviations
    """
    data = _counties()
    if interconnection is not None:
        data = data[data.interconnection == interconnection_name(interconnection)]
    return sorted(set(data.ST))

def counties(state:str) -> list[str]:
    """List all counties of a state in scope

    Arguments
    ---------

      - `state`: state abbreviation

    Returns
    -------

      - `list[str]`: sorted `fips` county names (with spaces)

    Exceptions
    ----------

      - `ValueError`: `state` is not in scope
    """
    state = str(state).upper()
    data = _counties()
    names = sorted(data[data.ST == state].COUNTY)
    if not names:
        raise ValueError(f"{state=} is not in the archive (valid states are {', '.join(states())})")
    return names

def interconnection(state:str,county:str) -> str:
    """Get the interconnection of a county

    Arguments
    ---------

      - `state`: state abbreviation

      - `county`: `fips` county name (spaces or underscores)

    Returns
    -------

      - `str`: `WECC`, `EAST`, or `ERCOT`

    Exceptions
    ----------

      - `ValueError`: the county is not in scope
    """
    data = _counties()
    found = data[(data.ST == str(state).upper()) & (data.COUNTY == county.replace("_"," "))]
    if found.empty:
        raise ValueError(f"{county} {state} is not a county in the archive "
            f"(see `archive states -c` for the fips county names)")
    return found.interconnection.iloc[0]

def index() -> pd.DataFrame:
    """Get the county index

    Returns
    -------

      - `pandas.DataFrame`: one row per county with the columns `ST`,
        `COUNTY`, `FIPS`, and `interconnection`, sorted by state and county
        (the contents of `archive/counties.csv`)
    """
    return _counties().sort_values(["ST","COUNTY"]).reset_index(drop=True)
