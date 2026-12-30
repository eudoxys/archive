Review
------

Notebooks to look at the archived data. They read the bucket anonymously
(no AWS credentials) and write nothing.

## `review.py`: contents of one archived file

Run it from the repository root:

	pip install -e .
	marimo run archive/_review/review.py

Use `marimo edit` in place of `marimo run` to change the notebook. `marimo`
and `plotly` are installed with the `loads` package.

1. Select the **State**. The list has only the states with files in the
   bucket. `(all states)` is in the list when there are package-wide files,
   such as `loads/industry.csv.gz`.
2. Select the **County**. `(state files)` is in the list when the state has
   files that are not for one county, such as `loads/ST/units.csv.gz`.
3. Select the **File**, such as `weather/W_2018.csv.gz` or `loads/R.csv.gz`.

The **Data** tab shows the contents of the file as a table. The **Plot** tab
shows one column as a time series (UTC); drag to zoom and double-click to
reset. It has a **Column** dropdown when the file has more than one numeric
column. The file, column and tab stay selected when you change the county,
if the new county has the same file.

To read a different bucket, set `ARCHIVE_BUCKET` and `ARCHIVE_REGION` (see
`archive/storage.py`).

The notebook does not check the file contracts; see
[`archive/_validate/README.md`](../_validate/README.md). A file that cannot
be read (for example, a damaged gzip file) shows an error message.

The test is `archive/_test/test_review.py`.
