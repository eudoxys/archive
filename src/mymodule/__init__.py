# pylint: disable=line-too-long
# (the markdown tables in the docstring are kept one row per line)
"""Arras Energy `mymodule` module

TEMPLATE: replace this paragraph with what the module does, in the words
of gridlabd's module documentation.

The `mymodule` package implements the gridlabd `mymodule` module in
Python for the `arras` engine. Its objects get their behavior from class
event handlers in `arras.runner.Runner` simulations.

Syntax
------

    module mymodule {
        message_flags "[QUIET|WARNING|DEBUG|VERBOSE]";
    }

Classes
-------

| Class | Python class | Holds |
| ----- | ------------ | ----- |
| `myclass` | `mymodule.myclass.Myclass` | an example value that grows at each interval |

Globals
-------

- `mymodule::message_flags`: a `set {QUIET, WARNING, DEBUG, VERBOSE}` of
  module message control flags.

Description
-----------

Users load the module from GLM (`module mymodule;`) or with
`arras.model.Model.load_module("mymodule")`. The package is an
`arras.modules` entry point (see `arras.model.MODULE_ENTRY_POINTS`), so
when a model loads the module, `load()` is expected to:

1. load the module in `arras.module.Module.registry`;
2. register the classes of `CLASSES` for module `mymodule` in
   `arras.oclass.Class.registry` (unless they are registered already),
   with the properties, types, keywords, defaults, flags, descriptions,
   pass configuration, and technology readiness level that gridlabd
   publishes; and
3. create the `mymodule::` globals in the model.

Each class has the event handlers `on_EVENT "python:mymodule.EVENT"` for
the events it handles; `init()` ... `finalize()` call the behavior that
each class's module documents.

Examples
--------

    >>> from arras import Model, Class
    >>> import mymodule
    >>> Class.reset()
    >>> m = Model()
    >>> m.read_glm("module mymodule;\\n")
    >>> [oclass.name for oclass in mymodule.classes()]
    ['myclass']
    >>> Class.reset()

Caveats
-------

- The objects get their behavior from class event handlers, so they work
  only in `arras.runner.Runner` simulations; calling the handlers outside
  a run raises `MymoduleError`.
- See each class's module for its caveats and differences from gridlabd.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

None at the module level. See each class's module for the differences
that remain.

References
----------

- `arras-energy/gridlabd`: `module/mymodule/` (`init.cpp` and the class
  files), `source/gridlabd.h` (`INIT_MMF()`, `gld_object`)
- [Mymodule module](https://docs.gridlabd.us/index.html?owner=arras-energy&project=gridlabd&doc=/Module/Mymodule.md)
  (`docs/Module/Mymodule.md`)
"""

from typing import Any

from arras.module import Module
from arras.oclass import Class

from ._common import MymoduleError, MODULE, runner
from .myclass import Myclass

CLASSES = (Myclass,)
"""Behavior of each class of the module, in gridlabd's registration order"""

MESSAGE_FLAGS = {"QUIET": 0x00010000, "WARNING": 0x00020000, "DEBUG": 0x00040000, "VERBOSE": 0x00080000}
"""Keywords of the `mymodule::message_flags` global (gridlabd `INIT_MMF()`)"""

__all__ = ["MymoduleError", "Myclass", "load", "classes", "init", "precommit", "presync",
    "sync", "postsync", "commit", "finalize"]

def load(model:Any) -> None:
    """Load the module into a model (the `arras.modules` entry point that
    `arras.model.Model.load_module()` calls)

    Arguments
    ---------
    - `model`: `arras.model.Model` that loads the module

    Exceptions
    ----------
    - `arras.oclass.ClassError`: a class of the module cannot be registered
    """
    module = Module.load(MODULE)
    for cls in CLASSES:
        if Class.find(cls.NAME, module=MODULE) is None:
            cls.register(module)
    globs = model.globals
    name = f"{MODULE}::message_flags"
    if not globs.isdefined(name):
        globs.create(name, None, ptype="set", keywords=MESSAGE_FLAGS,
            description="module message control flags")

def classes() -> list[Class]:
    """Classes registered for the module, in registration order"""
    return [oclass for oclass in Class.registry if oclass.module == MODULE]

_BY_NAME = {cls.NAME: cls for cls in CLASSES}

def _behavior(model:Any, name:str) -> Any:
    """Behavior of an object: that of its class, or of the nearest class it
    inherits from that the module defines"""
    oclass = model.objects[name].oclass
    while oclass is not None:
        if oclass.module == MODULE and oclass.name in _BY_NAME:
            return _BY_NAME[oclass.name]
        oclass = getattr(oclass, "parent", None)
    raise MymoduleError(f"object '{name}' is not a {MODULE} object")

def _call(event:str, name:str, t:int) -> Any:
    model = runner().model
    return getattr(_behavior(model, name), event)(model, name, t)

def init(name:str, t:int) -> bool:
    """`on_init` event handler

    Exceptions
    ----------
    - `MymoduleError`: no simulation is running, or the object is not a
      mymodule object
    """
    return _call("init", name, t)

def precommit(name:str, t:int) -> int:
    """`on_precommit` event handler (exceptions: see `init()`)"""
    return _call("precommit", name, t)

def presync(name:str, t:int) -> int:
    """`on_presync` event handler (exceptions: see `init()`)"""
    return _call("presync", name, t)

def sync(name:str, t:int) -> int:
    """`on_sync` event handler (exceptions: see `init()`)"""
    return _call("sync", name, t)

def postsync(name:str, t:int) -> int:
    """`on_postsync` event handler (exceptions: see `init()`)"""
    return _call("postsync", name, t)

def commit(name:str, t:int) -> int:
    """`on_commit` event handler (exceptions: see `init()`)"""
    return _call("commit", name, t)

def finalize(name:str, t:int) -> None:
    """`on_finalize` event handler (exceptions: see `init()`)"""
    _call("finalize", name, t)
