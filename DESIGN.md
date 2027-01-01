# eudoxys/industry — package design (draft 10)

Status: draft for review, 2026-12-15; maintainer answers to draft 1 open
questions recorded 2026-12-16 (decisions 6, 6b, 11, 12, 15–18); draft 2
review recorded 2026-12-16 (decisions 6b, 11b, 18, 19, 20); FRS size
filter recorded 2026-12-16 (decision 21); agriculture, mining and water
shapes recorded 2026-12-16 (decisions 18, 22); NEMS review recorded
2026-12-16 (decision 23); first implementation 2026-12-16 proposes
decisions 24–28 for review; territory source and ZIP code step
proposed 2026-12-16 (decisions 11c, 29); crop and animal production
allocation recorded 2026-12-17 (decision 30); aggregates of loads at or
below 1 MW added 2026-12-17 (decision 6c); curated site energy data
proposed 2027-01-01 (decision 31)

## Purpose

`industry` builds a catalog of US industrial and agricultural electric loads
whose nameplate load exceeds 1 MW, for each year from 2018 on. Each
catalog row is one facility (named, from a public registry) or one synthetic
facility (unnamed, from county establishment counts) with its NAICS code,
location, years of operation, serving utility and balancing authority, and
modeled load statistics: nameplate, average, peak and minimum MW, with the
day-of-year and hour-of-day of the peak and the minimum.

**Every load value in the catalog is a model estimate, not a measurement.**
No public US dataset reports metered hourly load for individual industrial
facilities. The catalog distributes published county and industry energy
totals to facilities and shapes them with industry-typical hourly profiles.
The `basis` column records how each row's load was obtained.

Excluded:
- county-level hourly industrial and agricultural load for network models,
  which is in `eudoxys/loads`; `loads` is expected to read this catalog,
  not the reverse (decision 19);
- data centers (NAICS 518210) and other computing loads, which are in
  `eudoxys/datacenters` (decision 15);
- electricity generation (NAICS 2211) and generator nameplate, which are in
  `eudoxys/generation` and `eudoxys/eia`.

Coverage: all 50 states and DC (no territories in the first release);
calendar years 2018 to the latest year that every source covers.

## Decisions settled

Numbers are permanent: add `Nb` rows for related later decisions; edit a
reversed decision in place and note the date.

