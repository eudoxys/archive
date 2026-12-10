# pylint: disable=line-too-long
"""Compare the classes that the `mymodule` package registers with the classes
that gridlabd's `module/mymodule` publishes

Usage: python3 src/mymodule/_validate/validate_classes.py [GRIDLABD_CLASSES_JSON]

Reads the classes extracted from gridlabd's C++ source by
`extract_classes.py` (default `data/gridlabd_classes.json`, see
`README.md`), loads the `mymodule` module into an empty `arras.model.Model`,
and compares, for each class of module `mymodule`: the class order, the pass
configuration, the technology readiness level, and each property's name,
order, type, unit, flags (other than `CHARSET`, which `arras` sets for
sets of single-character keywords), keywords (names and values, and their
order: `arras` lists them in reverse publication order, as gridlabd
does), default (where the source publishes one), and description.

Prints one line per difference and a summary, and returns the number of
differences as the exit code (0 when the classes match).
"""

import os
import sys
import json

from arras.oclass import Class, FLAGS, PASSCONFIG
from arras.model import Model

DATA = os.path.join(os.path.dirname(__file__), "data", "gridlabd_classes.json")
"""Default classes extracted from gridlabd's source"""

IGNORED_FLAGS = ("CHARSET",)
"""Flags not compared"""

def _same(theirs:object, ours:object) -> bool:
    """Values are equal as text, or as numbers ('0' and '0.0', '-1 s' and
    '-1')"""
    if (theirs or None) == (ours or None):
        return True
    def number(value:object) -> complex|None:
        text = str(value).strip().split(" ", maxsplit=1)[0].replace("i", "j")
        try:
            return complex(text)
        except ValueError:
            return None
    left, right = number(theirs), number(ours)
    return left is not None and left == right

def compare(data:dict) -> list[str]:
    """Differences between the extracted gridlabd classes `data` and the
    registered classes of module `mymodule`, one line each"""
    # pylint: disable=too-many-locals,too-many-branches,import-outside-toplevel
    import mymodule
    Class.reset()
    Model().load_module("mymodule")
    diffs = []
    expected = list(data["classes"])
    actual = [oclass.name for oclass in mymodule.classes()]
    if expected != actual:
        diffs.append(f"classes: gridlabd {expected}, arras {actual}")
    for name in expected:
        info = data["classes"][name]
        oclass = Class.find(name, module="mymodule")
        if oclass is None:
            continue
        passconfig = sorted(key for key, bit in PASSCONFIG.items() if bit and oclass.passconfig & bit == bit)
        if sorted(info["passconfig"]) != passconfig:
            diffs.append(f"{name}: passconfig gridlabd {sorted(info['passconfig'])}, arras {passconfig}")
        if info["trl"] != oclass.trl:
            diffs.append(f"{name}: trl gridlabd {info['trl']}, arras {oclass.trl}")
        props = {item["name"]: item for item in info["properties"]}
        mine = {prop.name: prop for prop in oclass.properties()}
        if list(props) != list(mine):
            diffs.append(f"{name}: properties gridlabd {list(props)}, arras {list(mine)}")
        for pname, pinfo in props.items():
            prop = mine.get(pname)
            if prop is None:
                continue
            flags = sorted(key for key, bit in FLAGS.items() if bit and prop.flags & bit == bit and key not in IGNORED_FLAGS)
            listed = dict(reversed(list(pinfo["keywords"].items())))
            checks = {
                "type": (pinfo["type"], prop.ptype),
                "unit": (pinfo["unit"], prop.unit),
                "flags": (sorted(x for x in pinfo["flags"] if x not in IGNORED_FLAGS), flags),
                "keywords": (listed, dict(prop.keywords)),
                "keyword order": (list(listed), list(prop.keywords)),
                "description": (pinfo["description"], prop.description),
            }
            if pinfo["default"] is not None:
                checks["default"] = (pinfo["default"], prop.default)
            for key, (theirs, ours) in checks.items():
                if key == "keyword order" and checks["keywords"][0] != checks["keywords"][1]:
                    continue # reported as a keyword difference
                if not _same(theirs, ours):
                    diffs.append(f"{name}.{pname}: {key} gridlabd {theirs!r}, arras {ours!r}")
    Class.reset()
    return diffs

def main(path:str=DATA) -> int:
    """Run the comparison and print the differences"""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    diffs = compare(data)
    for line in diffs:
        print(line)
    commit = (data.get("source", {}).get("commit") or "unknown")[:7]
    print(f"{len(diffs)} differences from gridlabd {commit}")
    return len(diffs)

if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
