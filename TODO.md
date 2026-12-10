# Package

- [x] Replace the arras module template with the `archive` package (this PR)
- [x] `DESIGN.md` draft 1 (agree on it, then mark agreed)
- [ ] Create the `approved` and `priority: *` labels and enable GitHub Pages (source: GitHub Actions)
- [ ] Add the `NSRDB_CREDENTIALS` secret for `update-archive.yaml`
- [ ] First release (`YEAR.MONTH.0`)

# Data

- [ ] `archive import`: seed the WECC states from `eudoxys/wecc` (decision 13)
- [ ] `archive states --write archive/counties.csv`
- [ ] Weather 2018–last year for the EAST and ERCOT states (`archive update -i EAST`, `-i ERCOT`)
- [ ] 2018 reference loads for the EAST and ERCOT states (`archive update -k loads -y 2018`)
- [ ] EAST and ERCOT clusters (`archive clusters EAST`, `archive clusters ERCOT`) and their harmonics (`loads/_explore/explore_estimator.py`)
- [ ] Load estimates 2018–last year for all clustered counties

# Sibling packages

- [ ] eudoxys/cache: read `eudoxys/archive` (then `eudoxys/wecc`) through the GitHub API (decision 14)

# Planned

- [ ] EIA 861M-anchored US county estimate (decision 17)
- [ ] EIA-930 validation of the county estimates (`archive/_validate/`)
