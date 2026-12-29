"""Archive status, upload, import and update

Compares the files in the archive bucket with the files each county
requires, uploads files built locally, copies files from `eudoxys/wecc`,
and runs the whole update (status, build, upload) state by state. The data
are in the S3 bucket of `archive.storage.Bucket` (`DESIGN.md` decision
20): reads are anonymous, uploads need AWS credentials and never delete
files (decision 8). `eudoxys/wecc` is read through the GitHub REST API
(`archive.github.Repo`, decision 6).

Examples
--------

Which 2024 weather files are missing in Nevada (no credentials needed):

    from archive import remote
    data = remote.status(states=["NV"],years=[2024],kinds=["weather"])
    print(data[~data.exists])

Upload the files built locally with `archive weather NV 2025`:

    remote.push()

Add the missing 2025 weather files of the ERCOT states and upload them:

    remote.update(interconnection="ERCOT",years=[2025],kinds=["weather"])

Caveats
-------

  - `status()` lists each state folder with one S3 listing per package
    and state (one request per 1000 files).

  - Uploads skip files whose MD5 matches the object's ETag, so re-running
    an upload is cheap.

  - `copy()` copies only the files missing from the bucket (all of them
    with `refresh`, still skipping identical contents), so re-running an
    import is cheap.
"""

import io
import os
import re
import gzip
import zlib
import logging
import tempfile
import datetime as dt

import pandas as pd

from archive import regions
from archive.github import Repo
from archive.storage import Bucket, md5

_logger = logging.getLogger(__file__)

ROOT = "archive"
"""Root of the paths of archived files (`archive/{package}/{path}`, the
object key `{package}/{path}` in the bucket)"""

DATADIR = os.path.dirname(__file__)
"""Default local data folder, holding `weather/` and `loads/` (the
`archive/` folder of a working copy)"""

KINDS = ["weather","loads"]
"""Archived packages (`cache` package names)"""

FIRST_MAINTAINED_YEAR = 2018
"""First year `update()` maintains by default (`DESIGN.md` decision 10)"""

SOURCE = ("eudoxys","wecc","wecc")
"""Owner, name and data folder of the repository `copy()` imports from"""

IMPORT_PATTERNS = {
    "weather": [r"[^/]+/W_\d{4}\.csv\.gz"],
    "loads": [
        r"[^/]+/(R|C|T_elec_1h_sectors|T_elec_1h_training)\.csv\.gz",
        r"[^/]+/Estimate_[0-9-]+\.csv\.gz",
        r"units\.csv\.gz",
        r"MWH_[0-9-]+\.csv",
        r"CF_[0-9-]+\.csv",
        r"T_[0-9-]+_None_1MS\.csv\.gz",
        ],
    }
"""Files of a state folder `copy()` imports, by package, as regular
expressions on the path below `ST/` (`DESIGN.md` decision 13)"""

PACKAGE_FILES = [r"industry\.csv\.gz",r"agriculture\.csv\.gz",r"floorarea(_region\d)?_\d{4}\.csv\.gz"]
"""Package-wide `loads` files `copy()` imports, as regular expressions"""

def last_year() -> int:
    """Get the last complete year

    Returns
    -------

      - `int`: last calendar year (NSRDB may not have published it yet)
    """
    return dt.date.today().year - 1

def _select_states(interconnection:str|None,states:list[str]|None) -> list[str]:
    """@private States selected by interconnection and/or list"""
    selected = regions.states(interconnection)
    if states:
        states = [x.upper() for x in states]
        for state in states:
            regions.counties(state) # raises ValueError if not in scope
        selected = [x for x in selected if x in states]
    return selected

def required(state:str,year:int,kind:str) -> list[tuple[str,str]]:
    """List the files a state requires for a year

    Arguments
    ---------

      - `state`: state abbreviation

      - `year`: data year

      - `kind`: `weather` or `loads`

    Returns
    -------

      - `list[tuple[str,str]]`: `(county,path)` of each required file, where
        `path` is the file's archive path (`archive/{kind}/...`)
    """
    if kind not in KINDS:
        raise ValueError(f"{kind=} is not valid (valid kinds are {', '.join(KINDS)})")
    result = []
    for county in regions.counties(state):
        folder = f"{ROOT}/{kind}/{state}/{county.replace(' ','_')}"
        if kind == "weather":
            result.append((county,f"{folder}/W_{year}.csv.gz"))
        else:
            from archive import loads # pylint: disable=import-outside-toplevel
            result.extend((county,f"{folder}/{x}") for x in loads.files(state,county,year))
    return result

