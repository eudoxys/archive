"""Fast tests of `archive.loads` and `archive loads`

Builds by the `loads` package are replaced by synthetic data, so these tests
need neither `loads`, network, nor credentials. Files are written to a
temporary folder.
"""

import os
import gzip

import pandas as pd
import pytest

from archive import loads
from archive.cli import main

REFERENCE = loads.REFERENCE_YEAR # 2018: reference files and estimates
YEAR = 2020 # leap year: estimates only

def _hours(year):
    """Hourly UTC index of a year"""
    return pd.date_range(f"{year}-01-01",f"{year+1}-01-01",freq="1h",tz="UTC",inclusive="left",name="timestamp")

def _reference(state,county,refresh=False): # pylint: disable=unused-argument
    """Stand-in for `loads._reference` returning valid reference files"""
    frame = pd.DataFrame({"elec_baseload_MW":1.0,loads.ENDUSE:2.0},index=_hours(REFERENCE))
    text = frame.to_csv().encode()
    return {x:text for x in loads.REFERENCE_FILES}

def _estimate(state,county,year,harmonic,refresh=False): # pylint: disable=unused-argument
    """Stand-in for `loads._estimate` returning a valid hourly year"""
    return pd.DataFrame({loads.ENDUSE:1.0},index=_hours(year))

@pytest.fixture(name="setup")
def fixture_setup(tmp_path,monkeypatch):
    """Redirect output to a temporary folder and stub out the builds"""
    calls = []
    def reference(*args,**kwargs):
        calls.append(("reference",)+args)
        return _reference(*args,**kwargs)
    def estimate(*args,**kwargs):
        calls.append(("estimate",)+args)
        return _estimate(*args,**kwargs)
    monkeypatch.setattr(loads,"LOADSDIR",str(tmp_path))
    monkeypatch.setattr(loads,"_reference",reference)
    monkeypatch.setattr(loads,"_estimate",estimate)
    monkeypatch.setattr(loads._archive_weather,"_check_credentials",lambda:None) # pylint: disable=protected-access
    return tmp_path,calls

def test_harmonics():
    """Clustered counties get their medoid harmonics, others none"""
    assert loads.harmonics("OR","Lincoln") == [2,2,2]
    assert all(isinstance(x,int) for x in loads.harmonics("CA","Los Angeles"))
    assert loads.harmonics("TX","Harris") is None
    assert len([x for x in loads.counties("NV") if loads.harmonics("NV",x)]) == 17

def test_default_harmonics(tmp_path,monkeypatch):
    """A medoid without selected harmonics gets DEFAULT_HARMONICS"""
    clusters = tmp_path / "clusters.csv"
    clusters.write_text("county_st,interconnection,medoid\nHarris TX,ERCOT,Harris TX\nLincoln OR,WECC,Lincoln OR\n")
    monkeypatch.setattr(loads,"CLUSTERS",str(clusters))
    assert loads.harmonics("TX","Harris") == loads.DEFAULT_HARMONICS
    assert loads.harmonics("OR","Lincoln") == [2,2,2]
    assert loads.harmonics("NV","Clark") is None

def test_clusters_file():
    """clusters.csv has an interconnection column matching fips"""
    from archive import regions # pylint: disable=import-outside-toplevel
    data = pd.read_csv(loads.CLUSTERS)
    assert list(data.columns) == ["county_st","interconnection","medoid"]
    assert data.county_st.is_unique and set(data.medoid) <= set(data.county_st)
    for county_st,interconnection in data[["county_st","interconnection"]].values[::25]:
        county,state = county_st.rsplit(" ",1)
        assert regions.interconnection(state,county) == interconnection

def test_files():
    """Reference files only in the reference year; estimates only for clustered counties"""
    assert loads.files("NV","Clark",REFERENCE) == loads.REFERENCE_FILES + [f"Estimate_{REFERENCE}.csv.gz"]
    assert loads.files("NV","Clark",YEAR) == [f"Estimate_{YEAR}.csv.gz"]
    assert loads.files("TX","Harris",REFERENCE) == loads.REFERENCE_FILES
    assert not loads.files("TX","Harris",YEAR)

def test_pathname():
    """County folder names use underscores for spaces"""
    path = loads.pathname("CA","Los Angeles","R.csv.gz","/x")
    assert path == "/x/CA/Los_Angeles/R.csv.gz"

@pytest.mark.parametrize("state,year",[("AK",YEAR),("XX",YEAR),("NV",1990),("NV",2999)])
def test_bad_arguments(state,year,setup):
    """States out of scope and impossible years are rejected before any build"""
    with pytest.raises(ValueError):
        loads.update(state,year)
    assert not setup[1]

