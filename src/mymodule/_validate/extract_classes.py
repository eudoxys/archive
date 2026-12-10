# pylint: disable=line-too-long
"""Extract the classes that gridlabd's `module/mymodule` publishes from its C++
source

Usage: python3 src/mymodule/_validate/extract_classes.py GRIDLABD_DIR [COMMIT] > src/mymodule/_validate/data/gridlabd_classes.json

Reads `GRIDLABD_DIR/module/mymodule/*.cpp` and `*.h` (a checkout of
[arras-energy/gridlabd](https://github.com/arras-energy/gridlabd)) and
writes JSON with, for each class that `mymodule.cpp`'s `init()` registers, in
registration order: the pass configuration, the technology readiness
level, and the properties in publication order (from `gl_publish_variable()`
and `PUBLISH_STRUCT()`), each with its type, unit, flags, keywords (names
and values, the values resolved from the module's `enum` and `#define`
constants), default, and description. `COMMIT` (optional) is recorded as
the source version.

The JSON stands in for `gridlabd --modhelp=json mymodule`, which
needs a gridlabd build (decision 1.6). `validate_classes.py` compares it with the
classes the package registers.
"""

import os
import re
import sys
import json
import glob

PROPERTY_TYPES = ("double", "complex", "enumeration", "set", "int16", "int32", "int64",
    "char8", "char32", "char256", "char1024", "object", "delegated", "bool", "timestamp",
    "double_array", "complex_array", "real", "float", "loadshape", "enduse", "randomvar",
    "method", "string", "python")
"""gridlabd property types (`PT_<type>`)"""

FLAG_OPTIONS = {"PT_REQUIRED": "REQUIRED", "PT_DEPRECATED": "DEPRECATED", "PT_OUTPUT": "OUTPUT",
    "PT_HIDDEN": "HIDDEN", "PT_CHARSET": "CHARSET", "PT_DYNAMIC": "DYNAMIC"}
"""Property options that set a flag"""

TRL = {"TRL_UNKNOWN": 0, "TRL_PRINCIPLE": 1, "TRL_CONCEPT": 2, "TRL_PROOF": 3,
    "TRL_STANDALONE": 4, "TRL_INTEGRATED": 5, "TRL_DEMONSTRATED": 6, "TRL_PROTOTYPE": 7,
    "TRL_QUALIFIED": 8, "TRL_PROVEN": 9}
"""Technology readiness levels (gridlabd `source/class.h`)"""

MODULE = "mymodule"
"""gridlabd module folder (`module/MODULE/`)"""

ORDER = ("mymodule.cpp",)
"""Files in the order `init()` (in `init.cpp` or `MODULE.cpp`) registers
their classes; list each file that calls `gl_register_class()` or
`gld_class::create()`"""

def strip_comments(text:str) -> str:
    """C source without comments and `#if 0` blocks (strings kept)"""
    text = re.sub(r"^#if 0\b.*?^#endif[^\n]*", "", text, flags=re.M|re.S)
    out, i = [], 0
    while i < len(text):
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = len(text) if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = len(text) if j < 0 else j + 2
        elif text[i] == '"':
            j = i + 1
            while j < len(text) and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j+1])
            i = j + 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)

def call_args(text:str, start:int) -> tuple[list[str],int]:
    """Top-level comma-separated arguments of the call whose `(` is at
    `start`, and the index after its `)`"""
    depth, args, current, i = 0, [], [], start
    while i < len(text):
        char = text[i]
        if char == '"':
            j = i + 1
            while text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            current.append(text[i:j+1])
            i = j + 1
            continue
        if char == "(":
            depth += 1
            if depth == 1:
                i += 1
                continue
        elif char == ")":
            depth -= 1
            if depth == 0:
                args.append("".join(current).strip())
                return args, i + 1
        elif char == "," and depth == 1:
            args.append("".join(current).strip())
            current = []
            i += 1
            continue
        current.append(char)
        i += 1
    raise ValueError("unbalanced call")

def unquote(arg:str) -> str:
    """Text of a C string literal (adjacent literals joined)"""
    parts = re.findall(r'"((?:[^"\\]|\\.)*)"', arg)
    return "".join(parts).encode().decode("unicode_escape")

def constants(texts:list[str]) -> dict[str,int]:
    """Integer constants of `#define NAME value` and `enum {...}`"""
    values: dict[str,int] = {}
    def evaluate(expr:str) -> int|None:
        expr = re.sub(r"\((?:enumeration|set|int\w*|unsigned\w*|long)\)", "", expr).strip()
        expr = re.sub(r"\b(0[xX][0-9a-fA-F]+|\d+)[uUlL]*\b", r"\1", expr)
        names = re.findall(r"[A-Za-z_]\w*", re.sub(r"\b0[xX][0-9a-fA-F]+\b", "", expr))
        if any(name not in values for name in names) or not re.fullmatch(r"[\w\s()|&<>+\-*~^]+", expr):
            return None
        try:
            return int(eval(expr, {"__builtins__": {}}, dict(values))) # pylint: disable=eval-used
        except Exception: # pylint: disable=broad-exception-caught
            return None
    for _ in range(3): # constants may refer to later ones
        for text in texts:
            for name, expr in re.findall(r"^\s*#define\s+([A-Za-z_]\w*)[ \t]+([^\n]+)", text, re.M):
                value = evaluate(expr)
                if value is not None:
                    values[name] = value
            for body in re.findall(r"\benum\b[^{;]*\{([^}]*)\}", text):
                last = -1
                for item in body.split(","):
                    item = item.strip()
                    if not item:
                        continue
                    name, _, expr = item.partition("=")
                    name = name.strip()
                    value = evaluate(expr) if expr else last + 1
                    if value is None:
                        break
                    values[name] = last = value
    return values

