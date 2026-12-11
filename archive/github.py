"""GitHub REST API access to the archive repository

All access to files in GitHub repositories goes through the GitHub REST API
(`https://api.github.com`), never through `raw.githubusercontent.com` or a
clone (`DESIGN.md` decision 6):

  - files are read with the contents API and the raw media type
    (`Repo.get()`, `Repo.exists()`);

  - folders are listed with the git trees API (`Repo.list_files()`);

  - files are written with the git data API: blobs, a tree on the
    branch head's tree, a commit, and a non-forced ref update
    (`Repo.push()`), so files that are not pushed are never deleted
    (decision 8). Large pushes are committed in chunks of at most
    `CHUNK_FILES` files, so each tree stays within GitHub's limits.

Token
-----

The token is read from the environment variable `GITHUB_TOKEN`, else from
the file `~/.github/token` (decision 7). Reads work without one, at
GitHub's unauthenticated rate of 60 requests per hour; writes need a token
with contents write access. The token is sent only in the `Authorization`
header of requests to `API`, and is never logged or printed.

Errors
------

A failed request raises `GitHubError` with one line holding the method,
URL, status, GitHub's whole message (and documentation link), and, for
authorization failures (401, or 403/404 on a write), what to check: that a
token is set, which source it came from (`GITHUB_TOKEN` or the token file),
and that it has Contents read and write access to the repository.

Examples
--------

    from archive.github import Repo
    repo = Repo()                                  # eudoxys/archive
    data = repo.get("archive/weather/NV/Clark/W_2020.csv.gz")
    names = repo.list_files("archive/weather/NV") # {path: blob sha}
    repo.push({"archive/weather/NV/Clark/W_2025.csv.gz": b"..."},
        branch="archive-update",message="Update weather NV 2025")

Caveats
-------

  - `list_files()` uses one recursive trees call per folder; GitHub truncates
    those past 100,000 entries, which raises `GitHubError` rather than
    returning a partial list.

  - The contents API serves files up to 100 MB.

  - Requests that hit the rate limit wait until the limit resets when that
    is less than `MAX_WAIT` seconds away, otherwise raise `GitHubError`.
"""

import os
import re
import json
import time
import base64
import hashlib
import logging
import urllib.error
import urllib.parse
import urllib.request

_logger = logging.getLogger(__file__)

API = "https://api.github.com"
"""GitHub REST API root"""

OWNER = "eudoxys"
"""Default repository owner"""

NAME = "archive"
"""Default repository name"""

DEFAULT_BRANCH = "main"
"""Default branch read when no branch is given"""

TOKEN_ENV = "GITHUB_TOKEN"
"""Environment variable holding the GitHub token"""

TOKEN_FILE = os.path.join("~",".github","token")
"""File holding the GitHub token (used when `TOKEN_ENV` is not set)"""

TIMEOUT = 60
"""Timeout in seconds of each request"""

RETRIES = 4
"""Attempts of a request that fails with a network or server error"""

MAX_WAIT = 900
"""Longest wait in seconds for a rate limit to reset before giving up"""

CHUNK_FILES = 200
"""Most files in one commit of `Repo.push()`; a chunk whose tree GitHub
cannot build in time (422 "timed out") is split in half and retried"""

API_VERSION = "2022-11-28"
"""GitHub REST API version requested"""

class GitHubError(Exception):
    """GitHub API request failed"""

    def __init__(self,message:str,status:int|None=None):
        super().__init__(message)
        self.status = status
        """HTTP status code, or `None` for a network error"""

def token_source() -> str|None:
    """Get where the GitHub token comes from

    Returns
    -------

      - `str|None`: `"the GITHUB_TOKEN environment variable"`, the token
        file path, or `None` when there is no token (the token itself is
        never returned)
    """
    if os.environ.get(TOKEN_ENV,"").strip():
        return f"the {TOKEN_ENV} environment variable"
    path = os.path.expanduser(TOKEN_FILE)
    if os.path.exists(path):
        with open(path,encoding="utf-8") as fh:
            if fh.readline().strip():
                return path
    return None

def get_token() -> str|None:
    """Get the GitHub token

    Returns
    -------

      - `str|None`: the value of `TOKEN_ENV`, else the first line of
        `TOKEN_FILE`, else `None`
    """
    value = os.environ.get(TOKEN_ENV)
    if value and value.strip():
        return value.strip()
    path = os.path.expanduser(TOKEN_FILE)
    if os.path.exists(path):
        with open(path,encoding="utf-8") as fh:
            value = fh.readline().strip()
        return value or None
    return None

