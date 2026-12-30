"""Review the contents of the archived files

Run with

    marimo run archive/_review/review.py

Select a state, county and file of the archive bucket to see its contents as
a table and as a time-series plot. See `archive/_review/README.md`.
"""

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="full", app_title="Archive review")

with app.setup:
    import marimo as mo
    import pandas as pd
    import plotly.express as px

    from archive._validate import contracts
    from archive.storage import Bucket, StorageError

    KINDS = ["weather", "loads"]
    ALL_STATES = "(all states)"
    STATE_FILES = "(state files)"


@app.function
def list_states(bucket):
    """States with files in the bucket, after `ALL_STATES` if there are package-wide files"""
    states = sorted({x for kind in KINDS for x in bucket.list_folders(f"archive/{kind}")})
    shared = any(bucket.list_files(f"archive/{kind}", recursive=False) for kind in KINDS)
    return ([ALL_STATES] if shared else []) + states


@app.function
def list_state(bucket, state):
    """Files of a state, as {county: {"kind/name": path}}"""
    result = {}
    for kind in KINDS:
        if state == ALL_STATES:
            paths = bucket.list_files(f"archive/{kind}", recursive=False)
        else:
            paths = bucket.list_files(f"archive/{kind}/{state}")
        for path in paths:
            folders = path.split("/")[3:-1]  # after archive/KIND/ST
            county = folders[0].replace("_", " ") if folders else STATE_FILES
            result.setdefault(county, {})[f"{kind}/{path.rsplit('/', 1)[1]}"] = path
    return dict(sorted(result.items()))


@app.function
def read_table(path, data):
    """Contents of a CSV file, with a UTC `timestamp` index if its first column is a time"""
    frame = contracts._frame(path, data)  # pylint: disable=protected-access
    if len(frame) and not pd.api.types.is_numeric_dtype(frame.index):
        times = pd.to_datetime(frame.index, utc=True, errors="coerce", format="ISO8601")
        if not times.hasnans:
            frame.index = times.rename("timestamp")
    return frame


@app.function
def pick(options, *wanted):
    """First of the `wanted` values that is in `options`, else the first option"""
    return next((x for x in wanted if x in options), next(iter(options), None))


@app.cell(hide_code=True)
def _():
    mo.md("""
    # Archive review

    Contents of the files in the `weather` and `loads` folders of the archive bucket.
    """)
    return


@app.cell
def _(county_ui, file_ui, state_ui):
    mo.hstack([state_ui, county_ui, file_ui], justify="start")
    return


@app.cell
def _(bucket, file_path, frame):
    mo.md(f"[`{file_path}`]({bucket.url(file_path)}): {len(frame):,} rows, {len(frame.columns)} column{'s' if len(frame.columns) != 1 else ''}")
    return


@app.cell
def _(plot_view, selected, table_view):
    mo.ui.tabs(
        {"Data": table_view, "Plot": plot_view},
        value=selected.get("tab", "Data"),
        on_change=lambda x: selected.update(tab=x),
    )
    return


@app.cell
def _():
    bucket = Bucket()
    selected = {}  # last file, column and tab, kept when the controls are rebuilt
    return bucket, selected


@app.cell
def _(bucket):
    # state selection
    try:
        with mo.status.spinner("Listing states"):
            _states = list_states(bucket)
    except StorageError as _err:
        mo.stop(True, mo.callout(str(_err), kind="danger"))
    mo.stop(not _states, mo.callout(f"{bucket} has no weather or loads files", kind="warn"))
    state_ui = mo.ui.dropdown(
        label="State:",
        options=_states,
        value=next((x for x in _states if x != ALL_STATES), ALL_STATES),
        allow_select_none=False,
    )
    return (state_ui,)


@app.cell
def _(bucket, state_ui):
    # county selection
    try:
        with mo.status.spinner(f"Listing {state_ui.value}"):
            files = list_state(bucket, state_ui.value)
    except StorageError as _err:
        mo.stop(True, mo.callout(str(_err), kind="danger"))
    mo.stop(not files, mo.callout(f"{state_ui.value} has no files", kind="warn"))
    county_ui = mo.ui.dropdown(
        label="County:",
        options=list(files),
        value=next((x for x in files if x != STATE_FILES), STATE_FILES),
        allow_select_none=False,
        searchable=True,
    )
    return county_ui, files


@app.cell
def _(county_ui, files, selected):
    # file selection
    county_files = files[county_ui.value]
    file_ui = mo.ui.dropdown(
        label="File:",
        options=list(county_files),
        value=pick(county_files, selected.get("file")),
        allow_select_none=False,
        on_change=lambda x: selected.update(file=x),
    )
    return county_files, file_ui


@app.cell
def _(bucket, county_files, file_ui):
    # file contents
    file_path = county_files[file_ui.value]
    try:
        with mo.status.spinner(f"Reading {file_path}"):
            _data = bucket.get(file_path)
            mo.stop(_data is None, mo.callout(f"{file_path} is no longer in {bucket}", kind="warn"))
            frame = read_table(file_path, _data)
    except (StorageError, ValueError) as _err:
        mo.stop(True, mo.callout(str(_err), kind="danger"))
    return file_path, frame


@app.cell
def _(frame):
    table_view = mo.ui.table(frame.reset_index(), selection=None, page_size=24)
    return (table_view,)


@app.cell
def _(frame, selected):
    # column selection
    columns = list(frame.select_dtypes("number").columns)
    column_ui = (
        mo.ui.dropdown(
            label="Column:",
            options=columns,
            value=pick(columns, selected.get("column"), contracts.ENDUSE),
            allow_select_none=False,
            on_change=lambda x: selected.update(column=x),
        )
        if len(columns) > 1
        else None
    )
    return column_ui, columns


@app.cell
def _(column_ui, columns, file_path, frame):
    # time-series plot
    _column = column_ui.value if column_ui is not None else pick(columns)
    if not isinstance(frame.index, pd.DatetimeIndex):
        _plot = mo.callout(f"{file_path} is not a time series: its first column is not a time", kind="neutral")
    elif _column is None:
        _plot = mo.callout(f"{file_path} has no numeric column to plot", kind="neutral")
    elif frame[_column].isna().all():
        _plot = mo.callout(f"{_column} has no values in {file_path}", kind="warn")
    else:
        _plot = px.line(x=frame.index, y=frame[_column], labels={"x": "Time (UTC)", "y": _column}, render_mode="webgl")
        _plot.update_traces(line={"color": "#257de0", "width": 1}, hovertemplate="%{x|%Y-%m-%d %H:%M} UTC<br>%{y:,.4g}")
        _plot.update_layout(height=550, margin={"t": 20}, hovermode="x", template="plotly_white")
    plot_view = mo.vstack([x for x in [column_ui, _plot] if x is not None])
    return (plot_view,)


if __name__ == "__main__":
    app.run()