def test_reference_year(setup):
    """The reference year adds reference and estimate files, not building type files"""
    _,calls = setup
    result = loads.update("NV",REFERENCE)
    assert (result.status=="added").all() and len(result) == 17
    assert (result.files==4).all()
    for name in loads.REFERENCE_FILES + [f"Estimate_{REFERENCE}.csv.gz"]:
        assert os.path.exists(loads.pathname("NV","White Pine",name))
    assert sorted(os.listdir(os.path.dirname(loads.pathname("NV","White Pine","R.csv.gz")))) \
        == sorted(loads.REFERENCE_FILES + [f"Estimate_{REFERENCE}.csv.gz"])
    data = pd.read_csv(loads.pathname("NV","White Pine",f"Estimate_{REFERENCE}.csv.gz"),
        index_col=["timestamp"],parse_dates=["timestamp"])
    assert list(data.columns) == [loads.ENDUSE] and len(data) == 8760
    assert len(calls) == 34

def test_add_then_skip_then_refresh(setup):
    """Missing files are added, existing ones kept unless refreshed"""
    folder,calls = setup
    result = loads.update("NV",YEAR)
    assert (result.status=="added").all() and (result.files==1).all()
    path = loads.pathname("NV","White Pine",f"Estimate_{YEAR}.csv.gz")
    data = pd.read_csv(path,index_col=["timestamp"],parse_dates=["timestamp"])
    assert len(data) == 8784 and not os.path.exists(loads.pathname("NV","White Pine","R.csv.gz"))
    with open(path,"rb") as fh:
        before = fh.read()

    calls.clear()
    result = loads.update("NV",YEAR)
    assert (result.status=="unchanged").all() and not calls

    result = loads.update("NV",YEAR,refresh=True)
    assert (result.status=="refreshed").all() and len(calls) == 17
    with open(path,"rb") as fh:
        assert fh.read() == before, "identical data must give identical bytes"
    assert not [x for x in os.listdir(os.path.dirname(path)) if x.endswith(".tmp")]
    assert str(folder) in path

def test_missing_file_only(setup):
    """Without refresh only the missing files of a county are written"""
    loads.update("NV",REFERENCE)
    os.remove(loads.pathname("NV","Clark","C.csv.gz"))
    result = loads.update("NV",REFERENCE)
    assert result.loc["Clark","status"] == "added" and result.loc["Clark","files"] == 1
    assert (result.drop("Clark").status=="unchanged").all()

def test_unclustered_counties_skipped(setup):
    """Counties without a medoid get reference data but no estimate"""
    _,calls = setup
    result = loads.update("TX",YEAR)
    assert (result.status=="skipped").sum() == len(result) - (result.status=="added").sum()
    assert 0 < (result.status=="added").sum() < 254
    assert all(x[0] == "estimate" for x in calls)
    result = loads.update("TX",REFERENCE)
    assert result.loc["Harris","status"] == "added" and result.loc["Harris","files"] == 3

def test_eastern_reference(setup):
    """An Eastern state gets reference data, and no estimate until clustered"""
    result = loads.update("RI",REFERENCE)
    assert (result.status=="added").all() and (result.files==3).all()
    result = loads.update("RI",YEAR)
    assert (result.status=="skipped").all()

def test_failure_keeps_file(setup,monkeypatch):
    """A failed or invalid build is reported and leaves existing files intact"""
    loads.update("NV",YEAR)
    path = loads.pathname("NV","Clark",f"Estimate_{YEAR}.csv.gz")
    def bad(state,county,year,harmonic,refresh=False):
        if county == "Clark":
            return _estimate(state,county,year,harmonic).iloc[:-1] # one hour short
        if county == "Washoe":
            data = _estimate(state,county,year,harmonic)
            data.iloc[5,0] = float("nan")
            return data
        raise RuntimeError("build failed")
    monkeypatch.setattr(loads,"_estimate",bad)
    result = loads.update("NV",YEAR,refresh=True)
    assert (result.status=="failed").all()
    assert "missing" in result.loc["Washoe","message"]
    with gzip.open(path,"rt") as fh:
        assert len(fh.readlines()) == 8785

def test_bad_reference(setup,monkeypatch):
    """Reference files that break the contract are not written"""
    def bad(state,county,refresh=False):
        result = _reference(state,county,refresh)
        result["R.csv.gz"] = b"timestamp,elec_total_MW\n2018-01-01 00:00:00+00:00,1.0\n"
        return result
    monkeypatch.setattr(loads,"_reference",bad)
    result = loads.update("NV",REFERENCE)
    assert (result.status=="failed").all()
    assert not os.path.exists(loads.pathname("NV","Clark","R.csv.gz"))

