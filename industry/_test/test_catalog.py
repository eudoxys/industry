"""Offline tests of the facility merge and catalog assembly on synthetic inputs"""

import logging
import numpy as np
import pandas as pd
import pytest

from industry.facilities import merge, COLUMNS as FACILITY_COLUMNS
from industry import catalog as catalog_module
from industry import _progress as progress_module
from industry import _cache as cache_module
from industry.catalog import Catalog, COLUMNS, major_interests
from industry.loadshape import hours
from industry._test.test_loadshape import qpc_table
from industry._test.test_territory import territory

def frs() -> pd.DataFrame:
    return pd.DataFrame({
        "registry_id":["110001","110002","110003","110004"],
        "name":["Mill","Plant","Shop","Mine"],
        "state":["DE"]*4,
        "fips":["10001","10001","10001","10003"],
        "county":["KENT"]*3+["NEW CASTLE"],
        "latitude":[0.5,0.5,np.nan,0.5],
        "longitude":[0.25,0.75,np.nan,1.5],
        "naics":["331110","331210","331110","212221"],
        "naics_all":["331110","331210","331110","212221"],
        "ghgrp_id":pd.array([1001,pd.NA,pd.NA,pd.NA],dtype="Int64"),
        "eia860_plant":pd.array([pd.NA,10017,pd.NA,pd.NA],dtype="Int64"),
        "interests":["AIR MAJOR","","TRI REPORTER","ICIS-NPDES NON-MAJOR"],
        }).set_index("registry_id")

def ghgrp() -> pd.DataFrame:
    return pd.DataFrame({"ghgrp_id":[1001,2002],"frs_id":["110001",""],"name":["Steel Mill","Closed"],
        "city":["",""],"state":["DE","DE"],"county":["KENT COUNTY","KENT COUNTY"],
        "latitude":[0.5,0.4],"longitude":[0.25,0.2],"naics":["331110","331110"],
        "year_start":pd.array([2011,2011],dtype="Int64"),"year_end":pd.array([pd.NA,2015],dtype="Int64"),
        "emissions_2023_tCO2e":[50000.0,np.nan]}).set_index("ghgrp_id")

def eia860() -> pd.DataFrame:
    return pd.DataFrame({"plant":[10017],"plant_name":["Plant CHP"],"state":["DE"],"county":["Kent"],
        "latitude":[0.5],"longitude":[0.75],"naics":["331210"],"td_owner":[1],"ba":["MISO"],
        "year_first":[2014.0],"year_last":[np.nan]}).set_index("plant")

def test_merge():
    """GHGRP and EIA-860 records link to FRS; unlinked records keep source ids"""
    data = merge(frs(),ghgrp(),eia860())
    assert list(data.columns) == FACILITY_COLUMNS
    assert data.loc["110001","sources"] == "frs+ghgrp" and data.loc["110001","name"] == "Steel Mill"
    assert data.loc["110001","location_source"] == "ghgrp"
    assert data.loc["110002","sources"] == "frs+eia860" and data.loc["110002","location_source"] == "eia860"
    assert data.loc["110002","year_start"] == 2014 and pd.isna(data.loc["110002","year_end"])
    assert data.loc["GHGRP-2002","year_end"] == 2015 and data.loc["GHGRP-2002","fips"] == "10001"
    assert data.loc["110001","emissions_tCO2e"] == 50000

def inputs(cell_MWh:float=8760*20):
    """Inventory and establishments for two cells: steel in 10001 and mining in 10003"""
    inventory = pd.DataFrame({"fips":["10001","10003"],"naics":["331110","212221"],
        "elec_MWh":[cell_MWh,cell_MWh/2],"base_MWh":[1.0,1.0]}).set_index(["fips","naics"])
    establishments = pd.DataFrame({"fips":["10001"]*3+["10003"],"naics":["331110","331110","331210","212221"],
        "size_class":["n1000","n<5","n100_249","n50_99"],"establishments":[1.0,6.0,2.0,1.0],
        "employees_mean":[1500.0,2.0,150.0,70.0],"estimated":[False]*4}).set_index(["fips","naics","size_class"])
    return inventory,establishments