def publish(args:list[str], consts:dict[str,int]) -> list[dict]:
    """Properties of the arguments of a `gl_publish_variable()` call"""
    # pylint: disable=too-many-branches
    props: list[dict] = []
    i = 1 # args[0] is the class
    while i < len(args):
        token = args[i]
        if token in ("NULL", "0", ""):
            break
        match = re.fullmatch(r"PT_(\w+)", token)
        if match and match.group(1) in PROPERTY_TYPES:
            name = unquote(args[i+1])
            unit = None
            if "[" in name:
                name, unit = name[:-1].split("[", 1)
            props.append({"name": name, "type": match.group(1), "unit": unit, "flags": [],
                "keywords": {}, "default": None, "description": None})
            i += 3
            continue
        prop = props[-1]
        if token in FLAG_OPTIONS:
            prop["flags"].append(FLAG_OPTIONS[token])
            i += 1
        elif token == "PT_DESCRIPTION":
            prop["description"] = unquote(args[i+1])
            i += 2
        elif token == "PT_DEFAULT":
            prop["default"] = unquote(args[i+1])
            i += 2
        elif token == "PT_UNITS":
            prop["unit"] = unquote(args[i+1])
            i += 2
        elif token == "PT_KEYWORD":
            expr = re.sub(r"\((?:enumeration|set|int\w*)\)", "", args[i+2]).strip()
            value = consts.get(expr)
            if value is None and re.fullmatch(r"0[xX][0-9a-fA-F]+|\d+", expr):
                value = int(expr, 0)
            prop["keywords"][unquote(args[i+1])] = value
            i += 3
        elif token in ("PT_ACCESS", "PT_SIZE", "PT_FLAGS", "PT_EXTEND", "PT_EXTENDBY"):
            i += 2
        else:
            raise ValueError(f"unknown publish option {token!r} after {prop['name']}")
    return props

def extract(gridlabd:str, commit:str|None=None) -> dict:
    """Classes of `gridlabd/module/MODULE` as a JSON-ready dict"""
    # pylint: disable=too-many-locals
    folder = os.path.join(gridlabd, "module", MODULE)
    texts = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.cpp")) + glob.glob(os.path.join(folder, "*.h"))):
        with open(path, encoding="utf-8", errors="replace") as fh:
            texts[os.path.basename(path)] = strip_comments(fh.read())
    consts = constants(list(texts.values()))
    classes: dict[str,dict] = {}
    for file in ORDER:
        text = texts[file]
        events = []
        for match in re.finditer(r"\b(?:gl_register_class|gld_class::create)\s*\(", text):
            events.append((match.start(), "register", match.end() - 1))
        for match in re.finditer(r"\bgl_publish_variable\s*\(", text):
            events.append((match.start(), "publish", match.end() - 1))
        for match in re.finditer(r"\bPUBLISH_STRUCT\s*\(\s*\w+\s*,\s*(\w+)\s*,\s*(\w+)\s*\)", text):
            events.append((match.start(), "struct", match))
        current: list[dict]|None = None # properties of the class being read
        for _, kind, data in sorted(events, key=lambda x: x[0]):
            if kind == "register":
                args, end = call_args(text, data)
                name = unquote(args[1])
                trl = re.search(r"->\s*trl\s*=\s*(TRL_\w+)", text[end:end+400])
                classes[name] = {
                    "passconfig": [x[3:] for x in re.findall(r"PC_\w+", args[3])],
                    # class_register() zeroes the class: TRL_UNKNOWN unless set
                    "trl": TRL[trl.group(1)] if trl else 0,
                    "properties": [],
                }
                current = classes[name]["properties"]
            elif kind == "publish" and current is not None:
                args, _ = call_args(text, data)
                current.extend(publish(args, consts))
            elif kind == "struct" and current is not None:
                current.append({"name": data.group(2), "type": data.group(1),
                    "unit": None, "flags": [], "keywords": {}, "default": None, "description": None})
    return {
        "source": {
            "repository": "https://github.com/arras-energy/gridlabd",
            "commit": commit,
            "files": [f"module/{MODULE}/{x}" for x in ORDER],
        },
        "classes": classes,
    }

def main(gridlabd:str, commit:str|None=None) -> int:
    """Write the JSON to standard output"""
    json.dump(extract(gridlabd, commit), sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 0

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        sys.exit(2)
    sys.exit(main(*sys.argv[1:3]))
