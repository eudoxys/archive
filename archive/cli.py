"""Command line interface

See `archive` for the command syntax. `archive --help` lists every command
with all its options, and `archive COMMAND --help` those of one command.

Examples
--------

    archive status -s NV -y 2024 -k weather

prints the number of required and missing files of each state, kind and
year, e.g.,

    state    kind  year  required  missing
       NV weather  2024        17       17

and with `--missing` lists the missing files.

    archive update -i ERCOT -y 2025

builds the missing 2025 weather files of TX and uploads them to the archive
bucket (AWS credentials needed). With `-v|--verbose` (before or after the
command) it reports each step on standard error, e.g.,

    checking weather TX in s3://eudoxys-archive
    listed s3://eudoxys-archive/weather/TX/: 2032 files
    TX weather 2025: building 254 missing files
    [1/254] TX Anderson 2025 added
    ...
    reading /tmp/archive-x1y2/weather/TX/Anderson/W_2025.csv.gz
    uploading s3://eudoxys-archive/weather/TX/Anderson/W_2025.csv.gz (86512 bytes)
    uploaded 254 of 254 files to s3://eudoxys-archive (Update weather TX 2025)

(illustrative only)
"""

import os
import sys
import argparse
import logging
import warnings

_logger = logging.getLogger(__file__)

def _common() -> argparse.ArgumentParser:
    """@private Options accepted both before and after the command"""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-d","--debug",action="store_true",default=argparse.SUPPRESS,
        help="show the traceback of exceptions (and of county failures), with debug logging")
    common.add_argument("-v","--verbose",action="store_true",default=argparse.SUPPRESS,
        help="show progress as files are read, built, and uploaded")
    common.add_argument("-w","--warning",action="store_true",default=argparse.SUPPRESS,
        help="enable warning messages from python")
    return common

VERBOSE_MODULES = ["github","storage","remote","weather","loads","clusters","regions"]
"""Modules of `archive` whose progress messages `--verbose` shows"""

def _verbose(level:int=logging.INFO):
    """@private Show the messages of the archive modules from `level` up
    (INFO: progress; DEBUG: also API requests and county failure tracebacks)"""
    import importlib # pylint: disable=import-outside-toplevel
    for name in VERBOSE_MODULES:
        module = importlib.import_module(f"archive.{name}")
        logging.getLogger(module.__file__).setLevel(level)

def _items(text:str) -> list[str]:
    """@private Split a comma-separated option value, dropping empty items"""
    return [x.strip() for x in text.split(",") if x.strip()]

def _states(text:str) -> list[str]:
    """@private Parse a `-s|--state` value: `ST`, `ST,ST,...`, or `ST-ST`
    (the states in scope from one to the other alphabetically, inclusive)"""
    # pylint: disable=import-outside-toplevel
    from archive import regions
    known = regions.states()
    result = []
    for item in _items(text.upper()):
        first,_,last = item.partition("-")
        for name in [first,last] if last else [first]:
            if name not in known:
                raise argparse.ArgumentTypeError(f"state '{name}' in '{text}' is not in scope "
                    f"(see `archive states` for the {len(known)} state abbreviations)")
        if last:
            if last < first:
                raise argparse.ArgumentTypeError(f"state range '{item}' in '{text}' is reversed "
                    f"(write it {last}-{first})")
            result.extend(x for x in known if first <= x <= last)
        else:
            result.append(first)
    if not result:
        raise argparse.ArgumentTypeError(f"no state in '{text}'")
    return result

def _years(text:str) -> list[int]:
    """@private Parse a `-y|--year` value: `YEAR`, `YEAR,YEAR,...`, or
    `YEAR-YEAR` (inclusive)"""
    result = []
    for item in _items(text):
        first,_,last = item.partition("-")
        try:
            first,last = int(first),int(last or first)
        except ValueError:
            raise argparse.ArgumentTypeError(f"year '{item}' in '{text}' is not a year "
                "or a range of years such as 2018-2022") from None
        if last < first:
            raise argparse.ArgumentTypeError(f"year range '{item}' in '{text}' is reversed "
                f"(write it {last}-{first})")
        result.extend(range(first,last+1))
    if not result:
        raise argparse.ArgumentTypeError(f"no year in '{text}'")
    return result