def catalog(**kwargs) -> Catalog:
    inventory,establishments = inputs(kwargs.pop("cell_MWh",8760*20))
    return Catalog(2022,states="DE",facilities=merge(frs(),ghgrp(),eia860()),inventory=inventory,
        establishments=establishments,qpc=qpc_table(120),territory=territory(),**kwargs)

def test_catalog_contract():
    """Columns, unique keys, threshold, invariants and flags"""
    data = catalog()
    assert list(data.columns) == COLUMNS
    assert not data.duplicated(["facility_id","year"]).any()
    assert (data.loc[data["basis"] != "aggregate","nameplate_MW"] > 1).all()
    assert (data["minimum_MW"] <= data["average_MW"]+1e-9).all()
    assert (data["average_MW"] <= data["peak_MW"]+1e-9).all()
    assert (data["peak_MW"] <= data["nameplate_MW"]+1e-9).all()
    assert data["peak_hour"].between(0,23).all() and data["peak_doy"].between(1,365).all()
    assert (data["agricultural"] == data["naics"].str.startswith("11")).all()
    assert set(data["basis"]) <= {"registry","synthetic","override","aggregate"}

def test_catalog_allocation():
    """The largest slot goes to the GHGRP facility; closed facilities are excluded;
    energy of a cell is conserved over all its slots"""
    data = catalog(cell_MWh=8760*2000).set_index("facility_id")
    assert "GHGRP-2002" not in data.index, "closed facility included"
    steel = data[data["naics"].str.startswith("331")]
    assert steel["average_MW"].idxmax() == "110001"
    total = 1500 + 6*2 + 2*150
    assert data.loc["110001","average_MW"] == pytest.approx(2000*1500/total)
    assert data.loc["110001","shape_source"] == "qpc" and data.loc["110003","shape_source"] == "qpc"
    mine = data.loc["110004"]
    assert mine["shape_source"] == "flat" and mine["peak_MW"] == pytest.approx(mine["average_MW"])

def test_catalog_synthetic():
    """Slots left after named facilities become synthetic facilities"""
    data = catalog(cell_MWh=8760*2000).set_index("facility_id")
    synthetic = data[data["basis"] == "synthetic"]
    assert len(synthetic) > 0
    assert synthetic.index.str.match(r"SYN-10001-331\d{3}-\d+").all()
    assert (synthetic["name"] == "").all() and synthetic["latitude"].isna().all()

def test_catalog_threshold():
    """Small cells drop below the nameplate threshold when not aggregated"""
    assert len(catalog(cell_MWh=1.0,aggregate=False)) == 0
    assert (catalog(aggregate=False)["nameplate_MW"] > 1).all()

def test_catalog_aggregate():
    """Loads at or below 1 MW become one row per county and NAICS code at the
    county centroid; energy is conserved, the peak is coincident, nameplates add"""
    data = catalog(cell_MWh=1.0)
    assert len(data) > 0 and (data["basis"] == "aggregate").all()
    assert not data.duplicated(["fips","naics"]).any()
    assert data["facility_id"].str.fullmatch(r"AGG-\d{5}-\d+").all()
    assert (data["name"] == "AGGREGATED "+data["naics"]+" LESS THAN 1MW").all()
    assert (data["location_source"] == "county_centroid").all()
    assert data["latitude"].between(38,40).all() and data["longitude"].between(-76,-75).all()
    assert (data["nameplate_source"] == "aggregate").all()
    assert (data["minimum_MW"] <= data["average_MW"]+1e-12).all()
    assert (data["average_MW"] <= data["peak_MW"]+1e-12).all()
    assert (data["peak_MW"] <= data["nameplate_MW"]+1e-12).all()
    assert data["year_start"].isna().all() and data["year_end"].isna().all()
    assert data["average_MW"].sum()*8760 == pytest.approx(1.0+0.5)
    assert data.energy["below_MWh"].sum() == pytest.approx(data["average_MW"].sum()*8760)
    mixed = catalog()
    assert (mixed.loc[mixed["basis"] != "aggregate","nameplate_MW"] > 1).all()
    assert mixed["average_MW"].sum()*8760 == pytest.approx(8760*20*1.5)