def status( # pylint: disable=too-many-arguments
        interconnection:str|None=None,
        states:list[str]|None=None,
        years:list[int]|None=None,
        kinds:list[str]|None=None,
        bucket:Bucket|None=None,
        ) -> pd.DataFrame:
    """Compare the archive with the files the selected counties require

    Arguments
    ---------

      - `interconnection`: select the states of this interconnection

      - `states`: select these states (default all, or all of
        `interconnection`)

      - `years`: data years (default `FIRST_MAINTAINED_YEAR` to
        `last_year()`)

      - `kinds`: packages (default `KINDS`)

      - `bucket`: archive bucket (default `Bucket()`)

    Returns
    -------

      - `pandas.DataFrame`: one row per required file with the columns
        `state`, `county`, `kind`, `year`, `path`, and `exists`
    """
    bucket = bucket or Bucket()
    years = years or list(range(FIRST_MAINTAINED_YEAR,last_year()+1))
    kinds = kinds or KINDS
    rows = []
    for state in _select_states(interconnection,states):
        for kind in kinds:
            _logger.info(f"checking {kind} {state} in {bucket}")
            found = bucket.list_files(f"{ROOT}/{kind}/{state}")
            for year in years:
                for county,path in required(state,year,kind):
                    rows.append([state,county,kind,year,path,path in found])
    return pd.DataFrame(rows,columns=["state","county","kind","year","path","exists"])

def local_files(folder:str|None=None,paths:list[str]|None=None) -> dict[str,str]:
    """Find local data files to upload

    Arguments
    ---------

      - `folder`: local data folder holding `weather/` and `loads/`
        (default `DATADIR`)

      - `paths`: only these files or folders (absolute, or relative to
        `folder`)

    Returns
    -------

      - `dict[str,str]`: local path of each file, by archive path
        (`archive/{kind}/...`)
    """
    folder = os.path.abspath(folder or DATADIR)
    tops = [os.path.join(folder,x) for x in KINDS]
    if paths:
        tops = [x if os.path.isabs(x) else os.path.join(folder,x) for x in paths]
    result = {}
    for top in tops:
        if os.path.isfile(top):
            names = [top]
        else:
            names = [os.path.join(x,z) for x,_,y in os.walk(top) for z in y]
        for name in names:
            rel = os.path.relpath(name,folder).replace(os.sep,"/")
            if rel.split("/")[0] not in KINDS or not re.search(r"\.csv(\.gz)?$",rel):
                continue
            result[f"{ROOT}/{rel}"] = name
    return result

def _groups(files:dict[str,str|bytes]) -> dict[str,dict]:
    """@private Group files by `kind ST` (or `kind` for package-wide files)"""
    result = {}
    for path,item in sorted(files.items()):
        parts = path.split("/")
        key = " ".join(parts[1:3]) if len(parts) > 3 else parts[1]
        result.setdefault(key,{})[path] = item
    return result

def push(
        folder:str|None=None,
        paths:list[str]|None=None,
        message:str|None=None,
        bucket:Bucket|None=None,
        dry_run:bool=False,
        ) -> pd.DataFrame:
    """Upload local data files to the archive, by kind and state

    Arguments
    ---------

      - `folder`: local data folder (default `DATADIR`)

      - `paths`: only these files or folders (see `local_files()`)

      - `message`: description stored with the objects (default
        `Update KIND ST`)

      - `bucket`: archive bucket (default `Bucket()`)

      - `dry_run`: list what would be uploaded without uploading

    Returns
    -------

      - `pandas.DataFrame`: one row per kind and state with the columns
        `group`, `files` (local files found), and `uploaded` (files whose
        contents were new or changed; 0 with `dry_run`)

    Files already in the bucket with the same contents are not uploaded,
    and no file is ever deleted (`DESIGN.md` decision 8).
    """
    bucket = bucket or Bucket()
    rows = []
    for group,files in _groups(local_files(folder,paths)).items():
        uploaded = 0
        if not dry_run:
            contents = {}
            for path,name in files.items():
                _logger.info(f"reading {name}")
                with open(name,"rb") as fh:
                    contents[path] = fh.read()
            uploaded = len(bucket.push(contents,message or f"Update {group}"))
            _logger.info(f"{group}: {len(files)} files, {uploaded} uploaded")
        rows.append([group,len(files),uploaded])
    return pd.DataFrame(rows,columns=["group","files","uploaded"])

