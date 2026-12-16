"""EPA Greenhouse Gas Reporting Program (GHGRP) facilities

`GHGRP` reads the "Direct Point Emitters" sheet of the multi-year GHGRP data
summary workbook (`ghgp_data_by_year_{year}.xlsx` in EPA's data summary zip
file) and returns one row per facility, with its FRS Registry ID, location,
primary NAICS code, the first and last reporting years, and total reported
direct emissions in each year.

Example
-------

    from industry import GHGRP
    print(GHGRP()[["name","state","naics","year_start","year_end"]].head(3))

Caveats
-------

  - GHGRP covers facilities that emit at least 25,000 t CO2e a year; low
    emitting facilities with large electric loads are not in it.

  - `year_end` is the last reporting year when it is before the latest
    year in the workbook, and NA otherwise (still reporting).

  - Power plants (NAICS 2211) and data centers (NAICS 518210) are dropped
    (decision 15 in DESIGN.md).

References
----------

  - https://www.epa.gov/ghgreporting/data-sets
"""

import io
import re
import zipfile
import logging
import pandas as pd

from industry._cache import cache_entry, download, read_table
from industry._naics import keep_naics, clean

_logger = logging.getLogger(__file__)

class GHGRP(pd.DataFrame):
    """EPA GHGRP direct emitter facilities

    Index
    -----

      - `ghgrp_id`: GHGRP facility id (int)

    Columns
    -------

      - `frs_id`: EPA FRS Registry ID (text, `""` if not reported)

      - `name`, `city`, `state`, `county`, `zip`: facility name and location
        as reported (county as reported, e.g., `"YOAKUM COUNTY"`; 5-digit ZIP)

      - `latitude`, `longitude`: degrees (WGS 84)

      - `naics`: primary NAICS code (6-digit text)

      - `year_start`, `year_end`: first and last reporting year (`Int64`;
        `year_end` is NA while the facility still reports)

      - `emissions_{year}_tCO2e`: total reported direct emissions in
        metric tons CO2e for each reporting year
    """

    CACHEDIR = None
    """Unused; see `industry.set_cache_dir()`"""

    CACHE_VERSION = 2
    """@private Cache schema version"""

    PAGE = "https://www.epa.gov/ghgreporting/data-sets"
    """EPA page that links the latest data summary zip file"""

    FALLBACK = "https://www.epa.gov/system/files/other-files/2024-10/" \
        "2023_data_summary_spreadsheets.zip"
    """Data summary zip file used when the page cannot be read"""

    SHEET = "Direct Point Emitters"
    """Workbook sheet read"""

    def __init__(self,*,refresh:bool=False):
        """Construct the GHGRP facility table

        Arguments
        ---------

          - `refresh`: download the data again (default `False`)

        Raises
        ------

          - `RuntimeError`: the data cannot be downloaded or read
        """
        cache = cache_entry("ghgrp.csv.gz",version=self.CACHE_VERSION)
        data = None if refresh else read_table(cache,dtype={"frs_id":str,"naics":str,"zip":str},
            keep_default_na=False,na_values=[""])
        if data is None:
            data = self.build(self._download())
            data.to_csv(cache.pathname,index=False,compression="gzip")
        data["frs_id"] = data["frs_id"].fillna("")
        for column in ["year_start","year_end"]:
            data[column] = data[column].astype("Int64")
        super().__init__(data.set_index("ghgrp_id").sort_index())

    @classmethod
    def _download(cls) -> bytes:
        """@private Download the latest data summary zip file"""
        url = cls.FALLBACK
        try:
            page = download(cls.PAGE,timeout=60).decode("utf-8","replace")
            pattern = r'href="([^"]*?(\d{4})_data_summary_spreadsheets\.zip)"'
            links = sorted(set(re.findall(pattern,page)),key=lambda x: x[1])
            if links:
                url = links[-1][0]
                if url.startswith("/"):
                    url = "https://www.epa.gov" + url
        except RuntimeError as err:
            _logger.warning(f"{cls.PAGE} not read ({err}); using {url}")
        _logger.debug(f"downloading {url}")
        return download(url)

    @classmethod
    def build(cls,content:bytes) -> pd.DataFrame: # pylint: disable=too-many-locals
        """@private Build the facility table from the data summary zip file content"""
        with zipfile.ZipFile(io.BytesIO(content)) as fh:
            names = [x for x in fh.namelist() if re.search(r"ghgp_data_by_year_\d{4}\.xlsx$",x)]
            if not names:
                raise RuntimeError("GHGRP zip file has no ghgp_data_by_year workbook")
            with fh.open(sorted(names)[-1]) as member:
                sheet = pd.read_excel(member,sheet_name=cls.SHEET,header=None,dtype=str)
        rows = [n for n in range(min(10,len(sheet))) if "Facility Id" in sheet.iloc[n].tolist()]
        if not rows:
            raise RuntimeError("GHGRP sheet has no 'Facility Id' header row")
        data = sheet.iloc[rows[0]+1:].copy()
        data.columns = [str(x).strip() for x in sheet.iloc[rows[0]]]
        years = {}
        for column in data.columns:
            match = re.fullmatch(r"(\d{4}) Total reported direct emissions",column)
            if match:
                years[column] = int(match.group(1))
        if not years:
            raise RuntimeError("GHGRP sheet has no yearly emissions columns")
        result = pd.DataFrame({
            "ghgrp_id": pd.to_numeric(data["Facility Id"],errors="coerce"),
            "frs_id": data["FRS Id"].fillna("").str.replace(r"\.0$","",regex=True).str.strip(),
            "name": data["Facility Name"].fillna("").str.strip(),
            "city": data["City"].fillna("").str.strip(),
            "state": data["State"].fillna("").str.strip(),
            "county": data["County"].fillna("").str.strip(),
            "zip": data["Zip Code"].fillna("").astype(str).str.replace(r"\.0$","",regex=True)
                .str.strip().str[:5].str.zfill(5).where(data["Zip Code"].notna(),""),
            "latitude": pd.to_numeric(data["Latitude"],errors="coerce"),
            "longitude": pd.to_numeric(data["Longitude"],errors="coerce"),
            "naics": data["Primary NAICS Code"].map(clean),
            })
        emissions = data[list(years)].apply(pd.to_numeric,errors="coerce")
        emissions.columns = [f"emissions_{y}_tCO2e" for y in years.values()]
        reported = emissions.notna() & (emissions != 0)
        ordered = sorted(years.values())
        reported = reported[[f"emissions_{y}_tCO2e" for y in ordered]]
        first = reported.idxmax(axis=1).str.extract(r"(\d{4})")[0].astype(float)
        last = reported.iloc[:,::-1].idxmax(axis=1).str.extract(r"(\d{4})")[0].astype(float)
        any_year = reported.any(axis=1)
        result["year_start"] = first.where(any_year)
        result["year_end"] = last.where(any_year & (last < max(ordered)))
        result = pd.concat([result,emissions[[f"emissions_{y}_tCO2e" for y in ordered]]],axis=1)
        result = result[result["ghgrp_id"].notna() & result["naics"].map(keep_naics)]
        result["ghgrp_id"] = result["ghgrp_id"].astype(int)
        return result.reset_index(drop=True)