| # | Decision |
|---|---|
| 1 | Load values are modeled estimates. Each row carries `basis` (decision 9) and the catalog never presents a value as metered. Agreed with maintainer 2026-12-15. |
| 2 | The facility universe is the union of four sources: EPA GHGRP, EIA-860 industrial plants, EPA FRS (via ECHO downloads), and NREL county industrial/agricultural inventories. Agreed with maintainer 2026-12-15. |
| 3 | Delivered as the `eudoxys/industry` package (this repo), with a cached national catalog. Agreed with maintainer 2026-12-15. |
| 4 | Coverage is all US states and DC in the first build, not WECC only. Agreed with maintainer 2026-12-15. |
| 5 | A row is one facility in one calendar year. Facility-level columns (`naics`, `name`, location, `year_start`, `year_end`, `agricultural`) repeat across a facility's years. |
| 6 | The 1 MW threshold applies to `nameplate_MW` (decision 6b): a facility-year is kept when `nameplate_MW > 1`. Edited 2026-12-16 (draft 1 proposed modeled `peak_MW`); maintainer decision. Decision 6c adds aggregate rows for the facility-years the threshold drops. |
| 6c | Facility-years with `nameplate_MW <= 1` are kept, by default, as one aggregate row per county FIPS and NAICS code: `facility_id` `AGG-<fips>-<naics>`, `name` `AGGREGATED <NAICS> LESS THAN 1MW`, `basis` and `nameplate_source` `aggregate`, located at the county centroid (`fips.Counties` `LAT`, `LON`; `location_source` `county_centroid`), with utility and BA assigned at that point (decisions 11, 12). `average_MW` is the sum of the member averages (energy conserved); `peak_MW` and `minimum_MW` and their times are the coincident peak and minimum of the summed hourly member loads (equal to the sums of the member values when the members share one shape, as modeled members of one county and NAICS code do); `nameplate_MW` is the sum of the member nameplates. `Catalog(aggregate=False)` and the CLI `--no-aggregate` leave them out. Maintainer request 2026-12-17. |
| 6b | `nameplate_MW` is the largest nameplate (service capacity) value reported for the facility by any source; `nameplate_source` names that source. Every available source that reports a nameplate or service capacity for the facility counts, and the largest of the available values is used. When no source reports one, `nameplate_MW = peak_MW / 0.8` (peak load is 80% of nameplate) and `nameplate_source` is `modeled`. Maintainer decisions 2026-12-16 (largest available value confirmed in draft 2 review). |
| 7 | Times of peak and minimum are reported in local standard time (no DST), hour-beginning, `hour` 0–23, `doy` 1–366. |
| 8 | `agricultural` is true when the 6-digit NAICS code starts with `11` (crop and animal production, forestry, fishing, and support activities). |
| 9 | `basis` takes one of `registry` (named facility, energy allocated from county totals), `synthetic` (unnamed facility from establishment counts), or `override` (user-supplied measured data; decision 14). |
| 10 | The annual energy anchor is NREL county-by-NAICS electricity scaled to each year by EIA-861 state industrial retail sales; county totals of the catalog are forced to match the anchor for each county and 3-digit NAICS, and differences from EIA state totals are reported, not forced. |
| 11 | Utility is the retail service territory polygon (HIFLD Electric Retail Service Territories) that contains the facility's latitude/longitude. Facilities without coordinates (synthetic rows, some FRS records) take the territory covering the largest share of the county's area among utilities that EIA-861 lists for that county. Where the facility hosts an EIA-860 plant, the plant's transmission/distribution system owner is compared with the polygon result and differences are reported, not forced. Edited 2026-12-16 (draft 1 used county lists and EIA-860 precedence); maintainer decision. |
| 11b | Where the facility point (or, without coordinates, its county) falls in more than one retail service territory polygon, the utility with `Bundled` or `Delivery` service for that state in EIA-861 Sales to Ultimate Customers is chosen (ties: the one with the most industrial sales). `territory_overlap` is true and `territory_utilities` lists every overlapping utility as a `|`-delimited string of EIA utility names, sorted by EIA utility ID; otherwise `territory_overlap` is false and `territory_utilities` is the chosen utility alone. Maintainer decision 2026-12-16. |
| 11c | *Proposed.* The HIFLD layer is read from the public NBAM copy of the final HIFLD Open release (services3.arcgis.com, item 597555ce8e4a4892a030784a7c657fdd; 2,931 territories, validated 2024-09-26), then the NASA NCCS mirror. HIFLD's own service was removed when HIFLD Open closed. An endpoint serving fewer than 2,000 territories (a regional copy) is skipped. |
| 12 | BA is the balancing authority EIA-861 Sales to Ultimate Customers reports for the chosen utility in that state and year (the BA with the most retail sales when several are reported). Where the facility hosts an EIA-860 plant, the plant's BA is compared and differences are reported. Edited 2026-12-16 to follow decision 11. |
| 13 | Facility identity is the FRS Registry ID where one exists; GHGRP and EIA-860 records are linked to FRS through the EPA crosswalks; synthetic facilities get IDs `SYN-<county FIPS>-<NAICS>-<n>`. |
| 14 | A user can supply measured hourly load for a facility (`override=`); its statistics then replace the modeled ones and `basis` becomes `override`. |
| 15 | Data centers (NAICS 518210) are excluded; they are handled in `eudoxys/datacenters`. Maintainer decision 2026-12-16. |
| 16 | Annual EIA-860 plant and EIA-861 service territory, sales and BA tables are read with `eudoxys/eia` (`Form860`, `Form861Territory`, `Form861Sales`, `Form861BA`), added in eudoxys/eia#53 / PR eudoxys/eia#54, not inside this package. Maintainer decision 2026-12-16. |
| 17 | EPRI Load Shape Library data are not used. EPRI's terms of use (effective 2026-10-22) bar copying, redistribution and networked use of site content without EPRI's written permission, and bar processing EPRI data with generative-AI tools without EPRI's prior written approval. Maintainer decision 2026-12-16: use EPRI only if the license permits, otherwise compile shapes from other sources (decision 18). |
| 18 | Hourly shapes are compiled from openly licensed or public-domain sources: (a) manufacturing (NAICS 31–33): operating schedules from the NLR "Hourly Thermal Load Profiles for U.S. Manufacturing Subsectors" (GDR submission 1832, CC BY 4.0; 63 subsectors, MECS 2022, QPC-based quarterly and hourly operating schedules), applied to the facility's electric load; (b) Census Quarterly Survey of Plant Capacity Utilization plant hours per week by NAICS (public domain), where (a) lacks the subsector; (c) water and sewage (NAICS 2213): a monthly shape compiled from "The Urban Energy-Water Nexus: Utility-Level Water Flows and Embedded Energy" (OpenEI submission 6461, University of Illinois for DOE, CC BY 4.0; monthly drinking-water and wastewater embedded energy for 56 and 70 US cities, mostly FY2012), normalized by month and held flat within each month; (d) agriculture (NAICS 11) and mining (21): continuous operation (flat), because no openly licensed source was found (decision 22). `eudoxys/loads` is not a source (decision 19). Edited 2026-12-16 (draft 2 used the `loads.Agriculture` shape for agriculture; draft 5 adds the water shape). Each row records the shape source in `shape_source`. |
| 19 | `industry` does not depend on `eudoxys/loads`, for data or code: `loads` is meant to use `industry` as a data source, and the reverse would be circular. Sources `loads` also reads (e.g., the NREL county inventory) are read directly from their publishers. Maintainer decision 2026-12-16. |
| 20 | Each row carries the facility's `latitude` and `longitude` (WGS 84 degrees) when a source reports them: EIA-860 plant coordinates first, then GHGRP, then FRS. They are NA for synthetic facilities and records without coordinates; `location_source` names the source. Maintainer decision 2026-12-16. |
| 21 | FRS size filter: an FRS facility is kept when the largest size value found for it in any available source exceeds 1 MW. Every available source counts (a reported nameplate or service capacity, EIA-860 or GHGRP data linked through the FRS Registry ID, or the modeled `peak_MW / 0.8` from its allocated energy), and the largest of them is compared with the threshold, consistent with decisions 6 and 6b. FRS program links (Title V, NPDES major, TRI) are not used as a filter. Maintainer decision 2026-12-16. |
| 22 | Search for openly licensed agriculture, mining and water shapes (2026-12-16). EPRI's own documentation of how it built its shapes was not inspected: EPRI's terms of use bar using generative-AI tools to analyze or process content derived from EPRI research, data or deliverables without EPRI's prior written approval. Searched instead: no openly licensed US hourly or seasonal shape for irrigation pumping or mining was found (open European datasets such as ELMAS and the German DemandRegio sector profiles exist, but are not US); for water and sewage, only monthly data were found (decision 18c). LBNL Shape Maker (2026) generates hypothetical shapes from user parameters, not measured data, and SIELS (ORNL, 2026) covers seven energy-intensive manufacturing subsectors from California meter data; neither is used for these sectors. Agriculture and mining stay flat. Maintainer decision 2026-12-16. |
| 23 | EIA NEMS (github.com/EIAgov/NEMS, AEO2025 snapshot of 2026-06-26) adds no usable load-shape data. Its Electricity Market Module has three national industrial shapes (`INDPMXXX` primary, `INDSHXXX` shift, `INDMSXXX` miscellaneous, plus `INDH2XXX` electrolyzers in `input/emm/emm_db/SYSLOAD_RDB.xlsx`), each a typical day for 12 months × 3 day types × 24 hours. `source/ind.f` assigns food, paper, chemicals, steel, aluminum and refining to primary; metal-based durables to shift; and agriculture, mining, construction and all other industries together to miscellaneous. There is no agriculture, mining or water shape (water and sewage are not in the NEMS industrial sector), and the manufacturing shapes are coarser than NLR GDR 1832 (decision 18). The NEMS end-use shapes trace to EPRI's RELOAD/HELM data (EPRI-derived, decision 17), and the repository states only that its contents are governed by specific licenses. NEMS is not used as a shape source. Maintainer request 2026-12-16; EPRI's NESSIE confirmed by the maintainer as not usable. |
| 24 | *Proposed with the first implementation, for maintainer review.* Allocation (method step 4) uses CBP establishment slots instead of MECS emissions-to-electricity weights: each county × NAICS group's energy is split over its CBP establishments in proportion to estimated employment; named facilities take the slots from the largest down, ranked by GHGRP emissions, then EIA-860 presence, then the number of FRS major-program interests (decision 25), then facility id; unused slots become synthetic facilities. This keeps every cell's energy conserved and needs no per-NAICS MECS ratios. |
| 25 | *Proposed.* FRS program interests (`MAJOR` air or water permits, TRI reporting) are used only to rank FRS-only facilities for slots, never to filter them (consistent with decision 21). |
| 26 | *Proposed.* Years from EIA-860 come from the first and last annual Form 860 plant files (2013 on) listing the plant, not from generator operating and retirement years. |
| 27 | *Proposed.* The anchor (decision 10) is scaled to EIA-861 industrial retail sales only (parts A, B and D, adjustments included); EIA-923 onsite generation is not added yet. |
| 28 | *Proposed.* NAICS scope is 11, 21, 2213, 31–33 and 493 (warehousing and storage); draft 6 also listed "42", which is wholesale trade, not refrigerated warehousing (49312), and is dropped. |
| 29 | *Proposed.* Between the point and county steps of decision 11, a facility with a ZIP code (EIA-860, GHGRP or FRS) but no coordinates, or whose point is in no territory, takes as candidates the utilities listed for its ZIP code in OpenEI's "U.S. Electric Utility Companies and Rates: Look-up by Zip Code" for the year (submissions 449–10259, 2018–2025, CC BY 4.0). OpenEI publishes no service territory polygons; the maintainer asked to check OpenEI for service areas (2026-12-16). The decision 11b tie rule and overlap fields apply. `utility_method` records the step used. |
| 30 | Crop and animal production (NAICS 111, 112) takes its county energy from the NREL inventory (data.nlr.gov submission 97), which has county cells for these codes (checked 2026-12-17: 32,352 rows in 3,077 counties, 69.6 TWh in the 2014 base year). Census CBP has no establishments for them, so the energy of each county × group is split equally among the named facilities (FRS, GHGRP, EIA-860) of that group active in the county; no synthetic farms are made, and CBP records for these groups, if any, are ignored. Energy of counties with no named farm and of farms at or below the threshold is reported in `Catalog.energy` (Outputs); since decision 6c (2026-12-17), farms at or below the threshold are also in the aggregate rows of their county and NAICS code. Maintainer decision 2026-12-17 (USDA Census of Agriculture farm counts and one aggregate row per county were considered and not chosen). |
| 31 | *Proposed with eudoxys/industry#18.* A curated table of site energy, `industry/data/sites.csv` (read by `industry.Sites`), records the reported electricity of large single sites by state, county and year, with the NAICS code and the share of that code's county inventory energy that the site stands for, a source and notes. It is the first data checked into the package; each row cites a published source, and a site's sum is checked against its utility's EIA-861 sales where the utility's customers of that class are all listed sites. `eudoxys/loads` reads it (decision 19 holds: `industry` does not read `loads`). `Inventory` and `Catalog` do not use it yet: rule 1 of #16 (subtract site energy before scaling) and the capacity limits (rule 2) are left for later. Rows: the WECC sites whose operators publish site electricity: Freeport (AZ, CO, NM, 2018–2025), Capstone's Pinto Valley (AZ, 2020–2025), Hecla's Lucky Friday (ID, 2023–2025), Kinross's Round Mountain and Bald Mountain (NV, 2023) and REC Silicon's Butte plant (MT, 2021–2022, a company total while Moses Lake was idle). Not included: sites whose energy is a design value (Intel's Ocotillo fabs), a company or regional total (ASARCO, TSMC Arizona, Sibanye-Stillwater's Montana operations, Kinross after 2023 and REC after 2022) or mostly self-generated (Nevada Gold Mines, Rio Tinto Kennecott); water pumping (the CAP, in `public_services` in `loads`); and Freeport's El Paso refinery (TX is not a WECC state, and `loads` would build every Texas county to place it). |

