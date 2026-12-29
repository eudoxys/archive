"""Fast tests of `archive._validate` (the checks CI runs on data pull requests)"""

import gzip

import pandas as pd
import pytest

from archive._validate import contracts, validate_files

def _gz(frame:pd.DataFrame) -> bytes:
    frame.index.name = "timestamp"
    return gzip.compress(frame.to_csv().encode(),mtime=0)

def _weather(year:int) -> bytes:
    return _gz(pd.DataFrame({x:1.0 for x in contracts.WEATHER_COLUMNS},index=contracts.hours(year)))

def _load(first:int,last:int|None=None,**extra) -> bytes:
    return _gz(pd.DataFrame(dict({contracts.ENDUSE:1.0},**extra),index=contracts.hours(first,last)))

GOOD = {
    "archive/weather/RI/Kent/W_2020.csv.gz": (_weather(2020),"weather"),
    "archive/loads/NM/Doña_Ana/R.csv.gz": (_load(2018,elec_heating_MW=0.5),"reference"),
    "archive/loads/NV/Clark/Estimate_2021.csv.gz": (_load(2021),"estimate"),
    "archive/loads/NV/Clark/Estimate_2018-2019.csv.gz": (_load(2018,2019),"estimates"),
    "archive/loads/NV/units.csv.gz": (gzip.compress(b"county,units\nClark,1\n"),"table"),
    "archive/loads/NV/MWH_2018-2022.csv": (b"county,mwh\nClark,1\n","table"),
    }

@pytest.mark.parametrize("path",GOOD)
def test_good(path):
    """Files that keep their contract pass"""
    data,kind = GOOD[path]
    assert contracts.check(path,data) == kind

BAD = {
    "archive/weather/RI/Kent/W_2021.csv.gz": _weather(2020), # wrong year
    "archive/weather/RI/Nowhere/W_2020.csv.gz": _weather(2020), # not a county
    "archive/weather/RI/Kent/W.csv.gz": _weather(2020), # not a weather name
    "archive/weather/RI/Kent/W_2020.csv": _weather(2020),
    "archive/loads/NV/Clark/R.csv.gz": _load(2019), # not 2018
    "archive/loads/NV/Clark/Estimate_2021.csv.gz": _load(2021,other=1.0), # extra column
    "archive/loads/NV/Clark/C.csv.gz": b"not gzip",
    "archive/loads/NV/Clark/RSD.csv.gz": _load(2018), # raw files are not archived
    "archive/loads/NV/Clark/notes.txt": b"x",
    "archive/loads/NV/empty.csv": b"a,b\n",
    "archive/other/x.csv": b"a\n1\n",
    "README.md": b"x",
    }

@pytest.mark.parametrize("path",BAD)
def test_bad(path):
    """Files that break their contract fail with a message naming them"""
    with pytest.raises(ValueError,match="."):
        contracts.check(path,BAD[path])

def test_missing_values():
    """Missing load values fail"""
    frame = pd.DataFrame({contracts.ENDUSE:1.0},index=contracts.hours(2021))
    frame.iloc[3,0] = float("nan")
    with pytest.raises(ValueError,match="missing"):
        contracts.check("archive/loads/NV/Clark/Estimate_2021.csv.gz",_gz(frame))

def test_repo_path():
    """Local paths map to repository paths"""
    assert validate_files.repo_path("/x/archive/archive/weather/RI/Kent/W_2020.csv.gz") \
        == "archive/weather/RI/Kent/W_2020.csv.gz"
    assert validate_files.repo_path("/tmp/work/loads/NV/units.csv.gz") == "archive/loads/NV/units.csv.gz"
    assert validate_files.repo_path("/tmp/x.csv").endswith("x.csv")

def test_local(tmp_path,capsys):
    """--local checks local files"""
    folder = tmp_path/"weather"/"RI"/"Kent"
    folder.mkdir(parents=True)
    (folder/"W_2020.csv.gz").write_bytes(_weather(2020))
    assert validate_files.main(["--local",str(folder/"W_2020.csv.gz")]) == 0
    (folder/"W_2021.csv.gz").write_bytes(_weather(2020))
    assert validate_files.main(["--local",str(folder/"W_2021.csv.gz")]) == 1
    assert "1 errors" in capsys.readouterr().out

def test_bucket(bucket,capsys): # pylint: disable=redefined-outer-name
    """--bucket checks archived paths, or the files of states, kinds and years"""
    bucket.seed({"archive/weather/RI/Kent/W_2020.csv.gz":_weather(2020),
        "archive/weather/RI/Bristol/W_2020.csv.gz":_weather(2019),
        "archive/weather/RI/Kent/W_2021.csv.gz":_weather(2021)})
    assert validate_files.main(["--bucket","archive/weather/RI/Kent/W_2020.csv.gz"]) == 0
    assert validate_files.main(["--bucket","weather/RI/Kent/W_2019.csv.gz"]) == 1
    assert "W_2019.csv.gz: not found in s3://test-archive" in capsys.readouterr().err
    assert validate_files.main(["--bucket","-s","RI","-k","weather","-y","2021"]) == 0
    assert "1 files checked, 0 errors" in capsys.readouterr().out
    assert validate_files.main(["--bucket","-s","RI"]) == 1
    captured = capsys.readouterr()
    assert "3 files checked, 1 errors" in captured.out and "Bristol" in captured.err

def test_errors(bucket,capsys): # pylint: disable=redefined-outer-name,unused-argument
    """An error that stops the check prints only its message, unless --debug"""
    assert validate_files.main(["--bucket"]) == 1
    assert capsys.readouterr().err == "ERROR [validate_files]: --bucket needs PATHs or states to check (-s ST)\n"
    assert validate_files.main(["--bucket","-B","nope","-s","RI"]) == 1
    assert "listing s3://nope/weather/RI failed (NoSuchBucket)" in capsys.readouterr().err
    with pytest.raises(ValueError):
        validate_files.main(["--bucket","--debug"])

def test_damaged_gzip(tmp_path,capsys):
    """A gzip CRC failure or truncation names the file that failed"""
    good = _weather(2020)
    damaged = good[:-8] + bytes(4) + good[-4:] # wrong CRC
    path = "archive/weather/RI/Kent/W_2020.csv.gz"
    with pytest.raises(ValueError,match=f"{path} is a damaged gzip file .*CRC check failed"):
        contracts.check(path,damaged)
    with pytest.raises(ValueError,match=f"{path} is a damaged gzip file"):
        contracts.check(path,good[:len(good)//2])
    folder = tmp_path/"weather"/"RI"/"Kent"
    folder.mkdir(parents=True)
    (folder/"W_2020.csv.gz").write_bytes(damaged)
    (folder/"W_2021.csv.gz").write_bytes(good[:40])
    assert validate_files.main(["--local",str(folder/"W_2020.csv.gz"),str(folder/"W_2021.csv.gz")]) == 1
    err = capsys.readouterr().err
    assert "W_2020.csv.gz is a damaged gzip file (CRC check failed" in err
    assert "W_2021.csv.gz is a damaged gzip file" in err

def test_wind_speed():
    """A weather file without wind speed breaks its contract"""
    frame = pd.DataFrame({x:1.0 for x in contracts.WEATHER_COLUMNS[:-1]},index=contracts.hours(2020))
    with pytest.raises(ValueError,match="expected .*wind_mps"):
        contracts.check("archive/weather/RI/Kent/W_2020.csv.gz",_gz(frame))
