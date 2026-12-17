"""Offline tests of utility and BA assignment on synthetic territories"""

import pandas as pd
from shapely.geometry import box, Polygon

from industry.territory import Territory, parse_features, normalize_county

def territory() -> Territory:
    """Two counties side by side; utility 1 covers both, utility 2 overlaps
    the east half of county 10001, utility 3 serves only by EIA-861 listing"""
    polygons = pd.DataFrame({"utility_id":[1,2],"name":["Big Utility","Coop"],
        "geometry":[box(0,0,2,1),box(0.5,0,1,1)]})
    counties = pd.DataFrame({"fips":["10001","10003"],"geometry":[box(0,0,1,1),box(1,0,2,1)]})
    listed = pd.DataFrame({"utility_id":[1,2,1,3],"state":["DE"]*4,
        "fips":["10001","10001","10003","10003"]})
    sales = pd.DataFrame({"utility_id":[1,2,2,3],
        "utility_name":["Big Utility","Coop","Coop","Muni"],
        "state":["DE"]*4,"ba":["PJM","PJM","MISO","PJM"],"service":["Bundled","Energy","Bundled","Bundled"],
        "ind_MWh":[100.0,500.0,10.0,1.0],"tot_MWh":[1000.0,50.0,60.0,5.0]})
    zipcodes = pd.DataFrame({"zip":["19901","19901","19977"],"utility_id":[1,2,3],
        "state":["DE"]*3})
    return Territory(2022,polygons=polygons,counties=counties,listed=listed,sales=sales,
        zipcodes=zipcodes)

def test_point_single():
    """A point in one territory is assigned to it with no overlap"""
    found = territory().assign("DE","10001",latitude=0.5,longitude=0.25)
    assert found["utility_id"] == 1 and not found["territory_overlap"]
    assert found["territory_utilities"] == "Big Utility" and found["ba"] == "PJM"
    assert found["utility_method"] == "point"

def test_point_overlap():
    """Overlapping territories are flagged and listed; bundled service wins"""
    found = territory().assign("DE","10001",latitude=0.5,longitude=0.75)
    assert found["territory_overlap"]
    assert found["territory_utilities"] == "Big Utility|Coop"
    assert found["utility_id"] in (1,2)
    # both have bundled or delivery service in DE; Coop has more industrial sales
    assert found["utility_id"] == 2 and found["ba"] == "MISO"

def test_county_fallback():
    """Without coordinates, EIA-861 county utilities are ranked by area share"""
    found = territory().assign("DE","10003")
    assert found["utility_method"] == "county" and found["territory_overlap"]
    assert found["utility_id"] == 1, "largest area share not chosen"
    assert found["territory_utilities"] == "Big Utility|Muni"

def test_county_invalid_polygon():
    """A self-intersecting territory polygon is repaired instead of failing"""
    base = territory()
    bowtie = Polygon([(1,0),(2,1),(2,0),(1,1),(1,0)]) # covers half of county 10003
    assert not bowtie.is_valid
    polygons = pd.DataFrame({"utility_id":[1,3],"name":["Big Utility","Muni"],
        "geometry":[box(0,0,1,1),bowtie]})
    terr = Territory(2022,polygons=polygons,counties=base.counties,listed=base.listed,
        sales=base.sales,zipcodes=base.zipcodes)
    shares = terr.county("10003")
    assert abs(shares[3]-0.5) < 1e-9 and shares[1] == 0
    found = terr.assign("DE","10003")
    assert found["utility_method"] == "county" and found["utility_id"] == 3

def test_no_service():
    """No coordinates and no county gives no utility"""
    found = territory().assign("DE","")
    assert pd.isna(found["utility_id"]) and found["utility_method"] == "none"

def test_county_of():
    """Points are placed in counties"""
    assert territory().county_of(0.5,1.5) == "10003"
    assert territory().county_of(5,5) == ""

def test_parse_features():
    """GeoJSON properties are matched without regard to case; bad ids skipped"""
    square = {"type":"Polygon","coordinates":[[[0,0],[1,0],[1,1],[0,0]]]}
    features = [
        {"properties":{"id":"123","name":"A"},"geometry":square},
        {"properties":{"ID":"NOT AVAILABLE","NAME":"B"},"geometry":square},
        {"properties":{"ID":"7","NAME":"C"},"geometry":None},
        ]
    data = parse_features(features)
    assert list(data["utility_id"]) == [123] and list(data["name"]) == ["A"]

def test_normalize_county():
    """County names match across sources, keeping Baltimore City distinct"""
    assert normalize_county("NEW CASTLE COUNTY") == normalize_county("New Castle")
    assert normalize_county("Saint Louis") == normalize_county("St. Louis County")
    assert normalize_county("Baltimore City") != normalize_county("Baltimore")

def test_territories_minimum(monkeypatch):
    """Endpoints returning a regional subset are skipped for the next one"""
    square = {"type":"Polygon","coordinates":[[[0,0],[1,0],[1,1],[0,0]]]}
    small = [{"properties":{"ID":"1","NAME":"A"},"geometry":square}]
    large = [{"properties":{"ID":str(n),"NAME":"B"},"geometry":square} for n in range(3)]
    monkeypatch.setattr(Territory,"MIN_FEATURES",3)
    monkeypatch.setattr(Territory,"URLS",["small","large"])
    monkeypatch.setattr(Territory,"_query",classmethod(lambda cls,url: small if url == "small" else large))
    assert len(Territory.territories()) == 3
    monkeypatch.setattr(Territory,"URLS",["small"])
    import pytest # pylint: disable=import-outside-toplevel
    with pytest.raises(RuntimeError,match="only 1 features"):
        Territory.territories(refresh=True)

def test_zip_step():
    """Without coordinates, a listed ZIP code gives the candidates (decision 29)"""
    found = territory().assign("DE","10003",zipcode="19901-1234")
    assert found["utility_method"] == "zip" and found["territory_overlap"]
    assert found["territory_utilities"] == "Big Utility|Coop" and found["utility_id"] == 2
    single = territory().assign("DE","10003",zipcode="19977")
    assert single["utility_method"] == "zip" and single["utility_id"] == 3
    assert not single["territory_overlap"]

def test_zip_after_point():
    """A point in a territory wins over the ZIP code; unknown ZIP codes fall to the county"""
    assert territory().assign("DE","10001",0.5,0.25,"19977")["utility_method"] == "point"
    assert territory().assign("DE","10003",zipcode="00000")["utility_method"] == "county"

def test_zip_lookup(monkeypatch):
    """The OpenEI look-up files are combined, ZIP codes padded, ids numeric"""
    files = {"iou":"zip,eiaid,utility_name,state,service_type,ownership,comm_rate,ind_rate,res_rate\n"
            "1001,5027,Delmarva,DE,Bundled,Investor Owned,0,0,0\n",
        "non":"zip,eiaid,utility_name,state,service_type,ownership,comm_rate,ind_rate,res_rate\n"
            "19977,3,Muni,DE,Bundled,Municipal,0,0,0\nbad,x,y,DE,Bundled,Municipal,0,0,0\n"}
    import industry.territory as module # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(module,"download",
        lambda url,**kw: (files["non"] if "non_iou" in url else files["iou"]).encode())
    data = Territory.zip_lookup(2022)
    assert sorted(data["zip"]) == ["01001","19977"] and set(data["utility_id"]) == {5027,3}
