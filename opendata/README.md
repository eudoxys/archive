# AWS Open Data release documents

This folder holds what the [AWS Open Data onboarding handbook for data
providers](https://assets.opendata.aws/aws-onboarding-handbook-for-data-providers-en-US.pdf)
asks for in its sections 2 to 4, for the `eudoxys-archive` bucket. Section 1
(the application) is done. Sections 5 (preparing and uploading data) and 6
(launch) are covered by `archive/README.md` and the `archive` commands.

| File | Handbook item | Where it goes |
|---|---|---|
| `eudoxys-archive.yaml` | 2: Registry of Open Data entry | draft pull request adding `datasets/eudoxys-archive.yaml` to [awslabs/open-data-registry](https://github.com/awslabs/open-data-registry) |
| `DATASET.md` | 2: dataset documentation (organization, data dictionary, sources, license) | `Documentation` field of the registry entry |
| `get-to-know-a-dataset.ipynb` | 2: tutorial notebook from AWS's [template](https://github.com/awslabs/open-data-docs/tree/main/get-to-know-a-dataset) | first `DataAtWork` tutorial of the registry entry |
| `../s3/LICENSE.txt` | 2: data license (CC BY 4.0) | bucket root, next to `index.html` |
| `../s3/index.html` | 2: landing page (links the above) | bucket root; `Explore` link of the registry entry |

The notebook is kept with its outputs cleared, as the template asks. Run it
with `jupyter nbconvert --to notebook --execute --stdout opendata/get-to-know-a-dataset.ipynb > /dev/null`
(needs `boto3`, `pandas`, `numpy`, `matplotlib`, and network access to the
bucket) and clear its outputs again before committing
(`jupyter nbconvert --clear-output --inplace opendata/get-to-know-a-dataset.ipynb`).

## Release checklist

The handbook asks for the section 2 drafts and the section 3 agreement
**within two weeks of the acceptance email**, and for launch within two
quarters.

### Section 2: documentation, tutorial, registry entry

- [x] Merge this folder into `main` so the GitHub URLs in the YAML resolve.
- [x] Publish the landing page and license to the bucket root
      (`archive/README.md` section 5.5):
      ```bash
      aws s3 cp s3/index.html s3://eudoxys-archive/index.html \
          --content-type "text/html; charset=utf-8" --cache-control "max-age=3600"
      aws s3 cp s3/LICENSE.txt s3://eudoxys-archive/LICENSE.txt \
          --content-type "text/plain; charset=utf-8" --cache-control "max-age=3600"
      ```
- [x] Open a **draft** pull request to `awslabs/open-data-registry` that adds
      `datasets/eudoxys-archive.yaml` (a copy of `eudoxys-archive.yaml`). The
      file name sets the registry URL,
      `https://registry.opendata.aws/eudoxys-archive/`. Pull request text: see
      [Drafts](#drafts) below.
- [x] Email the Eudoxys logo (wider than 160 px; PNG or SVG) to
      opendata@amazon.com with the confirmation email below.
- [x] Email opendata@amazon.com: intent to proceed and links to the three
      drafts (see [Drafts](#drafts)).

### Section 3: terms and conditions

- [x] An authorized representative of Eudoxys Sciences LLC reads the
      [Terms and Conditions](https://aws.amazon.com/opendata/open-data-sponsorship-program/terms/)
      and accepts them with the agreement form at
      <https://pages.awscloud.com/open-data-sponsorship-program.html>.
      Questions go to opendata@amazon.com.

### Section 4: dedicated AWS account

- [x] Create a new AWS account used only for this dataset (billing details
      are still required), not part of another AWS Organization. If the
      existing `eudoxys-archive` bucket is in another account, either
      have that account linked if it holds nothing else, or recreate the
      bucket in the new account (`archive/README.md` section 2) and copy the
      objects; a bucket name can only be reused after the old bucket is
      deleted, so plan that step with the Open Data team.
- [x] Email the 12-digit account number and the account's root email to
      opendata@amazon.com (draft below).
- [ ] Accept the invitation to the Open Data billing organization within
      its few days of validity (AWS Organizations console, Invitations).
- [ ] Wait for written confirmation of the link from opendata@amazon.com.
      Never leave that organization: the account owner would then pay the
      charges.
- [ ] Create the SNS object-created topic `eudoxys-archive-object_created`
      and the bucket's event notification (`archive/README.md` section 2.5,
      AWS's own guidance for program datasets), then replace `ACCOUNT_ID`
      in the topic ARN of `eudoxys-archive.yaml`, `DATASET.md` and the
      registry pull request.
- [ ] Use only Amazon S3 (and the SNS topic above) in the account unless the Open Data team allows
      another service; set up the writer policy, SSO and the GitHub OIDC
      role as in `archive/README.md` sections 2.4, 3 and 4.

## Drafts

These texts are for outside submissions and are sent only by the
maintainer. Replace the bracketed fields.

### Email: intent, drafts, and logo (section 2)

> **To:** opendata@amazon.com
> **Subject:** Eudoxys US County Load and Weather Archive: onboarding drafts
>
> Hello Open Data team,
>
> Eudoxys Sciences LLC confirms that it will proceed with the AWS Open Data
> Sponsorship Program for the Eudoxys US County Load and Weather Archive
> (bucket `eudoxys-archive`, `us-west-2`). The draft onboarding documents
> are:
>
> - Registry of Open Data entry (draft pull request):
>   [URL of the awslabs/open-data-registry pull request]
> - Dataset documentation:
>   https://github.com/eudoxys/archive/blob/main/opendata/DATASET.md
> - Tutorial notebook:
>   https://github.com/eudoxys/archive/blob/main/opendata/get-to-know-a-dataset.ipynb
>
> The terms and conditions [have been accepted on DATE / will be accepted
> by DATE] through the agreement form. Our logo for the dataset page is
> attached.
>
> Regards,
> David P. Chassin, Eudoxys Sciences LLC

### Email: AWS account (section 4)

> **To:** opendata@amazon.com
> **Subject:** Eudoxys US County Load and Weather Archive: AWS account for linking
>
> Hello Open Data team,
>
> The dedicated AWS account for the Eudoxys US County Load and Weather
> Archive is ready to be linked to the Open Data billing organization:
>
> - Account number: [12-digit account ID]
> - Account email: [root email of the account]
>
> [Optional: We would prefer to be invoiced rather than charged to a
> credit card.]
>
> Regards,
> David P. Chassin, Eudoxys Sciences LLC

### Pull request to `awslabs/open-data-registry` (section 2)

Open it as a draft, with the file `datasets/eudoxys-archive.yaml`.

> **Title:** Add Eudoxys US County Load and Weather Archive
>
> Adds the registry entry of the Eudoxys US County Load and Weather Archive
> (`s3://eudoxys-archive`, `us-west-2`), accepted into the Open Data
> Sponsorship Program: hourly weather (NSRDB) and electric load data for
> every county of the contiguous United States, as gzipped CSV files.
> Documentation, the "Get To Know A Dataset" tutorial, and the landing page
> are linked from the entry.