def copy( # pylint: disable=too-many-arguments,too-many-locals
        interconnection:str|None=None,
        states:list[str]|None=None,
        kinds:list[str]|None=None,
        bucket:Bucket|None=None,
        source:Repo|None=None,
        package_files:bool=True,
        refresh:bool=False,
        dry_run:bool=False,
        ) -> pd.DataFrame:
    """Import files from `eudoxys/wecc` (`DESIGN.md` decision 13)

    Arguments
    ---------

      - `interconnection`: select the states of this interconnection

      - `states`: select these states (default every state the source has)

      - `kinds`: packages (default `KINDS`)

      - `bucket`: archive bucket (default `Bucket()`)

      - `source`: source repository (default `Repo(*SOURCE[:2])`)

      - `package_files`: also import the package-wide `loads` files

      - `refresh`: download every selected file, not only those missing
        from the bucket (identical contents are still not uploaded)

      - `dry_run`: list what would be copied without copying

    Returns
    -------

      - `pandas.DataFrame`: one row per kind and state with the columns
        `group`, `files` (source files selected), `copied` (files
        downloaded from the source: those missing from the bucket, or all
        of them with `refresh`; 0 with `dry_run`), `missing` (files not in
        the bucket), and `uploaded` (files new or changed in the bucket)

    Weather files that break their contract, such as those made before wind
    speed was added (`DESIGN.md` decision 4b), are reported in a warning and
    not uploaded.
    """
    from archive._validate.contracts import check # pylint: disable=import-outside-toplevel
    bucket = bucket or Bucket()
    source = source or Repo(*SOURCE[:2])
    folder = SOURCE[2]
    kinds = kinds or KINDS
    selected = set(_select_states(interconnection,states))
    rows = []

    def transfer(group,paths,folder):
        found = bucket.list_files(folder,recursive=" " in group)
        missing = {x:y for x,y in paths.items() if x not in found}
        todo = paths if refresh else missing
        copied = uploaded = 0
        if todo and not dry_run:
            contents = {}
            for path,src in todo.items():
                _logger.info(f"copying {source.owner}/{source.name}/{src} to {path}")
                data = source.get(src)
                if data is None:
                    raise RuntimeError(f"{source.owner}/{source.name} lists {src} but it could not be read "
                        "(it may have been removed since the listing; run the import again)")
                copied += 1
                if path.startswith(f"{ROOT}/weather/"):
                    try:
                        check(path,data)
                    except ValueError as err: # e.g., made before wind speed was added (decision 4b)
                        _logger.warning(f"not importing {err}")
                        continue
                contents[path] = data
            uploaded = len(bucket.push(contents,f"Import {group} from {source.owner}/{source.name}"))
        rows.append([group,len(paths),copied,len(missing),uploaded])
        _logger.info(f"{group}: {len(paths)} files, {len(missing)} missing, {copied} copied, {uploaded} uploaded")

    for kind in kinds:
        tops = source.list_files(f"{folder}/{kind}")
        states_found = sorted({x.split("/")[2] for x in tops if x.count("/") >= 4})
        for state in [x for x in states_found if x in selected]:
            prefix = f"{folder}/{kind}/{state}/"
            paths = {}
            for path in tops:
                if path.startswith(prefix) and any(re.fullmatch(x,path[len(prefix):])
                        for x in IMPORT_PATTERNS[kind]):
                    paths[f"{ROOT}/{kind}/{state}/{path[len(prefix):]}"] = path
            if paths:
                transfer(f"{kind} {state}",paths,f"{ROOT}/{kind}/{state}")
        if kind == "loads" and package_files:
            prefix = f"{folder}/loads/"
            paths = {f"{ROOT}/loads/{x[len(prefix):]}":x for x in tops
                if x.startswith(prefix) and any(re.fullmatch(z,x[len(prefix):]) for z in PACKAGE_FILES)}
            if paths:
                transfer("loads",paths,f"{ROOT}/loads")
    return pd.DataFrame(rows,columns=["group","files","copied","missing","uploaded"])