KINDS = ["weather","loads"]
"""Data kinds accepted by `-k|--kind`"""

def _kinds(text:str) -> list[str]:
    """@private Parse a `-k|--kind` value: `KIND` or `KIND,KIND`"""
    result = _items(text.lower())
    for item in result:
        if item not in KINDS:
            raise argparse.ArgumentTypeError(f"kind '{item}' in '{text}' is not one of {', '.join(KINDS)}")
    if not result:
        raise argparse.ArgumentTypeError(f"no kind in '{text}'")
    return result

def _unique(values:list|None) -> list|None:
    """@private Drop repeated items of a selection, keeping the first"""
    return list(dict.fromkeys(values)) if values else values

def _selection(parser:argparse.ArgumentParser,years:bool=True,kinds:list[str]|None=None,
        found:bool=False):
    """@private Options that select interconnection, states, years and kinds"""
    parser.add_argument("-i","--interconnection",metavar="IC",help="WECC, EAST (EASTERN), or ERCOT (TEXAS)")
    parser.add_argument("-s","--state",action="extend",type=_states,dest="states",metavar="ST",
        help="state abbreviations: ST, a list ST,ST or an alphabetical range ST-ST, e.g., CA,NV or AL-GA "
            "(repeat for several)")
    if years:
        parser.add_argument("-y","--year",action="extend",type=_years,dest="years",metavar="YEAR",
            help="data years: YEAR, a list YEAR,YEAR or a range YEAR-YEAR, e.g., 2018-2020,2024 "
                "(repeat for several; default "
                + ("every year found)" if found else "2018 to last year)"))
    parser.add_argument("-k","--kind",action="extend",type=_kinds,dest="kinds",metavar="KIND",
        help="data kinds: weather, loads, or weather,loads (repeat for several; default "
            + ("every kind found)" if found else f"{', '.join(kinds or KINDS)})"))

def _bucket(parser:argparse.ArgumentParser):
    """@private Bucket option"""
    parser.add_argument("-B","--bucket",metavar="NAME",
        help="archive S3 bucket (default ARCHIVE_BUCKET, else eudoxys-archive; region ARCHIVE_REGION)")

def _build(parser:argparse.ArgumentParser,kind:str):
    """@private Arguments of the weather and loads commands"""
    parser.add_argument("state",type=str.upper,help="state abbreviation, e.g., NY")
    parser.add_argument("year",type=int,help="data year, e.g., 2024")
    parser.add_argument("-r","--refresh",action="store_true",
        help="rebuild and rewrite files that already exist")
    parser.add_argument("-q","--quiet",action="store_true",
        help="do not report progress per county")
    parser.add_argument("-f","--folder",
        help=f"local {kind} folder (default archive/{kind}/ of the working copy)")

class _MainParser(argparse.ArgumentParser):
    """@private Main parser, whose help also lists the arguments and options
    of every command (those that every command accepts are listed once)"""

    def format_help(self) -> str:
        """Format the help of the main parser and of its commands"""
        # pylint: disable=protected-access
        common = {x for action in self._actions for x in action.option_strings}
        commands = next(x for x in self._actions if isinstance(x,argparse._SubParsersAction))
        epilog,self.epilog = self.epilog,None
        try:
            text = [super().format_help()]
        finally:
            self.epilog = epilog
        text.append("options of each command (besides the options above, which every command "
            "accepts except --version):\n")
        for sub in commands.choices.values():
            actions = [x for x in sub._actions if not common.intersection(x.option_strings)]
            formatter = sub._get_formatter()
            formatter.add_usage(None,actions,[],prefix="")
            formatter.start_section(None)
            formatter.add_arguments(actions)
            formatter.end_section()
            text.append(formatter.format_help())
        formatter = self._get_formatter()
        formatter.add_text(epilog)
        text.append(formatter.format_help())
        return "\n".join(text)

