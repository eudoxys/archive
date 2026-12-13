"""Fast tests of `archive.github` against the fake GitHub API (`conftest.py`)"""

import pytest

from archive import github as ghapi
from archive.github import Repo, GitHubError, blob_sha

def test_blob_sha():
    """Blob SHAs are git's"""
    assert blob_sha(b"") == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
    assert blob_sha(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"

def test_token(tmp_path,monkeypatch):
    """The token comes from the environment, else from the token file"""
    monkeypatch.setenv(ghapi.TOKEN_ENV,"from-env")
    assert ghapi.get_token() == "from-env"
    monkeypatch.delenv(ghapi.TOKEN_ENV)
    monkeypatch.setenv("HOME",str(tmp_path))
    assert ghapi.get_token() is None
    (tmp_path/".github").mkdir()
    (tmp_path/".github"/"token").write_text("from-file\n")
    assert ghapi.get_token() == "from-file"
    assert Repo().authenticated

def test_read(github): # pylint: disable=redefined-outer-name
    """Files are read, tested and listed through the API"""
    github.repo().seed({"archive/weather/NV/Clark/W_2020.csv.gz":b"data",
        "archive/weather/NV/Clark/W_2021.csv.gz":b"more","archive/clusters.csv":b"x"})
    repo = Repo()
    assert repo.get("archive/weather/NV/Clark/W_2020.csv.gz") == b"data"
    assert repo.get("archive/weather/NV/Clark/missing.csv.gz") is None
    assert repo.exists("archive/weather/NV/Clark/W_2021.csv.gz")
    assert not repo.exists("archive/weather/NV/Clark/W_1999.csv.gz")
    assert not repo.exists("archive/weather/NY/Albany/W_2020.csv.gz")
    found = repo.list_files("archive/weather")
    assert found == {"archive/weather/NV/Clark/W_2020.csv.gz":blob_sha(b"data"),
        "archive/weather/NV/Clark/W_2021.csv.gz":blob_sha(b"more")}
    assert repo.list_files("archive/nothing") == {}
    assert repo.files("archive") == {"archive/clusters.csv":blob_sha(b"x")}
    assert repo.head("nope") is None
    with pytest.raises(GitHubError,match="not found"):
        repo.list_files("archive","nope")

def test_headers(github): # pylint: disable=redefined-outer-name
    """Requests go to the API with the token; raw reads ask for the raw media type"""
    Repo().get("README.md")
    method,path,auth,accept = github.requests[-1]
    assert (method,path) == ("GET","/repos/eudoxys/archive/contents/README.md")
    assert auth == "Bearer test-token" and accept == "application/vnd.github.raw"
    Repo(token="").get("README.md")
    assert github.requests[-1][2] is None

def test_push_keeps_other_files(github): # pylint: disable=redefined-outer-name
    """A push adds and replaces files and never deletes any"""
    fake = github.repo()
    fake.seed({"archive/weather/NV/Clark/W_2020.csv.gz":b"old","archive/loads/NV/Clark/R.csv.gz":b"r"})
    repo = Repo()
    commit = repo.push({"archive/weather/NV/Clark/W_2020.csv.gz":b"new",
        "archive/weather/NV/Washoe/W_2020.csv.gz":b"w"},"archive-update","Update weather NV")
    assert commit and fake.refs["archive-update"] == commit
    files = fake.files("archive-update")
    assert files["archive/weather/NV/Clark/W_2020.csv.gz"] == b"new"
    assert files["archive/weather/NV/Washoe/W_2020.csv.gz"] == b"w"
    assert files["archive/loads/NV/Clark/R.csv.gz"] == b"r"
    assert files["README.md"] == b"archive\n"
    assert fake.files("main")["archive/weather/NV/Clark/W_2020.csv.gz"] == b"old"
    assert fake.objects[commit][1]["message"] == "Update weather NV"

def test_push_unchanged(github): # pylint: disable=redefined-outer-name
    """Unchanged files are not uploaded and make no commit"""
    github.repo().seed({"archive/weather/NV/Clark/W_2020.csv.gz":b"same"})
    repo = Repo()
    assert repo.push({"archive/weather/NV/Clark/W_2020.csv.gz":b"same"},"main","no-op") is None
    assert not [x for x in github.requests if x[1].endswith("/git/blobs")]

def test_push_package_and_root_files(github): # pylint: disable=redefined-outer-name
    """Files at any depth are pushed"""
    fake = github.repo()
    Repo().push({"archive/loads/industry.csv.gz":b"i","top.txt":b"t"},"b","m")
    assert fake.files("b")["archive/loads/industry.csv.gz"] == b"i"
    assert fake.files("b")["top.txt"] == b"t"

def test_push_race(github): # pylint: disable=redefined-outer-name
    """A push that loses a race is rebuilt on the new head, keeping both"""
    fake = github.repo()
    github.race = 1
    commit = Repo().push({"a/b/c/d.txt":b"d"},"main","m")
    files = fake.files("main")
    assert fake.refs["main"] == commit and files["a/b/c/d.txt"] == b"d" and files["race/0.txt"] == b"other"
    github.race = 99
    with pytest.raises(GitHubError,match="branch moved"):
        Repo().push({"a/b/c/e.txt":b"e"},"main","m")

def test_retries(github): # pylint: disable=redefined-outer-name
    """Server errors and rate limits are retried; other errors raise"""
    github.fail = [(500,{}),(403,{"X-RateLimit-Remaining":"0","X-RateLimit-Reset":"0"}),(429,{"Retry-After":"1"})]
    assert Repo().get("README.md") == b"archive\n"
    github.fail = [(401,{})]
    with pytest.raises(GitHubError) as err:
        Repo().get("README.md")
    assert err.value.status == 401
    github.fail = [(403,{"Retry-After":str(ghapi.MAX_WAIT+1)})]
    with pytest.raises(GitHubError):
        Repo().get("README.md")

def test_network_error(monkeypatch):
    """Network errors are retried, then raise"""
    monkeypatch.setattr(ghapi.time,"sleep",lambda *x:None)
    monkeypatch.setenv("NO_PROXY","127.0.0.1")
    with pytest.raises(GitHubError):
        Repo(api="http://127.0.0.1:9").get("x")

def test_truncated(github): # pylint: disable=redefined-outer-name
    """A truncated listing raises instead of returning part of a folder"""
    github.repo().seed({"archive/weather/NV/Clark/W_2020.csv.gz":b"x"})
    github.truncate = True
    with pytest.raises(GitHubError,match="truncated"):
        Repo().list_files("archive/weather")

def test_branch(github): # pylint: disable=redefined-outer-name
    """Branches are created from main once"""
    repo = Repo()
    sha = repo.branch("x")
    assert sha == repo.head("main") == repo.branch("x")
    with pytest.raises(GitHubError):
        repo.branch("y","nope")

@pytest.mark.network
def test_wecc_through_api():
    """A eudoxys/wecc weather file is read and listed through the real API"""
    repo = Repo("eudoxys","wecc")
    data = repo.get("wecc/weather/NV/Clark/W_2020.csv.gz")
    assert data[:2] == b"\x1f\x8b"
    assert repo.list_files("wecc/weather/NV")["wecc/weather/NV/Clark/W_2020.csv.gz"] == blob_sha(data)

GITHUB_401 = b'{\n  "message": "Bad credentials",\n  "documentation_url": "https://docs.github.com/rest",\n  "status": "401"\n}'

def test_error_message_complete(github): # pylint: disable=redefined-outer-name
    """GitHub's pretty-printed JSON errors are reported whole, on one line, without the token"""
    github.fail = [(401,{},GITHUB_401,"POST")]
    with pytest.raises(GitHubError) as err:
        Repo().branch("x")
    text = str(err.value)
    assert "\n" not in text and err.value.status == 401
    assert "POST" in text and "/git/refs failed (401): Bad credentials (see https://docs.github.com/rest)" in text
    assert "rejected the token from the GITHUB_TOKEN environment variable" in text
    assert "test-token" not in text

def test_error_advice(github,tmp_path,monkeypatch): # pylint: disable=redefined-outer-name
    """Authorization failures say which token or setting to check"""
    monkeypatch.delenv(ghapi.TOKEN_ENV)
    monkeypatch.setenv("HOME",str(tmp_path))
    github.fail = [(401,{},GITHUB_401)]
    with pytest.raises(GitHubError,match="no GitHub token was sent: set GITHUB_TOKEN or put a token in"):
        Repo().get("README.md")
    (tmp_path/".github").mkdir()
    (tmp_path/".github"/"token").write_text("file-token\n")
    github.fail = [(401,{},GITHUB_401)]
    with pytest.raises(GitHubError,match=r"rejected the token from .*\.github/token"):
        Repo().get("README.md")
    github.fail = [(403,{},b'{"message":"Resource not accessible by personal access token"}',"POST")]
    with pytest.raises(GitHubError,match="Resource not accessible.*needs Contents read and write access"):
        Repo().branch("x")
    github.fail = [(404,{},b'{"message":"Not Found"}',"POST")]
    with pytest.raises(GitHubError,match="cannot write to eudoxys/archive"):
        Repo().branch("y")
    github.fail = [(403,{},b"<html>\n  forbidden\n</html>")]
    with pytest.raises(GitHubError,match="<html> forbidden </html>; the token cannot read"):
        Repo().get("README.md")
    github.fail = [(422,{},b'{"message":"Validation Failed","errors":[{"code":"invalid"},"x"]}')]
    with pytest.raises(GitHubError,match="Validation Failed; invalid; x"):
        Repo().get("README.md")
    monkeypatch.setattr(Repo,"_advice",lambda *a:"")
    assert ghapi.token_source().endswith("token")

def test_push_chunks(github): # pylint: disable=redefined-outer-name
    """Large pushes are committed in chunks, never deleting, and skip unchanged files"""
    fake = github.repo()
    fake.seed({"top.txt":b"t"})
    files = {f"archive/weather/TX/C{x:03d}/W_2020.csv.gz":str(x).encode() for x in range(7)}
    commit = Repo().push(files,"b","Update weather TX",chunk=3)
    assert fake.refs["b"] == commit and all(fake.files("b")[x] == y for x,y in files.items())
    messages = [fake.objects[x][1]["message"] for x in _history(fake,"b")[:3]]
    assert messages == [f"Update weather TX (part {x} of 3)" for x in [3,2,1]]
    assert fake.files("b")["top.txt"] == b"t", "files not pushed are kept"
    files["archive/weather/TX/C000/W_2020.csv.gz"] = b"new"
    head = fake.refs["b"]
    commit = Repo().push(files,"b","Fix TX",chunk=3)
    assert fake.objects[commit][1]["parents"] == [head] and fake.objects[commit][1]["message"] == "Fix TX"
    assert Repo().push(files,"b","Again",chunk=3) is None

def test_push_tree_timeout(github): # pylint: disable=redefined-outer-name
    """A chunk whose tree times out is split in half and retried"""
    fake = github.repo()
    github.max_tree = 2
    files = {f"archive/loads/TX/C{x}/R.csv.gz":str(x).encode() for x in range(5)}
    Repo().push(files,"b","Update loads TX",chunk=5)
    assert all(fake.files("b")[x] == y for x,y in files.items())
    github.max_tree = 0
    with pytest.raises(GitHubError,match="timed out"):
        Repo().push({"archive/loads/TX/X/R.csv.gz":b"x"},"b","m")

def test_push_partial_failure(github,monkeypatch): # pylint: disable=redefined-outer-name
    """A failure after some chunks keeps them and says how to finish"""
    fake = github.repo()
    files = {f"archive/weather/TX/C{x}/W_2020.csv.gz":str(x).encode() for x in range(4)}
    original = Repo._push_chunk # pylint: disable=protected-access
    calls = []
    def failing(self,*args):
        calls.append(1)
        if len(calls) == 2:
            raise GitHubError("POST https://api.github.com/x failed (500): boom",500)
        return original(self,*args)
    monkeypatch.setattr(Repo,"_push_chunk",failing)
    with pytest.raises(GitHubError,match="1 commits of 2 of 4 changed files were pushed to b"):
        Repo().push(files,"b","m",chunk=2)
    assert sum(x in fake.files("b") for x in files) == 2
    monkeypatch.setattr(Repo,"_push_chunk",original)
    Repo().push(files,"b","m",chunk=2)
    assert all(fake.files("b")[x] == y for x,y in files.items())

def _history(fake,branch):
    """Commits of a branch, newest first"""
    result,sha = [],fake.refs[branch]
    while sha:
        result.append(sha)
        parents = fake.objects[sha][1]["parents"]
        sha = parents[0] if parents else None
    return result
