"""Census County Business Patterns (CBP) establishments

`Establishments` reads the CBP county file for a year and returns the
number of establishments by county, 6-digit NAICS code, and employment size
class, for the in-scope NAICS codes, with an estimated mean employment per
establishment in each class.

Example
-------

    from industry import Establishments
    print(Establishments(2022).loc["10003"].head())

Method
------

  1. Read the county file `cbp{yy}co.zip` for the year (the latest
     published year before it when the year is not published yet).

  2. Keep 6-digit in-scope NAICS codes (CBP does not cover crop and animal
     production, NAICS 111 and 112).

  3. CBP suppresses some size-class counts (`N`). The establishments not
     accounted for by the published classes are spread over the suppressed
     classes in proportion to the national counts of that NAICS code in
     those classes (equally when there are none).

  4. Each class gets the employment of its size-class midpoint (`MIDPOINTS`,
     an assumption), scaled so that the cell's employment matches the
     published total when CBP publishes it, and clipped to the class
     range (`BOUNDS`).

Caveats
-------

  - Employment midpoints are assumptions; override `MIDPOINTS` to change
    them.

  - Establishment counts are not facilities: one facility can have several
    establishments and vice versa.

References
----------

  - https://www.census.gov/programs-surveys/cbp.html
"""

import io
import zipfile
import logging
import datetime as dt
import pandas as pd

from industry._cache import cache_entry, download
from industry._naics import keep_naics

_logger = logging.getLogger(__file__)

class Establishments(pd.DataFrame):
    """CBP establishments by county, NAICS code, and size class

    Index
    -----

      - `fips`: 5-digit county FIPS code

      - `naics`: 6-digit NAICS code

      - `size_class`: CBP employment size class (`n<5`, `n5_9`, ...,
        `n1000`)

    Columns
    -------

      - `establishments`: number of establishments (may be fractional where
        suppressed counts are estimated)

      - `employees_mean`: estimated mean employees per establishment

      - `estimated`: true where the count was estimated from a suppressed
        CBP value
    """

    CACHEDIR = None
    """Unused; see `industry.set_cache_dir()`"""

    CACHE_VERSION = 1
    """@private Cache schema version"""

    URL = "https://www2.census.gov/programs-surveys/cbp/datasets/{year}/cbp{yy}co.zip"
    """CBP county file URL"""

    FIRST_YEAR = 2017
    """First CBP year read (2017 NAICS codes)"""

    MIDPOINTS = {
        "n<5": 2.5, "n5_9": 7.0, "n10_19": 14.5, "n20_49": 34.5, "n50_99": 74.5,
        "n100_249": 174.5, "n250_499": 374.5, "n500_999": 749.5, "n1000": 1500.0,
        }
    """Assumed mean employees per establishment in each size class"""

    BOUNDS = {
        "n<5": (1,4), "n5_9": (5,9), "n10_19": (10,19), "n20_49": (20,49), "n50_99": (50,99),
        "n100_249": (100,249), "n250_499": (250,499), "n500_999": (500,999),
        "n1000": (1000,float("inf")),
        }
    """Employment range of each size class; scaled means are clipped to it"""

    def __init__(self,year:int,*,refresh:bool=False):
        """Construct the establishment table

        Arguments
        ---------

          - `year`: year (the latest published CBP year at or before it is used)

          - `refresh`: download the data again (default `False`)

        Raises
        ------

          - `ValueError`: `year` is before 2017

          - `RuntimeError`: no CBP file can be downloaded
        """
        if year < self.FIRST_YEAR:
            raise ValueError(f"{year=} is before the first CBP year read ({self.FIRST_YEAR})")
        data = None
        for cbp_year in range(min(year,dt.date.today().year-1),self.FIRST_YEAR-1,-1):
            cache = cache_entry("cbp",f"{cbp_year}.csv.gz",version=self.CACHE_VERSION)
            if cache.exists() and not refresh:
                data = pd.read_csv(cache.pathname,dtype={"fips":str,"naics":str})
                break
            try:
                url = self.URL.format(year=cbp_year,yy=f"{cbp_year%100:02d}")
                content = download(url,retries=1)
            except RuntimeError as err:
                _logger.debug(f"CBP {cbp_year} not available ({err})")
                continue
            data = self.build(content)
            data.to_csv(cache.pathname,index=False,compression="gzip")
            break
        if data is None:
            raise RuntimeError(f"no CBP county file found for {year=} or earlier")
        self.cbp_year = cbp_year # pylint: disable=attribute-defined-outside-init
        super().__init__(data.set_index(["fips","naics","size_class"]).sort_index())

    _metadata = ["cbp_year"]

    @classmethod
    def build(cls,content:bytes) -> pd.DataFrame: # pylint: disable=too-many-locals
        """@private Build the table from the CBP county zip file content"""
        with zipfile.ZipFile(io.BytesIO(content)) as fh:
            names = [x for x in fh.namelist() if x.lower().endswith(".txt")]
            with fh.open(names[0]) as member:
                data = pd.read_csv(member,dtype=str,keep_default_na=False)
        data.columns = [x.strip().lower() for x in data.columns]
        data = data[data["naics"].str.fullmatch(r"\d{6}") & data["naics"].map(keep_naics)]
        classes = list(cls.MIDPOINTS)
        counts = data[classes].apply(pd.to_numeric,errors="coerce") # "N" -> NaN
        total = pd.to_numeric(data["est"],errors="coerce").fillna(0)
        employees = pd.to_numeric(data["emp"],errors="coerce").fillna(0)

        # national share of each class by NAICS code, for suppressed classes
        national = counts.fillna(0).groupby(data["naics"]).sum()
        missing = (total - counts.fillna(0).sum(axis=1)).clip(lower=0)
        weights = national.loc[data["naics"]].set_index(data.index).where(counts.isna(),0.0)
        unknown = counts.isna()
        equal = unknown.div(unknown.sum(axis=1).replace(0,1),axis=0)
        share = weights.div(weights.sum(axis=1).replace(0,float("nan")),axis=0)
        share = share.where(share.notna(),equal)
        estimated = share.mul(missing,axis=0)
        filled = counts.fillna(0) + estimated.where(unknown,0.0)

        # scale class midpoints to the published employment
        modeled = filled.mul(pd.Series(cls.MIDPOINTS),axis=1).sum(axis=1)
        scale = (employees/modeled).where((employees > 0) & (modeled > 0),1.0)

        result = filled.assign(fips=data["fipstate"].str.zfill(2)+data["fipscty"].str.zfill(3),
                naics=data["naics"]) \
            .melt(id_vars=["fips","naics"],value_vars=classes,var_name="size_class",
                value_name="establishments")
        result["employees_mean"] = (result["size_class"].map(cls.MIDPOINTS)
            * pd.concat([scale]*len(classes),ignore_index=True).values) \
            .clip(lower=result["size_class"].map(lambda x: cls.BOUNDS[x][0]),
                upper=result["size_class"].map(lambda x: cls.BOUNDS[x][1]))
        result["estimated"] = pd.concat([unknown[x] for x in classes],ignore_index=True).values
        return result[result["establishments"] > 0].reset_index(drop=True)
