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

def test_pr(github,capsys): # pylint: disable=redefined-outer-name
    """--pr checks added files at the head and rejects deletions"""
    fake = github.repo()
    fake.seed({"archive/weather/RI/Kent/W_2020.csv.gz":_weather(2020),
        "archive/weather/RI/Bristol/W_2020.csv.gz":_weather(2019)},"pr7")
    files = [{"filename":"archive/weather/RI/Kent/W_2020.csv.gz","status":"added"},
        {"filename":"README.md","status":"modified"}]
    files += [{"filename":f"archive/x/{n}","status":"added"} for n in range(150)] # paged, not data
    fake.pulls[7] = files
    assert validate_files.main(["--pr","7"]) == 0
    assert "1 files checked, 0 errors" in capsys.readouterr().out
    fake.pulls[7] = files + [{"filename":"archive/weather/RI/Bristol/W_2020.csv.gz","status":"modified"},
        {"filename":"archive/weather/RI/Kent/W_2019.csv.gz","status":"removed"}]
    assert validate_files.main(["--pr","7"]) == 1
    err = capsys.readouterr().err
    assert "removed" in err and "Bristol" in err
    with pytest.raises(ValueError,match="not found"):
        validate_files.pr_files(validate_files.Repo(),8)

def test_branch(github,capsys): # pylint: disable=redefined-outer-name
    """--branch checks repository paths in a branch"""
    github.repo().seed({"archive/weather/RI/Kent/W_2020.csv.gz":_weather(2020)},"b")
    assert validate_files.main(["--branch","b","archive/weather/RI/Kent/W_2020.csv.gz"]) == 0
    assert validate_files.main(["--branch","b","archive/weather/RI/Kent/W_2021.csv.gz"]) == 1
    assert "not found" in capsys.readouterr().err

def test_errors(github,capsys): # pylint: disable=redefined-outer-name,unused-argument
    """An error that stops the check prints only its message, unless --debug"""
    assert validate_files.main(["--pr","99"]) == 1
    assert capsys.readouterr().err == "ERROR [validate_files]: pull request 99 not found in eudoxys/archive\n"
    with pytest.raises(ValueError):
        validate_files.main(["--pr","99","--debug"])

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