def update( # pylint: disable=too-many-arguments,too-many-locals,too-many-branches,too-many-statements
        interconnection:str|None=None,
        states:list[str]|None=None,
        years:list[int]|None=None,
        kinds:list[str]|None=None,
        refresh:bool=False,
        bucket:Bucket|None=None,
        folder:str|None=None,
        dry_run:bool=False,
        ) -> pd.DataFrame:
    """Build and upload the missing files of the selected states

    Arguments
    ---------

      - `interconnection`, `states`, `years`, `kinds`: selection, as for
        `status()` (default kinds: `weather` only, decision 15)

      - `refresh`: rebuild and upload every selected file, not only the
        missing ones

      - `bucket`: archive bucket (default `Bucket()`)

      - `folder`: local work folder (default a temporary folder)

      - `dry_run`: report what is missing and what would be built, without
        building or uploading

    Returns
    -------

      - `pandas.DataFrame`: one row per state, kind and year with the
        columns `state`, `kind`, `year`, `missing` (files not in the
        bucket), `to_build` (files selected to build: the missing ones, or
        all required files with `refresh`), `built` and `failed` (counties),
        `uploaded` (files), and `errors` (one `ST COUNTY YEAR KIND: message`
        per county that failed to build)

    Counties are built one at a time, and each county's files are uploaded
    as soon as they are built, so an interrupted update keeps the counties
    already done, and running it again continues with the rest.
    """
    # pylint: disable=import-outside-toplevel
    from archive import weather as _weather
    from archive import loads as _loads
    bucket = bucket or Bucket()
    kinds = kinds or ["weather"]
    rows = []
    with tempfile.TemporaryDirectory(prefix="archive-") as tmp:
        work = folder or tmp
        for state in _select_states(interconnection,states):
            data = status(states=[state],years=years,kinds=kinds,bucket=bucket)
            for (kind,year),group in data.groupby(["kind","year"]):
                missing = int((~group.exists).sum())
                # only the counties with a missing file (all with refresh)
                todo = group if refresh else group[~group.exists]
                built = failed = uploaded = 0
                errors = []
                if len(todo) and not dry_run:
                    # one county at a time, each uploaded as soon as it is built
                    counties = list(dict.fromkeys(todo.county))
                    _logger.info(f"{state} {kind} {int(year)}: building {missing} missing files"
                        + (" (refreshing all)" if refresh else "") + f" of {len(counties)} counties")
                    module = _weather if kind == "weather" else _loads
                    for n,county in enumerate(counties,1):
                        summary = module.update(state,int(year),refresh=refresh,
                            folder=os.path.join(work,kind),only=[county])
                        row = summary.loc[county]
                        if row.status == "failed":
                            failed += 1
                            errors.append(f"{state} {county} {int(year)} {kind}: {row.message}")
                            _logger.info(f"[{n}/{len(counties)}] {state} {county} {int(year)} {kind} "
                                f"failed: {row.message}")
                            continue
                        built += int(row.status in ("added","refreshed"))
                        names = [x[len(ROOT)+1:] for x in todo.path[todo.county == county]]
                        names = [x for x in names if os.path.exists(os.path.join(work,x))]
                        done = 0
                        if names:
                            result = push(work,names,f"Update {kind} {state} {year}",bucket)
                            done = int(result.uploaded.sum())
                            uploaded += done
                        _logger.info(f"[{n}/{len(counties)}] {state} {county} {int(year)} {kind} "
                            f"{row.status}, {done} files uploaded")
                rows.append([state,kind,int(year),missing,len(todo),built,failed,uploaded,errors])
                _logger.info(f"{state} {kind} {year}: {missing} missing, {len(todo)} to build, {built} built, "
                    f"{failed} failed, {uploaded} uploaded")
    return pd.DataFrame(rows,columns=["state","kind","year","missing","to_build","built","failed","uploaded","errors"])

