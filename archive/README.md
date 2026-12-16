# Archive bucket: setup and operation

The archived weather and load files are kept in a public AWS S3 bucket
sponsored by the [AWS Open Data Sponsorship
Program](https://aws.amazon.com/opendata/open-data-sponsorship-program/)
(`DESIGN.md` decision 20). AWS pays for storage and downloads, so anyone
can read the data anonymously and nobody pays per download. Only the
maintainers, and the *Update archive* workflow, write to the bucket, using
AWS credentials.

| | |
|---|---|
| Bucket | `eudoxys-archive` (override with `ARCHIVE_BUCKET` or `-B NAME`) |
| Region | `us-west-2` (override with `ARCHIVE_REGION`) |
| Object key | archive path without `archive/`, e.g., `weather/NV/Clark/W_2020.csv.gz` |
| Public URL | `https://eudoxys-archive.s3.us-west-2.amazonaws.com/weather/NV/Clark/W_2020.csv.gz` |
| Reads | anonymous (`status`, `get`, `fix`, data validation, `cache`) |
| Writes | AWS credentials (`push`, `upload`, `import`, `update`) |
| Deletes | never by the package; denied by the writer policy |

The bucket name and region are assumptions until the Open Data account is
created (`DESIGN.md` open question 4). If they differ, change `BUCKET` and
`REGION` in `archive/storage.py`, or set `ARCHIVE_BUCKET` and
`ARCHIVE_REGION` (and the repository variables of the same names for the
workflows).

## 1. Apply to the Open Data Sponsorship Program

The application is done. The documents of the onboarding handbook's
sections 2 to 4 (registry entry, dataset documentation, tutorial notebook,
data license) and the checklist of the remaining steps (terms, dedicated
account) are in [`opendata/`](../opendata/README.md).

1. Read the program's [Terms and
   Conditions](https://aws.amazon.com/opendata/open-data-sponsorship-program/terms)
   and [FAQ](https://aws.amazon.com/opendata/faqs/). An authorized
   representative of Eudoxys Sciences signs the terms.
2. Prepare what the application asks for:
   - an open license for the data (the code is MIT; choose the data
     license, e.g., CC BY 4.0, and state it in the documentation);
   - documentation of the dataset: the file contracts in `DESIGN.md`
     (Outputs) and this repository's `README.md`;
   - a Registry of Open Data entry: a YAML file submitted by pull request
     to the registry's GitHub repository (name, description, license,
     contact, update frequency "monthly", resources with the bucket ARN
     `arn:aws:s3:::eudoxys-archive` and region);
   - a tutorial notebook from AWS's template (e.g., read a county's
     weather with `pandas.read_csv(URL)`).
3. Apply at [application.opendata.aws](https://application.opendata.aws).
   AWS reviews applications on a rolling basis (about two weeks).
4. When accepted, create a **new, standalone AWS account used only for
   this dataset** (not part of another AWS Organization). AWS invites it to
   the Open Data billing organization, which pays its S3 storage and
   transfer. Eudoxys keeps ownership of the account, bucket, and objects.

Before acceptance, a bucket created in that account is billed to its
owner, downloads included. Keep it private (skip the public policy in step
2.3) or limit uploads to a test state such as `RI` until AWS confirms the
sponsorship.

## 2. Create and configure the bucket

AWS's onboarding may create the bucket for you (public read, intelligent
tiering, logging). If so, check its settings against these steps instead
of creating it. The commands use the AWS CLI v2, signed in to the dataset
account as an administrator.

### 2.1 Create the bucket

```bash
aws s3api create-bucket --bucket eudoxys-archive --region us-west-2 \
  --create-bucket-configuration LocationConstraint=us-west-2
```

### 2.2 Turn on versioning, and expire old versions

Versioning keeps the earlier version of an overwritten file, so a bad
upload can be undone (section 5.4). The lifecycle rule removes earlier
versions after 90 days, so they do not pile up.

```bash
aws s3api put-bucket-versioning --bucket eudoxys-archive \
  --versioning-configuration Status=Enabled
aws s3api put-bucket-lifecycle-configuration --bucket eudoxys-archive \
  --lifecycle-configuration '{"Rules":[{"ID":"expire-noncurrent","Status":"Enabled","Filter":{},
    "NoncurrentVersionExpiration":{"NoncurrentDays":90},
    "AbortIncompleteMultipartUpload":{"DaysAfterInitiation":7}}]}'
```

