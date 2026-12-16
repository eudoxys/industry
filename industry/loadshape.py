"""Hourly load shapes by NAICS code

`LoadShape` returns a year of hourly load, normalized to a mean of 1, for a
NAICS code and a time zone, and `statistics()` turns a shape and an average
load into the catalog's average, peak, and minimum values and times.

Example
-------

    from industry.loadshape import LoadShape, statistics
    shape = LoadShape("331110",2022,tzoffset=-6)
    print(shape.source, statistics(shape,average_MW=10.0))

Sources (decision 18 in DESIGN.md)
---------------------------------

  - Manufacturing (NAICS 31-33): operating schedule built from the Census
    Quarterly Survey of Plant Capacity Utilization (QPC, public domain):
    average plant hours per week in operation and the full utilization rate
    for the NAICS group in each quarter (`source="qpc"`).

  - Agriculture (11), mining (21), water and sewage (2213), refrigerated
    warehousing (493), and manufacturing codes QPC does not report:
    continuous operation (`source="flat"`).

Method (QPC schedule)
---------------------

  1. Find the most specific QPC NAICS group containing the code and read
     its plant hours per week `H` and utilization rate `U` for each quarter
     of the year (the latest published year at or before it).

  2. Weekdays operate `min(24,H/5)` hours; when `H > 120`, Saturdays and
     Sundays each operate `(H-120)/2` hours. Operation starts at
     `SHIFT_START` local standard time and runs contiguously (wrapping past
     midnight).

  3. Load is 1 while operating and `BASELOAD` otherwise (an assumption),
     multiplied by `U` divided by the year's mean `U` for each quarter.

  4. The shape is normalized to a mean of 1 over the year.

Caveats
-------

  - `BASELOAD` and `SHIFT_START` are assumptions with no authoritative
    source; change the class attributes to override them.

  - Holidays and plant shutdowns are not modeled.

  - The NLR GDR 1832 hourly manufacturing schedules (decision 18a) and the
    OpenEI 6461 monthly water shape (decision 18c) are not read yet: their
    hosts could not be reached when this module was written. QPC and flat
    shapes are used in their place until they are added.

References
----------

  - https://www.census.gov/programs-surveys/qpc.html
"""

import re
import io
import logging
import datetime as dt
import numpy as np
import pandas as pd

from industry._cache import cache_entry, download
from industry._naics import clean, sector

_logger = logging.getLogger(__file__)

