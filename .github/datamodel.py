"""Maintain the data dictionary of the module's classes

Usage: python3 .github/datamodel.py [--check]

Loads the module named by the `arras.modules` entry point of
`pyproject.toml` into an empty `arras.model.Model`, and writes:

- `DATAMODEL.json`: the data dictionary, i.e., the module's globals, and,
  for each class in registration order, its parent class, the Python class
  that implements it, its summary (the first paragraph of that class's
  module docstring), pass configuration, technology readiness level, event
  handlers, and published properties (type, unit, keywords, access, flags,
  default, description, and, for `object` properties, the classes the
  object is expected to be, from `REFERENCES`).

- `DATAMODEL.md`: Mermaid class diagrams of the same classes, with their
  published properties, published inheritance (solid arrows), and the
  `object` references between classes of the module (dotted arrows).

With `--check`, writes nothing, prints the files that are out of date, and
returns 1 if any is (CI runs it so). Both files are generated: edit the
classes (or `REFERENCES`) and re-run this script instead of editing them.
Run it after a change to a class, a property, or a global.

Every `object` property of the module needs an entry in `REFERENCES`; the
script fails, naming the property, when one is missing or when an entry
names a property that does not exist. `GROUPS` splits the class diagram
when one diagram of all the classes would exceed Mermaid's size limit
(`MAXSIZE`); the script fails when a diagram does.

Only `REFERENCES` and `GROUPS` are specific to the module; the rest is the
same in every module repository (from `arras-energy/arras-module-template`).
"""

# pylint: disable=invalid-name,line-too-long

import os
import sys
import json
import tomllib
import importlib

from typing import Callable

from arras.model import Model
from arras.oclass import Class, FLAGS, PASSCONFIG

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
"""Repository folder"""

JSONFILE = os.path.join(ROOT, "DATAMODEL.json")
"""Data dictionary file"""

MDFILE = os.path.join(ROOT, "DATAMODEL.md")
"""Mermaid diagram file"""

REFERENCES: dict[str,list[str]] = {
    # class.property: classes the object is expected to be (`isa`); an empty
    # list for any object; `module:class` names a class of another module.
    # TEMPLATE: one entry per `object` property of the module's classes,
    # e.g. "link.from": ["node"], "pqload.weather": ["climate:climate"]
}
"""Classes that each `object` property refers to (gridlabd does not publish
them; taken from the class modules' docstrings and initialization checks)"""

RESERVED = ("class", "classDef", "click", "callback", "direction", "link",
    "namespace", "note", "style", "cssClass")
"""Mermaid class diagram keywords that cannot be class identifiers"""

def module_name() -> str:
    """Module of the `arras.modules` entry point in `pyproject.toml`"""
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as fh:
        project = tomllib.load(fh)["project"]
    names = list(project["entry-points"]["arras.modules"])
    assert len(names) == 1, f"pyproject.toml has {len(names)} arras.modules entry points"
    return names[0]

def behaviors(module:str) -> dict[str,type]:
    """Python class of each class name (the package's `CLASSES`, if any)"""
    package = importlib.import_module(module)
    return {cls.NAME: cls for cls in getattr(package, "CLASSES", ())}

def summary(cls:type|None) -> str|None:
    """First paragraph of the docstring of the module of `cls`, without the
    `Class \\`NAME\\`: ` prefix"""
    if cls is None:
        return None
    doc = (sys.modules[cls.__module__].__doc__ or "").strip()
    text = " ".join(doc.split("\n\n", maxsplit=1)[0].split())
    prefix = f"Class `{cls.NAME}`: "
    return text[len(prefix):] if text.startswith(prefix) else text or None

