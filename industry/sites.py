"""Site energy by county and year

`Sites` returns the curated site energy data in `industry/data/sites.csv`
(decision 31): the reported electricity of large single sites, such as
mines, with the county they are in and the NAICS code whose county inventory
energy they stand for. `eudoxys/loads` uses it by default to move the energy
of these sites to their counties (`loads.Total(...,sites=True)`). The
inventory allocates energy by county establishment counts, so without it a
county with one very large plant gets too little energy and the rest of the
state too much.

Example
-------

    from industry import Sites
    print(Sites(2018,states="AZ")[["county","site","energy_GWh"]])

which outputs

         county                 site  energy_GWh
    0  Greenlee              Morenci      2391.1
    1    Graham    Safford/Lone Star       215.3
    2   Yavapai               Bagdad       575.6
    3      Pima             Sierrita       574.2
    4      Gila  Miami Smelter & Rod       532.5

Columns
-------

  - `state`: two-letter state code

  - `county`: county name without "County", where the site is (not the
    county of its utility)

  - `year`: year of the energy

  - `site`: site name

  - `energy_GWh`: electricity delivered to the site in the year (GWh)

  - `naics`: NAICS code of the site in the inventory, whose county energy
    the site replaces (text)

  - `naics_share`: fraction of the county's inventory energy of `naics`
    that the site stands for: 1 when it is the only plant of the code in
    the county

  - `source`: citation of the energy (document, page, table)

  - `notes`: checks, assumptions and unit conversions

Caveats
-------

  - The data is curated by hand and covers the WECC sites whose operators
    publish site electricity: Freeport's Arizona, New Mexico and Colorado
    sites (2018–2025), Capstone's Pinto Valley (AZ, 2020–2025), Hecla's
    Lucky Friday (ID, 2023–2025), Kinross's Round Mountain and Bald
    Mountain (NV, 2023) and REC Silicon's Butte plant (MT, 2021–2022). A
    year that is not in the file has no row; nothing is extrapolated.

  - `naics_share` below 1 assumes that the site is an equal part of the
    county's inventory energy of the code (the inventory does not list
    plants). Where the inventory puts a site under another code, or in a
    neighboring county, `notes` says which code is replaced and why.

  - `industry` does not use the data yet: `Inventory` and `Catalog` are
    unchanged (decision 31).

Adding a site
-------------

Add one row per year with a source that reports the site's electricity at
the utility meter (or its purchased energy, when that is all electricity).
Use the county the site is in. Check the site's sum against the EIA-861
sales of its utility when the utility's customers of that class are all
listed sites (`industry/_test/test_sites.py`), and record the result in
`notes`.
"""

import importlib.resources
import pandas as pd

PATH = str(importlib.resources.files("industry") / "data" / "sites.csv")
"""Path of the site data file"""

COLUMNS = ["state","county","year","site","energy_GWh","naics","naics_share","source","notes"]
"""Columns of the site data file, in order"""

class Sites(pd.DataFrame):
    """Site energy by county and year"""

    def __init__(self,
        year:int|None=None,
        *,
        states:str|list[str]|None=None,
        path:str|None=None,
        ):
        """Read the site energy data

        Arguments
        ---------

          - `year`: keep only this year (default all years)

          - `states`: keep only this state or these states (default all)

          - `path`: read another file with the same columns (default
            `PATH`)

        Raises
        ------

          - `ValueError`: the file does not have the columns of `COLUMNS`,
            or has a bad value (see `check()`)
        """
        data = pd.read_csv(path or PATH,dtype={"naics":str,"state":str,"county":str,
            "site":str,"source":str,"notes":str})
        check(data)
        if year is not None:
            data = data[data["year"] == int(year)]
        if states is not None:
            data = data[data["state"].isin([states] if isinstance(states,str) else list(states))]
        super().__init__(data.reset_index(drop=True))

def check(data:pd.DataFrame) -> None:
    """Check a site table: columns, values and one row per site and year

    Raises
    ------

      - `ValueError`: with the problem found
    """
    if list(data.columns) != COLUMNS:
        raise ValueError(f"site data columns are {list(data.columns)}, not {COLUMNS}")
    for name in ["state","county","site","source"]:
        if data[name].isna().any() or (data[name].astype(str).str.strip() == "").any():
            raise ValueError(f"site data has an empty {name}")
    if not data["state"].str.fullmatch(r"[A-Z]{2}").all():
        raise ValueError("site data state must be a two-letter code")
    if not (pd.to_numeric(data["energy_GWh"],errors="coerce") > 0).all():
        raise ValueError("site data energy_GWh must be positive")
    share = pd.to_numeric(data["naics_share"],errors="coerce")
    if data["naics"].notna().any() and not share[data["naics"].notna()].between(0,1).all():
        raise ValueError("site data naics_share must be between 0 and 1 where naics is given")
    if not data["naics"].dropna().str.fullmatch(r"\d{2,6}").all():
        raise ValueError("site data naics must be a 2- to 6-digit code")
    duplicated = data.duplicated(["state","county","site","year"])
    if duplicated.any():
        raise ValueError(f"site data has more than one row for {data[duplicated].iloc[0][['site','year']].tolist()}")
