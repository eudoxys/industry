"""Catalog of industrial and agricultural loads above 1 MW

`Catalog` returns one row per facility active in a year whose nameplate load
exceeds 1 MW (decisions 5, 6, 6b and 21 in DESIGN.md), with its NAICS code,
location, years of operation, modeled load statistics, serving utility, and
balancing authority.

**Every load value is a model estimate, not a measurement** (decision 1).

Example
-------

    from industry import Catalog
    columns = ["name","naics","nameplate_MW","peak_MW","utility","ba"]
    print(Catalog(2022,states="DE")[columns].head())

Progress messages go to the `industry` logs at `INFO` and to the optional
`progress` callback, e.g., a spinner in a marimo notebook:

    import marimo as mo
    with mo.status.spinner(title="Building catalog") as spinner:
        catalog = Catalog(2022,states="DE",progress=lambda x: spinner.update(subtitle=x))

or a progress bar, using the fraction of the build completed:

    with mo.status.progress_bar(total=100,title="Building catalog") as bar:
        done = [0]
        def progress(message,fraction=None):
            step = 0 if fraction is None else round(100*fraction)-done[0]
            done[0] += step
            bar.update(increment=step,subtitle=message)
        catalog = Catalog(2022,states="DE",progress=progress)

Method
------

  1. **Facilities.** Named facilities active in `year` (`industry.Facilities`);
     a facility is active when its `year_start` is NA or not after `year`
     and its `year_end` is NA or not before `year`.

  2. **Energy cells.** County electricity by NAICS group
     (`industry.Inventory`, scaled to EIA-861 industrial sales) is split
     over the CBP establishments of the same county and NAICS group
     (`industry.Establishments`) in proportion to their estimated
     employment.

  3. **Named facilities** take the establishment slots of their cell from the
     largest down, ranked by GHGRP emissions, then EIA-860 presence, then
     the number of FRS major-program interests (`MAJOR` air or water
     permits, TRI reporting; `major_interests()`), then facility id. FRS
     programs only rank facilities; they never filter them (decision 21).
     Named facilities left without a slot get no energy and
     drop out at step 6. Crop and animal production (NAICS groups in
     `NAMED_ONLY`) has no CBP establishments, so its county energy is
     split equally among the named facilities of the group in the county
     instead (decision 30).

  4. **Synthetic facilities** take the remaining slots, one per
     establishment (`SYN-<fips>-<naics>-<n>`, `basis="synthetic"`). No
     synthetic facilities are made for crop and animal production.

  5. **Shape and statistics.** Average load is annual energy over the hours
     in the year; peak, minimum and their local standard times come from
     the NAICS shape (`industry.loadshape`), or from measured data given in
     `override`.

  6. **Nameplate and filter.** `nameplate_MW` is the largest value given in
     `nameplates` for the facility, or else `peak_MW/0.8`; rows with
     `nameplate_MW <= 1` are dropped.

  7. **Utility and BA.** `industry.Territory` (skipped when
     `utilities=False`). Differences from the EIA-860 transmission or
     distribution owner and BA are listed in the `checks` attribute. A
     facility whose assignment fails (e.g., on an invalid territory polygon
     that cannot be repaired) keeps its row with no utility or BA
     (`utility_method` = `none`) and is listed in `checks` with the error;
     the rest of the catalog is unaffected.

What is not promised
--------------------

  - Facilities whose NAICS group has no inventory energy in their county
    (water and sewage) get no energy and are not in the catalog yet.

  - Crop and animal production appears only as named facilities (EPA FRS,
    GHGRP, EIA-860), which share their county's energy equally whatever
    their size (decision 30). Energy of counties with no named farm, and of
    farms at or below the threshold, is reported in `energy`, not in rows.

  - Synthetic facilities have no name or coordinates.

  - Times of peak and minimum come from the NAICS shape, so facilities with
    the same shape share them.
"""

import time
import logging
from typing import Callable
import numpy as np
import pandas as pd
from fips import Counties

from industry.facilities import Facilities
from industry.inventory import Inventory
from industry.establishments import Establishments
from industry.loadshape import LoadShape, QPC, statistics, hours
from industry._naics import agricultural, clean, keep_naics
from industry._progress import report, callback