class QPC(pd.DataFrame):
    """Census QPC plant hours and utilization by NAICS group and quarter

    Index
    -----

      - `group`: QPC NAICS group as published (e.g., `"3111,7,8"`)

      - `quarter`: 1 to 4

    Columns
    -------

      - `utilization_pct`: full production capacity utilization rate (%)

      - `hours_per_week`: average plant hours per week in operation
    """

    CACHE_VERSION = 1
    """@private Cache schema version"""

    PAGE = "https://www.census.gov/data/tables/{year}/econ/qpc/qpc-quarterly-tables.html"
    """Census page listing a year's QPC quarterly tables"""

    SHEET = "FULL Utilization Rates"
    """Workbook sheet read"""

    def __init__(self,year:int,*,refresh:bool=False):
        """Construct the QPC table for a year (latest published at or before it)

        Raises
        ------

          - `RuntimeError`: no year from `year` back to 2017 is published
        """
        data = None
        for qpc_year in range(min(year,dt.date.today().year),2016,-1):
            cache = cache_entry("qpc",f"{qpc_year}.csv.gz",version=self.CACHE_VERSION)
            if cache.exists() and not refresh:
                data = pd.read_csv(cache.pathname,dtype={"group":str})
                break
            try:
                data = self._download(qpc_year)
            except RuntimeError as err:
                _logger.debug(f"QPC {qpc_year} not available ({err})")
                continue
            data.to_csv(cache.pathname,index=False,compression="gzip")
            break
        if data is None:
            raise RuntimeError(f"no QPC tables found for {year=} or earlier")
        self.qpc_year = qpc_year # pylint: disable=attribute-defined-outside-init
        super().__init__(data.set_index(["group","quarter"]).sort_index())

    _metadata = ["qpc_year"]

    @classmethod
    def _download(cls,year:int) -> pd.DataFrame:
        """@private Download and parse the four quarterly tables of a year"""
        page = download(cls.PAGE.format(year=year),retries=1).decode("utf-8","replace")
        frames = []
        for quarter in range(1,5):
            pattern = rf'https://www2\.census\.gov/[^"]*?{year}[-_]qtr[-_]table' \
                rf'[-_]final[-_]q{quarter}\.xlsx'
            links = re.findall(pattern,page,flags=re.IGNORECASE)
            if not links:
                raise RuntimeError(f"no final table for {year} quarter {quarter}")
            frames.append(cls.parse(download(links[0]),quarter))
        return pd.concat(frames,ignore_index=True)

    @classmethod
    def parse(cls,content:bytes,quarter:int) -> pd.DataFrame:
        """@private Parse one quarterly workbook (the current quarter's columns)"""
        sheet = pd.read_excel(io.BytesIO(content),sheet_name=cls.SHEET,header=None,dtype=str)
        rows = [n for n in range(min(12,len(sheet)))
            if str(sheet.iloc[n,0]).strip() == "NAICS Code(s)"]
        if not rows:
            raise RuntimeError("QPC sheet has no 'NAICS Code(s)' header row")
        header = [str(x).strip().lower() for x in sheet.iloc[rows[0]]]
        rate = header.index("utilization rate")
        column = next(n for n,x in enumerate(header) if x.startswith("average plant hours"))
        data = sheet.iloc[rows[0]+1:]
        groups = data[0].fillna("").astype(str).str.strip()
        valid = groups.str.fullmatch(r"[\d,\-]+")
        return pd.DataFrame({
            "group": groups[valid],
            "quarter": quarter,
            "utilization_pct": pd.to_numeric(data.loc[valid,rate],errors="coerce"),
            "hours_per_week": pd.to_numeric(data.loc[valid,column],errors="coerce"),
            })

def expand_group(group:str) -> list[str]:
    """Expand a QPC NAICS group into NAICS prefixes

    Examples: `"3111,7,8"` -> `["3111","3117","3118"]`; `"31193-9"` ->
    `["31193",...,"31199"]`; `"3321,2,4-6"` -> `["3321","3322","3324","3325","3326"]`;
    `"31-33"` -> `["31","32","33"]`.
    """
    parts = group.replace(" ","").split(",")
    first = parts[0]
    result = []
    def span(start:str,end:str):
        return [str(x) for x in range(int(start),int(end)+1)]
    if "-" in first:
        start,end = first.split("-")
        if len(end) < len(start):
            end = start[:len(start)-len(end)] + end
        result.extend(span(start,end))
        stem = start[:-1]
    else:
        result.append(first)
        stem = first[:-1]
    for part in parts[1:]:
        if "-" in part:
            start,end = part.split("-")
            result.extend(stem+x for x in span(start,end))
        else:
            result.append(stem+part)
    return result

def qpc_group(naics:str,groups) -> str|None:
    """Most specific QPC group containing a NAICS code (`None` if none but `31-33`)"""
    code = clean(naics)
    best,length = None,0
    for group in groups:
        if group == "31-33":
            continue
        for prefix in expand_group(group):
            if code.startswith(prefix) and len(prefix) > length:
                best,length = group,len(prefix)
    return best

