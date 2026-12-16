"""Offline tests of the source readers on small synthetic files"""

import io
import gzip
import zipfile
import pandas as pd
import pytest

from industry import _naics
from industry.ghgrp import GHGRP
from industry.frs import FRS
from industry.establishments import Establishments
from industry.inventory import Inventory, TBTU_MWH

def _zip(files:dict) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer,"w") as fh:
        for name,content in files.items():
            fh.writestr(name,content)
    return buffer.getvalue()

def _xlsx(sheets:dict) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer,engine="openpyxl") as writer:
        for name,rows in sheets.items():
            pd.DataFrame(rows).to_excel(writer,sheet_name=name,index=False,header=False)
    return buffer.getvalue()

# NAICS scope

@pytest.mark.parametrize("code,keep",[("331110",True),("2213",True),("221310",True),
    ("221112",False),("518210",False),("541330",False),("111998",True),("493120",True),
    ("331110.0",True),("",False),("abc",False)])
def test_keep_naics(code,keep):
    """Scope keeps agriculture, mining, water, manufacturing, warehousing"""
    assert _naics.keep_naics(code) is keep

def test_naics_helpers():
    """First in-scope code, sectors, and the agricultural flag"""
    assert _naics.first_kept("541330, 331110, 111998") == "331110"
    assert _naics.first_kept("541330") == ""
    assert [_naics.sector(x) for x in ["311","212","221310","111","493110","541"]] \
        == ["manufacturing","mining","water","agriculture","warehousing",""]
    assert _naics.agricultural("112310") and not _naics.agricultural("311615")

# GHGRP

def ghgrp_zip() -> bytes:
    """GHGRP data summary zip with the multi-year workbook"""
    header = ["Facility Id","FRS Id","Facility Name","City","State","Zip Code","Address",
        "County","Latitude","Longitude","Primary NAICS Code","Latest Reported Industry Type (subparts)",
        "2023 Total reported direct emissions","2022 Total reported direct emissions",
        "2021 Total reported direct emissions"]
    rows = [["title"]+[""]*14,["",""]+[""]*13,["",""]+[""]*13,header,
        [1001,"110000000001","Mill","A","DE","1","x","NEW CASTLE COUNTY",39.7,-75.5,331110,"C",10,20,30],
        [1002,"","Old","B","DE","1","x","KENT COUNTY",39.1,-75.5,"311615","C",None,None,40],
        [1003,"110000000003","Power","C","DE","1","x","KENT COUNTY",39.2,-75.5,"221112","D",5,5,5],
        [1004,"","New","D","DE","1","x","SUSSEX COUNTY",38.7,-75.4,"325120","C",7,None,None]]
    return _zip({"ghgp_data_2023.xlsx":b"x","ghgp_data_by_year_2023.xlsx":_xlsx({"Direct Point Emitters":rows})})

def test_ghgrp_build():
    """Years of operation, NAICS scope, and emissions columns"""
    data = GHGRP.build(ghgrp_zip()).set_index("ghgrp_id")
    assert list(data.index) == [1001,1002,1004], "power plant not dropped"
    assert data.loc[1001,"year_start"] == 2021 and pd.isna(data.loc[1001,"year_end"])
    assert data.loc[1002,"year_start"] == 2021 and data.loc[1002,"year_end"] == 2021
    assert data.loc[1004,"year_start"] == 2023
    assert data.loc[1001,"frs_id"] == "110000000001" and data.loc[1001,"naics"] == "331110"
    assert "emissions_2022_tCO2e" in data.columns

def test_ghgrp_cached(monkeypatch):
    """The table is built once and read from the cache"""
    calls = []
    monkeypatch.setattr(GHGRP,"_download",classmethod(lambda cls: calls.append(1) or ghgrp_zip()))
    assert len(GHGRP()) == 3
    assert len(GHGRP()) == 3 and len(calls) == 1
    assert str(GHGRP()["year_start"].dtype) == "Int64"

# FRS

