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

def test_help_lists_all_options(capsys):
    """`archive --help` and the package docs list every option of every command"""
    import re # pylint: disable=import-outside-toplevel
    from archive.cli import parser # pylint: disable=import-outside-toplevel
    with pytest.raises(SystemExit):
        main(["--help"])
    text = capsys.readouterr().out
    main_parser = parser()
    commands = main_parser._subparsers._group_actions[0].choices # pylint: disable=protected-access
    names = "|".join(commands)
    sections = dict(re.findall(rf"^archive ({names})\b(.*?)(?=^archive (?:{names})\b|\Z)",
        text,re.M|re.S))
    assert list(sections) == list(commands)
    common = set(main_parser._option_string_actions) # pylint: disable=protected-access
    listed = lambda option,where: re.search(rf"(?<![\w-]){option}(?![\w-])",where)
    for name,sub in commands.items():
        for action in sub._actions: # pylint: disable=protected-access
            for option in action.option_strings:
                assert listed(option,text if option in common else sections[name]), (name,option)
                assert listed(option,archive.__doc__), (name,option)
            if not action.option_strings:
                assert action.dest in sections[name], (name,action.dest)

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

def test_status(bucket,capsys): # pylint: disable=redefined-outer-name
    """`archive status` counts and lists missing files"""
    bucket.seed({"archive/weather/RI/Kent/W_2020.csv.gz":b"x"})
    assert main(["status","-s","RI","-y","2020","-k","weather"]) == 0
    out = capsys.readouterr().out
    assert "RI weather  2020         5        4" in out
    assert main(["status","-s","RI","-y","2020","-k","weather","--missing"]) == 0
    out = capsys.readouterr().out.split()
    assert len(out) == 4 and "archive/weather/RI/Kent/W_2020.csv.gz" not in out

def test_get(bucket,tmp_path,capsys): # pylint: disable=redefined-outer-name
    """`archive get` downloads one file from the bucket"""
    bucket.seed({"archive/weather/RI/Kent/W_2020.csv.gz":b"x"})
    output = tmp_path/"w.csv.gz"
    assert main(["get","weather/RI/Kent/W_2020.csv.gz","-o",str(output)]) == 0
    assert output.read_bytes() == b"x"
    assert main(["get","weather/RI/Kent/W_1999.csv.gz","-o",str(output)]) == 1
    assert "W_1999.csv.gz is not in the archive bucket test-archive" in capsys.readouterr().err

def test_push_import_update(github,bucket,tmp_path,capsys,monkeypatch): # pylint: disable=redefined-outer-name,unused-argument
    """`archive push`, `import` and `update` report their results"""
    (tmp_path/"weather"/"RI"/"Kent").mkdir(parents=True)
    (tmp_path/"weather"/"RI"/"Kent"/"W_2020.csv.gz").write_bytes(b"x")
    assert main(["push","-f",str(tmp_path),"-n"]) == 0
    assert "weather RI" in capsys.readouterr().out
    assert main(["push","-f",str(tmp_path / "none")]) == 0
    assert "no data files to push" in capsys.readouterr().out
    github.repo("eudoxys","wecc").seed({"wecc/weather/NV/Clark/W_2020.csv.gz":b"w"})
    assert main(["import","-s","NV","-k","weather"]) == 0
    assert "weather NV" in capsys.readouterr().out
    assert main(["update","-s","RI","-y","2020","-n"]) == 0
    assert "RI weather  2020        5" in capsys.readouterr().out
    from archive import remote # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(remote,"update",lambda *x,**y:__import__("pandas").DataFrame({"failed":[1]}))
    assert main(["update","-s","RI"]) == 1
    monkeypatch.setattr(remote,"update",lambda *x,**y:__import__("pandas").DataFrame(
        {"state":["RI"],"failed":[1],"errors":[["RI Kent 2020 weather: NSRDB request failed"]]}))
    assert main(["update","-s","RI"]) == 1
    assert "RI Kent 2020 weather: NSRDB request failed" in capsys.readouterr().err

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

def test_verbose(bucket,tmp_path,caplog): # pylint: disable=redefined-outer-name
    """`-v|--verbose` shows progress as files are listed, read, and uploaded"""
    import logging # pylint: disable=import-outside-toplevel
    from archive import cli, storage, remote # pylint: disable=import-outside-toplevel
    loggers = [logging.getLogger(x.__file__) for x in [storage,remote]]
    levels = [x.level for x in loggers]
    try:
        bucket.seed({"archive/weather/RI/Kent/W_2020.csv.gz":b"x"})
        assert main(["status","-s","RI","-y","2020","-k","weather"]) == 0
        assert "checking weather RI" not in caplog.text
        assert main(["status","-s","RI","-y","2020","-k","weather","--verbose"]) == 0
        assert "checking weather RI in s3://test-archive" in caplog.text
        assert "listed s3://test-archive/weather/RI/: 1 files" in caplog.text
        (tmp_path/"weather"/"RI"/"Kent").mkdir(parents=True)
        (tmp_path/"weather"/"RI"/"Kent"/"W_2020.csv.gz").write_bytes(b"new")
        caplog.clear()
        assert main(["-v","push","-f",str(tmp_path)]) == 0
        for text in ["reading ","uploading s3://test-archive/weather/RI/Kent/W_2020.csv.gz (3 bytes)",
                "uploaded 1 of 1 files to s3://test-archive (Update weather RI)"]:
            assert text in caplog.text, text
        caplog.clear()
        assert main(["get","weather/RI/Kent/W_2020.csv.gz","-o",str(tmp_path/"x"),"-v"]) == 0
        assert "reading s3://test-archive/weather/RI/Kent/W_2020.csv.gz" in caplog.text
        assert set(cli.VERBOSE_MODULES) >= {"github","storage","remote","weather","loads"}
    finally:
        for logger,level in zip(loggers,levels):
            logger.setLevel(level)

