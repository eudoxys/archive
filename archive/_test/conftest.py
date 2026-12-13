"""Shared test setup

Set `ARCHIVE_CACHEDIR` to keep downloaded data in a folder other than the
`cache` package default (inside site-packages, so lost on every fresh
install, e.g., in CI).

The `github` fixture runs `FakeGitHub`, a local HTTP server that implements
the parts of the GitHub REST API that `archive.github` uses (refs, commits,
trees, blobs, contents, pull request files) on an in-memory git object
store, so the API client, uploads, imports, and the CLI are tested without
network or token.

The `bucket` fixture runs the archive bucket on `moto` (an in-process fake
of AWS S3) with the public read policy of `archive/README.md`, fake AWS
credentials for writes, and no network.
"""

# pylint: disable=invalid-name # http.server method names

import os
import json
import base64
import hashlib
import threading
import urllib.parse
import http.server

import pytest

try:
    from cache import Cache
except ImportError: # pragma: no cover
    Cache = None

if Cache is not None and os.environ.get("ARCHIVE_CACHEDIR"):
    Cache.CACHEDIR = os.environ["ARCHIVE_CACHEDIR"]

def _blob_sha(data:bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

class FakeRepo:
    """In-memory git repository: objects, refs, and pull request files"""

    def __init__(self):
        self.objects = {} # sha -> (type, content)
        self.refs = {}
        self.pulls = {} # number -> [{"filename","status"}]

    def blob(self,data:bytes) -> str:
        """Store a blob"""
        sha = _blob_sha(data)
        self.objects[sha] = ("blob",data)
        return sha

    def tree(self,entries:dict) -> str:
        """Store a nested {name: sha or dict} as trees"""
        items = []
        for name,item in sorted(entries.items()):
            if isinstance(item,dict):
                items.append({"path":name,"mode":"040000","type":"tree","sha":self.tree(item)})
            else:
                items.append({"path":name,"mode":"100644","type":"blob","sha":item})
        sha = hashlib.sha1(json.dumps(items).encode()).hexdigest()
        self.objects[sha] = ("tree",items)
        return sha

    def nested(self,sha:str) -> dict:
        """Read a tree as nested {name: sha or dict}"""
        return {x["path"]:(self.nested(x["sha"]) if x["type"] == "tree" else x["sha"])
            for x in self.objects[sha][1]}

    def commit(self,tree:str,parents:list,message:str) -> str:
        """Store a commit"""
        body = {"tree":tree,"parents":parents,"message":message}
        sha = hashlib.sha1(json.dumps(body).encode()).hexdigest()
        self.objects[sha] = ("commit",body)
        return sha

    def seed(self,files:dict[str,bytes],branch:str="main") -> str:
        """Commit files (path: bytes) on top of a branch (created if needed)"""
        head = self.refs.get(branch)
        entries = self.nested(self.objects[head][1]["tree"]) if head else {}
        for path,data in files.items():
            node = entries
            *folders,name = path.split("/")
            for folder in folders:
                node = node.setdefault(folder,{})
            node[name] = self.blob(data)
        self.refs[branch] = self.commit(self.tree(entries),[head] if head else [],"seed")
        return self.refs[branch]

    def files(self,branch:str="main") -> dict[str,bytes]:
        """All files of a branch, by path"""
        result = {}
        def walk(node,prefix):
            for name,item in node.items():
                if isinstance(item,dict):
                    walk(item,prefix+name+"/")
                else:
                    result[prefix+name] = self.objects[item][1]
        walk(self.nested(self.objects[self.refs[branch]][1]["tree"]),"")
        return result

    def find(self,ref:str,path:str) -> bytes|None:
        """File contents at a branch or commit"""
        commit = self.refs.get(ref,ref)
        if commit not in self.objects:
            return None
        node = self.nested(self.objects[commit][1]["tree"])
        for part in path.split("/"):
            if not isinstance(node,dict) or part not in node:
                return None
            node = node[part]
        return None if isinstance(node,dict) else self.objects[node][1]

class FakeGitHub(http.server.ThreadingHTTPServer):
    """Local fake of the GitHub REST API"""

    def __init__(self):
        super().__init__(("127.0.0.1",0),_Handler)
        self.repos = {}
        self.requests = [] # (method, path, authorization, accept)
        self.fail = [] # queued (status, headers[, body[, method]]) responses for the next requests (of method)
        self.race = 0 # number of ref updates to answer 422 after moving the branch
        self.truncate = False
        self.max_tree = None # trees of more entries answer 422 "timed out", as GitHub does for large trees
        self.thread = threading.Thread(target=self.serve_forever,daemon=True)

    @property
    def url(self) -> str:
        """API root URL"""
        return f"http://127.0.0.1:{self.server_address[1]}"

    def repo(self,owner:str="eudoxys",name:str="archive") -> FakeRepo:
        """Get (or create) a repository"""
        return self.repos.setdefault((owner,name),FakeRepo())

class _Handler(http.server.BaseHTTPRequestHandler):
    """Request handler of `FakeGitHub`"""

    server: FakeGitHub

    def log_message(self,*args): # silence
        pass

    def _send(self,status:int,body=None,headers:dict|None=None):
        data = body if isinstance(body,bytes) else json.dumps(body).encode() if body is not None else b""
        self.send_response(status)
        for key,value in (headers or {}).items():
            self.send_header(key,value)
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _route(self,method:str):
        url = urllib.parse.urlsplit(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        self.server.requests.append((method,urllib.parse.unquote(url.path),
            self.headers.get("Authorization"),self.headers.get("Accept")))
        if self.server.fail and (len(self.server.fail[0]) < 4 or self.server.fail[0][3] == method):
            status,headers,*body = self.server.fail.pop(0)
            return self._send(status,body[0] if body else {"message":"fake failure"},headers)
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length)) if length else None
        parts = urllib.parse.unquote(url.path).strip("/").split("/")
        if parts[0] != "repos" or len(parts) < 4:
            return self._send(404,{"message":"Not Found"})
        repo = self.server.repos.get((parts[1],parts[2]))
        if repo is None:
            return self._send(404,{"message":"Not Found"})
        return self._dispatch(repo,method,parts[3:],query,body)

    def _dispatch(self,repo:FakeRepo,method:str,parts:list,query:dict,body): # pylint: disable=too-many-return-statements,too-many-branches
        path = "/".join(parts)
        if method == "GET" and path.startswith("git/ref/heads/"):
            branch = path[len("git/ref/heads/"):]
            if branch not in repo.refs:
                return self._send(404,{"message":"Not Found"})
            return self._send(200,{"object":{"sha":repo.refs[branch]}})
        if method == "POST" and path == "git/refs":
            branch = body["ref"][len("refs/heads/"):]
            if branch in repo.refs:
                return self._send(422,{"message":"Reference already exists"})
            repo.refs[branch] = body["sha"]
            return self._send(201,{"ref":body["ref"],"object":{"sha":body["sha"]}})
        if method == "PATCH" and path.startswith("git/refs/heads/"):
            branch = path[len("git/refs/heads/"):]
            if self.server.race:
                self.server.race -= 1
                repo.seed({f"race/{self.server.race}.txt":b"other"},branch)
            parents = repo.objects[body["sha"]][1]["parents"]
            if repo.refs.get(branch) not in parents and not body.get("force"):
                return self._send(422,{"message":"Update is not a fast forward"})
            repo.refs[branch] = body["sha"]
            return self._send(200,{"object":{"sha":body["sha"]}})
        if method == "GET" and parts[:2] == ["git","commits"]:
            item = repo.objects.get(parts[2])
            if item is None or item[0] != "commit":
                return self._send(404,{"message":"Not Found"})
            return self._send(200,{"sha":parts[2],"tree":{"sha":item[1]["tree"]}})
        if method == "POST" and path == "git/commits":
            sha = repo.commit(body["tree"],body["parents"],body["message"])
            return self._send(201,{"sha":sha})
        if method == "GET" and parts[:2] == ["git","trees"]:
            item = repo.objects.get(parts[2])
            if item is None or item[0] != "tree":
                return self._send(404,{"message":"Not Found"})
            entries = item[1]
            if query.get("recursive"):
                entries = []
                def walk(sha,prefix):
                    for entry in repo.objects[sha][1]:
                        entries.append(dict(entry,path=prefix+entry["path"]))
                        if entry["type"] == "tree":
                            walk(entry["sha"],prefix+entry["path"]+"/")
                walk(parts[2],"")
            return self._send(200,{"sha":parts[2],"tree":entries,"truncated":self.server.truncate})
        if method == "POST" and path == "git/trees" and self.server.max_tree is not None \
                and len(body["tree"]) > self.server.max_tree:
            return self._send(422,{"message":"Sorry, your request timed out. It's likely that your input "
                "was too large to process.","documentation_url":"https://docs.github.com/rest/git/trees#create-a-tree"})
        if method == "POST" and path == "git/trees":
            entries = repo.nested(body["base_tree"]) if body.get("base_tree") else {}
            for entry in body["tree"]:
                node = entries
                *folders,name = entry["path"].split("/")
                for folder in folders:
                    node = node.setdefault(folder,{})
                if entry["sha"] is None:
                    node.pop(name,None)
                else:
                    node[name] = entry["sha"]
            return self._send(201,{"sha":repo.tree(entries)})
        if method == "POST" and path == "git/blobs":
            sha = repo.blob(base64.b64decode(body["content"]))
            return self._send(201,{"sha":sha})
        if method == "GET" and parts[0] == "contents":
            data = repo.find(query.get("ref","main"),"/".join(parts[1:]))
            if data is None:
                return self._send(404,{"message":"Not Found"})
            return self._send(200,data)
        if method == "GET" and parts[0] == "pulls" and parts[2:] == ["files"]:
            files = repo.pulls.get(int(parts[1]))
            if files is None:
                return self._send(404,{"message":"Not Found"})
            page,per_page = int(query.get("page",1)),int(query.get("per_page",30))
            return self._send(200,files[(page-1)*per_page:page*per_page])
        if method == "GET" and parts[0] == "pulls" and len(parts) == 2:
            if int(parts[1]) not in repo.pulls:
                return self._send(404,{"message":"Not Found"})
            return self._send(200,{"number":int(parts[1]),"head":{"sha":repo.refs.get(f"pr{parts[1]}")}})
        return self._send(404,{"message":"Not Found"})

    def do_GET(self):
        """GET"""
        self._route("GET")

    def do_POST(self):
        """POST"""
        self._route("POST")

    def do_PATCH(self):
        """PATCH"""
        self._route("PATCH")

