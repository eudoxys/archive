"""@private Helpers shared by the mymodule classes

Runner access and messages (gridlabd `gl_error()`, `gl_warning()`, ...),
technology readiness levels, and the state that each object keeps between
its event handlers. The gridlabd core behavior that module packages share
(C `printf` formats, local time, unit conversion, timestamps, and `Prop`,
a property read and written as `gl_get_value()` and `gl_set_value()` do
it) is in `arras._core` (`arras` decision 1.16); import what the classes
need from it here, so the class modules import every helper from this
module.
"""

import weakref
from typing import Any

from arras import exitcodes
from arras.exceptions import ArrasException

# pylint: disable=unused-import
from arras._core import TS_ZERO, TS_NEVER, TS_INVALID, to_double
# pylint: enable=unused-import

MODULE = "mymodule"
"""Module name"""

TRL_UNKNOWN, TRL_PRINCIPLE, TRL_CONCEPT, TRL_PROOF, TRL_STANDALONE, TRL_INTEGRATED, \
    TRL_DEMONSTRATED, TRL_PROTOTYPE, TRL_QUALIFIED, TRL_PROVEN = range(10)
"""Technology readiness levels (gridlabd `TECHNOLOGYREADINESSLEVEL`)"""

class MymoduleError(ArrasException):
    """Mymodule module error"""

#
# Runner access and messages
#
def runner() -> Any:
    """Runner of the calling thread

    Exceptions
    ----------
    - `MymoduleError`: no simulation is running in the calling thread
    """
    from arras.runner import Runner # pylint: disable=import-outside-toplevel
    current = Runner.current()
    if current is None:
        raise MymoduleError(f"{MODULE} handlers run only during an arras.runner.Runner simulation")
    return current

def gl_error(message:str) -> None:
    """`gl_error()`: an error line; the run goes on but ends with exit code
    `RUNERR`, as gridlabd's `output_error()` sets it"""
    current = runner()
    current.error(message)
    current.setexitcode(exitcodes.RUNERR)

def gl_warning(message:str) -> None:
    """`gl_warning()`: a warning line"""
    runner().warning(message)

def gl_verbose(message:str) -> None:
    """`gl_verbose()`: a verbose line"""
    runner().verbose(message)

#
# Object state kept between handler calls
#
_STATE: "weakref.WeakKeyDictionary[Any,dict[str,Any]]" = weakref.WeakKeyDictionary()

def get_state(model:Any, name:str) -> Any:
    """State saved by `set_state()` for an object of a model, or `None`"""
    return _STATE.get(model, {}).get(name)

def set_state(model:Any, name:str, state:Any) -> None:
    """Save the state of an object of a model (dropped with the model)"""
    _STATE.setdefault(model, {})[name] = state
