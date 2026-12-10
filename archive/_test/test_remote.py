"""Fast tests of `archive.remote` against the fake GitHub API (`conftest.py`)

Weather builds are replaced by synthetic data, so no NSRDB access is needed.
"""

import os
import gzip

import pandas as pd
import pytest

from archive import remote, weather, loads
from archive.github import Repo, blob_sha

YEAR = 2020

def _gz(text:str) -> bytes:
    return gzip.compress(text.encode(),mtime=0)

@pytest.fixture(name="stub_weather")
def fixture_stub_weather(monkeypatch):
    """Synthetic weather builds"""
    calls = []
    def fake(state,county,year,refresh=False): # pylint: disable=unused-argument
        calls.append((state,county,year))
        index = pd.date_range(f"{year}-01-01",f"{year+1}-01-01",freq="1h",tz="UTC",inclusive="left")
        return pd.DataFrame({x:1.0 for x in weather.COLUMNS},index=index)
    monkeypatch.setattr(weather._weather,"Weather",fake) # pylint: disable=protected-access
    monkeypatch.setattr(weather,"_check_credentials",lambda:None)
    return calls

def test_required():
    """Required files by kind, state and year"""
    files = remote.required("RI",YEAR,"weather")
    assert len(files) == 5 and files[0] == ("Bristol","archive/weather/RI/Bristol/W_2020.csv.gz")
    files = dict(remote.required("NV",loads.REFERENCE_YEAR,"loads"))
    assert files["Carson City"].startswith("archive/loads/NV/Carson_City/")
    assert len(remote.required("NV",loads.REFERENCE_YEAR,"loads")) == 17*4
    with pytest.raises(ValueError):
        remote.required("NV",YEAR,"solar")

def test_status(github): # pylint: disable=redefined-outer-name
    """Status marks the files the branch has"""
    github.repo().seed({"archive/weather/RI/Kent/W_2020.csv.gz":b"x"})
    data = remote.status(states=["RI"],years=[YEAR,2021],kinds=["weather"])
    assert len(data) == 10 and data.exists.sum() == 1
    assert data[data.exists].path.iloc[0] == "archive/weather/RI/Kent/W_2020.csv.gz"
    data = remote.status(interconnection="ERCOT",years=[YEAR],kinds=["weather"])
    assert set(data.state) == {"TX"} and len(data) == 254
    with pytest.raises(ValueError):
        remote.status(states=["HI"],years=[YEAR])

def test_local_files(tmp_path):
    """Local data files map to archive paths; other files are ignored"""
    (tmp_path/"weather"/"RI"/"Kent").mkdir(parents=True)
    (tmp_path/"weather"/"RI"/"Kent"/"W_2020.csv.gz").write_bytes(b"x")
    (tmp_path/"weather"/"RI"/"Kent"/"notes.txt").write_bytes(b"x")
    (tmp_path/"other").mkdir()
    (tmp_path/"other"/"x.csv").write_bytes(b"x")
    found = remote.local_files(str(tmp_path))
    assert list(found) == ["archive/weather/RI/Kent/W_2020.csv.gz"]
    assert remote.local_files(str(tmp_path),["weather/RI/Kent/W_2020.csv.gz"]) == found
    assert remote.local_files(str(tmp_path),[str(tmp_path/"other")]) == {}

def test_push(github,tmp_path): # pylint: disable=redefined-outer-name
    """Local files are pushed, one commit per kind and state"""
    for state,county in [("RI","Kent"),("NV","Clark")]:
        (tmp_path/"weather"/state/county).mkdir(parents=True)
        (tmp_path/"weather"/state/county/"W_2020.csv.gz").write_bytes(state.encode())
    (tmp_path/"loads").mkdir()
    (tmp_path/"loads"/"industry.csv.gz").write_bytes(b"i")
    assert remote.push(str(tmp_path),dry_run=True).commit.isna().all()
    data = remote.push(str(tmp_path))
    assert list(data.group) == ["loads","weather NV","weather RI"] and data.commit.notna().all()
    files = github.repo().files(remote.DEFAULT_BRANCH)
    assert files["archive/weather/RI/Kent/W_2020.csv.gz"] == b"RI" and files["README.md"]
    assert remote.push(str(tmp_path)).commit.isna().all(), "unchanged files make no commit"