def parser() -> argparse.ArgumentParser:
    """Get the command line parser

    Returns
    -------

      - `argparse.ArgumentParser`: the parser of `main()`
    """
    common = _common()
    main_parser = _MainParser(prog="archive",parents=[common],
        description="Create, maintain, and update the Eudoxys US load and weather archive",
        epilog="See https://www.eudoxys.com/archive for full documentation.")
    main_parser.add_argument("--version",action="version",
        version=f"%(prog)s {sys.modules[__package__].__version__}")
    commands = main_parser.add_subparsers(dest="command",required=True,metavar="COMMAND",
        parser_class=argparse.ArgumentParser)

    sub = commands.add_parser("states",parents=[common],help="list the states in the archive",
        description="List the states (and their counties) of an interconnection")
    sub.add_argument("-i","--interconnection",metavar="IC",help="WECC, EAST (EASTERN), or ERCOT (TEXAS)")
    sub.add_argument("-c","--counties",action="store_true",help="list counties as well")
    sub.add_argument("--write",metavar="FILE",help="write the county index CSV to FILE")

    sub = commands.add_parser("status",parents=[common],help="compare the archive with the required files",
        description="Count (or list) the required files missing from the archive")
    _selection(sub)
    _bucket(sub)
    sub.add_argument("-m","--missing",action="store_true",help="list the missing files")

    for kind in ["weather","loads"]:
        sub = commands.add_parser(kind,parents=[common],help=f"build county {kind.rstrip('s')} files of a state locally",
            description=f"Add or refresh the county {kind.rstrip('s')} files of a state and year in a local folder")
        _build(sub,kind)

    sub = commands.add_parser("clusters",parents=[common],help="compute the estimator clusters of an interconnection",
        description="Cluster the counties of an interconnection and update archive/clusters.csv")
    sub.add_argument("interconnection",help="EAST or ERCOT (WECC clusters come from eudoxys/wecc)")
    sub.add_argument("-K","--clusters",type=int,default=6,help="number of clusters (default 6)")
    sub.add_argument("-r","--refresh",action="store_true",help="rebuild the loads data of the counties")
    sub.add_argument("--output",help="clusters file to update (default archive/clusters.csv)")

    sub = commands.add_parser("push",parents=[common],help="upload local files to the archive",
        description="Upload local data files to the archive bucket (needs AWS credentials; never deletes)")
    sub.add_argument("paths",nargs="*",help="files or folders (default every file in the folder)")
    sub.add_argument("-f","--folder",help="local data folder holding weather/ and loads/ (default archive/)")
    _bucket(sub)
    sub.add_argument("-m","--message",help="description stored with the objects (default 'Update KIND ST')")
    sub.add_argument("-n","--dry-run",action="store_true",help="list what would be uploaded")

    sub = commands.add_parser("upload",parents=[common],help="upload local cache data to the archive",
        description="Upload the weather and load files of the local cache folder to the archive bucket "
            "(all states, years and kinds found unless selected; needs AWS credentials; never deletes)")
    _selection(sub,found=True)
    _bucket(sub)
    sub.add_argument("-C","--cachedir",help="cache folder (default the cache package folder)")
    sub.add_argument("-n","--dry-run",action="store_true",help="check and count what would be uploaded")

    sub = commands.add_parser("fix",parents=[common],help="repair local cache files that fail the CRC check",
        description="Find the cache files that fail their gzip CRC check (all states, years and kinds found "
            "unless selected) and replace each with a good copy from the archive, else from eudoxys/wecc, "
            "else (with --rebuild) a rebuilt one")
    _selection(sub,found=True)
    _bucket(sub)
    sub.add_argument("-C","--cachedir",help="cache folder (default the cache package folder)")
    sub.add_argument("--rebuild",action="store_true",
        help="rebuild from the sources (NSRDB, loads) when no good copy is archived")
    sub.add_argument("--remove",action="store_true",
        help="delete files that could not be repaired, so they are built again when next needed")
    sub.add_argument("-n","--dry-run",action="store_true",help="only list the damaged files")

    sub = commands.add_parser("import",parents=[common],help="copy files from eudoxys/wecc",
        description="Copy the archived files of eudoxys/wecc (read through the GitHub API) into the archive bucket "
            "(needs AWS credentials)")
    _selection(sub,years=False)
    _bucket(sub)
    sub.add_argument("--no-package-files",action="store_true",help="skip the package-wide loads files")
    sub.add_argument("-r","--refresh",action="store_true",
        help="copy every selected file, not only those missing from the archive (identical files are not uploaded)")
    sub.add_argument("-n","--dry-run",action="store_true",help="count what would be copied")

    sub = commands.add_parser("update",parents=[common],help="build and upload missing files",
        description="For each selected state: find missing files, build them, and upload them")
    _selection(sub,kinds=["weather"])
    _bucket(sub)
    sub.add_argument("-r","--refresh",action="store_true",help="rebuild and upload every selected file")
    sub.add_argument("-f","--folder",help="local work folder (default a temporary folder)")
    sub.add_argument("-n","--dry-run",action="store_true",help="report the files missing and the files to build only")

    sub = commands.add_parser("get",parents=[common],help="download one archived file",
        description="Download one archived file from the archive bucket (no credentials needed)")
    sub.add_argument("path",help="PACKAGE/PATH, e.g., weather/NV/Clark/W_2020.csv.gz")
    _bucket(sub)
    sub.add_argument("-o","--output",help="output file (default the file name)")

    return main_parser