## Conventions shared with `eudoxys/loads` (style only, not a dependency; decision 19)

- Accessors subclass `pd.DataFrame` and do their work in `__init__`.
- Cache-first through `eudoxys/cache`, namespaced `package="industry"` with a
  cache `version`; `CACHEDIR` class attribute and `refresh` argument.
- Units in column names (`_MW`, `_MWh`); state and county identified by USPS
  code and county name, plus 5-digit county FIPS from `eudoxys/fips`.
- Hourly series use tz-aware UTC indexes internally; reported times are
  converted per decision 7.
- EIA access through `eudoxys/eia` and the user's `~/.eia` API key.

## Module layout

```
industry/
  catalog.py        Catalog: the facility-year catalog, Catalog(year,*,states,nameplates,override,utilities,...,progress)
  facilities.py     Facilities: deduplicated facility universe, Facilities(*,states,refresh)
  ghgrp.py          GHGRP: EPA GHGRP facilities with reporting years, GHGRP(*,refresh)
  frs.py            FRS: EPA FRS in-scope facilities with program links, FRS(*,states,refresh)
  inventory.py      Inventory: NREL county x NAICS electricity scaled to EIA-861, Inventory(year,*,sales,refresh)
  establishments.py Establishments: Census CBP county x NAICS x size class, Establishments(year,*,refresh)
  territory.py      Territory: utility, overlap and BA for a point or county, Territory(year,*,refresh)
  loadshape.py      QPC(year), LoadShape(naics,year,*,tzoffset,qpc), statistics(shape,average_MW,tzoffset)
  sites.py          Sites: curated site energy by county and year, Sites(year,*,states,path) (decision 31)
  data/sites.csv    the site energy data (decision 31)
  cli.py            CLI main(): industry catalog -y YEAR [-S STATES] [-v]
  _naics.py         NAICS scope, sectors, agricultural flag
  _cache.py         cache folder and downloads
  _progress.py      progress reports: INFO logs (industry -v) and the Catalog progress callback
  # planned
  gdr1832.py        NLR GDR 1832 manufacturing schedules (decision 18a; host not reachable when written)
  water.py          OpenEI 6461 monthly water shape (decision 18c; host not reachable when written)
```

