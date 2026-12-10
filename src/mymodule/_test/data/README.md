Test data
---------

TEMPLATE: the two files here are examples for the class `myclass`.
Replace them with the autotests of gridlabd's `module/mymodule/autotest/`,
and record their provenance and changes below.

## Source

| File | Source | Changes |
| ---- | ------ | ------- |
| `test_myclass.glm` | example (not from gridlabd) | |
| `test_myclass_err.glm` | example (not from gridlabd); must fail | |

Ported from [arras-energy/gridlabd](https://github.com/arras-energy/gridlabd)
`master` at 076e78a (2026-08-16), `module/mymodule/autotest/`, on
YYYY-MM-DD.

## Changes made for `arras`

Changes that the ported autotests commonly need (list those made):

- GLM stand-ins (`class NAME { ... }`) for classes of modules that are
  not dependencies of this package;
- IANA time zones in place of gridlabd's POSIX ones;
- `#on_exit` comparisons replaced by assertions in
  `../test_mymodule_autotest.py`.

## Not ported

None.
