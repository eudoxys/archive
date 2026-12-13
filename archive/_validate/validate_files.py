"""Check archived data files against their contracts

Used by the `validate-data.yaml` and `update-archive.yaml` workflows to
check the files in the archive bucket, read anonymously, without any local
copy of the data (`DESIGN.md` decisions 16 and 20).

Syntax
------

    python3 -m archive._validate.validate_files --bucket [-B NAME] [-s ST ...] [-k KIND ...] [-y YEAR ...] [PATH ...]
    python3 -m archive._validate.validate_files --local FILE ...

Description
-----------

With `--bucket`, checks every archived file of the selected states, kinds
(`weather`, `loads`) and years (a file whose name has no year, such as the
2018 reference loads, is checked whatever the years), or only the given
archive PATHs (`archive/weather/NV/Clark/W_2020.csv.gz` or
`weather/NV/...`), with `archive._validate.contracts.check`. `-s`, `-k` and
`-y` take the lists and ranges of the `archive` command (e.g., `-s RI,ME-NH
-y 2018-2020`). With `--local`, checks local files, whose archive path is
taken from the last `archive/` in their path (or `weather/` or `loads/`
when there is no `archive/`).

Prints one line per failure and a summary, and exits with 1 if any file
fails, else 0. An error that stops the check (e.g., a missing bucket)
prints only its message, unless `-d|--debug` is given, which shows its
traceback.
"""

import os
import re
import sys
import argparse

from archive.cli import message, _states, _years, _kinds, _unique
from archive.storage import Bucket
from archive._validate.contracts import check

KINDS = ["weather","loads"]
"""Archived kinds"""

def bucket_files(bucket:Bucket,states:list[str],kinds:list[str]|None=None,
        years:list[int]|None=None) -> list[str]:
    """List the archived county files of states, kinds and years

    Arguments
    ---------

      - `bucket`: archive bucket

      - `states`: state abbreviations

      - `kinds`: kinds (default `KINDS`)

      - `years`: only files of these years (files without a year in their
        name are always included)

    Returns
    -------

      - `list[str]`: archive paths (`archive/{kind}/ST/COUNTY/NAME`)
    """
    result = []
    for kind in kinds or KINDS:
        for state in states:
            for path in sorted(bucket.list_files(f"archive/{kind}/{state}")):
                found = re.search(r"_(\d{4})(?:-\d{4})?\.csv",path.rsplit("/",1)[-1])
                if years and found and int(found[1]) not in years:
                    continue
                result.append(path)
    return result

def repo_path(path:str) -> str:
    """Archive path of a local data file (see Description)"""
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

    Returns
    -------

      - `list[str]`: one message per failing file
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
    group.add_argument("--bucket",action="store_true",help="check files in the archive bucket")
    group.add_argument("--local",action="store_true",help="PATHs are local files")
    parser.add_argument("-B","--bucket-name",metavar="NAME",
        help="bucket (default ARCHIVE_BUCKET, else eudoxys-archive)")
    parser.add_argument("-s","--state",action="extend",type=_states,dest="states",metavar="ST",
        help="states (ST, ST,ST or ST-ST)")
    parser.add_argument("-k","--kind",action="extend",type=_kinds,dest="kinds",metavar="KIND",
        help="kinds (default weather,loads)")
    parser.add_argument("-y","--year",action="extend",type=_years,dest="years",metavar="YEAR",
        help="years (YEAR, YEAR,YEAR or YEAR-YEAR; default all)")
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
    if args.local:
        if not args.paths:
            raise ValueError("--local needs the files to check")
        items = []
        for path in args.paths:
            with open(path,"rb") as fh:
                items.append((repo_path(path),fh.read()))
        where = ""
    else:
        bucket = Bucket(args.bucket_name)
        paths = [x.strip("/") if x.strip("/").startswith("archive/") else f"archive/{x.strip('/')}"
            for x in args.paths]
        if args.states:
            paths += bucket_files(bucket,_unique(args.states),_unique(args.kinds),_unique(args.years))
        elif not paths:
            raise ValueError("--bucket needs PATHs or states to check (-s ST)")
        items = [(x,bucket.get(x)) for x in paths]
        where = f" in s3://{bucket.name}"
    errors = validate(items,where)
    for error in errors:
        print(f"ERROR [validate_files]: {error}",file=sys.stderr)
    print(f"{len(items)} files checked, {len(errors)} errors")
    return 1 if errors else 0

if __name__ == "__main__":
    sys.exit(main())