EIA-860 and EIA-861 are read with `eudoxys/eia` (decision 16); there is no
`eia860.py`.

### Constructor and columns

```python
Catalog(year:int,state:str=None,county:str=None,*,override:dict=None,refresh:bool=False)
```

returns one row per facility active in `year` with `nameplate_MW > 1` (decision 6).

| class | columns |
|---|---|
| `Catalog` | see Outputs |
| `Facilities` | `facility_id`, `name`, `naics`, `state`, `county`, `fips`, `latitude`, `longitude`, `year_start`, `year_end`, `sources` |
| `Inventory` | index `(fips, naics)`; `elec_MWh` |
| `Establishments` | index `(fips, naics, size_class)`; `establishments`, `employees` |
| `Territory` | `.locate(latitude,longitude)` and `.county(fips)` → `utility_id`, `utility`, `ba` |
| `LoadShape` | index `timestamp` (UTC); `shape_pu` (mean 1.0) |
| `Sites` | `state`, `county`, `year`, `site`, `energy_GWh`, `naics`, `naics_share`, `source`, `notes` |

## Sources

| output | primary source | fallback | anchor/reconciliation |
|---|---|---|---|
| named facilities, NAICS, location, years | EPA GHGRP data summary spreadsheets (reporting years 2010–latest) | — | — |
| named facilities, NAICS, location | EPA FRS national combined CSV (facilities, NAICS, program links) | ECHO FRS download | kept when the largest size value found in any available source exceeds 1 MW (decision 21) |
| facilities hosting generators | EIA-860 plant file (`eia.Form860`), sectors 6 and 7 (industrial non-CHP, CHP), with primary purpose NAICS; generator operating and retirement years from `eia.Form860m` | — | — |
| annual electricity by county and NAICS | NREL county-level industrial and agricultural energy use (data.nlr.gov submission 97) | EIA MECS 2018/2022 regional electricity by NAICS × CBP employment | EIA-861 state industrial sales by year (decision 10) |
| establishment counts and size | Census County Business Patterns (CBP) by county, NAICS, employment size class | none for crop and animal production (111, 112): named facilities only (decision 30) | — |
| utility | HIFLD Electric Retail Service Territories polygons (ORNL; HIFLD Open, public domain; archived copies on DataLumos and the NASA NCCS ArcGIS mirror since HIFLD Open closed in 2025) | EIA-861 service territory counties (`eia.Form861Territory`) | EIA-860 plant T&D owner (`eia.Form860`), reported |
| BA | EIA-861 sales to ultimate customers (`eia.Form861Sales`) | EIA-861 BA by state (`eia.Form861BA`) | EIA-860 plant BA, reported |
| hourly shape, manufacturing | NLR GDR 1832 hourly manufacturing load schedule (CC BY 4.0) | Census QPC plant hours per week by NAICS | — |
| hourly shape, water and sewage | OpenEI submission 6461 monthly embedded energy (CC BY 4.0), flat within month | flat | — |
| hourly shape, mining | flat (continuous operation) | — | — |
| hourly shape, agriculture | flat (continuous operation; decision 22) | — | — |

