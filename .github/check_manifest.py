"""Check that MANIFEST.md covers every tracked file

Usage: python .github/check_manifest.py [MANIFEST.md]

Reads the first column of every table in MANIFEST.md, takes each
backquoted path or glob (`*`, `?`, `**`), and compares them with
`git ls-files`. Reports tracked files no entry covers and entries that
match no file (except entries marked "(optional)"). Exits 1 if either
list is non-empty.
"""

import re
import subprocess
import sys
from fnmatch import fnmatchcase

def entries(text:str,optional:bool=False) -> list[str]:
    """Paths/globs in the first column of the manifest tables

    With `optional`, only the entries of rows whose first column also says
    "(optional)": those may match no file (e.g. data not archived yet).
    """
    result = []
    for line in text.splitlines():
        if not line.startswith("|") or re.match(r"^\|\s*-+",line):
            continue
        first = line.split("|")[1]
        if optional and "(optional)" not in first:
            continue
        result.extend(x for x in re.findall(r"`([^`]+)`",first) if x != "Path")
    return result

def matches(pattern:str,path:str) -> bool:
    """Glob match where `*` stays within a folder and `**` crosses folders"""
    regex = re.escape(pattern).replace(r"\*\*/","(?:.*/)?").replace(r"\*\*",".*")
    regex = regex.replace(r"\*","[^/]*").replace(r"\?","[^/]")
    return re.fullmatch(regex,path) is not None or (pattern.endswith("/") and path.startswith(pattern))

def main(manifest:str="MANIFEST.md") -> int:
    """Run the check"""
    with open(manifest,encoding="utf-8") as fh:
        text = fh.read()
    patterns = entries(text)
    optional = set(entries(text,optional=True))
    # -z: file names with spaces or non-ASCII characters (e.g. Doña_Ana) come unquoted
    files = [x for x in subprocess.run(["git","ls-files","-z"],capture_output=True,text=True,
        check=True).stdout.split("\0") if x]
    uncovered = [f for f in files if not any(matches(p,f) for p in patterns)]
    unused = [p for p in patterns if p not in optional and not any(matches(p,f) for f in files)]
    for f in uncovered:
        print(f"not in manifest: {f}")
    for p in unused:
        print(f"matches no file: {p}")
    return 1 if uncovered or unused else 0

if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
