Validation
----------

## Classes

Are the classes that the package registers the classes that gridlabd's
`module/mymodule` publishes? The behavior is validated by the gridlabd
autotests ported to `../_test/data/`; this compares the class definitions
themselves.

Without a gridlabd build, the reference is gridlabd's C++ source rather
than `gridlabd --modhelp=json mymodule` (decision 1.6).
`extract_classes.py` reads the source and writes the classes it publishes
to `data/gridlabd_classes.json`; `validate_classes.py` compares that file
with the classes the package registers. Set `ORDER` in
`extract_classes.py` to the source files that register classes, then run
them from the repository root, with the package installed:

	python3 src/mymodule/_validate/extract_classes.py GRIDLABD_DIR COMMIT > src/mymodule/_validate/data/gridlabd_classes.json
	python3 src/mymodule/_validate/validate_classes.py [GRIDLABD_CLASSES_JSON]

`validate_classes.py` prints one line per difference and the number of
differences, which is also its exit code. `../_test/test_validate_classes.py`
runs it and checks that it finds only the differences recorded below.

### Inputs

| Input | File | Basis |
| ----- | ---- | ----- |
| gridlabd classes | `data/gridlabd_classes.json` | TEMPLATE: written by hand for the example class `myclass`; replace with the output of `extract_classes.py` on [arras-energy/gridlabd](https://github.com/arras-energy/gridlabd) at the reference commit of `DESIGN.md`, and record the date, commit, files, and counts here. |
| arras classes | the installed `mymodule` package | `load()` into an empty `arras.model.Model` |

### Procedure

1. Extract (once per gridlabd version): for each class registered by the
   files of `ORDER`, in registration order, take the pass configuration
   and `trl` of `gl_register_class()` or `gld_class::create()`, then the
   properties of each `gl_publish_variable()` call and `PUBLISH_STRUCT()`
   macro in source order: name, unit, type, flags, keywords, `PT_DEFAULT`,
   and `PT_DESCRIPTION`. Comments and `#if 0` blocks are skipped. An
   unknown publish option stops the extraction.
2. Reset `arras.oclass.Class.registry` and load the module into an empty
   model (`Model.load_module("mymodule")`).
3. Compare the class order, and for each class its pass configuration,
   `trl`, and properties in order: type, unit, flags (except `CHARSET`),
   keywords (names, values, and order), the default where the source
   publishes one (numbers compared as numbers), and the description.

### Results

TEMPLATE: 2026-11-28, the example class against its hand-written
definition: **0 differences**. Replace with the results for the module.

### Known gaps

- The extractor reads the publish calls, not a running gridlabd, so it
  cannot see properties published at run time or defaults that `create()`
  sets; `../_test/test_mymodule_module.py` checks those by hand.
- The globals are created with `gl_global_create()` and are not
  extracted; `../_test/test_mymodule_module.py` tests them.
- Re-extract when the gridlabd reference version changes, and update this
  README and the expected differences in the test.

## References

1. `arras-energy/gridlabd`: `module/mymodule/`, `source/class.cpp`
   (`class_register()`), `source/gridlabd.h` (`PUBLISH_STRUCT()`).
