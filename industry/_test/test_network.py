"""Network tests on the conventional small case (Delaware, 2022)

These download the real sources (first run: about 600 MB, mostly the FRS
national file and the EIA-860 annual files) and check the layouts the
readers expect. Each source has its own test so a layout change is easy to
locate. Run them alone with

    pytest -m network industry/_test/test_network.py
"""

import pytest

pytestmark = pytest.mark.network

YEAR = 2022
STATE = "DE"

def test_ghgrp():
    """GHGRP multi-year workbook layout"""
    from industry import GHGRP # pylint: disable=import-outside-toplevel
    data = GHGRP()
    assert len(data) > 2000
    assert data["year_start"].notna().mean() > 0.95
    assert (data["state"] == STATE).sum() > 5

def test_frs():
    """FRS national single file layout"""
    from industry import FRS # pylint: disable=import-outside-toplevel
    data = FRS(states=STATE)
    assert len(data) > 100
    assert (data["fips"] != "").mean() > 0.5

def test_establishments():
    """CBP county file layout"""
    from industry import Establishments # pylint: disable=import-outside-toplevel
    data = Establishments(YEAR)
    assert data.cbp_year <= YEAR
    assert data.loc["10003"]["establishments"].sum() > 100

def test_qpc():
    """Census QPC quarterly table layout"""
    from industry import QPC # pylint: disable=import-outside-toplevel
    data = QPC(YEAR)
    assert data.qpc_year == YEAR
    assert set(data.index.get_level_values("quarter")) == {1,2,3,4}
    assert data["hours_per_week"].notna().mean() > 0.8

def test_inventory():
    """NREL county industrial energy inventory layout, scaled to EIA-861"""
    from industry import Inventory # pylint: disable=import-outside-toplevel
    from industry.inventory import state_sales # pylint: disable=import-outside-toplevel
    data = Inventory(YEAR)
    delaware = data[data.index.get_level_values("fips").str.startswith("10")]
    assert delaware["elec_MWh"].sum() == pytest.approx(state_sales(YEAR)["DE"],rel=1e-6)

def test_territory():
    """HIFLD retail service territory layer and Census county boundaries"""
    from industry import Territory # pylint: disable=import-outside-toplevel
    territory = Territory(YEAR)
    if len(territory.polygons) == 0:
        pytest.xfail("no territory endpoint answered (see territory.py caveats)")
    assert len(territory.polygons) > 2000
    found = territory.assign(STATE,"10003",latitude=39.74,longitude=-75.55) # Wilmington
    assert found["utility_method"] == "point" and found["utility"]
    assert found["ba"] == "PJM"
    found = territory.assign(STATE,"10001",zipcode="19901") # Dover, no point
    assert found["utility_method"] == "zip" and found["utility"]

def test_catalog():
    """The Delaware catalog meets the package contract"""
    from industry import Catalog # pylint: disable=import-outside-toplevel
    data = Catalog(YEAR,states=STATE)
    assert len(data) > 5
    assert not data.duplicated(["facility_id","year"]).any()
    assert (data.loc[data["basis"] != "aggregate","nameplate_MW"] > 1).all()
    aggregates = data[data["basis"] == "aggregate"]
    assert not aggregates.duplicated(["fips","naics"]).any()
    assert aggregates["latitude"].notna().all()
    assert (data["state"] == STATE).all()
    assert (data["ba"] != "").mean() > 0.9
