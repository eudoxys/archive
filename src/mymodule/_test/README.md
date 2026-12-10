Testing
-------

From the repository root:

	python3.12 -m venv .venv
	. .venv/bin/activate
	pip install -e . pytest
	pip install --no-deps "arras-assert @ git+https://github.com/arras-energy/arras-assert"
	pytest src/mymodule/_test

The ported autotests load `module assert;`, so `arras-assert` must be
installed (`--no-deps` keeps the installed `arras`); the repository's
`conftest.py` turns `arras` module installs off, so the tests install
nothing. The package must be installed (editable or not), because `Model`
finds the module through the `arras.modules` entry point in
`pyproject.toml`. The tests use no network and no credentials, and finish
in about a second.

`conftest.py` runs each test in an empty temporary folder with empty
`arras.oclass.Class.registry` and `arras.module.Module.registry`, ignores
the `data` folder when collecting tests, and provides helpers (the
`helpers` fixture): `model()` and `run()` (GLM text after a clock and
`module mymodule;`), `copy_data()` (the test data into the working
folder), and `lines()`.

test_mymodule_module.py
-----------------------

The package docstring examples and those of each class module (`MODULES`)
and the README examples run as doctests; `module mymodule;` registers the
module, its classes in gridlabd's order (`CLASSES`), and its globals, once
per process; the class definitions (including the defaults that the C++
`create()` functions set, which the validation cannot see); the handlers
fail outside a run and on objects of other modules. TEMPLATE: the
`myclass` tests check the example class; replace them.

test_mymodule_autotest.py
-------------------------

Runs each ported gridlabd autotest (`data/test_*.glm`) in its own folder:
the `_err` files must fail with the exit code and first error of `ERRORS`,
the others must succeed with no error or warning lines. Checks that every
gridlabd autotest is ported or listed in `NOT_PORTED`.

test_validate_classes.py
------------------------

Runs `../_validate/validate_classes.py` and checks that it finds only the
differences recorded in `../_validate/README.md` (`EXPECTED`), that it
reports a changed class definition, and that `extract_classes.py` reads a
synthetic publish block correctly.