def main(argv:list[str]|None=None) -> int:
    """Command line entry point

    Arguments
    ---------

      - `argv`: command line arguments (default `sys.argv[1:]`)

    Returns
    -------

      - `int`: exit code (0 on success, 1 on failure, including any county
        that failed to build, 130 when interrupted)

    Without `-d|--debug`, an exception prints only its message, as
    `ERROR [archive]: MESSAGE` on standard error, and returns 1. With it,
    the exception is raised again, so its traceback is shown, and the
    traceback of each county that fails to build is logged.
    """
    args = parser().parse_args(argv)
    for name in ["states","years","kinds"]:
        if hasattr(args,name):
            setattr(args,name,_unique(getattr(args,name)))
    debug = getattr(args,"debug",False)

    logging.basicConfig(level=logging.DEBUG if debug else logging.WARNING,format="%(message)s")
    if not getattr(args,"warning",False):
        warnings.simplefilter("ignore")

    try:
        if debug:
            _verbose(logging.DEBUG)
        elif getattr(args,"verbose",False):
            _verbose()
        return _run(args,debug)
    except KeyboardInterrupt:
        if debug:
            raise
        print("ERROR [archive]: interrupted",file=sys.stderr)
        return 130
    except Exception as err: # pylint: disable=broad-exception-caught
        if debug:
            raise
        print(f"ERROR [archive]: {message(err)}",file=sys.stderr)
        return 1

def message(err:BaseException) -> str:
    """Get the one-line message of an exception

    Arguments
    ---------

      - `err`: exception

    Returns
    -------

      - `str`: the exception's whole message on one line (line breaks and
        runs of spaces become single spaces), or its type name when the
        message is empty
    """
    text = str(err.args[0]) if isinstance(err,KeyError) and err.args else str(err)
    return " ".join(text.split()) or type(err).__name__

def _selected(args:argparse.Namespace) -> str:
    """@private Describe the selection options given, for messages"""
    parts = []
    if getattr(args,"interconnection",None):
        parts.append(f"interconnection {args.interconnection}")
    for name in ["states","years","kinds"]:
        if getattr(args,name,None):
            parts.append(f"{name[:-1]} {', '.join(str(x) for x in getattr(args,name))}")
    return f" for {'; '.join(parts)}" if parts else ""