def test_aggregate_loads():
    """Coincident peak and minimum of members with different hourly loads;
    averages and nameplates add"""
    index = hours(2022)
    first = pd.Series(1.0,index=index)
    first.iloc[100] = 3.0
    second = pd.Series(2.0,index=index)
    second.iloc[200] = 5.0
    second.iloc[300] = 0.5
    small = pd.DataFrame({"facility_id":["A","B","C"],"fips":["10001","10001","10003"],
        "naics":["331110","331110","331110"],"state":["DE"]*3,"county":["Kent"]*3,
        "average_MW":[first.mean(),second.mean(),0.5],"nameplate_MW":[0.9,0.8,0.7],
        "shape_source":["override","override","flat"],"sources":["frs+ghgrp","frs","nrel+cbp"]})
    data = catalog_module.aggregate_loads(small,{0:first,1:second,2:pd.Series(1.0,index=index)}
        ).set_index("facility_id")
    row = data.loc["AGG-10001-331110"]
    assert row["average_MW"] == pytest.approx(first.mean()+second.mean())
    assert row["peak_MW"] == pytest.approx(6.0) # coincident, not 3+5
    assert row["minimum_MW"] == pytest.approx(1.5)
    assert row["nameplate_MW"] == pytest.approx(1.7)
    assert row["sources"] == "frs+ghgrp" and row["shape_source"] == "override"
    assert row["peak_doy"] == 9 and row["peak_hour"] == (200-5) % 24
    assert data.loc["AGG-10003-331110","sources"] == "nrel+cbp"
    with pytest.raises(ValueError):
        catalog_module.aggregate_loads(small,{0:first,1:second.iloc[:10],2:first})

def test_catalog_nameplates_and_override():
    """Reported nameplates above the modeled value win; measured load overrides"""
    measured = pd.Series(5.0,index=hours(2022))
    measured.iloc[10] = 9.0
    data = catalog(nameplates={"110001":[1e6,2e6]},override={"110004":measured}).set_index("facility_id")
    assert data.loc["110001","nameplate_MW"] == 2e6 and data.loc["110001","nameplate_source"] == "reported"
    assert data.loc["110004","basis"] == "override" and data.loc["110004","peak_MW"] == pytest.approx(9.0)

def test_catalog_service_and_checks():
    """Utility and BA come from the territory; EIA-860 differences are checked"""
    data = catalog(cell_MWh=8760*2000)
    plant = data.set_index("facility_id").loc["110002"]
    assert plant["territory_overlap"] and plant["territory_utilities"] == "Big Utility|Coop"
    checks = data.checks
    assert set(checks.columns) == {"facility_id","check","eia860","assigned","message"}
    assert data.checks[data.checks["facility_id"] == "110002"].empty or \
        set(data.checks.loc[data.checks["facility_id"] == "110002","check"]) <= {"utility","ba"}

def test_catalog_assignment_error():
    """A facility whose utility assignment fails is flagged; the catalog is still built"""
    full = catalog()
    terr = territory()
    assign = terr.assign
    def failing(state,fips="",latitude=None,longitude=None,zipcode=""):
        if fips == "10003":
            raise RuntimeError("TopologyException: side location conflict")
        return assign(state,fips,latitude,longitude,zipcode)
    terr.assign = failing
    inventory,establishments = inputs()
    data = Catalog(2022,states="DE",facilities=merge(frs(),ghgrp(),eia860()),inventory=inventory,
        establishments=establishments,qpc=qpc_table(120),territory=terr)
    assert len(data) == len(full)
    bad = data[data["fips"] == "10003"]
    assert len(bad) > 0 and (bad["utility_method"] == "none").all()
    assert bad["utility_id"].isna().all() and (bad["ba"] == "").all()
    good = data[data["fips"] != "10003"]
    assert (good["utility_method"] != "none").all()
    errors = data.checks[data.checks["check"] == "error"]
    assert set(errors["facility_id"]) == set(bad["facility_id"])
    assert errors["message"].str.contains("side location conflict").all()