class LoadShape(pd.Series):
    """Hourly load shape for a NAICS code, normalized to a mean of 1

    The index holds the UTC timestamps (hour-beginning) of the hours of
    `year` in local standard time, so local times all fall in `year`; the
    values are per-unit load. Pandas operations return plain `pd.Series`.
    The `source` attribute is `qpc` or `flat`, and `group` is the QPC group
    used (`None` for flat shapes).
    """

    BASELOAD = 0.35
    """Assumed load while a plant is not operating, relative to operating load"""

    SHIFT_START = 6
    """Assumed local standard hour at which daily operation starts"""

    _metadata = ["source","group"]

    @property
    def _constructor(self):
        """@private pandas operations return plain series"""
        return pd.Series

    def __init__(self,naics:str,year:int,*,tzoffset:float,qpc:QPC|None=None):
        """Construct the load shape

        Arguments
        ---------

          - `naics`: NAICS code

          - `year`: calendar year

          - `tzoffset`: local standard time offset from UTC in hours (e.g.,
            `-8` for Pacific)

          - `qpc`: QPC table (default `QPC(year)`, only read for
            manufacturing codes)
        """
        index = hours(year) - pd.Timedelta(hours=tzoffset)
        values = np.ones(len(index))
        self.source,self.group = "flat",None # pylint: disable=attribute-defined-outside-init
        if sector(naics) == "manufacturing":
            if qpc is None:
                qpc = QPC(year)
            group = qpc_group(naics,qpc.index.get_level_values("group").unique())
            if group is not None:
                values = self.schedule(index,qpc.loc[group],tzoffset)
                if values is not None:
                    self.source,self.group = "qpc",group # pylint: disable=attribute-defined-outside-init
                else:
                    values = np.ones(len(index))
        super().__init__(values/values.mean(),index=index,name="shape_pu")

    @classmethod
    def schedule(cls,index:pd.DatetimeIndex,table:pd.DataFrame,
            tzoffset:float) -> np.ndarray|None:
        """@private Build the QPC operating schedule (`None` if hours are missing)"""
        hours_week = table["hours_per_week"].reindex(range(1,5))
        rate = table["utilization_pct"].reindex(range(1,5))
        if hours_week.isna().all():
            return None
        hours_week = hours_week.fillna(hours_week.mean()).clip(0,168)
        rate = rate.fillna(rate.mean()) if rate.notna().any() else pd.Series(1.0,index=range(1,5))
        local = index + pd.Timedelta(hours=tzoffset)
        quarter = local.quarter.to_numpy()
        weekday = local.day_of_week.to_numpy() < 5
        hour = local.hour.to_numpy()
        week = hours_week.reindex(quarter).to_numpy()
        daily = np.where(weekday,np.minimum(24.0,week/5),np.maximum(0.0,(week-120)/2))
        elapsed = (hour - cls.SHIFT_START) % 24
        operating = np.clip(daily - elapsed,0.0,1.0) # fraction of the hour operating
        load = cls.BASELOAD + (1-cls.BASELOAD)*operating
        return load * (rate/rate.mean()).reindex(quarter).to_numpy()

def hours(year:int) -> pd.DatetimeIndex:
    """Hours of a calendar year in UTC, hour-beginning"""
    return pd.date_range(f"{year}-01-01",f"{year+1}-01-01",freq="h",inclusive="left",
        tz="UTC",name="timestamp")

def statistics(shape:pd.Series,average_MW:float,tzoffset:float=0.0) -> dict: # pylint: disable=invalid-name
    """Average, peak and minimum of a shaped load (decision 7: local
    standard time, hour-beginning)

    Arguments
    ---------

      - `shape`: hourly shape with mean 1 (UTC index)

      - `average_MW`: annual average load

      - `tzoffset`: local standard time offset from UTC in hours

    Returns
    -------

      - `dict`: `average_MW`, `peak_MW`, `peak_doy`, `peak_hour`,
        `minimum_MW`, `minimum_doy`, `minimum_hour`
    """
    values = shape.to_numpy()
    local = shape.index + pd.Timedelta(hours=tzoffset)
    peak,minimum = int(np.argmax(values)),int(np.argmin(values))
    return {
        "average_MW": float(average_MW),
        "peak_MW": float(average_MW*values[peak]),
        "peak_doy": int(local[peak].day_of_year),
        "peak_hour": int(local[peak].hour),
        "minimum_MW": float(average_MW*values[minimum]),
        "minimum_doy": int(local[minimum].day_of_year),
        "minimum_hour": int(local[minimum].hour),
        }