def build(module:str) -> dict:
    """Data dictionary of `module`"""
    Class.reset()
    model = Model()
    model.load_module(module)
    impl = behaviors(module)
    globs = {}
    for name in model.globals:
        if not name.startswith(f"{module}::"):
            continue
        var = model.globals.find(name)
        globs[name] = {
            "type": var.ptype,
            "unit": var.unit,
            "keywords": dict(var.keywords),
            "access": var.access,
            "default": var.to_string(),
            "description": var.description,
        }
    classes = {}
    used = set()
    for oclass in Class.registry:
        if oclass.module != module:
            continue
        cls = impl.get(oclass.name)
        props = {}
        for prop in oclass.properties():
            item = {
                "type": prop.ptype,
                "unit": prop.unit,
                "keywords": dict(prop.keywords),
                "access": prop.access,
                "flags": [key for key, bit in FLAGS.items() if prop.flags & bit],
                "default": prop.default,
                "description": prop.description,
            }
            if prop.ptype == "object":
                key = f"{oclass.name}.{prop.name}"
                if key not in REFERENCES:
                    raise KeyError(f"object property {key} has no entry in REFERENCES")
                item["references"] = REFERENCES[key]
                used.add(key)
            props[prop.name] = item
        classes[oclass.name] = {
            "parent": oclass.parent.name if oclass.parent is not None else None,
            "python": f"{cls.__module__}.{cls.__qualname__}" if cls is not None else None,
            "summary": summary(cls),
            "passconfig": [key for key, bit in PASSCONFIG.items() if bit and oclass.passconfig & bit == bit],
            "trl": oclass.trl,
            "events": dict(oclass.events),
            "properties": props,
        }
    unused = sorted(set(REFERENCES) - used)
    if unused:
        raise KeyError(f"REFERENCES names properties that are not object properties: {', '.join(unused)}")
    Class.reset()
    return {
        "module": module,
        "generator": ".github/datamodel.py",
        "globals": globs,
        "classes": classes,
    }

def _id(name:str) -> str:
    return f"{name}_" if name in RESERVED else name

def _member(name:str, item:dict) -> str:
    ptype = item["type"]
    refs = item.get("references")
    if refs and len(refs) == 1:
        ptype += f"~{refs[0].replace(':', '.')}~"
    unit = f" [{item['unit']}]" if item["unit"] else ""
    return f"{ptype} {name}{unit}"

def root(classes:dict, name:str) -> str:
    """Root of the published inheritance of class `name`"""
    while classes[name]["parent"] is not None:
        name = classes[name]["parent"]
    return name

def isa(classes:dict, name:str|None, bases:tuple[str,...]) -> bool:
    """Class `name` is or inherits from one of the classes `bases`"""
    while name is not None:
        if name in bases:
            return True
        name = classes[name]["parent"]
    return False

GROUPS: tuple[tuple[str,str,Callable[[dict,str],bool]],...] = (
    # TEMPLATE: none for a single diagram of all the classes; a module whose
    # diagram exceeds MAXSIZE splits it, e.g.
    # ("Nodes", "classes derived from `node`", lambda c, n: isa(c, n, ("node",))),
    # ("Other classes", "the other classes", lambda c, n: True),
)
"""Diagrams of the classes with their members, as (title, description,
membership test of `(classes, name)`); a class goes in the first diagram
whose test it passes, and every class must go in one; none for a single
diagram"""

MAXSIZE = 50000
"""Largest diagram (characters; Mermaid's default `maxTextSize`)"""

def _diagram(data:dict, names:list[str]) -> list[str]:
    classes = data["classes"]
    lines = ["```mermaid", "classDiagram", "    direction LR"]
    for name in names:
        info = classes[name]
        label = f'["{name}"]' if _id(name) != name else ""
        lines.append(f"    class {_id(name)}{label} {{")
        if info["parent"] is None and not info["properties"]:
            lines.append("        <<abstract>>")
        for pname, item in info["properties"].items():
            lines.append(f"        {_member(pname, item)}")
        lines.append("    }")
    shown = set(names)
    for name in names:
        parent = classes[name]["parent"]
        if parent is not None:
            if parent not in shown:
                label = f'["{parent}"]' if _id(parent) != parent else ""
                lines.append(f"    class {_id(parent)}{label}")
                shown.add(parent)
            lines.append(f"    {_id(parent)} <|-- {_id(name)}")
    lines += _references(classes, names, shown)
    lines.append("```")
    return lines

