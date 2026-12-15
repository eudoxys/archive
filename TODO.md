# Package

- [x] Replace the arras module template with the `archive` package (this PR)
- [x] `DESIGN.md` draft 1 (agree on it, then mark agreed)
- [ ] Create the `approved` and `priority: *` labels and enable GitHub Pages (source: GitHub Actions)
- [ ] Add the `NSRDB_CREDENTIALS` and `AWS_ROLE_ARN` secrets for `update-archive.yaml`

# Bucket (archive/README.md)

- [x] Choose the data license: CC BY 4.0 (`s3/LICENSE.txt`, `opendata/DATASET.md`)
- [x] Apply to the AWS Open Data Sponsorship Program
- [x] Write the Registry of Open Data YAML, dataset documentation and tutorial notebook (`opendata/`)
- [ ] Onboarding handbook sections 2–4: registry draft pull request, logo and drafts email, terms, dedicated account (`opendata/README.md` checklist)
- [ ] Create the dedicated AWS account and the bucket (versioning, lifecycle, public read policy)
- [ ] Writer policy, maintainer SSO permission set, GitHub OIDC role
- [ ] First release (`YEAR.MONTH.0`)

# Data

- [ ] `archive import`: seed the WECC states from `eudoxys/wecc` (decision 13)
- [ ] `archive states --write archive/counties.csv`
- [ ] Weather 2018–last year for the EAST and ERCOT states (`archive update -i EAST`, `-i ERCOT`)
- [ ] 2018 reference loads for the EAST and ERCOT states (`archive update -k loads -y 2018`)
- [ ] EAST and ERCOT clusters (`archive clusters EAST`, `archive clusters ERCOT`) and their harmonics (`loads/_explore/explore_estimator.py`)
- [ ] Load estimates 2018–last year for all clustered counties

# Sibling packages

- [x] eudoxys/cache: read the archive bucket anonymously over HTTPS (then `eudoxys/wecc`) (decision 14; eudoxys/cache#3)

# Planned

- [ ] EIA 861M-anchored US county estimate (decision 17)
- [ ] EIA-930 validation of the county estimates (`archive/_validate/`)