def test_copy(github): # pylint: disable=redefined-outer-name
    """Selected eudoxys/wecc files are imported; others are not"""
    weather_file = _gz("x")
    github.repo("eudoxys","wecc").seed({
        "wecc/weather/NV/Clark/W_2020.csv.gz":weather_file,
        "wecc/weather/NV/Clark/W.csv.gz":b"multi-year",
        "wecc/loads/NV/Clark/R.csv.gz":b"r",
        "wecc/loads/NV/Clark/RSD.csv.gz":b"raw",
        "wecc/loads/NV/Clark/Estimate_2018-2022.csv.gz":b"e",
        "wecc/loads/NV/Clark/2020/C.csv.gz":b"stray",
        "wecc/loads/NV/units.csv.gz":b"u",
        "wecc/loads/NV/MWH_2018-2022.csv":b"m",
        "wecc/loads/industry.csv.gz":b"i",
        "wecc/loads/floorarea_region1_2019.csv.gz":b"f",
        "wecc/weather/AZ/Apache/W_2020.csv.gz":b"az",
        })
    data = remote.copy(states=["NV"],dry_run=True)
    assert data.commit.isna().all() and data.copied.sum() == 7
    data = remote.copy(states=["NV"])
    files = github.repo().files(remote.DEFAULT_BRANCH)
    assert sorted(x for x in files if x.startswith("archive/")) == [
        "archive/loads/NV/Clark/Estimate_2018-2022.csv.gz",
        "archive/loads/NV/Clark/R.csv.gz",
        "archive/loads/NV/MWH_2018-2022.csv",
        "archive/loads/NV/units.csv.gz",
        "archive/loads/floorarea_region1_2019.csv.gz",
        "archive/loads/industry.csv.gz",
        "archive/weather/NV/Clark/W_2020.csv.gz",
        ]
    assert files["archive/weather/NV/Clark/W_2020.csv.gz"] == weather_file
    assert remote.copy(states=["NV"]).copied.sum() == 0, "a second import copies nothing"

def test_update(github,stub_weather): # pylint: disable=redefined-outer-name
    """Missing weather files are built and pushed; existing ones are not rebuilt"""
    data = remote.update(states=["RI"],years=[YEAR],dry_run=True)
    assert data.missing.tolist() == [5] and not stub_weather
    github.repo().seed({"archive/weather/RI/Kent/W_2020.csv.gz":b"x"})
    data = remote.update(states=["RI"],years=[YEAR])
    assert data.missing.tolist() == [4] and data.built.tolist() == [5] and data.commit.notna().all()
    files = github.repo().files(remote.DEFAULT_BRANCH)
    assert files["archive/weather/RI/Kent/W_2020.csv.gz"] == b"x", "existing files are not replaced"
    assert len([x for x in files if x.startswith("archive/weather/RI/")]) == 5
    data = remote.update(states=["RI"],years=[YEAR])
    assert data.missing.tolist() == [0] and data.commit.isna().all()

def test_blob(tmp_path):
    """Local blob SHAs are git's"""
    (tmp_path/"x").write_bytes(b"hello\n")
    assert remote.blob(str(tmp_path/"x")) == blob_sha(b"hello\n")

def test_repo_default_is_archive(github): # pylint: disable=redefined-outer-name
    """The default repository is eudoxys/archive on the API"""
    repo = Repo()
    assert (repo.owner,repo.name) == ("eudoxys","archive") and repo.api == github.url
    assert remote.last_year() >= 2025
    assert os.path.isdir(remote.DATADIR)
