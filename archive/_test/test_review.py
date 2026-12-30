"""Fast tests of the notebook `archive/_review/review.py` against the fake bucket (`conftest.py`)"""

import gzip

import pandas as pd
import pytest

pytest.importorskip("marimo")
pytest.importorskip("plotly")

from archive._review import review # pylint: disable=wrong-import-position
from archive.storage import Bucket # pylint: disable=wrong-import-position

def _csv(columns:dict,name:str="timestamp") -> bytes:
    """Gzipped hourly CSV file with these columns"""
    index = pd.date_range("2018-01-01",periods=3,freq="h",tz="UTC",name=name)
    return gzip.compress(pd.DataFrame(columns,index=index).to_csv().encode(),mtime=0)

WEATHER = _csv({"temperature_degF":[1.0,2.0,3.0],"wind_mps":[4.0,5.0,6.0]})
ESTIMATE = _csv({"elec_total_MW":[1.0,2.0,3.0]})

def _run() -> dict:
    """Run the notebook with its default selections and return its variables"""
    return review.app.run()[1]

def test_lists(bucket):
    """States, counties and files are those in the bucket"""
    bucket.seed({"archive/weather/RI/Kent/W_2018.csv.gz":WEATHER,"archive/loads/CA/Los_Angeles/R.csv.gz":ESTIMATE,
        "archive/loads/CA/units.csv.gz":b"u"})
    store = Bucket()
    assert review.list_states(store) == ["CA","RI"]
    assert review.list_state(store,"CA") == {
        "(state files)":{"loads/units.csv.gz":"archive/loads/CA/units.csv.gz"},
        "Los Angeles":{"loads/R.csv.gz":"archive/loads/CA/Los_Angeles/R.csv.gz"}}
    bucket.seed({"archive/loads/industry.csv.gz":b"i"})
    assert review.list_states(store) == ["(all states)","CA","RI"]
    assert review.list_state(store,"(all states)") == {
        "(state files)":{"loads/industry.csv.gz":"archive/loads/industry.csv.gz"}}

def test_read_table():
    """Files whose first column is a time (named or not) get a UTC index; others are unchanged"""
    for name in ["timestamp",""]:
        frame = review.read_table("archive/loads/RI/Kent/R.csv.gz",_csv({"elec_total_MW":[1,2,3]},name))
        assert isinstance(frame.index,pd.DatetimeIndex) and str(frame.index.tz) == "UTC"
        assert frame.index.name == "timestamp" and len(frame) == 3
    assert list(review.read_table("x.csv",b"FIPS,units\n1001,5\n").index) == [1001]
    assert list(review.read_table("x.csv",b"county,units\nKent,5\n").index) == ["Kent"]
    with pytest.raises(ValueError,match="damaged gzip"):
        review.read_table("x.csv.gz",WEATHER[:-9])

def test_notebook(bucket):
    """The column dropdown is there only when the file has several columns"""
    bucket.seed({"archive/weather/RI/Kent/W_2018.csv.gz":WEATHER})
    found = _run()
    assert found["file_path"] == "archive/weather/RI/Kent/W_2018.csv.gz" and len(found["frame"]) == 3
    assert found["column_ui"].value == "temperature_degF"
    bucket.seed({"archive/loads/AZ/Pima/Estimate_2018.csv.gz":ESTIMATE})
    found = _run()
    assert found["state_ui"].value == "AZ" and found["columns"] == ["elec_total_MW"]
    assert found["column_ui"] is None

@pytest.mark.parametrize("files,text",[
    ({},"has no weather or loads files"),
    ({"archive/loads/RI/Kent/R.csv.gz":WEATHER[:-9]},"damaged gzip"),
    ({"archive/loads/RI/units.csv":b"county,units\nKent,5\n"},"not a time series"),
    ({"archive/loads/RI/Kent/R.csv.gz":_csv({"elec_total_MW":[None]*3})},"has no values"),
    ])
def test_messages(bucket,files,text):
    """Files that cannot be read or plotted show a message, not a traceback"""
    bucket.seed(files)
    outputs,found = review.app.run()
    shown = [x.text for x in [*outputs,found.get("plot_view")] if hasattr(x,"text")]
    assert any(text in x for x in shown)
