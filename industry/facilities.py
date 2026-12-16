"""Deduplicated facility universe

`Facilities` merges the named facilities of EPA FRS, EPA GHGRP and EIA-860
industrial plants into one table keyed by FRS Registry ID (decision 13 in
DESIGN.md), with the best available NAICS code, location and years of
operation.

Example
-------

    from industry import Facilities
    print(Facilities(states="DE")[["name","naics","fips","sources"]].head())

Method
------

  1. Start from FRS facilities (`industry.FRS`).

  2. Link GHGRP facilities through their FRS Registry ID, or through the
     FRS `E-GGRT` program link; unlinked GHGRP facilities get the id
     `GHGRP-<id>`.

  3. Link EIA-860 industrial plants (sectors 6 and 7, every year from
     `FIRST_EIA860_YEAR` on, `eia.Form860`) through the FRS `EIA-860`
     program link; unlinked plants get the id `EIA860-<plant>`.

  4. NAICS code: GHGRP, then EIA-860 when it has 6 digits, then FRS.
     Location (decision 20): EIA-860, then GHGRP, then FRS. County FIPS:
     FRS, then the county name reported by GHGRP or EIA-860.

  5. Years: `year_start` is the earliest of the first GHGRP reporting year
     and the first EIA-860 year listing the plant; `year_end` is the latest
     end, NA when either source still reports the facility. FRS-only
     facilities are open-ended.

Caveats
-------

  - Facilities outside the NAICS scope (`industry._naics`) are dropped.

  - FRS has no dates, so FRS-only facilities may have closed.
"""

import logging
import datetime as dt
import pandas as pd
from fips import Counties

from industry.frs import FRS
from industry.ghgrp import GHGRP
from industry._naics import keep_naics, clean
from industry.territory import normalize_county

_logger = logging.getLogger(__file__)

COLUMNS = ["name","naics","state","fips","county","zip","latitude","longitude","location_source",
    "year_start","year_end","ghgrp_id","eia860_plant","emissions_tCO2e","td_owner","eia860_ba",
    "interests","sources"]
"""Columns of the facility table"""

class Facilities(pd.DataFrame):
    """Named facilities from FRS, GHGRP and EIA-860

    Index
    -----

      - `facility_id`: FRS Registry ID, or `GHGRP-<id>` / `EIA860-<plant>`
        when the record has no FRS link

    Columns
    -------

      - `name`, `naics`, `state`, `fips`, `county`, `zip`: facility identity
        (ZIP from the same source as the location, else any source)

      - `latitude`, `longitude`, `location_source`: decision 20

      - `year_start`, `year_end`: `Int64` (NA when unknown or still operating)

      - `ghgrp_id`, `eia860_plant`: source ids (`Int64`)

      - `emissions_tCO2e`: latest GHGRP total reported direct emissions
        (NaN for non-GHGRP facilities); used to rank facilities by size

      - `td_owner`, `eia860_ba`: EIA-860 transmission/distribution owner id
        and BA, reported for comparison with the assigned utility and BA

      - `interests`: FRS program interest types, comma separated (used
        only to rank facilities, never to filter them; decision 21)

      - `sources`: `+`-joined `frs`, `ghgrp`, `eia860`
    """

    FIRST_EIA860_YEAR = 2013
    """First EIA-860 year read"""

    def __init__(self,
            *,
            states:list[str]|str|None=None,
            frs:pd.DataFrame|None=None,
            ghgrp:pd.DataFrame|None=None,
            eia860:pd.DataFrame|None=None,
            refresh:bool=False):
        """Construct the facility universe

        Arguments
        ---------

          - `states`: state or states to include (`None` for all)

          - `frs`, `ghgrp`, `eia860`: source tables to use instead of reading
            them (`eia860` as returned by `eia860_plants()`)

          - `refresh`: download the sources again (default `False`)
        """
        if isinstance(states,str):
            states = [states]
        frs = FRS(refresh=refresh) if frs is None else frs
        ghgrp = GHGRP(refresh=refresh) if ghgrp is None else ghgrp
        eia860 = eia860_plants(self.FIRST_EIA860_YEAR,refresh=refresh) if eia860 is None else eia860
        if states is not None:
            frs = frs[frs["state"].isin(states)]
            ghgrp = ghgrp[ghgrp["state"].isin(states)]
            eia860 = eia860[eia860["state"].isin(states)]
        super().__init__(merge(frs,ghgrp,eia860))