def _references(classes:dict, names:list[str], shown:set[str]) -> list[str]:
    """Dotted arrows from the classes `names` to the classes of `shown` that
    their `object` properties refer to, one per pair of classes"""
    edges: dict[tuple[str,str],list[str]] = {}
    for name in names:
        for pname, item in classes[name]["properties"].items():
            for ref in item.get("references", []):
                if ref in shown:
                    edges.setdefault((name, ref), []).append(pname)
    return [f"    {_id(name)} ..> {_id(ref)} : {' '.join(pnames)}"
        for (name, ref), pnames in edges.items()]

def _overview(data:dict) -> list[str]:
    """Diagram of all the classes, without their members"""
    classes = data["classes"]
    lines = ["```mermaid", "classDiagram", "    direction LR"]
    for name, info in classes.items():
        label = f'["{name}"]' if _id(name) != name else ""
        lines.append(f"    class {_id(name)}{label}")
    for name, info in classes.items():
        if info["parent"] is not None:
            lines.append(f"    {_id(info['parent'])} <|-- {_id(name)}")
    lines += _references(classes, list(classes), set(classes))
    lines.append("```")
    return lines

def markdown(data:dict) -> str:
    """Mermaid diagrams of the data dictionary"""
    classes = data["classes"]
    module = data["module"]
    lines = [
        f"# `{module}` data model",
        "",
        f"Classes of the `{module}` module and their published properties, "
        "generated from `DATAMODEL.json` by `.github/datamodel.py`; "
        "don't edit this file, run `python3 .github/datamodel.py` instead.",
        "",
        "Members are `type name [unit]`; an `object` property shows the class "
        "it refers to as `object~class~` when it refers to one class. "
        "Solid arrows are published inheritance (gridlabd `PT_INHERIT`): the "
        "class has its parent's properties. Dotted arrows are `object` "
        "properties that refer to another class of the module shown in the "
        "same diagram, labeled with the names of those properties. A parent class shown "
        "without members is drawn in full in another diagram. "
        "`DATAMODEL.json` has the keywords, flags, defaults, and descriptions.",
        "",
    ]
    lines += ["## Overview", "",
        "All the classes, with inheritance and references, without their members.", ""]
    overview = _overview(data)
    assert len("\n".join(overview[1:-1])) <= MAXSIZE, "the overview diagram is larger than MAXSIZE"
    lines += overview
    lines.append("")
    groups = GROUPS or (("Classes", "the classes with their published properties", lambda c, n: True),)
    remaining = list(classes)
    for title, description, test in groups:
        names = [name for name in remaining if test(classes, name)]
        remaining = [name for name in remaining if name not in names]
        if not names:
            continue
        lines += [f"## {title}", "", f"{description[0].upper()}{description[1:]}." if description[0] != "`" else f"{description}.", ""]
        diagram = _diagram(data, names)
        size = len("\n".join(diagram[1:-1]))
        assert size <= MAXSIZE, f"diagram '{title}' has {size} characters (more than {MAXSIZE}): split it with GROUPS"
        lines += diagram
        lines.append("")
    assert not remaining, f"classes in no diagram of GROUPS: {', '.join(remaining)}"
    return "\n".join(lines)

def main(*args:str) -> int:
    """Write the files, or check them with `--check`"""
    check = "--check" in args
    unknown = [arg for arg in args if arg != "--check"]
    if unknown:
        print(f"usage: python3 .github/datamodel.py [--check] (unknown {' '.join(unknown)})", file=sys.stderr)
        return 2
    data = build(module_name())
    outputs = {
        JSONFILE: json.dumps(data, indent=2) + "\n",
        MDFILE: markdown(data),
    }
    stale = []
    for path, text in outputs.items():
        try:
            with open(path, encoding="utf-8") as fh:
                current = fh.read()
        except FileNotFoundError:
            current = None
        if current == text:
            continue
        stale.append(os.path.basename(path))
        if not check:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
    if check:
        for name in stale:
            print(f"{name} is out of date: run python3 .github/datamodel.py")
        return 1 if stale else 0
    for name in stale:
        print(f"updated {name}")
    return 0

if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
