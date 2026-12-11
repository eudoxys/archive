Validation
----------

## File contracts (CI)

Does every archived file have the shape its name promises? This check runs
in CI on every pull request that changes data (`validate-data.yaml`) and
after each scheduled update (`update-archive.yaml`):

	python3 -m archive._validate.validate_files --pr NUMBER
	python3 -m archive._validate.validate_files --branch BRANCH PATH ...
	python3 -m archive._validate.validate_files --local FILE ...

Add `-d` (`--debug`) to see the traceback of an error that stops the check.

### Inputs

| Input | File | Basis |
| ----- | ---- | ----- |
| changed data files | pull request files (GitHub API) | read at the PR head through the contents API |
| county list | `fips.counties.Counties` | `archive.regions` |

### Procedure

1. List the pull request's files (`validate_files.pr_files`, 100 per page,
   up to GitHub's 3,000-file limit).
2. Fail on any removed or renamed file under `archive/weather/` or
   `archive/loads/` (`DESIGN.md` decision 8).
3. Read each added or modified data file at the head and check it with
   `contracts.check`: name, state and county, gzip, columns, one UTC row per
   hour of its year(s), no missing `elec_total_MW`. A damaged gzip file (CRC check failed,
   truncated) fails with an error naming the file.

### Results

Pass/fail per file; no thresholds.

## County estimates against EIA-930 (planned)

Do the county load estimates, summed over the counties of each balancing
authority, reproduce EIA-930 hourly demand? Planned with the EIA-anchored
estimate (`DESIGN.md` decision 17), using `eia.form930` with the EIA key in
`~/.eia/api_key`. No thresholds are set before results are reviewed.

### Known gaps

- County-to-balancing-authority mapping is not yet chosen (`fips` `REGION`
  is an ISO/RTO or region, not a balancing authority).
- Estimates are uncalibrated, so energy bias is expected.