CACHE_FILES = {
    "weather": r"W_(?P<year>\d{4})\.csv\.gz",
    "loads": r"(?:(?:R|C|T_elec_1h_sectors|T_elec_1h_training)\.csv\.gz|Estimate_(?P<year>\d{4})\.csv\.gz)",
    }
"""County files of the `cache` folder that `upload()` archives, by kind, as
regular expressions on the file name (`DESIGN.md` decisions 4 and 5); the
reference load files are of `REFERENCE_YEAR`"""

REFERENCE_YEAR = 2018
"""Year of the reference load files (`R`, `C`, `T_elec_1h_sectors`, and
`T_elec_1h_training` from `eudoxys/wecc`)"""

def cachedir() -> str:
    """Get the local `cache` folder

    Returns
    -------

      - `str`: `cache.Cache.CACHEDIR` (set `ARCHIVE_CACHEDIR` in tests, or
        pass `-C|--cachedir` to `archive upload`)
    """
    from cache import Cache # pylint: disable=import-outside-toplevel
    return Cache.CACHEDIR

def _cache_scan( # pylint: disable=too-many-locals
        interconnection:str|None,
        states:list[str]|None,
        years:list[int]|None,
        kinds:list[str]|None,
        folder:str|None,
        ) -> list[tuple[str,str]]:
    """@private `(archive path, local path)` of every selected cache file,
    in every cache version, highest version first"""
    folder = folder or cachedir()
    kinds = kinds or KINDS
    for kind in kinds:
        if kind not in KINDS:
            raise ValueError(f"{kind=} is not valid (valid kinds are {', '.join(KINDS)})")
    if not os.path.isdir(folder):
        raise FileNotFoundError(f"cache folder {folder} does not exist (give the folder with -C|--cachedir)")
    selected = set(_select_states(interconnection,states))
    result = []
    for kind in kinds:
        top = os.path.join(folder,kind)
        versions = sorted((int(x) for x in os.listdir(top) if x.isdigit()),reverse=True) \
            if os.path.isdir(top) else []
        for version in versions:
            base = os.path.join(top,str(version))
            for state in sorted(x for x in os.listdir(base) if x in selected):
                counties = {x.replace(" ","_") for x in regions.counties(state)}
                for county in sorted(os.listdir(os.path.join(base,state))):
                    path = os.path.join(base,state,county)
                    if county not in counties or not os.path.isdir(path):
                        continue
                    for name in sorted(os.listdir(path)):
                        match = re.fullmatch(CACHE_FILES[kind],name)
                        if not match:
                            continue
                        year = int(match["year"]) if match["year"] else REFERENCE_YEAR
                        if years and year not in years:
                            continue
                        result.append((f"{ROOT}/{kind}/{state}/{county}/{name}",os.path.join(path,name)))
    return result

def cache_files(
        interconnection:str|None=None,
        states:list[str]|None=None,
        years:list[int]|None=None,
        kinds:list[str]|None=None,
        folder:str|None=None,
        ) -> dict[str,str]:
    """Find the archivable files in the local `cache` folder

    Arguments
    ---------

      - `interconnection`: only the states of this interconnection

      - `states`: only these states (default every state found)

      - `years`: only these years (default every year found)

      - `kinds`: only these kinds (default `KINDS`)

      - `folder`: `cache` folder (default `cachedir()`)

    Returns
    -------

      - `dict[str,str]`: local path of each file, by its archive path
        (`archive/{kind}/ST/COUNTY/NAME`)

    The `cache` folder holds `{kind}/{version}/ST/COUNTY/NAME`. When a file
    is in several cache versions, the highest version is used. Only the
    county files of `CACHE_FILES` of states and counties in the archive are
    returned; raw building type files, state files, and other years are
    left out.
    """
    result = {}
    for path,name in _cache_scan(interconnection,states,years,kinds,folder):
        result.setdefault(path,name)
    return dict(sorted(result.items()))