def eia860_plants(first:int,last:int|None=None,refresh:bool=False) -> pd.DataFrame:
    """EIA-860 industrial plants (sectors 6 and 7) with their first and last year

    Returns
    -------

      - `pd.DataFrame`: indexed by `plant`, with the latest year's plant
        columns of `eia.Form860` plus `year_first` and `year_last`
    """
    from eia import Form860 # pylint: disable=import-outside-toplevel
    last = dt.date.today().year if last is None else last
    frames = []
    for year in range(first,last+1):
        try:
            data = Form860(year,sectors=[6,7],refresh=refresh).reset_index()
        except (RuntimeError,ValueError) as err:
            _logger.debug(f"EIA-860 {year} not read ({err})")
            continue
        frames.append(data.assign(year=year))
    if not frames:
        raise RuntimeError(f"no EIA-860 plant data for {first} to {last}")
    data = pd.concat(frames,ignore_index=True)
    latest = data["year"].max()
    years = data.groupby("plant")["year"].agg(year_first="min",year_last="max")
    years["year_last"] = years["year_last"].where(years["year_last"] < latest)
    plants = data.sort_values("year").groupby("plant").last()
    return plants.join(years)

def _county_fips(state:pd.Series,county:pd.Series) -> pd.Series:
    """@private County FIPS from state codes and county names (`""` if not found)"""
    counties = Counties()
    key = {(s,normalize_county(c)):f
        for s,c,f in zip(counties["ST"],counties["COUNTY"],counties["FIPS"])}
    return pd.Series([key.get((s,normalize_county(c)),"") for s,c in zip(state,county)],
        index=state.index,dtype=str)

def _add(sources,source:str) -> str:
    """@private Append a source name to a `+`-joined source list"""
    sources = "" if pd.isna(sources) else str(sources)
    return f"{sources}+{source}" if sources else source

