"""Make a module repository from the Arras module template

Usage: python3 .github/new_module.py NAME

Run once, from the root of a new repository `arras-energy/arras-NAME`
created from `arras-energy/arras-module-template`. `NAME` is the gridlabd
module name: a lowercase Python identifier (a Python keyword, as `assert`,
works but needs `importlib.import_module()` everywhere, `arras` decision
1.13). The script:

1. replaces `mymodule`, `Mymodule`, and `MYMODULE` with `NAME`, `Name`, and
   `NAME` in every file of the repository (so `arras-mymodule` becomes
   `arras-NAME` and `MymoduleError` becomes `NameError`);
2. renames `src/mymodule/` to `src/NAME/` and each file whose name contains
   `mymodule`;
3. removes the template note from `README.md`, the `MANIFEST.md` rows of the
   template files, `TEMPLATE.md`, and this script.

The example class `myclass` stays: it is the pattern for the module's
classes, and is replaced by hand (see `TEMPLATE.md`). Review the result
with `git status` and `git diff`, then commit it. The steps that follow
are in `TEMPLATE.md` of `arras-energy/arras-module-template`.
"""

import os
import re
import sys
import keyword
import subprocess

PLACEHOLDER = "mymodule"
"""Module name of the template"""

TEMPLATE_FILES = ("TEMPLATE.md", ".github/new_module.py")
"""Files removed from the new repository"""

MANIFEST_MARK = "removed by `new_module.py`"
"""Text of the `MANIFEST.md` rows removed with the template files"""

README_NOTE = re.compile(r"<!-- template -->.*?<!-- /template -->\n\n?", re.S)
"""The template note in `README.md`"""

def files(root:str) -> list[str]:
    """Files of the repository: tracked by git, else all files outside
    `.git`, `.venv`, and caches"""
    try:
        listed = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True,
            text=True, check=True).stdout.splitlines()
        if listed:
            return listed
    except (OSError, subprocess.CalledProcessError):
        pass
    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x not in (".git", ".venv", "__pycache__", "docs", "htmlcov")
            and not x.endswith(".egg-info")]
        found.extend(os.path.relpath(os.path.join(folder, x), root) for x in names)
    return sorted(found)

def replace(text:str, name:str) -> str:
    """`text` with the placeholder replaced by `name` in its three cases"""
    return (text.replace(PLACEHOLDER, name)
        .replace(PLACEHOLDER.capitalize(), name.capitalize())
        .replace(PLACEHOLDER.upper(), name.upper()))

def main(name:str, root:str=".") -> int: # pylint: disable=too-many-branches
    """Make the module repository `name` in `root`; returns an exit code"""
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        print(f"new_module.py: '{name}' is not a lowercase Python identifier",
            file=sys.stderr)
        return 1
    if keyword.iskeyword(name):
        print(f"new_module.py: '{name}' is a Python keyword; "
            "import it with importlib.import_module()", file=sys.stderr)
    if not os.path.isdir(os.path.join(root, "src", PLACEHOLDER)):
        print(f"new_module.py: no src/{PLACEHOLDER}/ in '{root}' (already run?)", file=sys.stderr)
        return 1
    paths = files(root)
    for path in paths:
        full = os.path.join(root, path)
        if path in TEMPLATE_FILES or not os.path.isfile(full):
            continue
        try:
            with open(full, encoding="utf-8") as fh:
                text = fh.read()
        except UnicodeDecodeError:
            continue # binary file
        new = replace(text, name)
        if path == "README.md":
            new = README_NOTE.sub("", new)
        elif path == "MANIFEST.md":
            new = "".join(x for x in new.splitlines(keepends=True) if MANIFEST_MARK not in x)
        if new != text:
            with open(full, "w", encoding="utf-8") as fh:
                fh.write(new)
    # rename files, then folders (deepest first)
    for path in paths:
        if PLACEHOLDER in os.path.basename(path) and path not in TEMPLATE_FILES:
            folder = os.path.join(root, os.path.dirname(path))
            base = os.path.basename(path)
            os.rename(os.path.join(folder, base), os.path.join(folder, replace(base, name)))
    os.rename(os.path.join(root, "src", PLACEHOLDER), os.path.join(root, "src", name))
    for path in TEMPLATE_FILES:
        if os.path.exists(os.path.join(root, path)):
            os.remove(os.path.join(root, path))
    print(f"arras-{name}: done; review with 'git status' and 'git diff', "
        "then replace the example class (see TEMPLATE.md in arras-energy/arras-module-template)")
    return 0

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