_logger = logging.getLogger(__file__)

UTILIZATION = 0.8
"""Peak load as a fraction of nameplate when no source reports a nameplate (decision 6b)"""

THRESHOLD_MW = 1.0
"""Nameplate threshold (decision 6)"""

NAMED_ONLY = ("111","112")
"""NAICS groups whose county energy goes to named facilities only (crop and
animal production; decision 30): CBP has no establishments for them, so no
synthetic facilities are made"""

COLUMNS = ["facility_id","year","naics","name","county","state","fips","latitude","longitude",
    "location_source","year_start","year_end","nameplate_MW","nameplate_source","average_MW",
    "peak_MW","peak_doy","peak_hour","minimum_MW","minimum_doy","minimum_hour","utility",
    "utility_id","utility_method","territory_overlap","territory_utilities","ba","agricultural",
    "basis","shape_source","sources"]
"""Catalog columns, in order"""

class Catalog(pd.DataFrame):
    """Facility-year catalog of loads with nameplate above 1 MW

    Index
    -----

      - default integer index; `(facility_id, year)` is unique

    Columns
    -------

    See `COLUMNS` and the Outputs section of DESIGN.md: identity (`facility_id`,
    `year`, `naics`, `name`, `county`, `state`, `fips`, `latitude`,
    `longitude`, `location_source`, `year_start`, `year_end`), load
    (`nameplate_MW`, `nameplate_source`, `average_MW`, `peak_MW`,
    `peak_doy`, `peak_hour`, `minimum_MW`, `minimum_doy`, `minimum_hour`),
    service (`utility`, `utility_id`, `utility_method` (`point`, `zip`,
    `county`, or `none`), `territory_overlap`, `territory_utilities`, `ba`),
    and provenance (`agricultural`, `basis`, `shape_source`, `sources`).
    Times are local standard time, hour-beginning (decision 7).

    Attributes
    ----------

      - `checks`: one row per finding, with columns `facility_id`, `check`,
        `eia860`, `assigned`, and `message`. `check` is `utility` or `ba`
        where the assigned utility or BA differs from the EIA-860
        transmission/distribution owner or BA of a hosted plant, or `error`
        where the utility and BA could not be assigned (`message` gives the
        reason)

      - `energy`: inventory energy by county (`fips`) and NAICS group
        (`group`, 3 digits) in scope, with columns `agricultural` (group
        starts with `11`), `inventory_MWh` (the cell's energy for the
        year), `catalog_MWh` (energy of catalog rows), `below_MWh` (energy
        of facilities at or below the 1 MW threshold), and
        `unallocated_MWh` (energy no facility took, e.g., crop and animal
        production in a county with no named farm);
        `catalog_MWh + below_MWh + unallocated_MWh = inventory_MWh`
    """

    _metadata = ["checks","energy"]

    @property
    def _constructor(self):
        """@private pandas operations return plain data frames"""
        return pd.DataFrame

    def __init__(self,
            year:int,
            *,
            states:list[str]|str|None=None,
            nameplates:dict[str,float|list[float]]|None=None,
            override:dict[str,pd.Series]|None=None,
            utilities:bool=True,
            facilities:pd.DataFrame|None=None,
            inventory:pd.DataFrame|None=None,
            establishments:pd.DataFrame|None=None,
            territory=None,
            qpc:pd.DataFrame|None=None,
            refresh:bool=False,
            progress:Callable[[str],None]|None=None):
        """Construct the catalog for a year

        Arguments
        ---------

          - `year`: calendar year (2018 or later)

          - `states`: state or states to include (`None` for all)

          - `nameplates`: reported nameplate values in MW by facility id; the
            largest is used (decision 6b)

          - `override`: measured hourly load in MW by facility id (decision 14)

          - `utilities`: assign utility and BA (default `True`)

          - `facilities`, `inventory`, `establishments`, `territory`, `qpc`:
            inputs to use instead of building them

          - `refresh`: download the sources again (default `False`)

          - `progress`: function called with each progress message (stages,
            downloads, row counts, elapsed time) while the catalog is built,
            whatever the logging level, e.g., to update a notebook spinner
            or progress bar. A function that accepts two positional
            arguments is called as `progress(message,fraction)`, where
            `fraction` is the approximate fraction of the build completed
            (0 to 1, never decreasing) or `None` when the message does not
            change it (e.g., a download); any other function is called as
            `progress(message)`. An exception it raises stops the build

        Raises
        ------

          - `ValueError`: `year` is before 2018
        """
        # pylint: disable=too-many-arguments,too-many-locals
        if year < 2018:
            raise ValueError(f"{year=} is before 2018")
        with callback(progress):
            if isinstance(states,str):
                states = [states]
            start = time.time()
            report(_logger,f"building the {year} catalog for "
                f"{'all states' if states is None else ','.join(states)}",0.0)
            if facilities is None:
                with _Stage("reading facilities (FRS, GHGRP, EIA-860)","facilities"):
                    facilities = Facilities(states=states,refresh=refresh)
                report(_logger,f"{len(facilities)} facilities")
            if inventory is None:
                with _Stage(f"reading the {year} industrial inventory (NREL, EIA-861)",
                        "inventory"):
                    inventory = Inventory(year,refresh=refresh)
            if establishments is None:
                with _Stage(f"reading {year} establishments (Census CBP)","establishments"):
                    establishments = Establishments(year,refresh=refresh)
            if qpc is None:
                with _Stage(f"reading {year} plant capacity utilization (Census QPC)","qpc"):
                    qpc = QPC(year,refresh=refresh)
            if utilities and territory is None:
                from industry.territory import Territory # pylint: disable=import-outside-toplevel
                with _Stage(f"reading {year} service territories (HIFLD, EIA-861)","territory"):
                    territory = Territory(year,refresh=refresh)
            rows,checks,totals = build(year,facilities,inventory,establishments,qpc,
                states=states,nameplates=nameplates or {},override=override or {},
                territory=territory if utilities else None)
            super().__init__(rows)
            self.checks = checks
            self.energy = totals
            report(_logger,f"catalog has {len(rows)} facilities above {THRESHOLD_MW} MW "
                f"({len(checks)} checks) in {time.time()-start:.0f} s",1.0)