## Method

1. **Universe.** Load GHGRP (excluding NAICS 2211 and supplier-only
   reporters), EIA-860 plants with industrial sector codes, and FRS
   facilities with NAICS in 11, 21, 2213, 31–33, 493 (decision 28). Drop
   NAICS 2211 and 518210 (decision 15). Link through FRS Registry ID; merge duplicates; keep
   the most specific NAICS (6-digit, GHGRP first, then EIA-860, then FRS).
2. **Years.** (Implemented per decision 26.) `year_start` is the earliest of the first GHGRP reporting
   year and the earliest operating year of a hosted EIA-860 generator;
   `year_end` is the last GHGRP reporting year before the latest published
   year, or the retirement year of the last hosted generator. Facilities
   with neither are open-ended (`year_start`, `year_end` NA).
3. **Anchor energy.** (Implemented per decision 27.) For each `year`, scale NREL county × NAICS electricity
   so each state's total matches EIA-861 industrial sales plus EIA-923
   industrial onsite generation consumed onsite.
4. **Allocate to named facilities.** (Implemented per decision 24.) Within each county and 3-digit NAICS,
   split anchor energy among named facilities in proportion to a size
   weight: GHGRP combustion emissions converted to electricity with the
   MECS electricity-to-fuel ratio for that NAICS; else CBP mean employees
   for the facility's size class times MECS MWh per employee.
