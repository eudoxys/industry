"""Site energy data (`industry/data/sites.csv`, decision 31)"""

import pandas as pd
import pytest
from fips import Counties

from industry.sites import Sites, PATH, COLUMNS, check

# EIA-861 industrial sales of Morenci Water and Electric (utility 12919), whose
# two industrial customers are the Morenci and Safford sites (GWh)
MORENCI_WATER_AND_ELECTRIC = {2018:2606.282,2019:2606.610,2020:2630.411,2021:2652.135,
    2022:2782.660,2023:2747.805,2024:2702.496,2025:2898.054}

def test_file():
    """The packaged file has the columns, valid values and real counties"""
    data = Sites()
    assert list(data.columns) == COLUMNS
    assert PATH.endswith("sites.csv") and len(data) >= 46
    counties = Counties()
    known = set(zip(counties["ST"],counties["COUNTY"]))
    assert set(zip(data["state"],data["county"])) <= known

def test_filter():
    """`year` and `states` select rows"""
    data = Sites(2018,states="AZ")
    assert set(data["year"]) == {2018} and set(data["state"]) == {"AZ"}
    assert data.set_index("site").loc["Morenci","energy_GWh"] == pytest.approx(2391.1)
    assert Sites(2017).empty
    assert set(Sites(states="AZ")["year"]) == set(range(2018,2026))

def test_morenci_utility_match():
    """Morenci plus Safford matches the utility's EIA-861 industrial sales"""
    data = Sites(states="AZ")
    total = data[data["site"].isin(["Morenci","Safford/Lone Star"])].groupby("year")["energy_GWh"].sum()
    for year,sales in MORENCI_WATER_AND_ELECTRIC.items():
        tolerance = 0.011 if year == 2021 else 0.002 # 2021: see the notes column
        assert total[year] == pytest.approx(sales,rel=tolerance), year

def test_shares():
    """The sites of a county, code and year replace at most all of its inventory energy"""
    data = Sites()
    total = data.dropna(subset=["naics"]).groupby(["state","county","naics","year"])["naics_share"].sum()
    assert (total <= 1 + 1e-9).all()

def test_check():
    """Bad tables are refused"""
    good = Sites().iloc[:2].copy()
    check(good)
    for change in [
            lambda x: x.drop(columns="notes"),
            lambda x: x.assign(energy_GWh=-1.0),
            lambda x: x.assign(naics_share=2.0),
            lambda x: x.assign(naics="21A"),
            lambda x: x.assign(state="Arizona"),
            lambda x: x.assign(source=""),
            lambda x: pd.concat([x,x.iloc[:1]]),
            ]:
        with pytest.raises(ValueError):
            check(change(good.copy()))

def test_path(tmp_path):
    """Another file can be read"""
    csvfile = tmp_path / "sites.csv"
    Sites().iloc[:3].to_csv(csvfile,index=False)
    assert len(Sites(path=str(csvfile))) == 3
