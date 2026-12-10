"""Fast tests of `archive.regions`"""

import pytest

from archive import regions

def test_interconnections():
    """Three interconnections, with aliases"""
    assert regions.interconnections() == ["EAST","ERCOT","WECC"]
    assert regions.interconnection_name("eastern") == "EAST"
    assert regions.interconnection_name("Texas") == "ERCOT"
    with pytest.raises(ValueError):
        regions.interconnection_name("ALASKA")

def test_states():
    """States by interconnection; split states are in each of theirs"""
    assert regions.states("ERCOT") == ["TX"]
    assert len(regions.states("WECC")) == 13 and "TX" in regions.states("WECC")
    assert len(regions.states("EAST")) == 40 and {"TX","MT","NM","SD","DC"} <= set(regions.states("EAST"))
    assert len(regions.states()) == 49

def test_counties():
    """Counties of a state, any interconnection; AK and HI are out of scope"""
    assert len(regions.counties("tx")) == 254
    with pytest.raises(ValueError):
        regions.counties("AK")

def test_interconnection():
    """A county's interconnection is the fips SYSTEM"""
    assert regions.interconnection("TX","El Paso") == "WECC"
    assert regions.interconnection("TX","Harris") == "ERCOT"
    assert regions.interconnection("NY","New_York") == "EAST"
    with pytest.raises(ValueError):
        regions.interconnection("TX","Nowhere")

def test_index():
    """The county index covers the contiguous US and DC"""
    data = regions.index()
    assert list(data.columns) == ["ST","COUNTY","FIPS","interconnection"]
    assert len(data) == 3108 and data.FIPS.is_unique
    assert data.interconnection.value_counts().to_dict() == {"EAST":2502,"WECC":407,"ERCOT":199}
