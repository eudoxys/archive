# arras-energy/arras-mymodule — package design (draft 1)

Status: package decisions (group 1) from `arras-energy/arras-module-template`,
2026-11-28; module decisions (group N) to be written.

TEMPLATE: group 1 records the decisions that every module distribution
shares; keep them and edit only what differs for this module. Add the
module's own decisions as a new group. If the module moved from `arras`,
the group keeps the number it had in `arras/DESIGN.md` (as group 8 in
`arras-assert` and group 10 in `arras-tape`), so citations name the same
decision in both repositories.

## Purpose

`arras-mymodule` is the gridlabd `mymodule` module for the `arras` engine of
Arras Energy (HiPAS GridLAB-D), as a distribution of its own. It provides
the top-level package `mymodule`, which registers the module's classes and
`mymodule::` globals when a model loads the module (`module mymodule;`),
and gives their objects the behavior of gridlabd's `module/mymodule` in
`arras.runner.Runner` simulations.

Excluded: the `arras` engine itself (models, classes, the runner, the
find-expression subset `arras._find`, and the core behavior of
`arras._core`), which is in
[arras-energy/arras](https://github.com/arras-energy/arras).

Reference version: gridlabd `master` at 076e78a (2026-08-16). Every
"Differences from gridlabd" section in the module docstrings is stated
against that commit.

## Decisions settled

Decisions are numbered `MAJOR.MINOR`, as in `arras`. Numbers are
permanent: a new decision takes the next minor number in its group, and a
reversed decision is edited in place with the date noted rather than
deleted.

### 1. Package

| # | Decision |
|---|---|
| 1.1 | The distribution `arras-mymodule`, in the repository `arras-energy/arras-mymodule`, holds the top-level package `mymodule` in `src/mymodule/` and registers it as the `arras.modules` entry point `mymodule = "mymodule:load"` (`arras` decisions 1.13, 1.14). It depends on `arras` only (`arras @ git+https://github.com/arras-energy/arras`, in `requirements.txt`) and otherwise on the standard library. |
| 1.2 | `arras` installs the distribution when a model loads `mymodule` and no installed package provides it (`arras.model.install_module()`, `arras` decision 6.17); users may install it ahead of time with `pip`. Nothing in this package installs other packages. |
| 1.3 | Tests are fast and self-contained: no network, no credentials, no gridlabd install. The repository `conftest.py` turns `arras` module installs off. Coverage is reported but has no threshold. The README examples and the module docstring examples run as doctests. The ported autotests load `module assert;`, so `arras-assert` is a test dependency, installed by CI with `--no-deps` and not listed in `requirements.txt`. |
| 1.4 | Python 3.12 only (`requires-python = "== 3.12.*"`), as `arras`. CI pins `ubuntu-24.04` and Python 3.12, installs the package non-editable (with `arras` from its `main`), checks `MANIFEST.md`, runs pylint (informational) and the tests with coverage, and runs weekly as well, because `arras` changes without a push here. |
| 1.5 | Documentation is pdoc from the docstrings, published with the coverage report at https://arras-energy.github.io/arras-mymodule after Validation passes on `main`. The docstring style is `arras`'s (decision 1.7 there): Syntax, a spec-style Description, Examples with real output, Caveats, Differences from gridlabd, References. |
| 1.6 | Validation compares the classes the package registers with the classes gridlabd's C++ source publishes, extracted by a script (`src/mymodule/_validate/extract_classes.py`) into `src/mymodule/_validate/data/gridlabd_classes.json`, since there is no gridlabd build to run `--modhelp`; the differences found are recorded in `src/mymodule/_validate/README.md` and checked by a test, so a change in the class definitions shows up as a test failure. Behavior is validated by the ported gridlabd autotests (`src/mymodule/_test/data/`). |
| 1.7 | One module per class, with one public class whose `NAME` is the gridlabd class name, derived from `_base.MymoduleClass`, which registers the class from its `NAME`, `PASSCONFIG`, `TRL`, `PROPERTIES`, and `EVENTS`. Object behavior comes from class event handlers `python:mymodule.EVENT` (`arras` decision 2.6), which dispatch to the classmethod `EVENT(model, name, t)` of the object's class. Shared code is in private modules: `_base.py` (registration), `_common.py` (messages, per-object state, and the names imported from `arras._core`). |
| 1.8 | Errors raise `MymoduleError` (an `arras.exceptions.ArrasException`); object errors are written as `gl_error()` writes them and end the run with `RUNERR` (`Runner.setexitcode()`, `arras` decision 2.14), as gridlabd's `output_error()` does. |
| 1.9 | The data dictionary of the module's classes is generated, not written: `.github/datamodel.py` loads the module named by the `arras.modules` entry point into an empty `arras.model.Model` and writes `DATAMODEL.json` (the module globals and, for each class in registration order, its parent, Python class, summary from its module docstring, pass configuration, TRL, event handlers, and published properties with type, unit, keywords, access, flags, default, description, and, for `object` properties, the classes referred to) and `DATAMODEL.md` (Mermaid class diagrams: an overview of inheritance and references, then the classes with their properties, split by `GROUPS` when a diagram would exceed Mermaid's default 50,000-character limit). gridlabd does not publish the class an `object` property refers to, so `REFERENCES` in the script lists it for every `object` property (`module:class` for another module's class, an empty list for any object); the script fails when an `object` property has no entry, an entry names no `object` property, or a diagram is too large. CI runs it with `--check`, which fails when either file differs from what the script writes, so a class change is merged with its data dictionary. Only `REFERENCES` and `GROUPS` are specific to a module; the rest of the script is the same in every module repository (arras-energy/arras-module-template#1, from arras-energy/arras-powerflow#18). |

## Conventions inherited

From `arras` ([DESIGN.md](https://github.com/arras-energy/arras/blob/main/DESIGN.md),
"Conventions inherited"), and through it the Eudoxys package guidelines
([eudoxys/claude](https://github.com/eudoxys/claude), `skills/eudoxys-package`):

- `src/` layout with the tests in `src/mymodule/_test/` and their data in
  `src/mymodule/_test/data/`, each with a README (`arras` decision 1.11);
  test file names start with `test_mymodule_` so that they do not repeat
  those of other packages;
- one module per class with one public class; private helpers start
  with `_`;
- behavior from class event handlers `python:mymodule.EVENT` (`arras`
  decisions 1.13, 2.6); messages through `Runner.current()`;
- exceptions derived from `arras.exceptions.ArrasException`
  (`MymoduleError`), arguments checked early;
- "Differences from gridlabd" numbered in each module docstring with the
  reference commit (`arras` decision 1.4);
- pinned runner and Python in CI; pylint informational; coverage
  informational;
- one concern per PR, each PR referencing an approved issue
  (`CONTRIBUTING.md`); every issue assigned (`assign-issues.yaml`).

Departures from the Eudoxys guidelines, as in `arras`: the `src/` layout,
the documentation at `arras-energy.github.io` rather than `eudoxys.com`,
and no `"eudoxys"` keyword (not a Eudoxys package; not installed with
`epm`).

## Module layout

```
src/mymodule/      gridlabd mymodule module, entry point mymodule:load
  __init__.py      package docs; load(model), classes(), init/precommit/presync/sync/postsync/commit/finalize(name,t)
  myclass.py       Myclass: class myclass (TEMPLATE example; replace)
  _base.py         MymoduleClass: registration shared by the classes
  _common.py       messages, per-object state; names from arras._core
  _test/           pytest tests
    data/          gridlabd mymodule autotests ported to arras
  _validate/       class definitions compared with gridlabd's source (1.6)
    data/          classes extracted from gridlabd's source
```

Dependencies on `arras`:

```mermaid
graph LR
  mymodule --> arras.model
  mymodule --> arras.module
  mymodule --> arras.oclass
  mymodule --> arras.runner
  mymodule --> arras._core
```

## Contracts

| function | called by | does |
|---|---|---|
| `load(model)` | `arras.model.Model.load_module("mymodule")` (entry point) | loads the module in `Module.registry`; registers the classes (once per process); creates the `mymodule::` globals in the model |
| `init`, `precommit`, `presync`, `sync`, `postsync`, `commit`, `finalize` `(name, t)` | the class event handlers | the event of the object's class; raises `MymoduleError` outside a run or for an object of another module |
| `classes()` | users | the registered classes of module `mymodule`, in registration order |

## Dependencies

| need | status |
|---|---|
| `arras` | ✔ `arras-energy/arras` `main`, with `arras._core` (`arras` decision 1.16), `Runner.setexitcode()` (2.14), and `Model.module_installer` (6.17) |
| `arras-assert` | test only: the ported autotests load `module assert;` (1.3) |
| third-party packages | none |
| `gridlabd` install | not needed; the validation reads gridlabd's source through the committed extract (1.6) |

## Known issues to handle

- The package imports the private `arras._core`; a change to it in `arras`
  can break this package. This repository's CI tests `arras` `main` after
  the merge, and weekly.

## Open questions

None at this time.