### 2.3 Allow anonymous reads

Allow a public bucket policy (the account and bucket "Block Public Access"
settings block it by default), then add the policy:

```bash
aws s3api put-public-access-block --bucket eudoxys-archive \
  --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=false,RestrictPublicBuckets=false
aws s3api put-bucket-policy --bucket eudoxys-archive --policy '{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "PublicRead",
    "Effect": "Allow",
    "Principal": "*",
    "Action": ["s3:GetObject", "s3:ListBucket"],
    "Resource": ["arn:aws:s3:::eudoxys-archive", "arn:aws:s3:::eudoxys-archive/*"]
  }]
}'
```

Check from a machine without credentials:

```bash
aws s3 ls --no-sign-request s3://eudoxys-archive/
curl -sI https://eudoxys-archive.s3.us-west-2.amazonaws.com/weather/NV/Clark/W_2020.csv.gz
```

### 2.4 Writer policy

Create an IAM policy `archive-writer` that allows uploads and listings but
no deletes and no changes to the bucket's settings:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Sid": "Write", "Effect": "Allow",
     "Action": ["s3:PutObject", "s3:GetObject"],
     "Resource": "arn:aws:s3:::eudoxys-archive/*"},
    {"Sid": "List", "Effect": "Allow",
     "Action": "s3:ListBucket",
     "Resource": "arn:aws:s3:::eudoxys-archive"},
    {"Sid": "NoDelete", "Effect": "Deny",
     "Action": ["s3:DeleteObject", "s3:DeleteObjectVersion", "s3:PutBucketPolicy",
                "s3:PutBucketVersioning", "s3:PutLifecycleConfiguration", "s3:DeleteBucket"],
     "Resource": ["arn:aws:s3:::eudoxys-archive", "arn:aws:s3:::eudoxys-archive/*"]}
  ]
}
```

```bash
aws iam create-policy --policy-name archive-writer --policy-document file://archive-writer.json
```

### 2.5 Notify subscribers of new files

An SNS topic receives an event for every object written to the bucket, so
users can subscribe (Amazon SQS or AWS Lambda) and pick up new files of the
monthly updates automatically. Its ARN is the second resource of the
registry entry (`opendata/eudoxys-archive.yaml`). This follows AWS's
[guidance](https://github.com/aws-samples/aws-opendata-samples/blob/main/guidances/adding-sns-topic-to-roda.md);
if AWS's onboarding already created a topic (CloudFormation stack
`pds-buckets`, output `SNSTopic`, or an event notification in the bucket's
properties), use that topic's ARN instead of creating one.

Create the topic, allow the bucket to publish to it and anyone to subscribe
with SQS or Lambda (replace `ACCOUNT_ID` with the dataset account's 12-digit
ID), then send the bucket's object-created events to it:

```bash
aws sns create-topic --region us-west-2 --name eudoxys-archive-object_created
TOPIC=arn:aws:sns:us-west-2:ACCOUNT_ID:eudoxys-archive-object_created
aws sns set-topic-attributes --region us-west-2 --topic-arn $TOPIC \
  --attribute-name Policy --attribute-value '{
  "Version": "2012-10-17",
  "Statement": [
    {"Sid": "AllowS3BucketToPublish", "Effect": "Allow",
     "Principal": {"Service": "s3.amazonaws.com"},
     "Action": "sns:Publish",
     "Resource": "arn:aws:sns:us-west-2:ACCOUNT_ID:eudoxys-archive-object_created",
     "Condition": {"StringEquals": {"aws:SourceAccount": "ACCOUNT_ID"},
                   "ArnLike": {"aws:SourceArn": "arn:aws:s3:::eudoxys-archive"}}},
    {"Sid": "AllowOnlySQSLambdaSubscriptions", "Effect": "Allow",
     "Principal": {"AWS": "*"},
     "Action": ["sns:Subscribe", "sns:Receive"],
     "Resource": "arn:aws:sns:us-west-2:ACCOUNT_ID:eudoxys-archive-object_created",
     "Condition": {"StringEquals": {"SNS:Protocol": ["sqs", "lambda"]}}}
  ]
}'
aws s3api put-bucket-notification-configuration --bucket eudoxys-archive \
  --notification-configuration '{"TopicConfigurations": [{
    "Id": "ObjectCreatedNotification",
    "TopicArn": "arn:aws:sns:us-west-2:ACCOUNT_ID:eudoxys-archive-object_created",
    "Events": ["s3:ObjectCreated:*"]}]}'
