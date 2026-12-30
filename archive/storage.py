"""AWS S3 storage of the archived data

The archived data are kept in a public S3 bucket hosted under the AWS Open
Data Sponsorship Program (`DESIGN.md` decision 20), not in this GitHub
repository. The repository path `archive/{kind}/ST/COUNTY/NAME` of a file
is the object key `{kind}/ST/COUNTY/NAME` in the bucket, so the public URL
of `archive/weather/NV/Clark/W_2020.csv.gz` is

    https://eudoxys-archive.s3.us-west-2.amazonaws.com/weather/NV/Clark/W_2020.csv.gz

Access
------

  - Reads (`Bucket.get()`, `Bucket.exists()`, `Bucket.list_files()`,
    `Bucket.list_folders()`) are anonymous: no AWS account or credentials are needed, and AWS pays for
    the downloads under the sponsorship.

  - Writes (`Bucket.push()`) need AWS credentials allowed to put objects
    in the bucket, found the usual AWS way: the environment variables
    `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` (and `AWS_SESSION_TOKEN`),
    the profile `AWS_PROFILE` of `~/.aws/credentials` or `~/.aws/config`
    (including `aws sso login` profiles), or a role (GitHub Actions OIDC).
    See `archive/README.md` for the setup.

  - Writes never delete: `Bucket` has no delete operation, and only files
    whose MD5 differs from the object's ETag are uploaded (decision 8).

Configuration
-------------

  - `ARCHIVE_BUCKET`: bucket name (default `BUCKET`)

  - `ARCHIVE_REGION`: bucket region (default `REGION`)

  - `ARCHIVE_ENDPOINT`: S3 endpoint URL, for an S3-compatible service or
    tests (default AWS)

Example
-------

    from archive.storage import Bucket
    bucket = Bucket()
    data = bucket.get("archive/weather/NV/Clark/W_2020.csv.gz")
    files = bucket.list_files("archive/weather/NV")
"""

import os
import base64
import hashlib
import logging
from typing import NamedTuple

_logger = logging.getLogger(__file__)

BUCKET = "eudoxys-archive"
"""Default bucket name (override with `ARCHIVE_BUCKET`)"""

REGION = "us-west-2"
"""Default bucket region (override with `ARCHIVE_REGION`)"""

ROOT = "archive"
"""Repository folder that the bucket's keys are relative to"""

CONTENT_TYPES = {".gz":"application/gzip",".csv":"text/csv",".html":"text/html"}
"""Content type of uploaded objects, by file extension"""

class StorageError(Exception):
    """S3 request failure, with the bucket, key, AWS error, and what to do"""
    def __init__(self,message:str,code:str|None=None):
        super().__init__(message)
        self.code = code

class ObjectInfo(NamedTuple):
    """Listing entry of an object"""
    etag: str
    """MD5 of the contents (hex) for objects uploaded in one part"""
    size: int
    """Size in bytes"""

def md5(data:bytes) -> str:
    """Get the MD5 of contents, as S3 gives it in the ETag of a one-part upload

    Arguments
    ---------

      - `data`: file contents

    Returns
    -------

      - `str`: hex digest
    """
    return hashlib.md5(data,usedforsecurity=False).hexdigest()

def key(path:str) -> str:
    """Get the object key of a repository path

    Arguments
    ---------

      - `path`: path such as `archive/weather/NV/Clark/W_2020.csv.gz`

    Returns
    -------

      - `str`: key such as `weather/NV/Clark/W_2020.csv.gz`
    """
    path = path.strip("/")
    return path[len(ROOT)+1:] if path.startswith(ROOT+"/") else ("" if path == ROOT else path)

def _client(signed:bool,region:str,endpoint:str|None):
    """@private boto3 S3 client, anonymous unless `signed` (`None` when signed
    and no AWS credentials are found)"""
    # pylint: disable=import-outside-toplevel
    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config
    session = boto3.session.Session()
    if signed and session.get_credentials() is None:
        return None
    config = Config(retries={"max_attempts":5,"mode":"standard"},
        **({} if signed else {"signature_version":UNSIGNED}))
    return session.client("s3",region_name=region,endpoint_url=endpoint,config=config)