def test_catalog_agriculture_named_only():
    """Crop and animal production energy goes to named facilities only, in
    equal shares; the energy report accounts for every cell"""
    farms = pd.DataFrame({
        "registry_id":["120001","120002","120003"],
        "name":["Dairy A","Dairy B","Small Ranch"],
        "state":["DE"]*3,"fips":["10001","10001","10003"],"county":["KENT","KENT","NEW CASTLE"],
        "latitude":[0.5,0.5,np.nan],"longitude":[0.25,0.25,np.nan],
        "naics":["112120","112120","112210"],"naics_all":["112120","112120","112210"],
        "ghgrp_id":pd.array([pd.NA]*3,dtype="Int64"),"eia860_plant":pd.array([pd.NA]*3,dtype="Int64"),
        "interests":["ICIS-NPDES NON-MAJOR","",""],
        }).set_index("registry_id")
    inventory,establishments = inputs()
    farm_cells = pd.DataFrame({"fips":["10001","10003","10003"],"naics":["112120","112210","111150"],
        "elec_MWh":[8760*4.0,8760*0.5,8760*3.0],"base_MWh":[1.0]*3}).set_index(["fips","naics"])
    inventory = pd.concat([inventory,farm_cells])
    cbp_farm = pd.DataFrame({"fips":["10001"],"naics":["112120"],"size_class":["n100_249"],
        "establishments":[5.0],"employees_mean":[150.0],"estimated":[False]}) \
        .set_index(["fips","naics","size_class"])
    establishments = pd.concat([establishments,cbp_farm])
    data = Catalog(2022,states="DE",facilities=merge(pd.concat([frs(),farms]),ghgrp(),eia860()),
        inventory=inventory,establishments=establishments,qpc=qpc_table(120),territory=territory())
    farm_rows = data[data["naics"].str[:3].isin(["111","112"])]
    small = farm_rows[farm_rows["basis"] == "aggregate"].set_index("facility_id")
    assert list(small.index) == ["AGG-10003-112210"], "small farm not aggregated"
    assert np.isclose(small.loc["AGG-10003-112210","average_MW"],0.5)
    farm_rows = farm_rows[farm_rows["basis"] != "aggregate"]
    assert set(farm_rows["facility_id"]) == {"120001","120002"}, "only named farms above 1 MW"
    assert np.allclose(farm_rows["average_MW"],2.0), "county energy not split equally"
    assert farm_rows["agricultural"].all() and (farm_rows["basis"] == "registry").all()
    assert not data["facility_id"].str.startswith("SYN-10001-112").any(), "synthetic farm made"
    energy = data.energy
    assert list(energy.columns) == ["agricultural","inventory_MWh","catalog_MWh","below_MWh",
        "unallocated_MWh"]
    total = energy["catalog_MWh"]+energy["below_MWh"]+energy["unallocated_MWh"]
    assert np.allclose(total,energy["inventory_MWh"])
    assert np.isclose(energy.loc[("10001","112"),"catalog_MWh"],8760*4.0)
    assert np.isclose(energy.loc[("10003","112"),"below_MWh"],8760*0.5), "small farm not reported"
    assert np.isclose(energy.loc[("10003","111"),"unallocated_MWh"],8760*3.0), \
        "county without a named farm not reported"
    assert energy.loc[("10003","111"),"agricultural"] and not energy.loc[("10001","331"),"agricultural"]

def test_catalog_year():
    """Years before 2018 are refused"""
    with pytest.raises(ValueError):
        Catalog(2017,facilities=pd.DataFrame(),inventory=pd.DataFrame(),establishments=pd.DataFrame(),
            qpc=qpc_table(),utilities=False)