def merge(frs:pd.DataFrame,ghgrp:pd.DataFrame,eia860:pd.DataFrame) -> pd.DataFrame:
    """@private Merge the three sources (see the module documentation)"""
    # pylint: disable=too-many-locals,too-many-statements
    frs = frs.reset_index()
    rows = pd.DataFrame({
        "facility_id": frs["registry_id"].astype(str),
        "name": frs["name"],
        "naics": frs["naics"].map(clean),
        "state": frs["state"],
        "fips": frs["fips"].fillna(""),
        "county": frs["county"],
        "zip": frs["zip"] if "zip" in frs else "",
        "latitude": frs["latitude"],
        "longitude": frs["longitude"],
        "location_source": pd.Series("frs",index=frs.index).where(frs["latitude"].notna(),""),
        "ghgrp_id": frs["ghgrp_id"].astype("Int64"),
        "eia860_plant": frs["eia860_plant"].astype("Int64"),
        "interests": frs["interests"] if "interests" in frs else "",
        }).set_index("facility_id")
    rows["sources"] = "frs"
    for column in ["year_start","year_end","emissions_tCO2e","td_owner"]:
        rows[column] = float("nan")
    rows["ghgrp_open"] = pd.NA
    rows["eia860_ba"] = ""

    # GHGRP: link by FRS id, then by the FRS E-GGRT link
    ghgrp = ghgrp.reset_index()
    emissions = [x for x in ghgrp.columns if x.startswith("emissions_")]
    ghgrp["emissions_tCO2e"] = ghgrp[sorted(emissions)].ffill(axis=1).iloc[:,-1] \
        if emissions else float("nan")
    by_link = {int(g):f for f,g in rows["ghgrp_id"].dropna().items()}
    ghgrp["facility_id"] = [frs_id if frs_id in rows.index
            else by_link.get(int(g),f"GHGRP-{int(g)}")
        for frs_id,g in zip(ghgrp["frs_id"].astype(str),ghgrp["ghgrp_id"])]
    ghgrp = ghgrp.drop_duplicates("facility_id").set_index("facility_id")
    new = ghgrp.index.difference(rows.index)
    rows = pd.concat([rows,pd.DataFrame(index=new)])
    g = ghgrp
    rows.loc[g.index,"ghgrp_id"] = g["ghgrp_id"].astype("Int64")
    rows.loc[g.index,"name"] = g["name"]
    rows.loc[g.index,"naics"] = g["naics"].map(clean)
    rows.loc[g.index,"state"] = g["state"]
    county = rows.loc[g.index,"county"]
    rows.loc[g.index,"county"] = county.where(county.notna(),g["county"])
    rows.loc[g.index,"emissions_tCO2e"] = \
        pd.to_numeric(g["emissions_tCO2e"],errors="coerce").astype(float)
    rows.loc[g.index,"year_start"] = pd.to_numeric(g["year_start"],errors="coerce").astype(float)
    rows.loc[g.index,"year_end"] = pd.to_numeric(g["year_end"],errors="coerce").astype(float)
    rows.loc[g.index,"ghgrp_open"] = g["year_end"].isna()
    has_point = g["latitude"].notna()
    rows.loc[g.index[has_point],"latitude"] = g.loc[has_point,"latitude"]
    rows.loc[g.index[has_point],"longitude"] = g.loc[has_point,"longitude"]
    rows.loc[g.index[has_point],"location_source"] = "ghgrp"
    if "zip" in g:
        has_zip = g["zip"].fillna("").str.fullmatch(r"\d{5}")
        rows.loc[g.index[has_zip],"zip"] = g.loc[has_zip,"zip"]
    rows.loc[g.index,"sources"] = rows.loc[g.index,"sources"].map(lambda x: _add(x,"ghgrp"))

    # EIA-860: link by the FRS EIA-860 program link
    e = eia860.reset_index()
    e = e[e["naics"].map(keep_naics) | e["naics"].map(lambda x: len(clean(x)) < 3)]
    by_plant = {int(p):f for f,p in rows["eia860_plant"].dropna().items()}
    e["facility_id"] = [by_plant.get(int(p),f"EIA860-{int(p)}") for p in e["plant"]]
    e = e.drop_duplicates("facility_id").set_index("facility_id")
    new = e.index.difference(rows.index)
    rows = pd.concat([rows,pd.DataFrame(index=new)])
    rows.loc[e.index,"eia860_plant"] = e["plant"].astype("Int64")
    rows.loc[new,"name"] = e.loc[new,"plant_name"]
    rows.loc[new,"state"] = e.loc[new,"state"]
    rows.loc[new,"county"] = e.loc[new,"county"]
    six = e["naics"].map(lambda x: len(clean(x)) == 6)
    use = e.index[six & ~rows.loc[e.index,"sources"].fillna("").str.contains("ghgrp")]
    rows.loc[use,"naics"] = e.loc[use,"naics"].map(clean)
    blank = rows.loc[new,"naics"].isna() | (rows.loc[new,"naics"] == "")
    rows.loc[new[blank],"naics"] = e.loc[new[blank],"naics"].map(clean)
    point = e["latitude"].notna()
    rows.loc[e.index[point],"latitude"] = e.loc[point,"latitude"]
    rows.loc[e.index[point],"longitude"] = e.loc[point,"longitude"]
    rows.loc[e.index[point],"location_source"] = "eia860"
    if "zip" in e:
        code = e["zip"].fillna("").astype(str).str.replace(r"\.0$","",regex=True)
        code = code.str.strip().str[:5]
        has_zip = code.str.fullmatch(r"\d{5}")
        rows.loc[e.index[has_zip],"zip"] = code[has_zip]
    rows.loc[e.index,"td_owner"] = pd.to_numeric(e["td_owner"],errors="coerce").astype(float)
    rows.loc[e.index,"eia860_ba"] = e["ba"]
    start = pd.concat([rows.loc[e.index,"year_start"],e["year_first"]],axis=1).min(axis=1)
    rows.loc[e.index,"year_start"] = start
    open_end = rows.loc[e.index,"ghgrp_open"].fillna(False).astype(bool) | e["year_last"].isna()
    end = pd.concat([rows.loc[e.index,"year_end"],e["year_last"]],axis=1).max(axis=1)
    rows.loc[e.index,"year_end"] = end.where(~open_end)
    rows.loc[e.index,"sources"] = rows.loc[e.index,"sources"].map(lambda x: _add(x,"eia860"))

    # county FIPS from reported names where FRS gave none
    missing = rows["fips"].isna() | (rows["fips"] == "")
    rows.loc[missing,"fips"] = _county_fips(rows.loc[missing,"state"].fillna(""),
        rows.loc[missing,"county"].fillna(""))

    rows = rows[rows["naics"].map(keep_naics)]
    rows.index.name = "facility_id"
    for column in ["year_start","year_end","ghgrp_id","eia860_plant","td_owner"]:
        rows[column] = pd.to_numeric(rows[column],errors="coerce").astype("Int64")
    for column in ["name","state","fips","county","zip","location_source","eia860_ba","interests",
            "sources"]:
        rows[column] = rows[column].fillna("").astype(str)
    rows["emissions_tCO2e"] = pd.to_numeric(rows["emissions_tCO2e"],errors="coerce")
    return rows[COLUMNS].sort_index()
