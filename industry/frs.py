"""EPA Facility Registry Service (FRS) facilities

`FRS` reads EPA's national single-file FRS download and keeps the
stationary facilities with an in-scope NAICS code (agriculture, mining,
water and sewage, manufacturing, and warehousing; see `industry._naics`).
The national file is about 360 MB zipped and 2.7 GB unzipped; it is read in
chunks and only the filtered table is cached.

Example
-------

    from industry import FRS
    print(FRS(states="DE")[["name","naics","ghgrp_id","eia860_plant"]].head(3))

Caveats
-------

  - FRS has no size data; the 1 MW filter is applied later from the
    largest size value found in any source (decision 21 in DESIGN.md).

  - FRS lists inactive sites and sites of all sizes, so it has many more
    records than there are large loads.

  - `naics` is the first in-scope code of the facility's NAICS list.

References
----------

  - https://www.epa.gov/frs/frs-facilities-state-single-file-csv-download
"""

import os
import re
import zipfile
import logging
import pandas as pd
from fips import States, Counties

from industry._cache import cache_entry, download, read_table
from industry._naics import first_kept

_logger = logging.getLogger(__file__)

class FRS(pd.DataFrame):
    """EPA FRS stationary facilities with in-scope NAICS codes

    Index
    -----

      - `registry_id`: FRS Registry ID (text)

    Columns
    -------

      - `name`: primary facility name

      - `state`: USPS state code

      - `fips`: 5-digit county FIPS code (`""` if not reported or not a
        current county, e.g., Connecticut planning regions)

      - `county`: county name as reported

      - `zip`: 5-digit ZIP code (`""` if not reported)

      - `latitude`, `longitude`: degrees (NAD83, treated as WGS 84)

      - `naics`: first in-scope NAICS code

      - `naics_all`: all NAICS codes reported, comma separated

      - `ghgrp_id`: GHGRP facility id from the `E-GGRT` program link (`Int64`)

      - `eia860_plant`: EIA plant id from the `EIA-860` program link (`Int64`)

      - `interests`: FRS program interest types, comma separated
    """

    CACHEDIR = None
    """Unused; see `industry.set_cache_dir()`"""

    CACHE_VERSION = 2
    """@private Cache schema version"""

    URL = "https://ordsext.epa.gov/FLA/www3/state_files/national_single.zip"
    """National single-file FRS download"""

    CHUNKSIZE = 200000
    """Rows read at a time from the national file"""

    COLUMNS = ["REGISTRY_ID","PRIMARY_NAME","COUNTY_NAME","FIPS_CODE","STATE_CODE","POSTAL_CODE",
        "SITE_TYPE_NAME","PGM_SYS_ACRNMS","INTEREST_TYPES","NAICS_CODES",
        "LATITUDE83","LONGITUDE83"]
    """@private FRS columns read"""

    def __init__(self,*,states:list[str]|str|None=None,refresh:bool=False):
        """Construct the FRS facility table

        Arguments
        ---------

          - `states`: state or states to include (`None` for all)

          - `refresh`: download the national file again (default `False`)

        Raises
        ------

          - `RuntimeError`: the data cannot be downloaded or read
        """
        if isinstance(states,str):
            states = [states]
        cache = cache_entry("frs.csv.gz",version=self.CACHE_VERSION)
        data = None if refresh else read_table(cache,dtype=str,keep_default_na=False)
        if data is None:
            zipname = cache_entry("national_single.zip",version=self.CACHE_VERSION).pathname
            if refresh or not os.path.exists(zipname):
                download(self.URL,stream_to=zipname,timeout=1800)
            try:
                data = self.build(zipname)
            except Exception as err:
                raise RuntimeError(f"{zipname} cannot be read ({err})") from err
            data.to_csv(cache.pathname,index=False,compression="gzip")
            os.remove(zipname) # only the filtered table is kept
        for column in ["latitude","longitude"]:
            data[column] = pd.to_numeric(data[column],errors="coerce")
        for column in ["ghgrp_id","eia860_plant"]:
            data[column] = pd.to_numeric(data[column],errors="coerce").astype("Int64")
        if states is not None:
            data = data[data["state"].isin(states)]
        super().__init__(data.set_index("registry_id").sort_index())

    @classmethod
    def build(cls,source) -> pd.DataFrame:
        """@private Filter the national single file (a zip file name or file object)"""
        state_fips = dict(zip(States()["ST"],States()["FIPS"]))
        valid = set(Counties()["FIPS"])
        frames = []
        with zipfile.ZipFile(source) as fh:
            names = [x for x in fh.namelist() if x.upper().endswith(".CSV")]
            if not names:
                raise RuntimeError("FRS zip file has no CSV file")
            with fh.open(names[0]) as member:
                for chunk in pd.read_csv(member,dtype=str,keep_default_na=False,
                        usecols=cls.COLUMNS,chunksize=cls.CHUNKSIZE,encoding="latin-1"):
                    chunk = chunk[chunk["SITE_TYPE_NAME"].isin(["STATIONARY",""])]
                    naics = chunk["NAICS_CODES"].map(first_kept)
                    chunk = chunk[naics != ""].assign(naics=naics[naics != ""])
                    if len(chunk):
                        frame = cls._normalize(chunk,state_fips)
                        frame.loc[~frame["fips"].isin(valid),"fips"] = ""
                        frames.append(frame)
        if not frames:
            return pd.DataFrame(columns=["registry_id","name","state","fips","county","zip",
                "latitude","longitude","naics","naics_all","ghgrp_id","eia860_plant","interests"])
        return pd.concat(frames,ignore_index=True)

    @staticmethod
    def _program(links:pd.Series,acronym:str) -> pd.Series:
        """@private Extract the first program id for an acronym, e.g., `E-GGRT:1010624`"""
        pattern = re.compile(rf"(?:^|,\s*){re.escape(acronym)}:(\d+)")
        return links.map(lambda x: (m.group(1) if (m := pattern.search(x)) else ""))

    @classmethod
    def _normalize(cls,chunk:pd.DataFrame,state_fips:dict) -> pd.DataFrame:
        """@private Rename and derive columns"""
        # FRS writes the county as 5 digits ("06001"), 4 digits with the
        # leading zero dropped ("6001"), 3 county digits ("001"), or state
        # letters and 3 county digits ("AK185")
        code = chunk["FIPS_CODE"].str.strip()
        state = chunk["STATE_CODE"].str.strip().map(state_fips).fillna("")
        lettered = code.str.extract(r"^([A-Z]{2})(\d{3})$")
        fips = pd.Series("",index=chunk.index)
        fips = fips.mask(code.str.fullmatch(r"\d{5}"),code)
        fips = fips.mask(code.str.fullmatch(r"\d{4}"),code.str.zfill(5))
        fips = fips.mask(code.str.fullmatch(r"\d{3}") & (state != ""),state + code)
        lettered = lettered[0].map(state_fips).fillna("") + lettered[1].fillna("")
        fips = fips.mask(code.str.fullmatch(r"[A-Z]{2}\d{3}"),lettered)
        fips = fips.where(fips.str[:2] == state,"") # county must be in the facility's state
        return pd.DataFrame({
            "registry_id": chunk["REGISTRY_ID"].str.strip(),
            "name": chunk["PRIMARY_NAME"].str.strip(),
            "state": chunk["STATE_CODE"].str.strip(),
            "fips": fips.where(fips.str.len() == 5,""),
            "county": chunk["COUNTY_NAME"].str.strip(),
            "zip": chunk["POSTAL_CODE"].str.strip().str[:5].where(
                chunk["POSTAL_CODE"].str.strip().str[:5].str.fullmatch(r"\d{5}")
                & (chunk["POSTAL_CODE"].str.strip().str[:5] != "00000"),""),
            "latitude": chunk["LATITUDE83"],
            "longitude": chunk["LONGITUDE83"],
            "naics": chunk["naics"],
            "naics_all": chunk["NAICS_CODES"].str.replace(" ",""),
            "ghgrp_id": cls._program(chunk["PGM_SYS_ACRNMS"],"E-GGRT"),
            "eia860_plant": cls._program(chunk["PGM_SYS_ACRNMS"],"EIA-860"),
            "interests": chunk["INTEREST_TYPES"].str.replace(", ",","),
            })