5. **Synthetic remainder.** Energy left after named facilities is assigned
   to synthetic facilities, one per CBP establishment in the size classes
   whose modeled nameplate (`peak_MW / 0.8`) exceeds 1 MW.
6. **Shape.** Multiply each facility's average MW by its NAICS `LoadShape`
   (decision 18) for the year to get 8760/8784 hourly MW; compute `average_MW`,
   `peak_MW`, `peak_doy`, `peak_hour`, `minimum_MW`, `minimum_doy`,
   `minimum_hour` per decision 7.
7. **Nameplate.** Take the largest nameplate value any source reports for
   the facility; otherwise `nameplate_MW = peak_MW / 0.8` (decision 6b).
8. **Filter.** Keep rows with `nameplate_MW > 1` (decision 6); by default,
   aggregate the others by county and NAICS code (decision 6c).
9. **Utility and BA.** Locate each facility in the retail service territory
   polygons, then apply decisions 11 and 12.
10. **Report.** Log county/NAICS cells where named facilities exceed the
    anchor (named weights rescaled down) and state totals that differ from
    EIA-861 by more than the reporting tolerance (no pass/fail threshold
    yet).

## Outputs

### `catalog`

Key: `(facility_id, year)`.

| column | dtype | notes |
|---|---|---|
| `facility_id` | str | FRS Registry ID, `SYN-…` (decision 13), or `AGG-<fips>-<naics>` (decision 6c) |
| `year` | int | calendar year |
| `naics` | str | 6-digit NAICS 2017 |
| `name` | str | facility name; NA for synthetic; `AGGREGATED <NAICS> LESS THAN 1MW` for aggregates (decision 6c) |
| `county` | str | county name |
| `state` | str | USPS code |
| `fips` | str | 5-digit county FIPS |
| `latitude` | float | WGS 84 degrees; NA if not reported (decision 20) |
| `longitude` | float | WGS 84 degrees; NA if not reported (decision 20) |
| `location_source` | str | `eia860`, `ghgrp`, `frs`, `county_centroid` (aggregates, decision 6c), or NA (decision 20) |
| `year_start` | Int64 | first year of evidence of operation; may be before 2018 |
| `year_end` | Int64 | last year of operation; NA if operating |
| `nameplate_MW` | float | largest reported value, else `peak_MW / 0.8` (decision 6b) |
| `nameplate_source` | str | source of `nameplate_MW`, `modeled`, or `aggregate` (sum of member nameplates, decision 6c) |
| `average_MW` | float | annual mean |
| `peak_MW` | float | annual maximum hourly MW |
| `peak_doy` | int | 1–366 |
| `peak_hour` | int | 0–23, local standard time, hour-beginning |
| `minimum_MW` | float | annual minimum hourly MW |
| `minimum_doy` | int | 1–366 |
| `minimum_hour` | int | 0–23, local standard time, hour-beginning |
| `utility` | str | EIA utility name (decision 11) |
| `utility_id` | int | EIA utility ID |
| `utility_method` | str | `point` (territory polygon), `zip` (OpenEI ZIP code look-up), `county` (EIA-861 county listing), or `none` (decision 29) |
| `territory_overlap` | bool | true if more than one service territory covers the facility (decision 11b) |
| `territory_utilities` | str | `|`-delimited EIA names of the overlapping utilities, or the chosen utility alone (decision 11b) |
| `ba` | str | EIA BA code (decision 12) |
| `agricultural` | bool | decision 8 |
| `basis` | str | `registry`, `synthetic`, `override`, `aggregate` (decision 6c) |
| `shape_source` | str | `nlr_gdr1832`, `qpc`, `openei6461`, `flat`, or `override` (decision 18) |
| `sources` | str | `+`-joined: `ghgrp`, `eia860`, `frs`, `nrel`, `cbp` |

