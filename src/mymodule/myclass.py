# pylint: disable=line-too-long
# (the markdown tables in the docstring are kept one row per line)
"""Example class (class `myclass`)

TEMPLATE: this class shows the pattern every class module follows. Replace
it with the module's first gridlabd class: rename the file to
`<class>.py`, set `NAME`, `PASSCONFIG`, `TRL`, `PROPERTIES`, and `EVENTS`
from the gridlabd source, write the event handlers, and update every
section of this docstring.

A `myclass` object adds `step` to `value` every `interval` seconds of an
`arras.runner.Runner` simulation.

Syntax
------

    module mymodule;
    object myclass {
        value <decimal> W;
        step <decimal> W;
        interval <seconds>;
    }

Properties
----------

| Property | Type | Default | Description |
| -------- | ---- | ------- | ----------- |
| `value` | `double[W]` | `0 W` | the value that grows by `step` at each interval |
| `step` | `double[W]` | `1 W` | the amount added to `value` at each interval |
| `interval` | `double[s]` | `3600 s` | the time between steps |
| `status` | `enumeration` | `OFF` | `ON` once the object is initialized |

Description
-----------

A `myclass` object is expected to satisfy:

1. At initialization it checks that `interval` is positive (else it
   writes an error, the run ends with `RUNERR`, and initialization
   fails), sets `status` to `ON`, and schedules its first step at the
   start time plus `interval`.
2. In the sync pass, when the clock reaches the scheduled time, it adds
   `step` to `value` and schedules the next step `interval` seconds
   later.
3. It returns the time of its next step.

Examples
--------

    >>> from arras import Model, Class, Runner
    >>> Class.reset()
    >>> m = Model()
    >>> m.read_glm('''clock { timezone "UTC"; starttime "2020-01-01 00:00:00"; stoptime "2020-01-01 03:00:00"; }
    ... module mymodule;
    ... object myclass { name "c1"; step 2.5 W; }
    ... ''')
    >>> Runner(model=m).returncode
    0
    >>> m.get_property("c1", "value"), m.get_property("c1", "status")
    ('7.5 W', 'ON')
    >>> Class.reset()

Caveats
-------

- The object gets its behavior from class event handlers, so it works only
  in `arras.runner.Runner` simulations.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

None: gridlabd has no `myclass` class. List each difference of the class
that replaces it here, numbered (`arras` decision 1.4).

References
----------

- `arras-energy/gridlabd`: `module/mymodule/myclass.cpp`, `myclass.h`
  (replace with the source files of the class)
"""

from typing import Any

from ._base import MymoduleClass, prop, keywords
from ._common import TRL_PROTOTYPE, gl_error, get_state, set_state, to_double

class Myclass(MymoduleClass):
    """Behavior of class `myclass`"""

    NAME = "myclass"
    PASSCONFIG = "PRETOPDOWN|BOTTOMUP"
    TRL = TRL_PROTOTYPE
    PROPERTIES = (
        ("value[W]", "double", prop("the value that grows by step at each interval", "0 W")),
        ("step[W]", "double", prop("the amount added to value at each interval", "1 W")),
        ("interval[s]", "double", prop("the time between steps", "3600 s")),
        ("status", "enumeration", prop("ON once the object is initialized", "OFF",
            keywords=keywords("OFF", "ON"))),
    )
    EVENTS = ("init", "sync")

    @classmethod
    def init(cls, model:Any, name:str, t:int) -> bool:
        """`myclass::init()`: check the interval and schedule the first step"""
        interval = to_double(model.get_property(name, "interval"), "s")
        if interval <= 0:
            gl_error(f"{cls.NAME}:{name}: interval must be positive ({interval:g} s)")
            return False
        model.set_property(name, "status", "ON")
        set_state(model, name, {"next": t + int(interval)})
        return True

    @classmethod
    def sync(cls, model:Any, name:str, t:int) -> int:
        """`myclass::sync()`: add `step` to `value` when a step is due;
        returns the time of the next step"""
        state = get_state(model, name)
        if t >= state["next"]:
            value = to_double(model.get_property(name, "value"), "W")
            step = to_double(model.get_property(name, "step"), "W")
            model.set_property(name, "value", f"{value+step:g} W")
            state["next"] = t + int(to_double(model.get_property(name, "interval"), "s"))
        return state["next"]

__all__ = ["Myclass"]
