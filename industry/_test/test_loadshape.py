"""Offline tests of the load shapes and statistics"""

import io
import pandas as pd
import pytest

from industry.loadshape import QPC, LoadShape, expand_group, qpc_group, statistics, hours

@pytest.mark.parametrize("group,prefixes",[
    ("3111,7,8",["3111","3117","3118"]),
    ("31193-9",["31193","31194","31195","31196","31197","31198","31199"]),
    ("3321,2,4-6",["3321","3322","3324","3325","3326"]),
    ("31-33",["31","32","33"]),
    ("3313",["3313"]),
    ])
def test_expand_group(group,prefixes):
    """QPC NAICS groups expand to their prefixes"""
    assert expand_group(group) == prefixes

def test_qpc_group():
    """The most specific group wins and 31-33 is never chosen"""
    groups = ["31-33","3311,2","3313","3111,7,8"]
    assert qpc_group("331110",groups) == "3311,2"
    assert qpc_group("331313",groups) == "3313"
    assert qpc_group("339999",groups) is None

def qpc_table(hours_week:float=168,rate:float=80.0) -> pd.DataFrame:
    """QPC table with one group"""
    frame = pd.DataFrame({"group":["3311,2"]*4,"quarter":[1,2,3,4],
        "utilization_pct":[rate,rate,rate,rate*1.25],"hours_per_week":[hours_week]*4})
    table = QPC.__new__(QPC)
    pd.DataFrame.__init__(table,frame.set_index(["group","quarter"]))
    return table

def qpc_workbook() -> bytes:
    """QPC quarterly workbook"""
    rows = [["TABLE 1."]+[""]*11,[""]*12,[""]*12,[""]*12,
        ["NAICS Code(s)","Description","","Utilization Rate ","Standard Error ",
            "Average Plant hours per week in operation  ","Standard Error  ","","Utilization Rate ",
            "Standard Error ","Average Plant hours per week in operation  ","Standard Error  "],
        [""]*12,
        ["31-33","All","c","76.3","0.6","70.9","1","c","76","0.6","70","1"],
        ["3311,2","Iron","","80","1","120","2","","79","1","118","2"],
        ["  1/ note"]+[""]*11]
    buffer = io.BytesIO()
    pd.DataFrame(rows).to_excel(buffer,sheet_name=QPC.SHEET,index=False,header=False)
    return buffer.getvalue()

def test_qpc_parse():
    """The current quarter's rate and hours are read"""
    data = QPC.parse(qpc_workbook(),2).set_index("group")
    assert list(data.index) == ["31-33","3311,2"]
    assert data.loc["3311,2","hours_per_week"] == 120 and data.loc["3311,2","utilization_pct"] == 80
    assert (data["quarter"] == 2).all()

@pytest.mark.parametrize("year,length",[(2022,8760),(2024,8784)])
def test_shape_normalized(year,length):
    """Shapes cover the local year and have mean 1"""
    shape = LoadShape("331110",year,tzoffset=-5,qpc=qpc_table(80))
    assert len(shape) == length and shape.mean() == pytest.approx(1.0)
    assert shape.source == "qpc" and shape.group == "3311,2"
    local = shape.index + pd.Timedelta(hours=-5)
    assert local[0] == pd.Timestamp(f"{year}-01-01",tz="UTC")

def test_shape_schedule():
    """Weekday operation follows the plant hours, weekends idle below 120 h/week"""
    shape = LoadShape("331110",2022,tzoffset=0,qpc=qpc_table(40,80))
    jan = shape[:24*7] # Saturday 2022-01-01 to Friday 2022-01-07
    weekday = jan["2022-01-03"] # Monday: 8 hours from 06:00
    assert weekday.iloc[6:14].nunique() == 1 and weekday.iloc[6] > weekday.iloc[3]
    assert jan["2022-01-01"].nunique() == 1, "weekend operates below 120 h/week"
    assert shape["2022-12"].max() > shape["2022-06"].max(), "quarter 4 utilization not applied"

def test_shape_flat():
    """Mining, water, agriculture and unmatched manufacturing are flat"""
    for naics in ["212221","221310","111998","339999"]:
        shape = LoadShape(naics,2022,tzoffset=-6,qpc=qpc_table())
        assert shape.source == "flat" and shape.nunique() == 1

def test_statistics_local_time():
    """Peak and minimum are reported in local standard time"""
    index = hours(2022) - pd.Timedelta(hours=-8)
    values = pd.Series(1.0,index=index)
    values.iloc[100] = 2.0
    values.iloc[200] = 0.5
    stats = statistics(values/values.mean(),5.0,-8)
    assert stats["peak_doy"] == 5 and stats["peak_hour"] == 4
    assert stats["minimum_doy"] == 9 and stats["minimum_hour"] == 8
    assert stats["peak_MW"] > stats["average_MW"] > stats["minimum_MW"]