@pytest.fixture(name="github")
def fixture_github(monkeypatch):
    """Fake GitHub API used by every `archive.github.Repo()` in the test"""
    from archive import github # pylint: disable=import-outside-toplevel
    server = FakeGitHub()
    server.thread.start()
    monkeypatch.setattr(github,"API",server.url)
    monkeypatch.setattr(github.time,"sleep",lambda *x:None)
    monkeypatch.setenv("NO_PROXY","127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy","127.0.0.1,localhost")
    monkeypatch.setenv(github.TOKEN_ENV,"test-token")
    server.repo("eudoxys","archive").seed({"README.md":b"archive\n"})
    yield server
    server.shutdown()
    server.server_close()

@pytest.fixture(autouse=True)
def fixture_logger_levels():
    """Restore the levels of the archive module loggers that the CLI sets
    (`--verbose`, `--debug`, progress of `weather` and `loads`)"""
    import logging # pylint: disable=import-outside-toplevel
    import importlib # pylint: disable=import-outside-toplevel
    from archive.cli import VERBOSE_MODULES # pylint: disable=import-outside-toplevel
    loggers = [logging.getLogger(importlib.import_module(f"archive.{x}").__file__) for x in VERBOSE_MODULES]
    levels = [x.level for x in loggers]
    yield
    for logger,level in zip(loggers,levels):
        logger.setLevel(level)

