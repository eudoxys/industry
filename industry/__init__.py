"""Catalog of US industrial and agricultural electric loads

Syntax
------

    industry catalog -y YEAR [-S STATE[,STATE...]] [--no-utilities]
             [--no-aggregate] [-o OUTPUT] [--refresh] [-d] [-v] [-w] [-h] [--version]

Positional arguments
--------------------

  - `catalog`: build the catalog of loads with nameplate above 1 MW for a
    year, with the loads at or below 1 MW aggregated by county and NAICS code

Optional arguments
------------------

  - `-y|--year YEAR`: catalog year (2018 or later)

  - `-S|--states STATES`: comma separated state codes (default all states)

  - `--no-utilities`: skip utility and balancing authority assignment

  - `--no-aggregate`: leave out the aggregate rows of the loads at or below
    1 MW (`AGGREGATED <NAICS> LESS THAN 1MW`, one per county and NAICS code)

  - `-o|--output OUTPUT`: write CSV to this file (default standard output)

  - `--refresh`: download the source data again

  - `-d|--debug`: enable debug logging and traceback on exceptions

  - `-h|--help`: show this help message and exit

  - `--version`: show the package version and exit

  - `-v|--verbose`: report progress on standard error while processing
    commands (stages, downloads, row counts, and elapsed time)

  - `-w|--warning`: enable warning messages from python

Description
-----------

`industry` builds a catalog of US industrial and agricultural electric loads
whose nameplate load exceeds 1 MW, for each year from 2018 on, from public
data: EPA FRS and GHGRP facilities, EIA-860 industrial plants, the NREL
county industrial energy inventory scaled to EIA-861 industrial sales,
Census County Business Patterns establishments, Census plant capacity
utilization schedules, and HIFLD retail service territories.

**Every load value is a model estimate, not a measurement.** No public US
dataset reports metered hourly load for individual facilities.

Given a year, `industry.catalog.Catalog` returns a data frame that is
expected to satisfy:

  1. **Shape.** One row per facility active in the year whose nameplate
     exceeds 1 MW, plus (unless `aggregate=False`) one row per county and
     NAICS code that aggregates the facilities at or below 1 MW
     (`basis="aggregate"`, see `industry.catalog.aggregate_loads`), with the
     columns of `industry.catalog.COLUMNS`; `(facility_id, year)` is unique.

  2. **Threshold.** Every `nameplate_MW` of a row whose `basis` is not
     `aggregate` exceeds 1.

  3. **Invariants.** `minimum_MW <= average_MW <= peak_MW <= nameplate_MW`
     when `nameplate_source` is `modeled`; `peak_doy` and `minimum_doy` are
     1 to 366 and `peak_hour` and `minimum_hour` are 0 to 23 (local
     standard time, hour-beginning); `agricultural` is true exactly when the
     NAICS code starts with `11`.

  4. **Energy.** In each county and NAICS group in scope, the energy of
     the catalog rows, of the facilities at or below the threshold, and
     the energy no facility took add up to the inventory energy of the
     cell (`Catalog.energy`); the last is zero where the cell has CBP
     establishments. With aggregates (the default), the energy of the
     facilities at or below the threshold is in the aggregate rows.

  5. **Repeatability.** The same inputs give the same rows.

What is not promised
--------------------

  - Measured loads: values are modeled unless `override` data are given.

  - Water and sewage (NAICS 2213): the energy inventory has no cells for
    it yet, so it is not in the catalog.

  - Crop and animal production (111, 112) appears only as named
    facilities, which share their county's energy equally (decision 30);
    `Catalog.energy` reports the energy of counties with no named farm;
    farms at or below the threshold are in the aggregate rows.

  - Manufacturing shapes use the Census QPC schedule; the NLR GDR 1832
    schedules (DESIGN.md decision 18a) and the OpenEI 6461 water shape
    (18c) are not read yet.

  - Data centers (NAICS 518210) are excluded (decision 15), but some
    utilities report them as industrial in EIA-861, so part of their energy
    is spread over the other facilities of the state (`industry.inventory`,
    Caveats).

  - Aggregate rows are located at the county centroid, not at their loads,
    and take the utility and BA found there.

Data
----

  - `facility_id`: FRS Registry ID, `GHGRP-<id>`, `EIA860-<plant>`,
    `SYN-<fips>-<naics>-<n>` for synthetic facilities, or
    `AGG-<fips>-<naics>` for aggregates of the loads at or below 1 MW

  - `name`: facility name; `AGGREGATED <naics> LESS THAN 1MW` for aggregates

  - `location_source`: `eia860`, `ghgrp`, `frs`, `county_centroid`
    (aggregates), or empty

  - `nameplate_MW`, `average_MW`, `peak_MW`, `minimum_MW`: MW

  - `peak_doy`, `peak_hour`, `minimum_doy`, `minimum_hour`: local standard
    time, hour-beginning

  - `utility`, `utility_id`, `ba`: EIA names, ids and codes

  - `utility_method`: `point` (service territory polygon), `zip` (OpenEI
    ZIP code look-up), `county` (EIA-861 county listing), or `none`

  - `territory_overlap`, `territory_utilities`: decision 11b

  - `basis`: `registry`, `synthetic`, `override`, or `aggregate`

  - `nameplate_source`: the reporting source, `modeled`, or `aggregate`
    (sum of the member nameplates)

```mermaid
flowchart LR
    frs[(EPA FRS)] --> Facilities
    ghgrp[(EPA GHGRP)] --> Facilities
    e860[(EIA-860)] --> Facilities
    nrel[(NREL inventory)] --> Inventory
    e861[(EIA-861)] --> Inventory
    cbp[(Census CBP)] --> Establishments
    qpc[(Census QPC)] --> LoadShape
    hifld[(HIFLD territories)] --> Territory
    e861 --> Territory
    Facilities --> Catalog
    Inventory --> Catalog
    Establishments --> Catalog
    LoadShape --> Catalog
    Territory --> Catalog
```

Site data
---------

`industry.Sites` reads the curated site energy in `industry/data/sites.csv`:
the reported electricity of large single sites in the WECC states (mines of
Freeport, Capstone, Hecla and Kinross, and REC Silicon's Butte plant) by
county and year, with a source for each row.
`eudoxys/loads` uses it to put these sites in their own counties. The
catalog does not use it yet (decision 31).

Citation
--------

To cite this dataset or package use the following:

  - Chassin, David P., "Catalog of US industrial and agricultural electric
    loads" (2026). URL: https://www.eudoxys.com/industry.
"""

try:
    import importlib.metadata
    __version__ = importlib.metadata.version("industry")
except Exception: # pylint: disable=broad-exception-caught
    __version__ = "dev"

from industry._cache import cache_dir, set_cache_dir
from industry.ghgrp import GHGRP
from industry.frs import FRS
from industry.inventory import Inventory
from industry.establishments import Establishments
from industry.loadshape import LoadShape, QPC
from industry.territory import Territory
from industry.facilities import Facilities
from industry.catalog import Catalog
from industry.sites import Sites
from industry.cli import main