def frs_zip() -> bytes:
    """FRS national single file with each county code form"""
    header = ["REGISTRY_ID","PRIMARY_NAME","COUNTY_NAME","FIPS_CODE","STATE_CODE","POSTAL_CODE",
        "SITE_TYPE_NAME","PGM_SYS_ACRNMS","INTEREST_TYPES","NAICS_CODES","LATITUDE83","LONGITUDE83","OTHER"]
    rows = [
        ["1","A","NEW CASTLE","10003","DE","19720-1234","STATIONARY","E-GGRT:1001, EIA-860:10017","AIR MAJOR, TRI REPORTER","331110","39.7","-75.5",""],
        ["2","B","AUTAUGA","1001","AL","00000","STATIONARY","","ICIS-NPDES NON-MAJOR","541330, 311615","32.5","-86.6",""],
        ["3","C","NORTH SLOPE","AK185","AK","","","","","212221","","",""],
        ["4","D","X","001","DE","","STATIONARY","","","541330","1","1",""],
        ["5","E","Y","99999","DE","","BROWNFIELDS SITE","","","331110","1","1",""],
        ["6","F","Z","09110","CT","","STATIONARY","","","331110","41","-73",""],
        ]
    text = ",".join(f'"{x}"' for x in header) + "\n" + "\n".join(",".join(f'"{x}"' for x in r) for r in rows)
    return _zip({"NATIONAL_SINGLE.CSV":text.encode()})

def test_frs_build():
    """FIPS forms, NAICS scope, site types, and program links"""
    data = FRS.build(io.BytesIO(frs_zip())).set_index("registry_id")
    assert sorted(data.index) == ["1","2","3","6"]
    assert data.loc["1","fips"] == "10003" and data.loc["2","fips"] == "01001"
    assert data.loc["3","fips"] == "02185"
    assert data.loc["6","fips"] == "", "code that is not a county kept"
    assert data.loc["2","naics"] == "311615"
    assert data.loc["1","ghgrp_id"] == "1001" and data.loc["1","eia860_plant"] == "10017"
    assert data.loc["1","interests"] == "AIR MAJOR,TRI REPORTER"
    assert data.loc["1","zip"] == "19720" and data.loc["2","zip"] == ""

# CBP

def cbp_zip() -> bytes:
    """CBP county file with one suppressed size class"""
    header = "fipstate,fipscty,naics,emp_nf,emp,qp1_nf,qp1,ap_nf,ap,est,n<5,n5_9,n10_19,n20_49," \
        "n50_99,n100_249,n250_499,n500_999,n1000,n1000_1,n1000_2,n1000_3,n1000_4"
    rows = [
        '"10","003","331110","G",700,"G",1,"G",1,3,1,"N","N","N","N","N","N",1,"N","N","N","N","N"',
        '"10","003","3311//","G",700,"G",1,"G",1,3,1,"N","N","N","N","N","N",1,"N","N","N","N","N"',
        '"10","001","541330","G",10,"G",1,"G",1,2,2,"N","N","N","N","N","N","N","N","N","N","N","N"',
        '"10","001","311615","G",0,"D",1,"G",1,1,1,"N","N","N","N","N","N","N","N","N","N","N","N"',
        ]
    return _zip({"cbp22co.txt":(header+"\n"+"\n".join(rows)).encode()})

def test_establishments_build():
    """Suppressed classes are filled to the published total and employment is in range"""
    data = Establishments.build(cbp_zip())
    mill = data[data["naics"] == "331110"]
    assert mill["establishments"].sum() == pytest.approx(3)
    assert set(data["naics"]) == {"331110","311615"}
    assert mill["estimated"].any()
    for size,lo,hi in [(x,*Establishments.BOUNDS[x]) for x in Establishments.BOUNDS]:
        means = data.loc[data["size_class"] == size,"employees_mean"]
        assert ((means >= lo) & (means <= hi)).all()

# NREL inventory

def inventory_gz(columns:dict) -> bytes:
    return gzip.compress(pd.DataFrame(columns).to_csv(index=False).encode())

def test_inventory_build_and_scale(monkeypatch):
    """TBtu are converted to MWh, summed by county and NAICS, and scaled to state sales"""
    content = inventory_gz({"fips_matching":[10003,10003,10001,6001],"naics":[331110,331110,311615,331110],
        "Net_electricity":[1.0,1.0,2.0,1.0],"Coal":[0,0,0,0]})
    base = Inventory.build(content)
    assert base.set_index(["fips","naics"]).loc[("10003","331110"),"base_MWh"] == pytest.approx(2*TBTU_MWH)
    monkeypatch.setattr(Inventory,"base",classmethod(lambda cls,refresh=False: base))
    data = Inventory(2022,sales=pd.Series({"DE":2*TBTU_MWH}))
    assert data.loc[data.index.get_level_values("fips").str.startswith("10"),"elec_MWh"].sum() \
        == pytest.approx(2*TBTU_MWH)
    assert data.loc[("06001","331110"),"elec_MWh"] == pytest.approx(TBTU_MWH), "unsold state scaled"

def test_inventory_layout_error():
    """An unrecognized layout names the columns found"""
    with pytest.raises(RuntimeError,match="layout not recognized"):
        Inventory.build(inventory_gz({"county":[1],"electricity":[1.0]}))