@pytest.mark.parametrize("interests,count",[("AIR MAJOR,TRI REPORTER",2),
    ("ICIS-NPDES NON-MAJOR",0),("ICIS-NPDES MAJOR",1),("",0)])
def test_major_interests(interests,count):
    """Major program interests are counted for ranking"""
    assert major_interests(interests) == count

def test_catalog_progress(caplog):
    """The catalog reports its stages at INFO"""
    with caplog.at_level(logging.INFO,logger=catalog_module._logger.name):
        data = catalog()
    text = caplog.text
    assert "building the 2022 catalog for DE" in text
    assert "computing load shapes" in text and "assigning utilities" in text
    assert f"catalog has {len(data)} rows" in text

def test_progress(caplog):
    """Loops of 1000 or more rows report every 10%"""
    with caplog.at_level(logging.INFO,logger=catalog_module._logger.name):
        for count in range(2000):
            catalog_module._progress("loop",count,2000,"shapes") # pylint: disable=protected-access
        catalog_module._progress("short",5,10,"shapes") # pylint: disable=protected-access
    assert caplog.text.count("loop:") == 9 and "short" not in caplog.text

def test_catalog_progress_callback(caplog):
    """`progress` receives the stage messages at any logging level and is removed afterwards"""
    messages = []
    with caplog.at_level(logging.WARNING):
        data = catalog(progress=messages.append)
    assert messages[0] == "building the 2022 catalog for DE"
    assert messages[-1].startswith(f"catalog has {len(data)} rows")
    assert not caplog.text
    catalog()
    assert messages[-1].startswith(f"catalog has {len(data)} rows") and len(messages) > 3
    assert not progress_module._callbacks # pylint: disable=protected-access

def test_catalog_progress_stop():
    """An exception raised by `progress` stops the build and removes the callback"""
    def stop(message):
        raise KeyboardInterrupt(message)
    with pytest.raises(KeyboardInterrupt,match="building"):
        catalog(progress=stop)
    assert not progress_module._callbacks # pylint: disable=protected-access

def test_download_progress(monkeypatch):
    """Downloads report through the installed callback"""
    class Response: # pylint: disable=too-few-public-methods,missing-class-docstring
        status_code = 200
        content = b"x"*2000000
        def __enter__(self):
            return self
        def __exit__(self,*exc):
            return False
    monkeypatch.setattr(cache_module.requests,"get",lambda *a,**k: Response())
    messages = []
    with progress_module.callback(messages.append):
        assert cache_module.download("https://example.com/x") == Response.content
    assert messages == ["downloading https://example.com/x","downloaded 2.0 MB in 0 s"]

def test_catalog_progress_fraction():
    """A two-argument `progress` receives the fraction completed, never decreasing"""
    calls = []
    data = catalog(progress=lambda message,fraction: calls.append((message,fraction)))
    fractions = [x for _,x in calls if x is not None]
    assert calls[0] == ("building the 2022 catalog for DE",0.0)
    assert calls[-1][0].startswith(f"catalog has {len(data)} rows") and calls[-1][1] == 1.0
    assert fractions == sorted(fractions) and all(0 <= x <= 1 for x in fractions)

@pytest.mark.parametrize("func,expected",[
    (lambda message: None,False),
    (lambda message,fraction=None: None,True),
    (lambda *args: None,True),
    (print,True),
    (list().append,False),
    ])
def test_accepts_fraction(func,expected):
    """Callbacks get the fraction only when they accept a second positional argument"""
    assert progress_module.accepts_fraction(func) is expected

def test_progress_loop_fraction():
    """Loop reports carry the fraction within the stage span"""
    calls = []
    with progress_module.callback(lambda message,fraction: calls.append(fraction)):
        catalog_module._progress("loop",500,1000,"shapes") # pylint: disable=protected-access
    start,stop = catalog_module.PROGRESS["shapes"]
    assert calls == [pytest.approx((start+stop)/2)]