Example rows (values are illustrative only):

```
facility_id   year naics  name               county  state ... peak_MW peak_doy peak_hour ... ba   agricultural basis
110000123456  2018 331313 Example Aluminum   Example KY    ...   410.2      201        15 ... TVA  False        registry
SYN-06029-311 2018 311119 NA                 Kern    CA    ...     2.4      190        14 ... CISO False        synthetic
110000654321  2018 112120 Example Dairy      Tulare  CA    ...     1.9      190        14 ... CISO True         registry
```

### `energy`

`Catalog.energy` accounts for the inventory energy of each county and
NAICS group in scope (decisions 10, 30). Key: `(fips, group)`.

| column | dtype | notes |
|---|---|---|
| `fips` | str | 5-digit county FIPS (index) |
| `group` | str | 3-digit NAICS group (index) |
| `agricultural` | bool | group starts with `11` |
| `inventory_MWh` | float | inventory energy of the cell for the year |
| `catalog_MWh` | float | energy of the facilities above the 1 MW threshold |
| `below_MWh` | float | energy of facilities at or below the 1 MW threshold; with aggregates (decision 6c), the energy of the aggregate rows |
| `unallocated_MWh` | float | energy no facility took (e.g., crop and animal production in a county with no named farm) |

`catalog_MWh + below_MWh + unallocated_MWh = inventory_MWh` in every row.

## Files and formats

Packaged data: `industry/data/sites.csv` (decision 31), curated by hand, one
row per site and year; see `industry.sites` for the columns and how to add
a site.

Cache: one CSV.GZ per year, `catalog_<year>.csv.gz`, in the `eudoxys/cache`
namespace `industry`. Size estimate (to confirm on real data): 20,000–60,000
rows per year, under 5 MB compressed.

## Dependencies and gaps in sibling packages

| need | status |
|---|---|
| cache | `cache` ✔ |
| county FIPS and names | `fips` ✔ |
| EIA-861 monthly state sales | `eia.Form861mSales` ✔ |
| EIA-861 annual service territory, utility sales, BA files | `eia.Form861Territory`, `eia.Form861Sales`, `eia.Form861BA`: eudoxys/eia PR #54 (open; issue #53) |
| EIA-860 annual plant file with NAICS and T&D owner | `eia.Form860`: eudoxys/eia PR #54 (open; issue #53) |
| retail service territory polygons | none; new `territory.py` reads the archived HIFLD layer |
| manufacturing hourly schedules | none; new `loadshape.py` reads NLR GDR 1832 and Census QPC |
| NREL county industrial and agricultural inventory | none; new `inventory.py` reads data.nlr.gov submission 97 directly, by NAICS (not through `loads`; decision 19) |

