# Arras module template

This repository is the template for the repositories of gridlabd modules
implemented in Python for the [`arras`](https://github.com/arras-energy/arras)
engine (`arras` decisions 1.13 and 1.14). It holds a working placeholder
module, `mymodule`, with one example class, `myclass`, so that the
template's own tests, validation, and documentation run as they will in a
module repository. Its layout, packaging, CI, and documents are those that
`arras-assert`, `arras-climate`, `arras-commercial`, `arras-pypower`,
`arras-residential`, and `arras-tape` share.

`.github/new_module.py` removes this file from the new repository; keep
this page open (in `arras-energy/arras-module-template`) for the steps
that follow.

## Create a module repository

1. Create the repository `arras-energy/arras-NAME` from this template
   (GitHub: **Use this template**, or
   `gh repo create arras-energy/arras-NAME --public --template arras-energy/arras-module-template`).
   `NAME` is the gridlabd module name; `arras` installs `arras-NAME` when
   a model loads `module NAME;` (`arras` decision 6.17), so the repository
   name must be exactly that.
2. Clone it, then rename the placeholder and remove the template files:

       python3 .github/new_module.py NAME
       git add -A && git commit -m "Create arras-NAME from arras-module-template"

3. Set up the development environment and check that the renamed module
   passes its tests:

       python3.12 -m venv .venv && . .venv/bin/activate
       pip install -e . pytest pytest-cov
       pip install --no-deps "arras-assert @ git+https://github.com/arras-energy/arras-assert"
       pytest

4. On GitHub: enable Pages (Settings > Pages > Source: GitHub Actions),
   create the `approved` and `priority: *` labels, and set the
   `ISSUE_OWNER` Actions variable if the owner is not the organization's.

## Replace the example with the module

Work on a branch, through pull requests that reference approved issues
(`CONTRIBUTING.md`).

1. **Design.** Fill in `DESIGN.md`: the purpose, the module's decisions as
   a new group (keep the `arras` group number if the module moves from
   `arras`), the module layout, and the open questions. Agree on it
   before writing code.
2. **Classes.** For each class gridlabd's `module/NAME/` registers, add
   `src/NAME/<class>.py` with one class derived from `_base.<Name>Class`
   (`Name` is `NAME` capitalized)
   (`NAME`, `PASSCONFIG`, `TRL`, `PROPERTIES` in publication order,
   `EVENTS`, and a classmethod per event), following `myclass.py`. Add
   each to `CLASSES` in `src/NAME/__init__.py` in registration order.
   Then delete `myclass.py`.
3. **Globals.** Create the `NAME::` globals in `load()`
   (`src/NAME/__init__.py`), as gridlabd's `init()` does.
4. **Validation.** Set `ORDER` in `src/NAME/_validate/extract_classes.py`
   to the source files that register classes, run it on a gridlabd
   checkout to replace `src/NAME/_validate/data/gridlabd_classes.json`,
   run `validate_classes.py`, and record the differences in
   `src/NAME/_validate/README.md` and `EXPECTED` and `COMMIT` in
   `src/NAME/_test/test_validate_classes.py`.
5. **Tests.** Port gridlabd's `module/NAME/autotest/` to
   `src/NAME/_test/data/` (listing the changes in its README), replace the
   two example autotests, and update `NOT_PORTED`, `ERRORS`, and the count
   in `src/NAME/_test/test_NAME_autotest.py`. Update `MODULES` and
   `CLASSES` in `src/NAME/_test/test_NAME_module.py`, replace the
   `myclass` tests, and add a `test_NAME_<topic>.py` per group of classes.
6. **Data dictionary.** In `.github/datamodel.py`, set `REFERENCES` to
   the classes each `object` property refers to (gridlabd does not
   publish them; take them from the class docstrings and initialization
   checks), and, if one diagram of all the classes exceeds Mermaid's
   50,000-character limit, set `GROUPS` to split it (see
   `arras-powerflow`). Then run `python3 .github/datamodel.py` to
   regenerate `DATAMODEL.json` and `DATAMODEL.md`; CI fails while they
   are out of date. Leave the rest of the script as it is, so that it
   stays the same in every module repository.
7. **Documents.** Update the package docstring, `README.md` (its examples
   are doctests), `CLAUDE.md`, `MANIFEST.md`, `TODO.md`, and the READMEs of
   `_test/`, `_test/data/`, and `_validate/`. Search for `TEMPLATE` to find
   what is left: `grep -rn TEMPLATE .`

## Keep the template current

When a convention changes in the module repositories (CI, packaging,
`_base.py`, `_common.py`, `.github/datamodel.py` outside its
`REFERENCES` and `GROUPS`, the documents), change it here too, so that new
modules start from it. The template's own CI runs the placeholder module's
tests and the manifest check.
