"""Fast tests of `archive.storage` against the fake bucket (`conftest.py`)"""

import pytest

from archive import storage
from archive.storage import Bucket, StorageError, key, md5

def test_key():
    """Archive paths map to bucket keys"""
    assert key("archive/weather/NV/Clark/W_2020.csv.gz") == "weather/NV/Clark/W_2020.csv.gz"
    assert key("weather/NV") == "weather/NV" and key("archive") == "" and key("/archive/loads/") == "loads"

def test_url(monkeypatch):
    """Public URLs are virtual-hosted S3 URLs, or under the endpoint"""
    for name in ["ARCHIVE_BUCKET","ARCHIVE_REGION","ARCHIVE_ENDPOINT"]:
        monkeypatch.delenv(name,raising=False)
    assert Bucket().url("archive/weather/NV/Clark/W_2020.csv.gz") == \
        f"https://{storage.BUCKET}.s3.{storage.REGION}.amazonaws.com/weather/NV/Clark/W_2020.csv.gz"
    assert Bucket("b",endpoint="http://localhost:9000/").url("archive/loads/x") == "http://localhost:9000/b/loads/x"
    assert repr(Bucket("b")) == "s3://b"

def test_read(bucket): # pylint: disable=redefined-outer-name
    """Anonymous reads: get, exists, and listings with ETag and size"""
    bucket.seed({"archive/weather/NV/Clark/W_2020.csv.gz":b"abc","archive/loads/industry.csv.gz":b"i",
        "archive/loads/NV/Clark/R.csv.gz":b"r"})
    store = Bucket()
    assert store.get("archive/weather/NV/Clark/W_2020.csv.gz") == b"abc"
    assert store.get("archive/weather/NV/Clark/W_2021.csv.gz") is None
    assert store.exists("archive/loads/industry.csv.gz")
    assert not store.exists("archive/loads/industry.csv")
    found = store.list_files("archive/weather/NV")
    assert found == {"archive/weather/NV/Clark/W_2020.csv.gz":storage.ObjectInfo(md5(b"abc"),3)}
    assert list(store.list_files("archive/loads",recursive=False)) == ["archive/loads/industry.csv.gz"]
    assert len(store.list_files("archive/loads")) == 2
    assert store.list_folders("archive") == ["loads","weather"]
    assert store.list_folders("archive/loads") == ["NV"] and store.list_folders("archive/loads/RI") == []

def test_push(bucket): # pylint: disable=redefined-outer-name
    """Only new or changed files are uploaded; nothing is deleted"""
    bucket.seed({"archive/weather/NV/Clark/W_2020.csv.gz":b"same","archive/weather/NV/Elko/W_2020.csv.gz":b"keep"})
    store = Bucket()
    files = {"archive/weather/NV/Clark/W_2020.csv.gz":b"same","archive/weather/NV/Clark/W_2021.csv.gz":b"new",
        "archive/loads/industry.csv.gz":b"i"}
    assert store.push(files,"m") == ["archive/loads/industry.csv.gz","archive/weather/NV/Clark/W_2021.csv.gz"]
    assert store.push(files) == [] and store.push({}) == []
    assert bucket.files()["archive/weather/NV/Elko/W_2020.csv.gz"] == b"keep"
    head = bucket.client.head_object(Bucket=bucket.name,Key="loads/industry.csv.gz")
    assert head["ContentType"] == "application/gzip" and head["Metadata"] == {"archive-message":"m"}

def test_push_partial_failure(bucket,monkeypatch): # pylint: disable=redefined-outer-name,unused-argument
    """A failure part way says how many files were uploaded and how to finish"""
    from botocore.exceptions import ClientError # pylint: disable=import-outside-toplevel
    store = Bucket()
    client = store._write() # pylint: disable=protected-access
    original = client.put_object
    calls = []
    def failing(**kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise ClientError({"Error":{"Code":"AccessDenied","Message":"Access Denied"}},"PutObject")
        return original(**kwargs)
    monkeypatch.setattr(client,"put_object",failing)
    with pytest.raises(StorageError,match=r"uploading s3://test-archive/weather/RI/B/W_2020.csv.gz failed "
            r"\(AccessDenied\): Access Denied; the credentials in use are not allowed to write .* "
            r"\(1 of 3 files were uploaded before this failure; run the command again"):
        store.push({f"archive/weather/RI/{x}/W_2020.csv.gz":x.encode() for x in "ABC"})

def test_errors(bucket,monkeypatch): # pylint: disable=redefined-outer-name,unused-argument
    """Errors name the bucket and key, the AWS error, and what to check"""
    with pytest.raises(StorageError,match="reading s3://nope/weather/x failed \\(NoSuchBucket\\).*ARCHIVE_BUCKET"):
        Bucket("nope").get("archive/weather/x")
    with pytest.raises(StorageError,match="checking s3://nope/weather/x failed"):
        Bucket("nope").exists("archive/weather/x")
    monkeypatch.delenv("AWS_ACCESS_KEY_ID")
    with pytest.raises(StorageError,match="needs AWS credentials") as err:
        Bucket().push({"archive/weather/x":b"x"})
    assert err.value.code == "NoCredentials"