def test_cachefile(tmp_path,monkeypatch):
    """Cached files are found in the latest cache version"""
    from cache import Cache # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    for version in ["0","2","10"]:
        os.makedirs(tmp_path/"loads"/version/"NV"/"Clark")
        (tmp_path/"loads"/version/"NV"/"Clark"/"C.csv.gz").write_bytes(b"")
    path = loads._cachefile("NV","Clark","C.csv.gz") # pylint: disable=protected-access
    assert path == str(tmp_path/"loads"/"10"/"NV"/"Clark"/"C.csv.gz")
    assert loads._cachefile("NV","Clark","R.csv.gz") is None # pylint: disable=protected-access

def test_missing_credentials(tmp_path,monkeypatch):
    """Builds without credentials fail with a clear message"""
    monkeypatch.setattr(loads,"LOADSDIR",str(tmp_path))
    monkeypatch.setenv("HOME",str(tmp_path))
    with pytest.raises(RuntimeError,match="weather register"):
        loads.update("NV",YEAR)

def test_cli(setup,capsys):
    """`archive loads STATE YEAR` updates the state and summarizes"""
    assert main(["loads","nv",str(YEAR),"-q"]) == 0
    assert capsys.readouterr().out.strip() == f"NV {YEAR}: 17 added"
    assert main(["loads","NV",str(YEAR),"--refresh","-q"]) == 0
    assert "17 refreshed" in capsys.readouterr().out

def test_cli_errors(setup,capsys,monkeypatch):
    """Bad arguments and failed counties give errors and exit code 1"""
    assert main(["loads","HI",str(YEAR)]) == 1
    assert "not in the archive" in capsys.readouterr().err
    with pytest.raises(SystemExit) as err:
        main(["loads","NV"])
    assert err.value.code != 0
    def bad(*args,**kwargs):
        raise RuntimeError("build failed")
    monkeypatch.setattr(loads,"_estimate",bad)
    assert main(["loads","NV",str(YEAR),"-q"]) == 1
    assert "ERROR [archive]: NV Clark 2020: build failed" in capsys.readouterr().err

def test_damaged_cache_file(tmp_path,monkeypatch):
    """A damaged gzip file in the loads cache is named in the error"""
    from cache import Cache # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    folder = tmp_path/"loads"/"0"/"NV"/"Clark"
    folder.mkdir(parents=True)
    good = gzip.compress(b"timestamp,elec_total_MW\n",mtime=0)
    for name in loads.REFERENCE_FILES:
        (folder/name).write_bytes(good[:-8] + bytes(4) + good[-4:])
    import sys,types # pylint: disable=import-outside-toplevel,multiple-imports
    for name,attrs in {"loads.resstock":["RESstock"],"loads.comstock":["COMstock"],
            "loads.residential":["Residential"],"loads.commercial":["Commercial"],"loads.total":["Total"]}.items():
        module = types.ModuleType(name)
        for attr in attrs:
            stub = type(attr,(),{"BUILDING_TYPES":[],"__init__":lambda self,*a,**k:None})
            setattr(module,attr,stub)
        monkeypatch.setitem(sys.modules,name,module)
    with pytest.raises(RuntimeError,match=r"NV/Clark/R\.csv\.gz is a damaged gzip file \(CRC check failed"):
        loads._reference("NV","Clark") # pylint: disable=protected-access

def test_missing_reference_file(tmp_path,monkeypatch):
    """A reference file loads did not write is named, with the other files found"""
    from cache import Cache # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    assert loads.REFERENCE_FILES == ["R.csv.gz","C.csv.gz","T_elec_1h_sectors.csv.gz"], "as loads names them"
    folder = tmp_path/"loads"/"3"/"AZ"/"Apache"
    folder.mkdir(parents=True)
    good = gzip.compress(b"timestamp,elec_total_MW\n",mtime=0)
    for name in ["R.csv.gz","C.csv.gz","RSD.csv.gz","T_elec_1h_other.csv.gz"]:
        (folder/name).write_bytes(good)
    import sys,types # pylint: disable=import-outside-toplevel,multiple-imports
    for name,attrs in {"loads.resstock":["RESstock"],"loads.comstock":["COMstock"],
            "loads.residential":["Residential"],"loads.commercial":["Commercial"],"loads.total":["Total"]}.items():
        module = types.ModuleType(name)
        for attr in attrs:
            stub = type(attr,(),{"BUILDING_TYPES":[],"__init__":lambda self,*a,**k:None})
            setattr(module,attr,stub)
        monkeypatch.setitem(sys.modules,name,module)
    with pytest.raises(RuntimeError,match=r"loads did not produce T_elec_1h_sectors.csv.gz for Apache AZ: no .*"
            r"AZ/Apache/T_elec_1h_sectors.csv.gz \(that folder holds T_elec_1h_other.csv.gz besides"):
        loads._reference("AZ","Apache") # pylint: disable=protected-access
    (folder/"T_elec_1h_other.csv.gz").unlink()
    with pytest.raises(RuntimeError,match=r"\(rerun with --debug"):
        loads._reference("AZ","Apache") # pylint: disable=protected-access

