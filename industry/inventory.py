"""County industrial electricity inventory

`Inventory` returns annual electricity use by county and NAICS code for a
year: the NREL county-level industrial energy use inventory (read directly
from NREL, decision 19), scaled so that each state's total matches EIA-861
industrial retail sales for that year (decision 10).

Example
-------

    from industry import Inventory
    print(Inventory(2022).loc["10003"].head())

Method
------

  1. Read `County_industry_energy_use.gz` from NREL data catalog submission
     97 and keep the county FIPS (`fips_matching`), NAICS code, and net
     electricity (`Net_electricity`, TBtu a year) columns.

  2. Sum net electricity by county and NAICS code and convert it to MWh
     (1 TBtu = 293,071.07 MWh).

  3. For each state, multiply every county value by the ratio of EIA-861
     industrial retail sales in `year` (parts A, B and D, adjustments
     included; `eia.Form861Sales`) to the inventory's state total over all
     NAICS codes.

Caveats
-------

  - The inventory's base year is earlier than 2018; scaling keeps state
    totals current but not the county or industry mix.

  - EIA-861 industrial sales exclude electricity generated and used on site,
    and include some loads outside this catalog (e.g., construction).

  - Some utilities report data centers as industrial. The inventory has no
    data centers, so the default scaling spreads their energy over the
    state's other NAICS codes (e.g., 14% of the 2018 industrial sales in
    Oregon). `datacenters.Datacenters.industrial_MWh(year)`
    (github.com/eudoxys/datacenters) gives the part that is known, by state.
    To leave it out, subtract it from `state_sales(year)` and give the result
    as `sales`, as `eudoxys/loads` does.

  - **The source layout could not be checked when this module was written**
    (the NREL host was not reachable); `NAICS_COLUMNS` lists the column
    names tried, and `RuntimeError` names the columns found if none match.

References
----------

  - https://data.nrel.gov/submissions/97
"""

import io
import logging
import pandas as pd
from fips import States

from industry._cache import cache_entry, download, read_table

_logger = logging.getLogger(__file__)

TBTU_MWH = 293071.07
"""MWh per TBtu"""

class Inventory(pd.DataFrame):
    """County industrial electricity by NAICS code, scaled to a year

    Index
    -----

      - `fips`: 5-digit county FIPS code

      - `naics`: NAICS code as reported by the inventory (text)

    Columns
    -------

      - `elec_MWh`: annual electricity use scaled to `year` (MWh)

      - `base_MWh`: annual electricity use in the inventory (MWh)
    """

    CACHEDIR = None
    """Unused; see `industry.set_cache_dir()`"""

    CACHE_VERSION = 1
    """@private Cache schema version"""

    URL = "https://data.nlr.gov/system/files/97/County_industry_energy_use.gz"
    """NREL county industrial energy use file"""

    NAICS_COLUMNS = ["naics","NAICS","naics_code","MECS_NAICS"]
    """Candidate names of the NAICS column, in order of preference"""

    def __init__(self,year:int,*,sales:pd.DataFrame|None=None,refresh:bool=False):
        """Construct the inventory for a year

        Arguments
        ---------

          - `year`: year whose EIA-861 industrial sales the state totals are
            scaled to

          - `sales`: state industrial sales in MWh indexed by state code
            (default from `eia.Form861Sales(year)`)

          - `refresh`: download the data again (default `False`)

        Raises
        ------

          - `RuntimeError`: the inventory cannot be downloaded or read
        """
        base = self.base(refresh=refresh)
        if sales is None:
            sales = state_sales(year)
        state = base["fips"].str[:2].map(dict(zip(States()["FIPS"],States()["ST"])))
        total = base.groupby(state)["base_MWh"].sum()
        factor = (sales.reindex(total.index)/total).fillna(1.0)
        missing = sorted(set(total.index) - set(sales.index))
        if missing:
            _logger.warning(f"no EIA-861 industrial sales for {missing} in {year}; not scaled")
        data = base.assign(elec_MWh=base["base_MWh"]*state.map(factor).fillna(1.0).values)
        super().__init__(data.set_index(["fips","naics"]).sort_index())

    @classmethod
    def base(cls,refresh:bool=False) -> pd.DataFrame:
        """Get the unscaled inventory (cached)

        Returns
        -------

          - `pd.DataFrame`: columns `fips`, `naics`, `base_MWh`
        """
        cache = cache_entry("inventory.csv.gz",version=cls.CACHE_VERSION)
        data = None if refresh else read_table(cache,dtype={"fips":str,"naics":str})
        if data is not None:
            return data
        data = cls.build(download(cls.URL))
        data.to_csv(cache.pathname,index=False,compression="gzip")
        return data

    @classmethod
    def build(cls,content:bytes) -> pd.DataFrame:
        """@private Build the unscaled inventory from the gzipped CSV content"""
        raw = pd.read_csv(io.BytesIO(content),compression="gzip",low_memory=False)
        naics = [x for x in cls.NAICS_COLUMNS if x in raw.columns]
        missing = [x for x in ["fips_matching","Net_electricity"] if x not in raw.columns]
        if not naics or missing:
            raise RuntimeError("NREL inventory layout not recognized: "
                f"columns {list(raw.columns)} (need fips_matching, Net_electricity, "
                f"and one of {cls.NAICS_COLUMNS})")
        data = pd.DataFrame({
            "fips": pd.to_numeric(raw["fips_matching"],errors="coerce"),
            "naics": raw[naics[0]].astype(str).str.replace(r"\.0$","",regex=True).str.strip(),
            "base_MWh": pd.to_numeric(raw["Net_electricity"],errors="coerce")*TBTU_MWH,
            }).dropna(subset=["fips"])
        data["fips"] = data["fips"].astype(int).astype(str).str.zfill(5)
        return data.groupby(["fips","naics"],as_index=False)["base_MWh"].sum()

def state_sales(year:int) -> pd.Series:
    """EIA-861 industrial retail sales by state in MWh (parts A, B and D,
    adjustment rows included; see `eia.Form861Sales`)

    The latest published year at or before `year` is used.
    """
    from eia import Form861Sales # pylint: disable=import-outside-toplevel
    last = None
    for sales_year in range(year,2015,-1):
        try:
            data = Form861Sales(sales_year).reset_index()
            break
        except (RuntimeError,ValueError) as err:
            last = err
    else:
        raise RuntimeError(f"no EIA-861 sales for {year=} or earlier ({last})")
    data = data[data["part"].isin(["A","B","D"])]
    return data.groupby("state")["ind_energy_mwh"].sum()