@pytest.mark.parametrize("error,text",[
    (ValueError("bad state\n  second line"),"bad state second line"),
    (RuntimeError(),"RuntimeError"),
    (KeyError("ST"),"ST"),
    ])
def test_debug(monkeypatch,capsys,error,text):
    """Without --debug an exception prints only its message; with it, it is raised"""
    from archive import remote # pylint: disable=import-outside-toplevel
    def fail(*args,**kwargs):
        raise error
    monkeypatch.setattr(remote,"status",fail)
    assert main(["status","-s","RI"]) == 1
    captured = capsys.readouterr()
    assert captured.err == f"ERROR [archive]: {text}\n" and "Traceback" not in captured.err
    for argv in [["--debug","status","-s","RI"],["status","-s","RI","-d"]]:
        with pytest.raises(type(error)):
            main(argv)

def test_interrupt(monkeypatch,capsys):
    """An interrupt exits with code 130 and one line, or raises with --debug"""
    from archive import remote # pylint: disable=import-outside-toplevel
    def stop(*args,**kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr(remote,"status",stop)
    assert main(["status"]) == 130
    assert capsys.readouterr().err == "ERROR [archive]: interrupted\n"
    with pytest.raises(KeyboardInterrupt):
        main(["status","-d"])

def test_debug_county_traceback(tmp_path,monkeypatch,caplog):
    """With --debug a county that fails to build logs its traceback"""
    from archive import weather # pylint: disable=import-outside-toplevel
    def fail(*args,**kwargs):
        raise RuntimeError("download failed")
    monkeypatch.setattr(weather._weather,"Weather",fail) # pylint: disable=protected-access
    monkeypatch.setattr(weather,"_check_credentials",lambda:None)
    assert main(["weather","RI","2020","-q","-f",str(tmp_path)]) == 1
    assert "Traceback" not in caplog.text
    caplog.clear()
    caplog.set_level("DEBUG")
    assert main(["weather","RI","2020","-d","-f",str(tmp_path)]) == 1
    assert "Traceback" in caplog.text and "download failed" in caplog.text

def test_selection_lists_and_ranges(capsys):
    """-s, -y and -k take lists and (states, years) ranges; repeats count once"""
    from archive.cli import parser, _unique # pylint: disable=import-outside-toplevel
    args = parser().parse_args(["status","-s","ri,CT","-s","ME-NH","-s","RI","-y","2018-2020,2024",
        "-y","2019","-k","weather,loads"])
    assert _unique(args.states) == ["RI","CT","ME","MI","MN","MO","MS","MT","NC","ND","NE","NH"]
    assert _unique(args.years) == [2018,2019,2020,2024]
    assert args.kinds == ["weather","loads"]
    assert parser().parse_args(["upload","-s","AL-AR"]).states == ["AL","AR"], "AK is not in scope"
    for option,value,text in [
            ("-s","NV-CA","reversed (write it CA-NV)"),
            ("-s","RI,ZZ","state 'ZZ' in 'RI,ZZ' is not in scope"),
            ("-s","AK-AR","state 'AK'"),
            ("-y","2022-2020","reversed (write it 2020-2022)"),
            ("-y","20x","year '20x' in '20x' is not a year"),
            ("-y",",","no year"),
            ("-k","weather,solar","kind 'solar' in 'weather,solar' is not one of weather, loads"),
            ]:
        with pytest.raises(SystemExit):
            parser().parse_args(["status",option,value])
        assert text in capsys.readouterr().err

def test_selection_unique(github,monkeypatch): # pylint: disable=redefined-outer-name,unused-argument
    """main passes each selected state, year and kind once"""
    from archive import remote # pylint: disable=import-outside-toplevel
    seen = {}
    def status(*args,**_):
        seen["args"] = args
        return __import__("pandas").DataFrame({"missing":[0]})
    monkeypatch.setattr(remote,"status",status)
    main(["status","-s","RI,RI","-y","2020,2019-2020","-k","weather,weather"])
    assert seen["args"][1:4] == (["RI"],[2020,2019],["weather"])