```

`put-bucket-notification-configuration` replaces the bucket's whole
notification configuration; check it first with
`aws s3api get-bucket-notification-configuration --bucket eudoxys-archive`.
To test, subscribe an SQS queue of another account to the topic and upload
a file (`archive upload -s RI`): the queue receives one message per object.
Re-uploading a file whose contents did not change sends nothing, because
`archive` skips it.

Then replace `ACCOUNT_ID` in the registry entry (`opendata/eudoxys-archive.yaml`
and the `awslabs/open-data-registry` pull request).

## 3. Credentials for the `archive` command

Reading needs nothing. Writing needs AWS credentials allowed by the
`archive-writer` policy. The package uses `boto3`, which finds them the
usual AWS way, in this order: environment variables, then the profile in
`AWS_PROFILE` (default `default`) of `~/.aws/credentials` and
`~/.aws/config`, then a role of the machine. The package never prints,
logs, or writes them.

### Recommended: IAM Identity Center (single sign-on)

Short-lived credentials, nothing secret on disk. In the dataset account,
turn on IAM Identity Center, create a permission set with the
`archive-writer` policy, and assign it to each maintainer. Then, once per
machine:

```bash
aws configure sso --profile archive     # start URL, region, account, permission set
```

and in each session:

```bash
aws sso login --profile archive
export AWS_PROFILE=archive
aws sts get-caller-identity             # check
archive upload -s RI -n                 # check without uploading
```

### Alternative: access keys

Create an IAM user `archive-maintainer` with the `archive-writer` policy
and an access key, then store the key in a profile (not in the repository
or a shell history):

```bash
aws configure --profile archive         # access key id, secret, region us-west-2
export AWS_PROFILE=archive
```

or, for one session, set the variables `AWS_ACCESS_KEY_ID` and
`AWS_SECRET_ACCESS_KEY` (and `AWS_SESSION_TOKEN` for temporary keys).
Rotate the key regularly and delete it when no longer needed.

### Configuration variables

| variable | default | meaning |
|---|---|---|
| `ARCHIVE_BUCKET` | `eudoxys-archive` | bucket name |
| `ARCHIVE_REGION` | `us-west-2` | bucket region |
| `ARCHIVE_ENDPOINT` | AWS | S3 endpoint URL (an S3-compatible service, e.g., MinIO for local tests) |
| `AWS_PROFILE` | `default` | AWS credentials profile for writes |

Errors name the bucket and key, the AWS error code, and what to check,
e.g., `writing to s3://eudoxys-archive needs AWS credentials, and none were
found (...)` or `uploading s3://eudoxys-archive/weather/NV/... failed
(AccessDenied): ...`.

## 4. Credentials for the GitHub workflows

The *Update archive* workflow writes with a role it assumes through GitHub
OIDC, so no AWS key is stored in GitHub.

1. In the dataset account, add GitHub as an identity provider (once):

   ```bash
   aws iam create-open-id-connect-provider \
     --url https://token.actions.githubusercontent.com \
     --client-id-list sts.amazonaws.com
   ```

2. Create a role `archive-update` with the `archive-writer` policy and
   this trust policy (replace `ACCOUNT`), which lets only workflows of
   `eudoxys/archive` on `main` assume it:

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Principal": {"Federated": "arn:aws:iam::ACCOUNT:oidc-provider/token.actions.githubusercontent.com"},
       "Action": "sts:AssumeRoleWithWebIdentity",
       "Condition": {
         "StringEquals": {"token.actions.githubusercontent.com:aud": "sts.amazonaws.com"},
         "StringLike": {"token.actions.githubusercontent.com:sub": "repo:eudoxys/archive:ref:refs/heads/main"}
       }
     }]
   }
   ```