PROGRESS = {
    "facilities": (0.00,0.30),
    "inventory": (0.30,0.35),
    "establishments": (0.35,0.40),
    "qpc": (0.40,0.45),
    "territory": (0.45,0.65),
    "matching": (0.65,0.70),
    "shapes": (0.70,0.85),
    "utilities": (0.85,1.00),
    }
"""@private Approximate span of each build stage in the fraction reported to
`progress` (stages whose inputs are given are skipped)"""

class _Stage:
    """@private Report the start and elapsed time of a catalog stage"""
    # pylint: disable=too-few-public-methods
    def __init__(self,text:str,stage:str):
        self.text = text
        self.span = PROGRESS[stage]
        self.start = 0.0
    def __enter__(self):
        self.start = time.time()
        report(_logger,f"{self.text}...",self.span[0])
        return self
    def __exit__(self,*exc):
        if exc[0] is None:
            report(_logger,f"{self.text} done in {time.time()-self.start:.0f} s",self.span[1])
        return False

def _progress(text:str,count:int,total:int,stage:str):
    """@private Report loop progress every 10% of a loop of 1000 or more rows"""
    if total >= 1000 and count % max(1,total//10) == 0 and 0 < count < total:
        start,stop = PROGRESS[stage]
        report(_logger,f"{text}: {count}/{total} ({100*count//total}%)",
            start+(stop-start)*count/total)

def major_interests(interests:str) -> int:
    """Number of FRS program interests that indicate a large facility: any
    `MAJOR` interest (e.g., `AIR MAJOR`, `ICIS-NPDES MAJOR`, excluding
    `NON-MAJOR`) and `TRI REPORTER`"""
    count = 0
    for item in str(interests).upper().split(","):
        item = item.strip()
        if ("MAJOR" in item and "NON-MAJOR" not in item) or item.startswith("TRI"):
            count += 1
    return count

def active(facilities:pd.DataFrame,year:int) -> pd.DataFrame:
    """@private Facilities operating in `year`"""
    start = facilities["year_start"]
    end = facilities["year_end"]
    return facilities[(start.isna() | (start <= year)) & (end.isna() | (end >= year))]

def group_key(naics:pd.Series,length:int) -> pd.Series:
    """@private NAICS group key of a given length (first `length` digits)"""
    return naics.map(clean).str[:length]

def slots(establishments:pd.DataFrame,inventory:pd.DataFrame,length:int) -> pd.DataFrame:
    """@private Establishment slots with their annual energy

    Returns one row per establishment (`count` rounded to whole
    establishments, at least one per class with a positive count) with
    columns `fips`, `group`, `naics`, `employees`, `energy_MWh`, sorted by
    cell and descending employment.
    """
    data = establishments.reset_index()
    data["group"] = group_key(data["naics"],length)
    data["count"] = np.maximum(1,np.round(data["establishments"])).astype(int)
    data = data.loc[data.index.repeat(data["count"])].reset_index(drop=True)
    data["employees"] = data["employees_mean"]
    energy = inventory.reset_index()
    energy["group"] = group_key(energy["naics"],length)
    cell = energy.groupby(["fips","group"])["elec_MWh"].sum()
    total = data.groupby(["fips","group"])["employees"].transform("sum")
    key = pd.MultiIndex.from_frame(data[["fips","group"]])
    data["energy_MWh"] = cell.reindex(key).fillna(0).to_numpy()*data["employees"]/total
    return data.sort_values(["fips","group","employees"],ascending=[True,True,False],
        kind="stable").reset_index(drop=True)[["fips","group","naics","employees","energy_MWh"]]

def build(year:int,facilities:pd.DataFrame,inventory:pd.DataFrame,establishments:pd.DataFrame,
        qpc,*,states,nameplates:dict,override:dict,territory) \
        -> tuple[pd.DataFrame,pd.DataFrame,pd.DataFrame]:
    """@private Build the catalog rows (see the module documentation)"""
    # pylint: disable=too-many-locals,too-many-statements,too-many-branches,too-many-arguments
    counties = Counties()
    tz = dict(zip(counties["FIPS"],counties["TZOFFSET"]))
    state_of = dict(zip(counties["FIPS"],counties["ST"]))
    county_name = dict(zip(counties["FIPS"],counties["COUNTY"]))
    nhours = len(hours(year))
    length = int(min(3,inventory.reset_index()["naics"].map(lambda x: len(clean(x))).min()))

    named = active(facilities,year).reset_index().copy()
    if states is not None:
        named = named[named["state"].isin(states)]
    report(_logger,f"matching {len(named)} facilities active in {year} to establishments",
        PROGRESS["matching"][0])
    if territory is not None:
        blank = (named["fips"] == "") & named["latitude"].notna()
        named.loc[blank,"fips"] = [territory.county_of(a,b) for a,b in
            zip(named.loc[blank,"latitude"],named.loc[blank,"longitude"])]
    named["group"] = group_key(named["naics"],length)
    named["rank_emissions"] = named["emissions_tCO2e"].fillna(-1)
    named["rank_eia860"] = named["eia860_plant"].notna()
    named["rank_major"] = named["interests"].map(major_interests) if "interests" in named else 0
    order = ["fips","group","rank_emissions","rank_eia860","rank_major","facility_id"]
    named = named.sort_values(order,ascending=[True,True,False,False,False,True],kind="stable")
    named["slot"] = named.groupby(["fips","group"]).cumcount()

    farms = establishments.index.get_level_values("naics").map(clean).str.startswith(NAMED_ONLY)
    cells = slots(establishments[~farms],inventory,length)
    if states is not None:
        cells = cells[cells["fips"].map(state_of).isin(states)]
    cells["slot"] = cells.groupby(["fips","group"]).cumcount()
    merged = named.merge(cells[["fips","group","slot","energy_MWh"]],
        on=["fips","group","slot"],how="left")
    merged["energy_MWh"] = merged["energy_MWh"].fillna(0.0)
    merged["basis"] = "registry"
    energy = cell_energy(inventory,length,states,state_of)
    farm = merged["naics"].map(clean).str.startswith(NAMED_ONLY)
    if farm.any():
        # decision 30: the county energy of each crop or animal production
        # group is split equally among its named facilities
        count = merged[farm].groupby(["fips","group"])["facility_id"].transform("count")
        key = pd.MultiIndex.from_frame(merged.loc[farm,["fips","group"]])
        merged.loc[farm,"energy_MWh"] = energy.reindex(key).fillna(0.0).to_numpy()/count.to_numpy()

    taken = named.groupby(["fips","group"]).size()
    key = pd.MultiIndex.from_frame(cells[["fips","group"]])
    free = cells[cells["slot"].to_numpy() >= taken.reindex(key).fillna(0).to_numpy()].copy()
    free["n"] = free.groupby(["fips","group","naics"]).cumcount()+1
    synthetic = pd.DataFrame({
        "facility_id": "SYN-"+free["fips"]+"-"+free["naics"]+"-"+free["n"].astype(str),
        "naics": free["naics"], "name": "", "fips": free["fips"],
        "state": free["fips"].map(state_of), "county": free["fips"].map(county_name),
        "latitude": float("nan"), "longitude": float("nan"), "location_source": "", "zip": "",
        "year_start": pd.NA, "year_end": pd.NA, "energy_MWh": free["energy_MWh"],
        "basis": "synthetic", "sources": "nrel+cbp", "td_owner": pd.NA, "eia860_ba": "",
        })
    merged = merged.drop(columns=["group","rank_emissions","rank_eia860","rank_major","slot"])
    data = pd.concat([merged,synthetic],ignore_index=True)
    data = data[(data["energy_MWh"] > 0) | data["facility_id"].isin(list(override))]
    data["county"] = data["fips"].map(county_name).fillna(data["county"])
    report(_logger,f"{len(merged)} registry and {len(synthetic)} synthetic candidates; "
        f"{len(data)} with energy",
        PROGRESS["matching"][1])

    # shapes and statistics (shapes are shared by NAICS code and time zone)
    shapes = {}
    records = []
    report(_logger,f"computing load shapes and statistics for {len(data)} facilities",
        PROGRESS["shapes"][0])
    for count,row in enumerate(data.itertuples(index=False)):
        _progress("load shapes",count,len(data),"shapes")
        offset = float(tz.get(row.fips,-6.0))
        if row.facility_id in override:
            measured = override[row.facility_id]
            stats = statistics(measured/measured.mean(),float(measured.mean()),offset)
            stats.update(shape_source="override",basis="override")
        else:
            shape_key = (clean(row.naics),offset)
            if shape_key not in shapes:
                shapes[shape_key] = LoadShape(row.naics,year,tzoffset=offset,qpc=qpc)
            shape = shapes[shape_key]
            stats = statistics(shape,row.energy_MWh/nhours,offset)
            stats.update(shape_source=shape.source,basis=row.basis)
        reported = nameplates.get(row.facility_id)
        reported = max(reported) if isinstance(reported,(list,tuple)) and reported else reported
        modeled = stats["peak_MW"]/UTILIZATION
        if reported is not None and float(reported) >= modeled:
            stats.update(nameplate_MW=float(reported),nameplate_source="reported")
        else:
            stats.update(nameplate_MW=modeled,nameplate_source="modeled")
        records.append(stats)
    stats = pd.DataFrame(records,index=data.index,columns=["average_MW","peak_MW","peak_doy",
        "peak_hour","minimum_MW","minimum_doy","minimum_hour","shape_source","basis",
        "nameplate_MW","nameplate_source"])
    data = pd.concat([data.drop(columns=["basis"]),stats],axis=1)
    above = data["nameplate_MW"] > THRESHOLD_MW
    totals = energy_report(energy,data,above,length)
    data = data[above]
    report(_logger,f"{len(shapes)} load shapes; {len(data)} facilities above {THRESHOLD_MW} MW",
        PROGRESS["shapes"][1])

    # utility and BA
    checks = []
    service = []
    if territory is not None:
        report(_logger,f"assigning utilities and balancing authorities to {len(data)} facilities",
            PROGRESS["utilities"][0])
    for count,row in enumerate(data.itertuples(index=False)):
        if territory is None:
            service.append({"utility_id":pd.NA,"utility":"","territory_overlap":False,
                "territory_utilities":"","ba":"","utility_method":"none"})
            continue
        _progress("utility assignment",count,len(data),"utilities")
        try:
            found = territory.assign(row.state,row.fips,row.latitude,row.longitude,
                row.zip if isinstance(row.zip,str) else "")
        except Exception as err: # pylint: disable=broad-exception-caught
            _logger.warning(f"facility {row.facility_id}: utility and BA not assigned ({err})")
            found = {"utility_id":pd.NA,"utility":"","territory_overlap":False,
                "territory_utilities":"","ba":"","utility_method":"none"}
            checks.append({"facility_id":row.facility_id,"check":"error",
                "eia860":pd.NA,"assigned":pd.NA,"message":f"{type(err).__name__}: {err}"})
        service.append(found)
        if pd.notna(row.td_owner) and pd.notna(found["utility_id"]) \
                and int(row.td_owner) != int(found["utility_id"]):
            checks.append({"facility_id":row.facility_id,"check":"utility",
                "eia860":int(row.td_owner),"assigned":int(found["utility_id"])})
        if row.eia860_ba and found["ba"] and row.eia860_ba != found["ba"]:
            checks.append({"facility_id":row.facility_id,"check":"ba",
                "eia860":row.eia860_ba,"assigned":found["ba"]})
    service = pd.DataFrame(service,index=data.index,columns=["utility","utility_id",
        "territory_overlap","territory_utilities","ba","utility_method"])
    data = pd.concat([data,service[["utility","utility_id","utility_method",
        "territory_overlap","territory_utilities","ba"]]],axis=1)
    data["year"] = year
    data["agricultural"] = data["naics"].map(agricultural)
    data["utility_id"] = pd.to_numeric(data["utility_id"],errors="coerce").astype("Int64")
    for column in ["year_start","year_end"]:
        data[column] = pd.to_numeric(data[column],errors="coerce").astype("Int64")
    data = data[COLUMNS].sort_values(["state","fips","facility_id"]).reset_index(drop=True)
    checks = pd.DataFrame(checks,columns=["facility_id","check","eia860","assigned","message"])
    return data,checks,totals

def cell_energy(inventory:pd.DataFrame,length:int,states,state_of:dict) -> pd.Series:
    """@private Inventory energy (MWh) by county and in-scope NAICS group"""
    data = inventory.reset_index()
    data["group"] = group_key(data["naics"],length)
    data = data[data["group"].map(keep_naics)]
    if states is not None:
        data = data[data["fips"].map(state_of).isin(states)]
    return data.groupby(["fips","group"])["elec_MWh"].sum()

def energy_report(energy:pd.Series,data:pd.DataFrame,above:pd.Series,length:int) -> pd.DataFrame:
    """@private Inventory energy by county and NAICS group, split into the
    energy of catalog rows, of facilities at or below the threshold, and
    energy no facility took (see `Catalog.energy`)"""
    group = group_key(data["naics"],length)
    catalog = data[above].groupby([data["fips"],group])["energy_MWh"].sum()
    below = data[~above].groupby([data["fips"],group])["energy_MWh"].sum()
    index = energy.index.union(catalog.index).union(below.index)
    result = pd.DataFrame({
        "inventory_MWh": energy.reindex(index).fillna(0.0),
        "catalog_MWh": catalog.reindex(index).fillna(0.0),
        "below_MWh": below.reindex(index).fillna(0.0),
        },index=index)
    result["unallocated_MWh"] = (result["inventory_MWh"]-result["catalog_MWh"]
        -result["below_MWh"]).clip(lower=0.0)
    result.insert(0,"agricultural",[str(x).startswith("11") for x in
        result.index.get_level_values(1)])
    result.index.names = ["fips","group"]
    return result.sort_index()