def test_reference_county_with_space(tmp_path,monkeypatch):
    """Cache folders of counties with spaces use underscores, as cache.Cache writes them"""
    from cache import Cache # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(Cache,"CACHEDIR",str(tmp_path))
    good = gzip.compress(b"timestamp,elec_total_MW\n",mtime=0)
    for version,name in [(1,"R.csv.gz"),(2,"C.csv.gz"),(3,"T_elec_1h_sectors.csv.gz")]:
        assert Cache(package="loads",version=version,path=["AZ","La Paz",name]).pathname.endswith(
            os.path.join("AZ","La_Paz",name))
        folder = tmp_path/"loads"/str(version)/"AZ"/"La_Paz"
        folder.mkdir(parents=True,exist_ok=True)
        (folder/name).write_bytes(good)
    import sys,types # pylint: disable=import-outside-toplevel,multiple-imports
    for name,attrs in {"loads.resstock":["RESstock"],"loads.comstock":["COMstock"],
            "loads.residential":["Residential"],"loads.commercial":["Commercial"],"loads.total":["Total"]}.items():
        module = types.ModuleType(name)
        for attr in attrs:
            stub = type(attr,(),{"BUILDING_TYPES":[],"__init__":lambda self,*a,**k:None})
            setattr(module,attr,stub)
        monkeypatch.setitem(sys.modules,name,module)
    assert sorted(loads._reference("AZ","La Paz")) == sorted(loads.REFERENCE_FILES) # pylint: disable=protected-access

def test_source_message(setup,monkeypatch):
    """The message says where the files came from and where they were written"""
    monkeypatch.setattr(loads,"_cachefile",lambda state,county,name:f"/cache/{name}")
    result = loads.update("NV",REFERENCE)
    message = result.loc["White Pine","message"]
    assert message.startswith("R.csv.gz, C.csv.gz, T_elec_1h_sectors.csv.gz from the loads cache; "
        f"Estimate_{REFERENCE}.csv.gz estimated; 4 files written to ")
    assert message.endswith(os.path.join("NV","White_Pine"))
    monkeypatch.setattr(loads,"_cachefile",lambda state,county,name:None)
    result = loads.update("NV",REFERENCE,refresh=True)
    assert "T_elec_1h_sectors.csv.gz built by loads" in result.loc["White Pine","message"]

def test_only(setup):
    """`only` limits the update to some counties"""
    result = loads.update("NV",REFERENCE,only=["Clark"])
    assert list(result.index) == ["Clark"] and result.status.tolist() == ["added"]

def test_no_buildings(setup,monkeypatch):
    """A sector file with no buildings (every value missing) is archived and reported"""
    index = pd.date_range("2018-01-01","2019-01-01",freq="1h",tz="UTC",inclusive="left",name="timestamp")
    empty = pd.DataFrame({loads.ENDUSE:float("nan")},index=index).to_csv().encode()
    good = pd.DataFrame({loads.ENDUSE:1.0},index=index).to_csv().encode()
    def reference(state,county,refresh=False): # pylint: disable=unused-argument
        return {"R.csv.gz":empty,"C.csv.gz":good,"T_elec_1h_sectors.csv.gz":good}
    monkeypatch.setattr(loads,"_reference",reference)
    result = loads.update("TX",REFERENCE,only=["Loving"])
    assert result.loc["Loving","status"] == "added"
    assert "R.csv.gz: no residential (ResStock) buildings in this county" in result.loc["Loving","message"]
    from archive._validate import contracts # pylint: disable=import-outside-toplevel
    assert contracts.check("archive/loads/TX/Loving/R.csv.gz",gzip.compress(empty)) == "reference"
    partly = pd.DataFrame({loads.ENDUSE:[float("nan")]+[1.0]*(len(index)-1)},index=index).to_csv().encode()
    with pytest.raises(ValueError,match="1 missing elec_total_MW values"):
        contracts.check("archive/loads/TX/Loving/R.csv.gz",gzip.compress(partly))
    with pytest.raises(ValueError,match="8760 missing"):
        contracts.check("archive/loads/TX/Loving/T_elec_1h_sectors.csv.gz",gzip.compress(empty))
