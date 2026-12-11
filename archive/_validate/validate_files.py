"""Check archived data files against their contracts

Used by the `validate-data.yaml` and `update-archive.yaml` workflows to
check the data files a pull request adds or changes, reading them through
the GitHub API without checking out the data (`DESIGN.md` decision 16).

Syntax
------

    python3 -m archive._validate.validate_files --pr NUMBER [--repo OWNER/NAME]
    python3 -m archive._validate.validate_files --branch BRANCH PATH ...
    python3 -m archive._validate.validate_files --local FILE ...

Description
-----------

With `--pr`, lists the files of the pull request (GitHub API, up to 3,000
files), fails if any data file under `archive/weather/` or `archive/loads/`
is removed or renamed (decision 8: updates never delete), and checks every
added or modified data file at the pull request head with
`archive._validate.contracts.check`. With `--branch`, checks the given
repository paths in that branch. With `--local`, checks local files, whose
repository path is taken from the last `archive/` in their path (or
`weather/` or `loads/` when there is no `archive/`).

Prints one line per failure and a summary, and exits with 1 if any file
fails, else 0. An error that stops the check (e.g., a missing pull request)
prints only its message, unless `-d|--debug` is given, which shows its
traceback.
"""

import os
import sys
import argparse

from archive.cli import message
from archive.github import Repo
from archive._validate.contracts import check

DATA = ("archive/weather/","archive/loads/")
"""Folders of the archived data"""

PER_PAGE = 100
"""Files per page of the pull request files listing"""

def pr_files(repo:Repo,number:int) -> list[dict]:
    """List the files of a pull request

    Arguments
    ---------

      - `repo`: repository

      - `number`: pull request number

    Returns
    -------

      - `list[dict]`: GitHub file entries (`filename`, `status`, ...)
    """
    result = []
    page = 1
    while True:
        files = repo.request("GET",f"pulls/{number}/files",per_page=PER_PAGE,page=page)
        if files is None:
            raise ValueError(f"pull request {number} not found in {repo.owner}/{repo.name}")
        result.extend(files)
        if len(files) < PER_PAGE:
            return result
        page += 1

def repo_path(path:str) -> str:
    """Repository path of a local data file (see Description)"""
    parts = os.path.abspath(path).replace(os.sep,"/").split("/")
    found = [n for n,x in enumerate(parts[:-1]) if x == "archive"]
    if found:
        return "/".join(parts[found[-1]:])
    for n in range(len(parts)-1,-1,-1):
        if parts[n] in ("weather","loads"):
            return "/".join(["archive"]+parts[n:])
    return path

def validate(items:list[tuple[str,bytes|None]],where:str="") -> list[str]:
    """Check files, returning one error message per failing file

    Arguments
    ---------

      - `items`: `(path,data)` of each file; `data` is `None` when the file
        could not be read

      - `where`: where the files were read from, for "not found" messages
    """
    errors = []
    for path,data in items:
        if data is None:
            errors.append(f"{path}: not found{where}")
            continue
        try:
            check(path,data)
        except ValueError as err:
            errors.append(str(err))
    return errors

def main(argv:list[str]|None=None) -> int:
    """Command line entry point

    Returns
    -------

      - `int`: exit code (1 if any file fails)
    """
    parser = argparse.ArgumentParser(prog="validate_files",description=__doc__.split("\n",1)[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pr",type=int,help="pull request number")
    group.add_argument("--branch",help="branch to read PATHs from")
    group.add_argument("--local",action="store_true",help="PATHs are local files")
    parser.add_argument("--repo",default=os.environ.get("GITHUB_REPOSITORY","eudoxys/archive"),
        help="OWNER/NAME (default $GITHUB_REPOSITORY or eudoxys/archive)")
    parser.add_argument("paths",nargs="*",help="files to check")
    parser.add_argument("-d","--debug",action="store_true",
        help="show the traceback of exceptions (otherwise only their message)")
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except Exception as err: # pylint: disable=broad-exception-caught
        if args.debug:
            raise
        print(f"ERROR [validate_files]: {message(err)}",file=sys.stderr)
        return 1

def _run(args:argparse.Namespace) -> int:
    """@private Run the checks"""
    errors = []
    if args.local:
        items = []
        for path in args.paths:
            with open(path,"rb") as fh:
                items.append((repo_path(path),fh.read()))
    else:
        repo = Repo(*args.repo.split("/",1))
        if args.pr is not None:
            pull = repo.request("GET",f"pulls/{args.pr}")
            if pull is None:
                raise ValueError(f"pull request {args.pr} not found in {repo.owner}/{repo.name}")
            head = pull["head"]["sha"]
            files = [x for x in pr_files(repo,args.pr) if x["filename"].startswith(DATA)
                or x.get("previous_filename","").startswith(DATA)]
            for entry in files:
                if entry["status"] in ("removed","renamed"):
                    errors.append(f"{entry.get('previous_filename',entry['filename'])}: "
                        f"{entry['status']} (updates must not delete archived files)")
            paths = [x["filename"] for x in files if x["status"] != "removed" and x["filename"].startswith(DATA)]
            ref = head
        else:
            paths,ref = args.paths,args.branch
        items = [(x,repo.get(x,ref)) for x in paths]
    where = "" if args.local else f" in {args.repo} at {ref}"
    errors.extend(validate(items,where))
    for error in errors:
        print(f"ERROR [validate_files]: {error}",file=sys.stderr)
    print(f"{len(items)} files checked, {len(errors)} errors")
    return 1 if errors else 0

if __name__ == "__main__":
    sys.exit(main())
