"""Tests of archive._checks"""

import pandas as pd

from archive._checks import hours, hours_problem, missing_values

def test_hours():
    """A leap year has 8784 hours"""
    assert len(hours(2020)) == 8784 and len(hours(2020,2021)) == 8784+8760

def test_hours_problem():
    """Index problems are described with counts and sample timestamps"""
    index = hours(2021)
    assert hours_problem(index,2021) is None
    text = hours_problem(index[:-1],2021)
    assert "expected 8760" in text and "got 8759 rows" in text and "1 hours missing (2021-12-31 23:00:00+00:00)" in text
    text = hours_problem(index.append(index[:2]),2021)
    assert "2 duplicate timestamps" in text
    text = hours_problem(hours(2020),2021)
    assert "unexpected timestamps" in text and "hours missing" in text
    assert "no time zone" in hours_problem(index.tz_localize(None),2021)
    assert "not in time order" in hours_problem(index[::-1],2021)
    assert "got no rows" in hours_problem(pd.DatetimeIndex([],tz="UTC"),2021)
    assert "not a timestamp" in hours_problem(["x"],2021)

def test_missing_values():
    """Missing values are counted and located"""
    data = pd.DataFrame({"a":[1.0,None,None]},index=hours(2021)[:3])
    assert missing_values(data,"a").startswith("2 missing a values (2021-01-01 01:00:00+00:00")
    assert missing_values(data.fillna(0),"a") is None
