"""The class validation (`_validate/`): the classes extracted from
gridlabd's C++ source in `_validate/data/` match the registered classes,
with only the differences recorded in `_validate/README.md`, and the
extractor reads the publish calls it relies on"""
# pylint: disable=missing-function-docstring

import os
import copy
import json
import importlib.util

import pytest

VALIDATE = os.path.join(os.path.dirname(__file__), "..", "_validate")
"""The validation folder (not a package, not installed)"""

def _load(name:str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(VALIDATE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

validate = _load("validate_classes")
extract = _load("extract_classes")

EXPECTED: list[str] = []
"""Differences recorded in `_validate/README.md` (none)"""

COMMIT = "0000000000000000000000000000000000000000"
"""gridlabd commit of `_validate/data/gridlabd_classes.json` (TEMPLATE: the
example data has none; set the commit given to `extract_classes.py`)"""

def test_classes_match_gridlabd(capsys):
    assert validate.main() == len(EXPECTED)
    lines = capsys.readouterr().out.splitlines()
    assert lines[:-1] == EXPECTED
    assert lines[-1] == f"{len(EXPECTED)} differences from gridlabd {COMMIT[:7]}"

@pytest.fixture(name="data")
def fixture_data():
    with open(validate.DATA, encoding="utf-8") as fh:
        return json.load(fh)

def test_source_recorded(data):
    assert data["source"]["commit"] == COMMIT
    assert list(data["classes"]) == ["myclass"]

def test_differences_found(data):
    changed = copy.deepcopy(data)
    classes = changed["classes"]
    myclass = classes["myclass"]
    myclass["properties"][0]["type"] = "int32"
    myclass["properties"][1]["description"] = "x"
    myclass["trl"] = 1
    myclass["passconfig"] = ["BOTTOMUP"]
    status = next(p for p in myclass["properties"] if p["name"] == "status")
    status["keywords"] = dict(reversed(list(status["keywords"].items())))
    interval = next(p for p in myclass["properties"] if p["name"] == "interval")
    interval["default"] = "60 s"
    classes["other"] = copy.deepcopy(myclass)
    diffs = validate.compare(changed)
    assert diffs[0] == "classes: gridlabd ['myclass', 'other'], arras ['myclass']"
    assert "myclass.value: type gridlabd 'int32', arras 'double'" in diffs
    assert "myclass.step: description gridlabd 'x', arras 'the amount added to value at each interval'" in diffs
    assert "myclass: trl gridlabd 1, arras 7" in diffs
    assert "myclass: passconfig gridlabd ['BOTTOMUP'], arras ['BOTTOMUP', 'PRETOPDOWN']" in diffs
    assert "myclass.interval: default gridlabd '60 s', arras '3600 s'" in diffs
    assert any(x.startswith("myclass.status: keyword order gridlabd ") for x in diffs)

def test_same():
    assert validate._same("-1 s", "-1") # pylint: disable=protected-access
    assert validate._same("0", "0.0") # pylint: disable=protected-access
    assert validate._same(None, "") # pylint: disable=protected-access
    assert not validate._same("INIT", "OK") # pylint: disable=protected-access

SOURCE = r"""
// module/MODULE/MODULE.cpp (synthetic)
#define TOP 0x04
typedef enum {LOW, MID=2, HIGH} LEVEL;
EXPORT CLASS *init(CALLBACKS *fntable, void *module, int argc, char *argv[])
{
    widget_class = gl_register_class((MODULE*)module,"widget",sizeof(struct widget),PC_PRETOPDOWN|PC_OBSERVER);
    widget_class->trl = TRL_PROVEN;
    if ( gl_publish_variable(widget_class,
        PT_char256,"property",((char*)&my.property-(char*)&my),
            PT_REQUIRED,
            PT_DESCRIPTION, "property to " "play, with \"quotes\"",
        PT_double,"interval[s]",PADDR(interval), PT_DEFAULT, "-1 s",
        PT_enumeration,"level",PADDR(level),
            PT_KEYWORD,"LOW",(enumeration)LOW,
            PT_KEYWORD,"HIGH",(enumeration)HIGH,
        PT_set,"bits",PADDR(bits),
            PT_KEYWORD,"TOP",(set)TOP,
            PT_KEYWORD,"ONE",(set)1,
        NULL) < 1 ) GL_THROW("unable to publish");
    /* PUBLISH_STRUCT(widget,double,ignored); */
    PUBLISH_STRUCT(widget,int32,count);
#if 0
    PUBLISH_STRUCT(widget,int32,disabled);
#endif
}
"""

@pytest.fixture(name="source")
def fixture_source(tmp_path, monkeypatch):
    """A gridlabd checkout with one synthetic module file"""
    folder = tmp_path / "module" / extract.MODULE
    folder.mkdir(parents=True)
    monkeypatch.setattr(extract, "ORDER", ("widget.cpp",))
    return folder / "widget.cpp"

def test_extract(tmp_path, source):
    source.write_text(SOURCE, encoding="utf-8")
    data = extract.extract(str(tmp_path), "abc")
    assert data["source"]["commit"] == "abc"
    widget = data["classes"]["widget"]
    assert widget["passconfig"] == ["PRETOPDOWN", "OBSERVER"]
    assert widget["trl"] == 9
    props = {p["name"]: p for p in widget["properties"]}
    assert list(props) == ["property", "interval", "level", "bits", "count"]
    assert props["property"]["flags"] == ["REQUIRED"]
    assert props["property"]["description"] == 'property to play, with "quotes"'
    assert (props["interval"]["unit"], props["interval"]["default"]) == ("s", "-1 s")
    assert props["level"]["keywords"] == {"LOW": 0, "HIGH": 3}
    assert props["bits"]["keywords"] == {"TOP": 4, "ONE": 1}
    assert props["count"]["type"] == "int32"

def test_extract_unknown_option(tmp_path, source):
    source.write_text(SOURCE.replace("PT_REQUIRED", "PT_NOSUCH"), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown publish option 'PT_NOSUCH' after property"):
        extract.extract(str(tmp_path))