def upload( # pylint: disable=too-many-arguments,too-many-locals
        interconnection:str|None=None,
        states:list[str]|None=None,
        years:list[int]|None=None,
        kinds:list[str]|None=None,
        folder:str|None=None,
        bucket:Bucket|None=None,
        dry_run:bool=False,
        ) -> pd.DataFrame:
    """Upload local `cache` data to the archive, by kind and state

    Arguments
    ---------

      - `interconnection`, `states`, `years`, `kinds`: selection (default
        everything found in the cache; see `cache_files()`)

      - `folder`: `cache` folder (default `cachedir()`)

      - `bucket`: archive bucket (default `Bucket()`)

      - `dry_run`: check the files and report what would be uploaded
        without uploading

    Returns
    -------

      - `pandas.DataFrame`: one row per kind and state with the columns
        `group`, `files` (files found), `invalid` (files that break their
        contract, e.g., a gzip CRC check failure, and are not uploaded),
        `uploaded` (files new or changed in the bucket; 0 with `dry_run`), and
        `errors` (one message per invalid file, naming the local file and
        what is wrong with it)

    Every file is checked with `archive._validate.contracts.check` before
    it is uploaded; files already in the bucket with the same contents are
    not uploaded, and no file is deleted (`DESIGN.md` decision 8).
    """
    from archive._validate.contracts import check # pylint: disable=import-outside-toplevel
    bucket = bucket or Bucket()
    rows = []
    for group,files in _groups(cache_files(interconnection,states,years,kinds,folder)).items():
        contents = {}
        errors = []
        for path,name in files.items():
            _logger.info(f"reading {name}")
            with open(name,"rb") as fh:
                data = fh.read()
            try:
                check(path,data)
            except ValueError as err:
                errors.append(f"{name}: {err}")
                _logger.info(f"not uploading {name}: {err}")
                continue
            contents[path] = data
        invalid = len(errors)
        uploaded = 0
        if contents and not dry_run:
            uploaded = len(bucket.push(contents,f"Upload {group} from cache"))
        rows.append([group,len(files),invalid,uploaded,errors])
        _logger.info(f"{group}: {len(files)} files, {invalid} invalid, {uploaded} uploaded")
    return pd.DataFrame(rows,columns=["group","files","invalid","uploaded","errors"])

FIX_ACTIONS = ["archive","wecc","rebuilt","removed","unrepaired","damaged"]
"""Outcomes of a damaged file reported by `fix()`: replaced by the archive's
copy, by the `eudoxys/wecc` copy, rebuilt from the sources, removed, left
as is (no good copy found), or only found damaged (`dry_run`)"""

def gzip_error(data:bytes) -> str|None:
    """Test the gzip integrity of file contents

    Arguments
    ---------

      - `data`: contents of a `.gz` file

    Returns
    -------

      - `str|None`: what is wrong (e.g., `CRC check failed 0x... != 0x...`,
        truncated or not gzip), or `None` if the contents decompress
    """
    if data[:2] != b"\x1f\x8b":
        return "not a gzip file"
    try:
        gzip.decompress(data)
    except (OSError,EOFError,zlib.error) as err:
        return str(err) or type(err).__name__
    return None

def _gz(text:bytes) -> bytes:
    """@private Gzip without a timestamp (identical data gives identical bytes)"""
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer,mode="wb",mtime=0,filename="") as fh:
        fh.write(text)
    return buffer.getvalue()

def _rebuild(path:str) -> bytes:
    """@private Rebuild an archived county file from its sources

    `path` is the repository path `archive/{kind}/ST/COUNTY/NAME`; weather is
    downloaded again from NSRDB, reference loads and estimates are rebuilt
    with `loads` (NSRDB credentials needed).
    """
    # pylint: disable=import-outside-toplevel,protected-access
    from archive import weather as _weather, loads as _loads
    _,kind,state,county,name = path.split("/")
    county = county.replace("_"," ")
    if kind == "weather":
        year = int(name[2:6])
        _weather._check_credentials()
        data = _weather._weather.Weather(state,county,year,refresh=True)
        frame = pd.DataFrame(data)
        frame.index.name = "timestamp"
        return _gz(frame.to_csv(index=True,header=True).encode())
    _weather._check_credentials()
    if name in _loads.REFERENCE_FILES: # a legacy file cannot be rebuilt
        return _gz(_loads._reference(state,county,refresh=True)[name])
    year = int(name[len("Estimate_"):len("Estimate_")+4])
    harmonic = _loads.harmonics(state,county)
    if harmonic is None:
        raise ValueError(f"{county} {state} has no cluster medoid, so no estimate")
    frame = _loads._estimate(state,county,year,harmonic,refresh=True)
    frame.index.name = "timestamp"
    return _gz(frame.to_csv(index=True,header=True).encode())