def _run(args:argparse.Namespace,debug:bool) -> int: # pylint: disable=too-many-return-statements,too-many-branches
    """@private Run a parsed command"""
    # pylint: disable=import-outside-toplevel
    import pandas as pd
    from archive import regions, remote
    from archive.storage import Bucket
    bucket = Bucket(getattr(args,"bucket",None))

    match args.command:

        case "states":
            data = regions.index()
            if args.interconnection:
                states = regions.states(args.interconnection)
                data = data[data.ST.isin(states)]
            if args.write:
                data.to_csv(args.write,index=False)
                return 0
            if args.counties:
                print(data.to_string(index=False))
            else:
                print(" ".join(sorted(set(data.ST))))
            return 0

        case "status":
            data = remote.status(args.interconnection,args.states,args.years,args.kinds,bucket)
            if args.missing:
                for path in data.path[~data.exists]:
                    print(path)
                return 0
            summary = data.groupby(["state","kind","year"]).exists.agg(["size","sum"])
            summary = pd.DataFrame({"required":summary["size"],"missing":summary["size"]-summary["sum"]})
            print(summary.reset_index().to_string(index=False))
            return 0

        case "weather" | "loads":
            if args.command == "weather":
                from archive import weather as module
            else:
                from archive import loads as module
            if not args.quiet and not debug and not getattr(args,"verbose",False):
                logging.getLogger(module.__file__).setLevel(logging.INFO)
            summary = module.update(args.state,args.year,refresh=args.refresh,folder=args.folder)
            counts = summary.status.value_counts()
            print(f"{args.state} {args.year}: "
                + ", ".join(f"{counts[x]} {x}" for x in module.STATUS if x in counts))
            failed = summary[summary.status=="failed"]
            for county,row in failed.iterrows():
                print(f"ERROR [archive]: {args.state} {county} {args.year}: {row.message}",file=sys.stderr)
            return 1 if len(failed) else 0

        case "clusters":
            from archive import clusters
            name = regions.interconnection_name(args.interconnection)
            if name == "WECC":
                raise ValueError("WECC clusters come from eudoxys/wecc; use EAST or ERCOT")
            output = args.output or os.path.join(os.path.dirname(__file__),"clusters.csv")
            data = clusters.clusters(name,args.clusters,args.refresh)
            clusters.merge(data,output)
            print(data.medoid.value_counts().to_string())
            return 0

        case "push":
            data = remote.push(args.folder,args.paths,args.message,bucket,dry_run=args.dry_run)
            if not len(data):
                print(f"no data files to push in {os.path.abspath(args.folder or remote.DATADIR)}"
                    + (f" matching {' '.join(args.paths)}" if args.paths else "")
                    + " (expected weather/ST/COUNTY/*.csv.gz or loads/... below that folder)")
            else:
                print(data.to_string(index=False))
            return 0

        case "upload":
            data = remote.upload(args.interconnection,args.states,args.years,args.kinds,
                args.cachedir,bucket,dry_run=args.dry_run)
            if not len(data):
                print(f"no cache files to upload in {args.cachedir or remote.cachedir()}{_selected(args)}")
            else:
                print(data.drop(columns="errors").to_string(index=False))
            for error in [x for y in data.errors for x in y]:
                print(f"ERROR [archive]: {error}",file=sys.stderr)
            return 1 if data.invalid.sum() else 0

        case "fix":
            data = remote.fix(args.interconnection,args.states,args.years,args.kinds,
                args.cachedir,rebuild=args.rebuild,remove=args.remove,bucket=bucket,dry_run=args.dry_run)
            if not len(data):
                print(f"no damaged cache files found in {args.cachedir or remote.cachedir()}{_selected(args)}")
                return 0
            for row in data.itertuples():
                print(f"{row.file}: {row.problem}: {row.action}")
            for row in data[data.action.isin(["unrepaired","damaged"])].itertuples():
                print(f"ERROR [archive]: {row.file}: {row.problem}"
                    + (f" ({row.message})" if row.message else ""),file=sys.stderr)
            return 1 if data.action.isin(["unrepaired","damaged"]).any() else 0

        case "import":
            data = remote.copy(args.interconnection,args.states,args.kinds,bucket,
                package_files=not args.no_package_files,refresh=args.refresh,dry_run=args.dry_run)
            if not len(data):
                print(f"no files to import from eudoxys/wecc{_selected(args)}")
            else:
                print(data.to_string(index=False))
            return 0

        case "update":
            data = remote.update(args.interconnection,args.states,args.years,args.kinds,
                args.refresh,bucket,folder=args.folder,dry_run=args.dry_run)
            print(data.drop(columns="errors",errors="ignore").to_string(index=False))
            for error in [x for y in data.get("errors",[]) for x in y]:
                print(f"ERROR [archive]: {error}",file=sys.stderr)
            return 1 if data.failed.sum() else 0

        case "get":
            path = args.path.strip("/")
            if not path.startswith(remote.ROOT+"/"):
                path = f"{remote.ROOT}/{path}"
            data = bucket.get(path)
            if data is None:
                raise FileNotFoundError(f"{bucket.url(path)} is not in the archive bucket {bucket.name}; "
                    "see `archive status --missing` for what the archive lacks")
            with open(args.output or os.path.basename(path),"wb") as fh:
                fh.write(data)
            return 0

    raise ValueError(f"command {args.command} not implemented") # pragma: no cover

if __name__ == "__main__":
    sys.exit(main())