def _github_message(body:bytes) -> str:
    """@private One-line text of a GitHub error response body

    GitHub answers errors with JSON such as `{"message": "Bad credentials",
    "documentation_url": "...", "status": "401"}`; the message, any
    `errors` details, and the documentation URL are kept, on one line.
    """
    text = body.decode(errors="replace").strip()
    try:
        data = json.loads(text)
    except ValueError:
        return " ".join(text.split())[:1000] or "no message"
    if not isinstance(data,dict):
        return " ".join(text.split())[:1000]
    parts = [str(data.get("message") or "no message")]
    for error in data.get("errors") or []:
        parts.append(error.get("message") or error.get("code") or str(error) if isinstance(error,dict) else str(error))
    result = "; ".join(parts)
    if data.get("documentation_url"):
        result += f" (see {data['documentation_url']})"
    return result

def blob_sha(data:bytes) -> str:
    """Get the git blob SHA-1 of file contents

    Arguments
    ---------

      - `data`: file contents

    Returns
    -------

      - `str`: the SHA git (and GitHub) gives a blob with these contents,
        used to skip uploading files that are unchanged
    """
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

class Repo:
    """GitHub repository accessed through the REST API"""

    def __init__(self,
            owner:str=OWNER,
            name:str=NAME,
            token:str|None=None,
            api:str|None=None,
            ):
        """Construct a repository handle

        Arguments
        ---------

          - `owner`: repository owner

          - `name`: repository name

          - `token`: GitHub token (default from `get_token()`)

          - `api`: API root URL (default `API`; tests use a local server)
        """
        assert isinstance(owner,str) and owner, f"{owner=} must be a non-empty string"
        assert isinstance(name,str) and name, f"{name=} must be a non-empty string"
        self.owner = owner
        """Repository owner"""
        self.name = name
        """Repository name"""
        self.api = (api or API).rstrip("/")
        """API root URL"""
        self._token = token if token is not None else get_token()
        self._trees = {} # (ref,folder) -> {name:sha}, cleared by push()
        self._shas = {} # (commit,folder) -> tree sha (immutable)

    def __repr__(self):
        return f"Repo(owner='{self.owner}',name='{self.name}')"

    @property
    def authenticated(self) -> bool:
        """`True` if requests carry a token"""
        return bool(self._token)

    def _url(self,path:str,**query) -> str:
        url = f"{self.api}/repos/{self.owner}/{self.name}/{path}"
        query = {x:y for x,y in query.items() if y is not None}
        return url + ("?" + urllib.parse.urlencode(query) if query else "")

    def request(self,
            method:str,
            path:str,
            body:dict|None=None,
            raw:bool=False,
            **query,
            ) -> dict|list|bytes|None:
        """Send one API request

        Arguments
        ---------

          - `method`: HTTP method

          - `path`: path below `repos/OWNER/NAME/`

          - `body`: JSON body

          - `raw`: request the raw media type and return bytes

          - `**query`: query parameters (`None` values are left out)

        Returns
        -------

          - `dict|list|bytes|None`: decoded JSON, bytes when `raw`, or `None`
            when the resource does not exist (404)

        Exceptions
        ----------

          - `GitHubError`: any other failure after `RETRIES` attempts
        """
        url = self._url(path,**query)
        headers = {
            "Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": "eudoxys-archive",
            }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        for attempt in range(1,RETRIES+1):
            request = urllib.request.Request(url,data=data,headers=headers,method=method)
            try:
                with urllib.request.urlopen(request,timeout=TIMEOUT) as response:
                    content = response.read()
                _logger.debug(f"{method} {url} ok")
                if raw:
                    return content
                return json.loads(content) if content else {}
            except urllib.error.HTTPError as err:
                if err.code == 404 and method == "GET":
                    _logger.debug(f"{method} {url} not found")
                    return None
                wait = self._wait(err)
                if wait is not None and attempt < RETRIES:
                    _logger.info(f"GitHub API rate limit reached on {method} {url}; waiting {wait:.0f} s"
                        + ("" if self._token else f" (set {TOKEN_ENV} for a higher limit)"))
                    time.sleep(wait)
                    continue
                if err.code >= 500 and attempt < RETRIES:
                    time.sleep(2**attempt)
                    continue
                message = _github_message(err.read())
                raise GitHubError(f"{method} {url} failed ({err.code}): {message}{self._advice(err.code,method)}",
                    err.code) from None
            except (urllib.error.URLError,OSError) as err:
                if attempt < RETRIES:
                    time.sleep(2**attempt)
                    continue
                raise GitHubError(f"{method} {url} failed after {RETRIES} attempts: {err} "
                    "(check the network connection and any proxy settings)") from None
        raise GitHubError(f"{method} {url} failed") # pragma: no cover

    def _advice(self,status:int,method:str) -> str:
        """@private What to check after an authorization failure"""
        source = token_source() if self._token else None
        if status == 401:
            if not self._token:
                return (f"; no GitHub token was sent: set {TOKEN_ENV} or put a token in {TOKEN_FILE}")
            return (f"; GitHub rejected the token from {source or 'the caller'} (expired, revoked, or mistyped):"
                f" replace it, or set {TOKEN_ENV} or {TOKEN_FILE} to a valid token")
        if status in (403,404) and method != "GET":
            if not self._token:
                return (f"; writing to {self.owner}/{self.name} needs a token: set {TOKEN_ENV}"
                    f" or put a token in {TOKEN_FILE}")
            return (f"; the token from {source or 'the caller'} cannot write to {self.owner}/{self.name}:"
                " it needs Contents read and write access to that repository")
        if status == 403:
            return "; the token cannot read this repository, or the API rate limit was reached"
        return ""

    @staticmethod
    def _wait(err:urllib.error.HTTPError) -> float|None:
        """@private Seconds to wait before retrying a rate-limited request"""
        if err.code not in (403,429):
            return None
        headers = err.headers or {}
        if headers.get("Retry-After"):
            wait = float(headers["Retry-After"])
        elif headers.get("X-RateLimit-Remaining") == "0" and headers.get("X-RateLimit-Reset"):
            wait = float(headers["X-RateLimit-Reset"]) - time.time() + 1
        else:
            return None
        return max(wait,1.0) if wait <= MAX_WAIT else None

    # reading

    def get(self,path:str,branch:str|None=None) -> bytes|None:
        """Read a file

        Arguments
        ---------

          - `path`: file path in the repository

          - `branch`: branch, tag or commit (default: the default branch)

        Returns
        -------

          - `bytes|None`: file contents, or `None` if it does not exist
        """
        data = self.request("GET","contents/"+urllib.parse.quote(path),raw=True,ref=branch)
        if data is None:
            _logger.info(f"read {self.owner}/{self.name}/{path}: not found")
        else:
            _logger.info(f"read {self.owner}/{self.name}/{path} ({len(data)} bytes)")
        return data

    def exists(self,path:str,branch:str|None=None) -> bool:
        """Test whether a file exists, without downloading it

        Arguments
        ---------

          - `path`: file path in the repository

          - `branch`: branch, tag or commit (default: the default branch)

        Returns
        -------

          - `bool`: `True` if `path` is a file in the branch
        """
        folder,_,name = path.rpartition("/")
        return name in self._folder(folder,branch or DEFAULT_BRANCH)

    def _folder(self,folder:str,ref:str) -> dict[str,str]:
        """@private Blob SHA of the files directly in a folder, by name (cached per ref)"""
        key = (ref,folder)
        if key not in self._trees:
            tree = self._tree_sha(folder,ref)
            entries = {}
            if tree is not None:
                result = self.request("GET",f"git/trees/{tree}")
                entries = {x["path"]:x["sha"] for x in result["tree"] if x["type"] == "blob"}
            self._trees[key] = entries
        return self._trees[key]

    def files(self,folder:str,branch:str|None=None) -> dict[str,str]:
        """List the files directly in a folder (not in its subfolders)

        Arguments
        ---------

          - `folder`: folder path in the repository (`""` for the root)

          - `branch`: branch or commit SHA (default: the default branch)

        Returns
        -------

          - `dict[str,str]`: blob SHA of each file, by path from the
            repository root; empty if the folder does not exist
        """
        folder = folder.strip("/")
        prefix = folder + "/" if folder else ""
        return {prefix+x:y for x,y in self._folder(folder,branch or DEFAULT_BRANCH).items()}

    def head(self,branch:str=DEFAULT_BRANCH) -> str|None:
        """Get the commit SHA of a branch

        Returns
        -------

          - `str|None`: commit SHA, or `None` if the branch does not exist
        """
        ref = self.request("GET",f"git/ref/heads/{urllib.parse.quote(branch)}")
        return ref["object"]["sha"] if ref else None

    def _commit(self,ref:str) -> str:
        """@private Commit SHA of a branch name or commit SHA"""
        if re.fullmatch(r"[0-9a-f]{40}",ref):
            return ref
        commit = self.head(ref)
        if commit is None:
            raise GitHubError(f"branch {ref} not found in {self.owner}/{self.name} "
                "(check the -b|--branch option)",404)
        return commit

    def _tree_sha(self,folder:str,ref:str) -> str|None:
        """@private SHA of the tree of a folder at a branch or commit, by walking from the root"""
        commit = self._commit(ref)
        parts = [x for x in folder.split("/") if x]
        key = (commit,"")
        if key not in self._shas:
            self._shas[key] = self.request("GET",f"git/commits/{commit}")["tree"]["sha"]
        tree = self._shas[key]
        for n,part in enumerate(parts,1):
            key = (commit,"/".join(parts[:n]))
            if key not in self._shas:
                result = self.request("GET",f"git/trees/{tree}")
                for entry in result["tree"]:
                    if entry["type"] == "tree":
                        self._shas[(commit,"/".join(parts[:n-1]+[entry["path"]]))] = entry["sha"]
                if key not in self._shas:
                    return None
            tree = self._shas[key]
        return tree

    def list_files(self,folder:str,branch:str|None=None) -> dict[str,str]:
        """List every file below a folder

        Arguments
        ---------

          - `folder`: folder path in the repository (`""` for the root)

          - `branch`: branch or commit SHA (default: the default branch)

        Returns
        -------

          - `dict[str,str]`: blob SHA of each file, by path from the
            repository root; empty if the folder does not exist

        Exceptions
        ----------

          - `GitHubError`: GitHub truncated the listing
        """
        folder = folder.strip("/")
        tree = self._tree_sha(folder,branch or DEFAULT_BRANCH)
        if tree is None:
            return {}
        result = self.request("GET",f"git/trees/{tree}",recursive=1)
        if result.get("truncated"):
            raise GitHubError(f"GitHub truncated the listing of {self.owner}/{self.name}/{folder} at "
                f"{branch or DEFAULT_BRANCH} (over 100,000 entries or 7 MB); list a subfolder instead")
        prefix = folder + "/" if folder else ""
        found = {prefix+x["path"]:x["sha"] for x in result["tree"] if x["type"] == "blob"}
        _logger.info(f"listed {self.owner}/{self.name}/{folder}: {len(found)} files")
        return found

    # writing

    def branch(self,name:str,start:str=DEFAULT_BRANCH) -> str:
        """Create a branch if it does not exist

        Arguments
        ---------

          - `name`: branch to create

          - `start`: branch it starts from

        Returns
        -------

          - `str`: commit SHA of the branch head
        """
        sha = self.head(name)
        if sha is not None:
            return sha
        sha = self.head(start)
        if sha is None:
            raise GitHubError(f"branch {start} not found in {self.owner}/{self.name}; "
                f"cannot create branch {name} from it",404)
        self.request("POST","git/refs",{"ref":f"refs/heads/{name}","sha":sha})
        _logger.info(f"created branch {name} at {sha[:7]}")
        return sha

    def push(self, # pylint: disable=too-many-arguments
            files:dict[str,bytes],
            branch:str,
            message:str,
            start:str=DEFAULT_BRANCH,
            chunk:int|None=None,
            ) -> str|None:
        """Add or replace files, never deleting any, in commits of at most `chunk` files

        Arguments
        ---------

          - `files`: contents of each file, by path in the repository

          - `branch`: branch to commit to (created from `start` if needed)

          - `message`: commit message (with ` (part I of N)` appended when
            the files take more than one commit)

          - `start`: branch a new `branch` starts from

          - `chunk`: most files per commit (default `CHUNK_FILES`)

        Returns
        -------

          - `str|None`: SHA of the last new commit, or `None` if every file
            was already in the branch with the same contents (nothing
            pushed)

        Only new or changed files are sent. They are committed in chunks of
        at most `chunk` files, in path order, each moving the branch, so a
        push that fails part way keeps the chunks already committed and can
        simply be run again. A chunk whose tree GitHub cannot build in time
        (422 "timed out") is split in half and retried. The tree of each
        commit is built on the branch head's tree with only the files of
        the chunk, so every other file in the branch is kept (`DESIGN.md`
        decision 8). If the branch moves while pushing, the chunk is
        rebuilt on the new head (up to `RETRIES` times).
        """
        assert isinstance(files,dict), "files must be a dict of path:bytes"
        assert isinstance(message,str) and message, "message must be a non-empty string"
        chunk = chunk or CHUNK_FILES
        assert isinstance(chunk,int) and chunk > 0, "chunk must be a positive integer"
        self.branch(branch,start)
        shas = {path:blob_sha(data) for path,data in files.items()}
        remote = self._remote_shas(list(shas),self.head(branch))
        changed = {x:y for x,y in sorted(shas.items()) if remote.get(x) != y}
        if not changed:
            _logger.info(f"push to {branch}: {len(files)} files unchanged, nothing to commit")
            return None
        paths = list(changed)
        pending = [paths[x:x+chunk] for x in range(0,len(paths),chunk)]
        uploaded = set()
        commit = None
        done = pushed = 0
        while pending:
            part = pending.pop(0)
            total = done + 1 + len(pending)
            label = message if total == 1 else f"{message} (part {done+1} of {total})"
            try:
                result = self._push_chunk({x:files[x] for x in part},changed,branch,label,uploaded)
            except GitHubError as err:
                if err.status == 422 and "timed out" in str(err) and len(part) > 1:
                    half = len(part) // 2
                    _logger.info(f"push to {branch}: tree of {len(part)} files timed out, "
                        f"retrying as two commits of {half} and {len(part)-half} files")
                    pending[:0] = [part[:half],part[half:]]
                    continue
                if done:
                    raise GitHubError(f"{err} ({done} commits of {pushed} "
                        f"of {len(paths)} changed files were pushed to {branch} before this failure; "
                        "run the command again to push the rest)",err.status) from err
                raise
            commit = result or commit
            done += 1
            pushed += len(part)
        return commit

    def _push_chunk(self, # pylint: disable=too-many-arguments
            files:dict[str,bytes],
            shas:dict[str,str],
            branch:str,
            message:str,
            uploaded:set[str],
            ) -> str|None:
        """@private Commit one chunk of files on the branch head, retrying when
        the branch moves; returns the commit SHA, or `None` if nothing changed"""
        for _ in range(RETRIES):
            head = self.head(branch)
            base = self.request("GET",f"git/commits/{head}")["tree"]["sha"]
            for path,data in files.items():
                sha = shas[path]
                if sha not in uploaded:
                    _logger.info(f"uploading {path} ({len(data)} bytes)")
                    result = self.request("POST","git/blobs",{
                        "content":base64.b64encode(data).decode(),
                        "encoding":"base64",
                        })
                    if result["sha"] != sha:
                        raise GitHubError(f"blob of {path} stored as {result['sha']}, expected {sha}")
                    uploaded.add(sha)
            tree = self.request("POST","git/trees",{
                "base_tree":base,
                "tree":[{"path":x,"mode":"100644","type":"blob","sha":shas[x]} for x in sorted(files)],
                })["sha"]
            if tree == base:
                _logger.info(f"push to {branch}: {len(files)} files unchanged, nothing to commit")
                return None
            commit = self.request("POST","git/commits",{
                "message":message,"tree":tree,"parents":[head]})["sha"]
            try:
                self.request("PATCH",f"git/refs/heads/{urllib.parse.quote(branch)}",
                    {"sha":commit,"force":False})
            except GitHubError as err:
                if err.status == 422: # branch moved: rebuild on the new head
                    _logger.info(f"push to {branch}: branch moved, retrying on the new head")
                    self._trees.clear()
                    continue
                raise
            self._trees.clear()
            _logger.info(f"committed {len(files)} files to {branch} ({commit[:7]}: {message})")
            return commit
        raise GitHubError(f"push of {len(files)} files to {self.owner}/{self.name} branch {branch} failed: "
            f"the branch moved {RETRIES} times while pushing (another update is pushing to it; "
            "wait for it to finish or use another branch with -b)")

    def _remote_shas(self,paths:list[str],head:str) -> dict[str,str]:
        """@private Blob SHA of the files at a commit, listing each
        top-three-level folder (e.g. `archive/weather/NV`) once"""
        result = {}
        for prefix in sorted({"/".join(x.split("/")[:3]) if x.count("/") >= 3
                else x.rpartition("/")[0] for x in paths}):
            if prefix.count("/") >= 2:
                result.update(self.list_files(prefix,head))
            else:
                result.update(self.files(prefix,head))
        return result
