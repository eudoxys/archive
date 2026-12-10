"""The gridlabd `mymodule` module autotests, ported to `arras`

Each GLM file in `data/` is a gridlabd autotest from
`module/mymodule/autotest/` with the changes listed in `data/README.md`.
Files whose name ends in `_err` must fail with the exit code and first
error of `ERRORS`; the others must succeed without errors. Each runs in its
own empty folder, with the data copied there.
"""

import os
import glob

import pytest

from arras import exitcodes
from arras.runner import Runner

DATA = os.path.join(os.path.dirname(__file__), "data")
TESTS = sorted(os.path.basename(x) for x in glob.glob(os.path.join(DATA, "test_*.glm")))

NOT_PORTED: list[str] = []
"""gridlabd autotests not ported, with the reason in `data/README.md`"""

ERRORS = {
    "test_myclass_err.glm": (exitcodes.INIERR, "ERROR [INIT]: myclass:c1: interval must be positive (-60 s)"),
}
"""Exit code and first error line of each `_err` autotest"""

def autotest(helpers, file:str) -> Runner:
    """Run an autotest in the working folder, with the data copied there"""
    helpers.copy_data(os.getcwd())
    return Runner(file)

def test_files():
    """Every gridlabd autotest of the module is ported or listed in
    `NOT_PORTED`, and every `_err` autotest has its expected error"""
    assert len(TESTS) + len(NOT_PORTED) == 2 # the number of gridlabd autotests
    assert set(ERRORS) == {x for x in TESTS if x.endswith("_err.glm")}

@pytest.mark.parametrize("file", TESTS)
def test_autotest(helpers, file):
    """Each autotest succeeds, or fails with the expected first error"""
    runner = autotest(helpers, file)
    if file.endswith("_err.glm"):
        code, error = ERRORS[file]
        assert runner.returncode == code, runner.stderr
        assert runner.stderr[0] == error
    else:
        assert runner.returncode == exitcodes.SUCCESS, runner.stderr
        assert runner.stderr == []
