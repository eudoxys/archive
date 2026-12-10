"""Fast tests of the package import and command line interface"""

import pytest

import archive
from archive.cli import main

def test_version():
    """The package reports a version string"""
    assert isinstance(archive.__version__,str) and archive.__version__

@pytest.mark.parametrize("option",["--help","--version"])
def test_info_options(option,capsys):
    """`--help` and `--version` print to stdout and exit with code 0"""
    with pytest.raises(SystemExit) as err:
        main([option])
    assert err.value.code == 0
    assert capsys.readouterr().out

def test_bad_command():
    """An unknown command exits with a nonzero code"""
    with pytest.raises(SystemExit) as err:
        main(["no-such-command"])
    assert err.value.code != 0

def test_states(capsys,tmp_path):
    """`archive states` lists states, counties, or writes the index"""
    assert main(["states","-i","texas"]) == 0
    assert capsys.readouterr().out.strip() == "TX"
    assert main(["states","-i","ERCOT","-c"]) == 0
    assert "Harris" in capsys.readouterr().out
    assert main(["states","--write",str(tmp_path/"counties.csv")]) == 0
    assert len((tmp_path/"counties.csv").read_text().splitlines()) == 3109
    assert main(["states","-i","mars"]) == 1
    assert "not an interconnection" in capsys.readouterr().err

def test_status(github,capsys): # pylint: disable=redefined-outer-name
    """`archive status` counts and lists missing files"""
    github.repo().seed({"archive/weather/RI/Kent/W_2020.csv.gz":b"x"})
    assert main(["status","-s","RI","-y","2020","-k","weather"]) == 0
    out = capsys.readouterr().out
    assert "RI weather  2020         5        4" in out
    assert main(["status","-s","RI","-y","2020","-k","weather","--missing"]) == 0
    out = capsys.readouterr().out.split()
    assert len(out) == 4 and "archive/weather/RI/Kent/W_2020.csv.gz" not in out

def test_get(github,tmp_path,capsys): # pylint: disable=redefined-outer-name
    """`archive get` downloads one file through the API"""
    github.repo().seed({"archive/weather/RI/Kent/W_2020.csv.gz":b"x"})
    output = tmp_path/"w.csv.gz"
    assert main(["get","weather/RI/Kent/W_2020.csv.gz","-o",str(output)]) == 0
    assert output.read_bytes() == b"x"
    assert main(["get","weather/RI/Kent/W_1999.csv.gz","-o",str(output)]) == 1
    assert "not in the archive" in capsys.readouterr().err

def test_push_import_update(github,tmp_path,capsys,monkeypatch): # pylint: disable=redefined-outer-name
    """`archive push`, `import` and `update` report their results"""
    (tmp_path/"weather"/"RI"/"Kent").mkdir(parents=True)
    (tmp_path/"weather"/"RI"/"Kent"/"W_2020.csv.gz").write_bytes(b"x")
    assert main(["push","-f",str(tmp_path),"-n"]) == 0
    assert "weather RI" in capsys.readouterr().out
    assert main(["push","-f",str(tmp_path / "none")]) == 0
    assert "no files to push" in capsys.readouterr().out
    github.repo("eudoxys","wecc").seed({"wecc/weather/NV/Clark/W_2020.csv.gz":b"w"})
    assert main(["import","-s","NV","-k","weather"]) == 0
    assert "weather NV" in capsys.readouterr().out
    assert main(["update","-s","RI","-y","2020","-n"]) == 0
    assert "RI weather  2020        5" in capsys.readouterr().out
    from archive import remote # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(remote,"update",lambda *x,**y:__import__("pandas").DataFrame({"failed":[1]}))
    assert main(["update","-s","RI"]) == 1

def test_clusters(monkeypatch,tmp_path,capsys):
    """`archive clusters` refuses WECC and merges new rows"""
    assert main(["clusters","WECC"]) == 1
    assert "eudoxys/wecc" in capsys.readouterr().err
    import pandas as pd # pylint: disable=import-outside-toplevel
    from archive import clusters # pylint: disable=import-outside-toplevel
    output = tmp_path/"clusters.csv"
    output.write_text("county_st,interconnection,medoid\nLincoln OR,WECC,Lincoln OR\nOld TX,ERCOT,Old TX\n")
    data = pd.DataFrame({"county_st":["Harris TX","Travis TX"],"interconnection":"ERCOT",
        "medoid":"Harris TX"}).set_index("county_st")
    monkeypatch.setattr(clusters,"clusters",lambda *x:data)
    assert main(["clusters","ERCOT","--output",str(output)]) == 0
    assert output.read_text().splitlines() == ["county_st,interconnection,medoid",
        "Harris TX,ERCOT,Harris TX","Travis TX,ERCOT,Harris TX","Lincoln OR,WECC,Lincoln OR"]