## Known issues to handle

- GHGRP covers facilities emitting ≥25,000 t CO2e; electricity-intensive,
  low-emission facilities (e.g., some fabs, electric arc furnaces with low
  combustion, water pumping) appear only through FRS or as synthetic rows.
- FRS lists many inactive or tiny sites and has no size data of its own;
  for an FRS-only facility the largest available value (decision 21) is
  usually the modeled `peak_MW / 0.8`, so the filter depends on how county
  energy is allocated (step 4).
- NREL county inventory base year is earlier than 2018; scaling to EIA
  state sales by year keeps totals current but not county mix.
- Some utilities report data centers as industrial in EIA-861. The inventory
  has none (decision 15), so the scaling of decision 10 spreads their energy
  over the other NAICS codes of the state: at least 5.2 TWh in 2018, in OK,
  OR, SC and WY. `Datacenters.industrial_MWh(year)` in `eudoxys/datacenters`
  gives the known energy by state. `eudoxys/loads` subtracts it through the
  `sales` argument of `Inventory` (its decision 4e). `Catalog` does not, so its
  energy is too high in those states.
- CBP suppresses employment in small cells; size-class counts are kept.
- CBP excludes most crop and animal production (NAICS 111, 112), so
  those groups have no synthetic facilities; their county energy goes to
  named facilities in equal shares (decision 30), which overstates small
  named farms and understates large ones, and is unallocated in counties
  with no named farm (reported in `Catalog.energy`).
- HIFLD Open closed in 2025; the retail service territory layer (last
  ORNL update 2024-09-30) is read from archived copies, so territory
  changes after that date are not reflected. Overlapping polygons (e.g.,
  retail choice areas) are resolved by decision 11b and flagged.
- No public source is known to report facility service capacity for most
  facilities, so `nameplate_MW` will usually be `peak_MW / 0.8`.
- Flat shapes for agriculture and mining give `peak_MW` equal to
  `average_MW`, and their peak and minimum day and hour carry no
  information; irrigation load in particular is seasonal. The monthly
  water shape gives the peak and minimum month, but the day and hour
  within that month carry no information, and the 56-70 cities in
  OpenEI 6461 are mostly large urban utilities.
- FRS and GHGRP coordinates can mark a mailing address or a stack, not the
  service point; a facility near a territory boundary can be assigned to
  the wrong utility.
- NLR GDR 1832 schedules describe thermal end uses; using their operating
  schedule for electric load is an assumption to validate (e.g., against
  EIA-930 BA load in industrial-dominated BAs).
- Peak and minimum timing comes from the NAICS shape, not the facility;
  facilities sharing a NAICS shape share peak and minimum hours.
- The energy anchor has no cells for water and sewage (2213) yet, so
  those facilities get no energy and are not in the catalog until an
  anchor is added. It does have cells for crop and animal production
  (decision 30).
- MECS covers manufacturing (31–33) only; mining and agriculture
  electricity intensity comes from the NREL inventory alone.

## Open questions

1. **Decisions 11c, 24–29** are proposed with the first implementation and need
   maintainer review.
2. **Water anchor.** Which source should supply county electricity for
   water and sewage (2213), which the NREL industrial inventory does not
   cover? (Crop and animal production is covered by the inventory;
   decision 30.)

Resolved in draft 2: threshold metric (decision 6), nameplate (6b), data
centers (15), EIA readers (16), utility assignment (11), hourly shapes
(17, 18). Resolved in draft 3: nameplate sources (6b), territory ties and
overlap fields (11b), no `loads` dependency (19), coordinates (20).
Resolved in draft 4: FRS size filter (21). Resolved in draft 5:
agriculture, mining and water shapes (18, 22). Draft 6: NEMS reviewed,
not used (23). Draft 7: decisions 24–28 proposed with the first implementation. Draft 8:
territory polygons found (11c) and ZIP code step proposed (29). Draft 9:
crop and animal production allocated to named facilities (30). Draft 10:
curated site energy data proposed (31).