def _replace(name:str,data:bytes):
    """@private Replace a local file atomically"""
    fd,tmp = tempfile.mkstemp(dir=os.path.dirname(name),prefix=".fix-")
    try:
        with os.fdopen(fd,"wb") as fh:
            fh.write(data)
        os.replace(tmp,name)
    except BaseException:
        os.remove(tmp)
        raise

def fix( # pylint: disable=too-many-arguments,too-many-locals,too-many-branches
        interconnection:str|None=None,
        states:list[str]|None=None,
        years:list[int]|None=None,
        kinds:list[str]|None=None,
        folder:str|None=None,
        rebuild:bool=False,
        remove:bool=False,
        bucket:Bucket|None=None,
        source:Repo|None=None,
        dry_run:bool=False,
        ) -> pd.DataFrame:
    """Repair the local `cache` files that fail their gzip CRC check

    Arguments
    ---------

      - `interconnection`, `states`, `years`, `kinds`: selection, as for
        `upload()` (default everything found in the cache, in every cache
        version)

      - `folder`: `cache` folder (default `cachedir()`)

      - `rebuild`: rebuild a file from its sources (NSRDB, `loads`) when
        neither the archive nor `eudoxys/wecc` has a good copy

      - `remove`: delete a file that could not be repaired, so the package
        that uses it builds it again the next time it is needed

      - `bucket`: archive bucket (default `Bucket()`)

      - `source`: fallback repository (default `eudoxys/wecc`)

      - `dry_run`: only find and report the damaged files

    Returns
    -------

      - `pandas.DataFrame`: one row per damaged file with the columns
        `file` (local path), `problem` (what the gzip check found),
        `action` (one of `FIX_ACTIONS`), and `message`

    A damaged file is replaced, atomically, by the first good copy found:
    the archive's copy, then the copy in `eudoxys/wecc`, then
    (with `rebuild`) a rebuilt one. A copy is good when it passes its file
    contract (`archive._validate.contracts.check`), which includes the gzip
    check. Files that pass the gzip check are not touched.
    """
    from archive._validate.contracts import check # pylint: disable=import-outside-toplevel
    bucket = bucket or Bucket()
    source = source or Repo(*SOURCE[:2])
    rows = []
    for path,name in _cache_scan(interconnection,states,years,kinds,folder):
        with open(name,"rb") as fh:
            problem = gzip_error(fh.read())
        if problem is None:
            _logger.debug(f"{name} ok")
            continue
        _logger.info(f"{name} is damaged ({problem})")
        if dry_run:
            rows.append([name,problem,"damaged",None])
            continue
        action,message = "unrepaired",[]
        candidates = [("archive",lambda p=path:bucket.get(p)),
            ("wecc",lambda p=path:source.get(SOURCE[2]+p[len(ROOT):]))]
        if rebuild:
            candidates.append(("rebuilt",lambda p=path:_rebuild(p)))
        for label,get in candidates:
            try:
                data = get()
                if data is None:
                    message.append(f"{label}: not found")
                    continue
                check(path,data)
            except Exception as err: # pylint: disable=broad-exception-caught
                message.append(f"{label}: {str(err) or type(err).__name__}")
                continue
            _replace(name,data)
            action = label
            _logger.info(f"{name} replaced by the {label} copy")
            break
        if action == "unrepaired" and remove:
            os.remove(name)
            action = "removed"
            _logger.info(f"{name} removed")
        rows.append([name,problem,action,"; ".join(message) or None])
    return pd.DataFrame(rows,columns=["file","problem","action","message"])

def checksum(path:str) -> str:
    """Get the MD5 of a local file

    Arguments
    ---------

      - `path`: local file

    Returns
    -------

      - `str`: hex MD5, comparable with the `etag` of `Bucket.list_files()`
    """
    with open(path,"rb") as fh:
        return md5(fh.read())