PUBLIC_READ = {"Version":"2012-10-17","Statement":[{"Sid":"PublicRead","Effect":"Allow","Principal":"*",
    "Action":["s3:GetObject","s3:ListBucket"],"Resource":["arn:aws:s3:::{name}","arn:aws:s3:::{name}/*"]}]}
"""Bucket policy of anonymous reads (as in `archive/README.md`)"""

class FakeBucket:
    """Archive bucket on moto, with helpers to seed and inspect objects"""

    def __init__(self,name:str="test-archive",region:str="us-west-2"):
        import boto3 # pylint: disable=import-outside-toplevel
        self.name = name
        self.client = boto3.client("s3",region_name=region)
        self.client.create_bucket(Bucket=name,CreateBucketConfiguration={"LocationConstraint":region})
        self.client.put_bucket_policy(Bucket=name,
            Policy=json.dumps(PUBLIC_READ).replace("{name}",name))

    def seed(self,files:dict[str,bytes]):
        """Put objects, by archive path (`archive/{kind}/...`) or key"""
        for path,data in files.items():
            key = path[len("archive/"):] if path.startswith("archive/") else path
            self.client.put_object(Bucket=self.name,Key=key,Body=data)

    def files(self) -> dict[str,bytes]:
        """Contents of every object, by archive path"""
        result = {}
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.name):
            for item in page.get("Contents",[]):
                result["archive/"+item["Key"]] = self.client.get_object(Bucket=self.name,
                    Key=item["Key"])["Body"].read()
        return result

    def metadata(self,path:str) -> dict:
        """Metadata of an object, by archive path"""
        return self.client.head_object(Bucket=self.name,Key=path[len("archive/"):])["Metadata"]

@pytest.fixture(name="bucket")
def fixture_bucket(monkeypatch):
    """Fake archive bucket used by every `archive.storage.Bucket()` in the test"""
    from moto import mock_aws # pylint: disable=import-outside-toplevel
    for name in ["AWS_PROFILE","AWS_SESSION_TOKEN","ARCHIVE_ENDPOINT"]:
        monkeypatch.delenv(name,raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID","testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY","testing")
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE",os.devnull)
    monkeypatch.setenv("AWS_CONFIG_FILE",os.devnull)
    monkeypatch.setenv("ARCHIVE_BUCKET","test-archive")
    monkeypatch.setenv("ARCHIVE_REGION","us-west-2")
    with mock_aws():
        yield FakeBucket()
