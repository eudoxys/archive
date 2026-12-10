"""The `mymodule` package: docstrings, registration, classes, globals, and
event handlers"""

import os
import doctest
import importlib

import pytest

import mymodule
from mymodule import _common
from arras.oclass import Class
from arras.module import Module
from arras.model import Model
from arras import exitcodes

MODULES = ["mymodule", "mymodule.myclass"]
"""Modules whose docstring examples are tested (add each class module)"""

CLASSES = ["myclass"]
"""Classes in gridlabd's registration order"""

@pytest.mark.parametrize("name", MODULES)
def test_doctests(name):
    """The docstring examples give the output shown"""
    result = doctest.testmod(importlib.import_module(name), optionflags=doctest.ELLIPSIS)
    assert result.failed == 0

def test_readme():
    """README examples (doctest); the `reset` fixture runs each test in an
    empty folder with empty registries"""
    readme = os.path.join(os.path.dirname(__file__), "..", "..", "..", "README.md")
    with open(readme, encoding="utf-8") as fh:
        # code fences end the expected output
        text = "".join("\n" if line.startswith("```") else line for line in fh)
    test = doctest.DocTestParser().get_doctest(text, {}, "README.md", readme, 0)
    runner = doctest.DocTestRunner()
    runner.run(test)
    result = runner.summarize(verbose=False)
    assert result.failed == 0 and result.attempted > 0

def test_load():
    """GLM `module mymodule;` registers the module, its classes in
    gridlabd's order, and its globals, once per process"""
    m = Model()
    m.read_glm("module mymodule;\n")
    assert [x.name for x in mymodule.classes()] == CLASSES
    assert Module.find("mymodule") is not None
    assert m.globals.isdefined("mymodule::message_flags")
    second = Model()
    second.read_glm("module mymodule;\n")
    assert [x.name for x in mymodule.classes()] == CLASSES

def test_classes():
    """Class properties, defaults, keywords, pass configurations, and
    readiness levels follow gridlabd's source (the full comparison is
    `test_validate_classes.py`; check here the defaults that `create()`
    sets, which the validation cannot see)"""
    Model().read_glm("module mymodule;\n")
    myclass = Class.find("myclass", module="mymodule")
    assert [p.name for p in myclass.properties()] == ["value", "step", "interval", "status"]
    assert myclass.find_property("interval").unit == "s"
    assert myclass.find_property("interval").default == "3600 s"
    assert list(myclass.find_property("status").keywords) == ["ON", "OFF"]
    assert myclass.trl == _common.TRL_PROTOTYPE

def test_outside_run():
    """Handlers work only during a run"""
    with pytest.raises(mymodule.MymoduleError):
        mymodule.sync("x", 0)

def test_not_module_object(helpers):
    """A mymodule handler on another module's object fails the run"""
    runner = helpers.run('class test { double x; }\nobject test { name "t"; on_sync "python:mymodule.sync"; }')
    assert runner.returncode == exitcodes.RUNERR
    assert "is not a mymodule object" in runner.stderr[-1]

def test_myclass_steps(helpers):
    """`value` grows by `step` at each `interval`"""
    runner = helpers.run('object myclass { name "c"; step 2; interval 1800; }', stop="2020-01-01 02:00:00")
    assert runner.returncode == exitcodes.SUCCESS, runner.stderr
    assert runner.model.get_property("c", "value") == "8 W"
    assert runner.model.get_property("c", "status") == "ON"

def test_myclass_bad_interval(helpers):
    """A non-positive interval fails initialization with an error"""
    runner = helpers.run('object myclass { name "c"; interval 0; }')
    assert runner.returncode == exitcodes.INIERR
    assert runner.stderr[0] == "ERROR [INIT]: myclass:c: interval must be positive (0 s)"
