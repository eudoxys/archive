Validation
----------

## File contracts (CI)

Does every archived file have the shape its name promises? This check runs
in CI weekly and on demand (`validate-data.yaml`) and after each scheduled
update for the updated state (`update-archive.yaml`), reading the bucket
anonymously:

	python3 -m archive._validate.validate_files --bucket -s ST [-k KIND] [-y YEAR]
	python3 -m archive._validate.validate_files --bucket PATH ...
	python3 -m archive._validate.validate_files --local FILE ...

`-s`, `-k` and `-y` take lists and ranges (`-s RI,ME-NH -y 2018-2020`). Add
`-d` (`--debug`) to see the traceback of an error that stops the check.

### Inputs

| Input | File | Basis |
| ----- | ---- | ----- |
| archived data files | the archive bucket (`DESIGN.md` decision 20) | listed per state and kind, read anonymously |
| county list | `fips.counties.Counties` | `archive.regions` |

### Procedure

1. List the bucket's files of each selected state and kind
   (`validate_files.bucket_files`), keeping the selected years (files
   without a year in their name, such as the 2018 reference loads, are
   always kept), or take the PATHs given.
2. Read each file and check it with `contracts.check`: name, state and
   county, gzip, columns, one UTC row per hour of its year(s), no missing
   `elec_total_MW`. A damaged gzip file (CRC check failed, truncated) fails
   with an error naming the file.

Deletions cannot happen through the package (`archive.storage.Bucket` has
no delete operation) and are denied by the writer policy
(`archive/README.md`), so they are not checked here.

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