class Bucket:
    """Archive data bucket

    Arguments
    ---------

      - `name`: bucket name (default `ARCHIVE_BUCKET`, else `BUCKET`)

      - `region`: bucket region (default `ARCHIVE_REGION`, else `REGION`)

      - `endpoint`: S3 endpoint URL (default `ARCHIVE_ENDPOINT`, else AWS)
    """
    def __init__(self,name:str|None=None,region:str|None=None,endpoint:str|None=None):
        self.name = name or os.environ.get("ARCHIVE_BUCKET") or BUCKET
        self.region = region or os.environ.get("ARCHIVE_REGION") or REGION
        self.endpoint = endpoint or os.environ.get("ARCHIVE_ENDPOINT") or None
        self._reader = None
        self._writer = None

    def __repr__(self) -> str:
        return f"s3://{self.name}"

    def url(self,path:str) -> str:
        """Get the public HTTPS URL of a file

        Arguments
        ---------

          - `path`: repository path (`archive/{kind}/...`)

        Returns
        -------

          - `str`: URL that anyone can download the file from
        """
        if self.endpoint:
            return f"{self.endpoint.rstrip('/')}/{self.name}/{key(path)}"
        return f"https://{self.name}.s3.{self.region}.amazonaws.com/{key(path)}"

    def _read(self):
        if self._reader is None:
            self._reader = _client(False,self.region,self.endpoint)
        return self._reader

    def _write(self):
        if self._writer is None:
            client = _client(True,self.region,self.endpoint)
            if client is None:
                raise StorageError(f"writing to s3://{self.name} needs AWS credentials, and none were found "
                    "(set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, or AWS_PROFILE after `aws configure` "
                    "or `aws sso login`; see archive/README.md)","NoCredentials")
            self._writer = client
        return self._writer

    def _error(self,err:Exception,action:str,path:str|None=None) -> StorageError:
        """@private StorageError for a failed request, with advice"""
        # pylint: disable=import-outside-toplevel
        from botocore.exceptions import ClientError, BotoCoreError
        where = f"s3://{self.name}/{key(path)}" if path is not None else f"s3://{self.name}"
        if isinstance(err,ClientError):
            info = err.response.get("Error",{})
            code = str(info.get("Code","")) or str(err.response.get("ResponseMetadata",{}).get("HTTPStatusCode",""))
            text = info.get("Message") or code
            advice = {
                "NoSuchBucket": f"check ARCHIVE_BUCKET and ARCHIVE_REGION (bucket {self.name} in {self.region})",
                "AccessDenied": ("the credentials in use are not allowed to write this bucket (see the writer "
                    "policy in archive/README.md)" if action.startswith("upload") else
                    "the bucket must allow anonymous reads (see the bucket policy in archive/README.md)"),
                "403": "access denied (check the bucket policy and the credentials in use)",
                "InvalidAccessKeyId": "the AWS access key is not valid (check AWS_ACCESS_KEY_ID or AWS_PROFILE)",
                "SignatureDoesNotMatch": "the AWS secret key does not match (check AWS_SECRET_ACCESS_KEY)",
                "ExpiredToken": "the AWS session has expired (run `aws sso login` again, or renew the token)",
                "PermanentRedirect": f"the bucket is not in {self.region} (set ARCHIVE_REGION)",
                "301": f"the bucket is not in {self.region} (set ARCHIVE_REGION)",
                }.get(code)
            return StorageError(f"{action} {where} failed ({code}): {text}"
                + (f"; {advice}" if advice else ""),code)
        if isinstance(err,BotoCoreError):
            return StorageError(f"{action} {where} failed: {err} (check the network connection, any proxy "
                "settings, and ARCHIVE_ENDPOINT)",type(err).__name__)
        return StorageError(f"{action} {where} failed: {err}")

    def get(self,path:str) -> bytes|None:
        """Download a file

        Arguments
        ---------

          - `path`: repository path (`archive/{kind}/...`)

        Returns
        -------

          - `bytes|None`: contents, or `None` if there is no such object
        """
        # pylint: disable=import-outside-toplevel
        from botocore.exceptions import ClientError, BotoCoreError
        _logger.info(f"reading s3://{self.name}/{key(path)}")
        try:
            return self._read().get_object(Bucket=self.name,Key=key(path))["Body"].read()
        except ClientError as err:
            if err.response.get("Error",{}).get("Code") in ("NoSuchKey","404"):
                return None
            raise self._error(err,"reading",path) from err
        except BotoCoreError as err:
            raise self._error(err,"reading",path) from err

    def exists(self,path:str) -> bool:
        """Test whether a file is in the bucket

        Arguments
        ---------

          - `path`: repository path

        Returns
        -------

          - `bool`: whether the object exists
        """
        # pylint: disable=import-outside-toplevel
        from botocore.exceptions import ClientError, BotoCoreError
        try: # a listing, which the public read policy allows as for get()
            found = self._read().list_objects_v2(Bucket=self.name,Prefix=key(path),MaxKeys=1)
            return any(x["Key"] == key(path) for x in found.get("Contents",[]))
        except ClientError as err:
            raise self._error(err,"checking",path) from err
        except BotoCoreError as err:
            raise self._error(err,"checking",path) from err

    def list_files(self,folder:str,recursive:bool=True) -> dict[str,ObjectInfo]:
        """List the files below a folder

        Arguments
        ---------

          - `folder`: repository folder, e.g., `archive/weather/NV`

          - `recursive`: list every depth below `folder` (otherwise only the
            files directly in it)

        Returns
        -------

          - `dict[str,ObjectInfo]`: ETag and size of each file, by repository
            path (`archive/...`), at every depth below `folder`
        """
        # pylint: disable=import-outside-toplevel
        from botocore.exceptions import ClientError, BotoCoreError
        prefix = key(folder)
        prefix = prefix + "/" if prefix else ""
        result = {}
        try:
            pages = self._read().get_paginator("list_objects_v2").paginate(Bucket=self.name,Prefix=prefix,
                **({} if recursive else {"Delimiter":"/"}))
            for page in pages:
                for item in page.get("Contents",[]):
                    result[f"{ROOT}/{item['Key']}"] = ObjectInfo(item["ETag"].strip('"'),int(item["Size"]))
        except (ClientError,BotoCoreError) as err:
            raise self._error(err,"listing",folder) from err
        _logger.info(f"listed s3://{self.name}/{prefix}: {len(result)} files")
        return result

    def list_folders(self,folder:str) -> list[str]:
        """List the folders directly in a folder

        Arguments
        ---------

          - `folder`: repository folder, e.g., `archive/weather`

        Returns
        -------

          - `list[str]`: sorted names of the folders in `folder` that hold at
            least one file at any depth, e.g., `["AZ","CA"]`
        """
        # pylint: disable=import-outside-toplevel
        from botocore.exceptions import ClientError, BotoCoreError
        prefix = key(folder)
        prefix = prefix + "/" if prefix else ""
        result = []
        try:
            for page in self._read().get_paginator("list_objects_v2").paginate(Bucket=self.name,
                    Prefix=prefix,Delimiter="/"):
                result.extend(x["Prefix"][len(prefix):-1] for x in page.get("CommonPrefixes",[]))
        except (ClientError,BotoCoreError) as err:
            raise self._error(err,"listing",folder) from err
        return sorted(result)

    def push(self,files:dict[str,bytes],message:str|None=None) -> list[str]:
        """Upload new or changed files, never deleting any

        Arguments
        ---------

          - `files`: contents of each file, by repository path

          - `message`: description of the upload, stored as the object
            metadata `x-amz-meta-archive-message` (e.g., `Update weather NV`)

        Returns
        -------

          - `list[str]`: paths uploaded (files whose MD5 already matches the
            object's ETag are skipped)
        """
        # pylint: disable=import-outside-toplevel
        from botocore.exceptions import ClientError, BotoCoreError
        if not files:
            return []
        self._write() # fail early without credentials
        remote = {}
        folders = {"/".join(x.split("/")[:3]) if x.count("/") >= 3 else x.rpartition("/")[0] for x in files}
        for folder in sorted(folders): # each state folder once; package-wide files without recursion
            remote.update(self.list_files(folder,recursive=folder.count("/") >= 2))
        uploaded = []
        for path,data in sorted(files.items()):
            digest = md5(data)
            if path in remote and remote[path].etag == digest:
                _logger.debug(f"s3://{self.name}/{key(path)} unchanged")
                continue
            _logger.info(f"uploading s3://{self.name}/{key(path)} ({len(data)} bytes)")
            try:
                self._write().put_object(Bucket=self.name,Key=key(path),Body=data,
                    ContentMD5=base64.b64encode(bytes.fromhex(digest)).decode(),
                    ContentType=CONTENT_TYPES.get(os.path.splitext(path)[1],"application/octet-stream"),
                    Metadata={"archive-message":message} if message else {})
            except (ClientError,BotoCoreError) as err:
                done = f" ({len(uploaded)} of {len(files)} files were uploaded before this failure; " \
                    "run the command again to upload the rest)" if uploaded else ""
                error = self._error(err,"uploading",path)
                raise StorageError(str(error)+done,error.code) from err
            uploaded.append(path)
        _logger.info(f"uploaded {len(uploaded)} of {len(files)} files to s3://{self.name}"
            + (f" ({message})" if message else ""))
        return uploaded