3. In the repository settings (Secrets and variables, Actions), add:
   - secret `AWS_ROLE_ARN`: `arn:aws:iam::ACCOUNT:role/archive-update`;
   - secret `NSRDB_CREDENTIALS`: the contents of
     `~/.nsrdb/credentials.json`;
   - variables `ARCHIVE_BUCKET` and `ARCHIVE_REGION`, only if they differ
     from the defaults.

The *Data validation* workflow reads anonymously and needs none of these.

## 5. Operation

All commands take `-v` to show each file listed, read, built and uploaded,
and `-d` to show the traceback of an error. The selection options take
lists and ranges, e.g., `-s RI,ME-NH -y 2018-2020,2024 -k weather,loads`.

| task | command | credentials |
|---|---|---|
| what is missing | `archive status -s NV -y 2025 [-m]` | none |
| build and upload the missing files | `archive update -s NV -y 2025 [-k loads]` | AWS, NSRDB |
| upload files already in the local `cache` folder | `archive upload [-s NV] [-y 2025] [-k weather] [-n]` | AWS |
| upload files built in a local folder | `archive push -f FOLDER` | AWS |
| seed from `eudoxys/wecc` | `archive import [-s NV] [-r]` | AWS (and a GitHub token for the reads) |
| repair damaged local cache files | `archive fix [--rebuild] [--remove]` | none (NSRDB with `--rebuild`) |
| download one file | `archive get weather/NV/Clark/W_2020.csv.gz` | none |
| check archived files | `python3 -m archive._validate.validate_files --bucket -s NV -y 2025` | none |

Uploads check every file against its contract first, skip files whose
contents are already in the bucket (same MD5 as the object's ETag), and
never delete anything, so any upload can be run again: it uploads only
what is still missing or different. Each object carries the description
of its upload as the metadata `x-amz-meta-archive-message` (e.g., `Update
weather NV 2025`).

The *Update archive* workflow runs monthly for the last complete year's
weather, and on demand (Actions, *Update archive*, *Run workflow*) for a
year, interconnection or state. The *Data validation* workflow checks the
last year's weather weekly, and on demand any states, kinds and years.

### 5.1 Reading without the package

```bash
curl -O https://eudoxys-archive.s3.us-west-2.amazonaws.com/weather/NV/Clark/W_2020.csv.gz
aws s3 ls --no-sign-request s3://eudoxys-archive/weather/NV/
aws s3 sync --no-sign-request s3://eudoxys-archive/weather/RI/ ./weather/RI/
```

```python
import pandas as pd
data = pd.read_csv("https://eudoxys-archive.s3.us-west-2.amazonaws.com/weather/NV/Clark/W_2020.csv.gz",
    index_col=0, parse_dates=[0])
```

The bucket's landing page, `s3/index.html` in this repository, shows the
same instructions and the use of the `weather` and `loads` packages; see
section 5.5.

### 5.2 Usage and cost

Under the sponsorship the account's S3 charges go to AWS. Check the
account's billing console monthly anyway: anything other than S3 storage
and transfer (e.g., compute) is not covered.

### 5.3 Logs

If AWS's onboarding turned on server access logging, the logs show
download volume by key, e.g., for the program's usage reports.

### 5.4 Undo a bad upload

List the versions of the object, then copy the good version over the
current one (an administrator, since the writer policy allows only puts
of new contents, which also works):

```bash
aws s3api list-object-versions --bucket eudoxys-archive \
  --prefix weather/NV/Clark/W_2020.csv.gz
aws s3api copy-object --bucket eudoxys-archive --key weather/NV/Clark/W_2020.csv.gz \
  --copy-source "eudoxys-archive/weather/NV/Clark/W_2020.csv.gz?versionId=VERSION"
```

Earlier versions are kept for 90 days (section 2.2).

### 5.5 Publish the landing page

`s3/index.html` is the bucket's landing page, served at
<https://eudoxys-archive.s3.us-west-2.amazonaws.com/index.html>. It is not
a data file, so the `archive` commands do not upload it; a writer copies
it to the bucket root after each change:

```bash
aws s3 cp s3/index.html s3://eudoxys-archive/index.html \
    --content-type "text/html; charset=utf-8" --cache-control "max-age=3600"
```

The anonymous read policy (section 2.3) covers it. Give its URL as the
documentation link in the Open Data registry entry (section 1). If the
bucket name or region differ from the defaults, change the URLs in the
page first.
