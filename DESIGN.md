# eudoxys/industry — package design (draft 1)

Status: draft for review, 2026-12-15

## Purpose

`industry` builds a catalog of US industrial and agricultural electric loads
whose modeled peak demand exceeds 1 MW, for each year from 2018 on. Each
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
  which is in `eudoxys/loads` (`loads.Industry`, `loads.Agriculture`);
- data centers, crypto mining and other NAICS 518/5112 loads, which are in
  `eudoxys/datacenters` (proposed; see Open questions);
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
| 6 | The 1 MW threshold applies to modeled annual `peak_MW` in that year (proposed; see Open questions). |
| 7 | Times of peak and minimum are reported in local standard time (no DST), hour-beginning, `hour` 0–23, `doy` 1–366. |
| 8 | `agricultural` is true when the 6-digit NAICS code starts with `11` (crop and animal production, forestry, fishing, and support activities). |
| 9 | `basis` takes one of `registry` (named facility, energy allocated from county totals), `synthetic` (unnamed facility from establishment counts), or `override` (user-supplied measured data; decision 14). |
| 10 | The annual energy anchor is NREL county-by-NAICS electricity scaled to each year by EIA-861 state industrial retail sales; county totals of the catalog are forced to match the anchor for each county and 3-digit NAICS, and differences from EIA state totals are reported, not forced. |
| 11 | Utility is the EIA-861 utility with the largest industrial sales in the state among those whose service territory includes the facility county; EIA-860 plant-reported utility and BA take precedence where the facility hosts an EIA-860 plant. |
| 12 | BA is the EIA-861 balancing authority reported for the chosen utility in that state and year; EIA-860 plant BA takes precedence as in decision 11. |
| 13 | Facility identity is the FRS Registry ID where one exists; GHGRP and EIA-860 records are linked to FRS through the EPA crosswalks; synthetic facilities get IDs `SYN-<county FIPS>-<NAICS>-<n>`. |
| 14 | A user can supply measured hourly load for a facility (`override=`); its statistics then replace the modeled ones and `basis` becomes `override`. |

## Conventions inherited from `eudoxys/loads`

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
  # planned
  catalog.py        Catalog: the facility-year catalog, Catalog(year,state=None,county=None,refresh=False)
  facilities.py     Facilities: deduplicated facility universe, Facilities(refresh=False)
  ghgrp.py          GHGRP: EPA GHGRP facility list by reporting year, GHGRP(refresh=False)
  frs.py            FRS: EPA FRS facilities with NAICS and program links, FRS(state=None,refresh=False)
  eia860.py         EIA860Industrial: EIA-860 plants with industrial sector codes, EIA860Industrial(year,refresh=False)
  inventory.py      Inventory: NREL county x NAICS electricity, scaled by year, Inventory(year,refresh=False)
  establishments.py Establishments: Census CBP county x NAICS x size-class counts, Establishments(year,refresh=False)
  territory.py      Territory: EIA-861 utility and BA by county, Territory(year,refresh=False)
  loadshape.py      LoadShape: hourly shape by NAICS, LoadShape(naics,year,timezone)
  cli.py            CLI main()
```

### Constructor and columns

```python
Catalog(year:int,state:str=None,county:str=None,*,override:dict=None,refresh:bool=False)
```

returns one row per facility active in `year` with `peak_MW > 1`.

| class | columns |
|---|---|
| `Catalog` | see Outputs |
| `Facilities` | `facility_id`, `name`, `naics`, `state`, `county`, `fips`, `latitude`, `longitude`, `year_start`, `year_end`, `sources` |
| `Inventory` | index `(fips, naics)`; `elec_MWh` |
| `Establishments` | index `(fips, naics, size_class)`; `establishments`, `employees` |
| `Territory` | index `fips`; `utility_id`, `utility`, `ba` |
| `LoadShape` | index `timestamp` (UTC); `shape_pu` (mean 1.0) |

## Sources

| output | primary source | fallback | anchor/reconciliation |
|---|---|---|---|
| named facilities, NAICS, location, years | EPA GHGRP data summary spreadsheets (reporting years 2010–latest) | — | — |
| named facilities, NAICS, location | EPA FRS national combined CSV (facilities, NAICS, program links) | ECHO FRS download | restricted to facilities with a major-source program link (decision pending; Open questions) |
| facilities hosting generators, utility, BA | EIA-860 plant file, sectors 5 and 7 (industrial non-CHP, CHP); generator operating and retirement years | — | — |
| annual electricity by county and NAICS | NREL county-level industrial and agricultural energy use (data.nlr.gov submission 97) | EIA MECS 2018/2022 regional electricity by NAICS × CBP employment | EIA-861 state industrial sales by year (decision 10) |
| establishment counts and size | Census County Business Patterns (CBP) by county, NAICS, employment size class | USDA Census of Agriculture irrigation for NAICS 111 | — |
| utility, BA | EIA-861 service territory, sales to ultimate customers, balancing authority files | — | — |
| hourly shape | NAICS shift schedule from Census Quarterly Survey of Plant Capacity Utilization (hours per week) | flat (as in `loads.Industry`) | — |
| agricultural hourly shape | irrigation-season shape from `loads.Agriculture` | flat | — |

## Method

1. **Universe.** Load GHGRP (excluding NAICS 2211 and supplier-only
   reporters), EIA-860 plants with industrial sector codes, and FRS
   facilities with NAICS in 11, 21, 2213, 31–33, 42 (warehousing with
   refrigeration), 493. Link through FRS Registry ID; merge duplicates; keep
   the most specific NAICS (6-digit, GHGRP first, then EIA-860, then FRS).
2. **Years.** `year_start` is the earliest of the first GHGRP reporting
   year and the earliest operating year of a hosted EIA-860 generator;
   `year_end` is the last GHGRP reporting year before the latest published
   year, or the retirement year of the last hosted generator. Facilities
   with neither are open-ended (`year_start`, `year_end` NA).
3. **Anchor energy.** For each `year`, scale NREL county × NAICS electricity
   so each state's total matches EIA-861 industrial sales plus EIA-923
   industrial onsite generation consumed onsite.
4. **Allocate to named facilities.** Within each county and 3-digit NAICS,
   split anchor energy among named facilities in proportion to a size
   weight: GHGRP combustion emissions converted to electricity with the
   MECS electricity-to-fuel ratio for that NAICS; else CBP mean employees
   for the facility's size class times MECS MWh per employee.
5. **Synthetic remainder.** Energy left after named facilities is assigned
   to synthetic facilities, one per CBP establishment in the size classes
   whose modeled peak exceeds 1 MW.
6. **Shape.** Multiply each facility's average MW by its NAICS `LoadShape`
   for the year to get 8760/8784 hourly MW; compute `average_MW`,
   `peak_MW`, `peak_doy`, `peak_hour`, `minimum_MW`, `minimum_doy`,
   `minimum_hour` per decision 7.
7. **Nameplate.** `nameplate_MW = peak_MW / utilization`, with
   `utilization` an assumption (0.8 default; see Open questions).
8. **Filter.** Keep rows with `peak_MW > 1` (decision 6).
9. **Utility and BA.** Apply decisions 11 and 12.
10. **Report.** Log county/NAICS cells where named facilities exceed the
    anchor (named weights rescaled down) and state totals that differ from
    EIA-861 by more than the reporting tolerance (no pass/fail threshold
    yet).

## Outputs

### `catalog`

Key: `(facility_id, year)`.

| column | dtype | notes |
|---|---|---|
| `facility_id` | str | FRS Registry ID, or `SYN-…` (decision 13) |
| `year` | int | calendar year |
| `naics` | str | 6-digit NAICS 2017 |
| `name` | str | facility name; NA for synthetic |
| `county` | str | county name |
| `state` | str | USPS code |
| `fips` | str | 5-digit county FIPS |
| `year_start` | Int64 | first year of evidence of operation; may be before 2018 |
| `year_end` | Int64 | last year of operation; NA if operating |
| `nameplate_MW` | float | modeled (step 7) |
| `average_MW` | float | annual mean |
| `peak_MW` | float | annual maximum hourly MW |
| `peak_doy` | int | 1–366 |
| `peak_hour` | int | 0–23, local standard time, hour-beginning |
| `minimum_MW` | float | annual minimum hourly MW |
| `minimum_doy` | int | 1–366 |
| `minimum_hour` | int | 0–23, local standard time, hour-beginning |
| `utility` | str | EIA utility name |
| `utility_id` | int | EIA utility ID |
| `ba` | str | EIA BA code |
| `agricultural` | bool | decision 8 |
| `basis` | str | `registry`, `synthetic`, `override` |
| `sources` | str | `+`-joined: `ghgrp`, `eia860`, `frs`, `nrel`, `cbp` |

Example rows (values are illustrative only):

```
facility_id   year naics  name               county  state ... peak_MW peak_doy peak_hour ... ba   agricultural basis
110000123456  2018 331313 Example Aluminum   Example KY    ...   410.2      201        15 ... TVA  False        registry
SYN-06019-111 2018 111339 NA                 Fresno  CA    ...     2.4      190        14 ... CISO True         synthetic
```

## Files and formats

Cache: one CSV.GZ per year, `catalog_<year>.csv.gz`, in the `eudoxys/cache`
namespace `industry`. Size estimate (to confirm on real data): 20,000–60,000
rows per year, under 5 MB compressed.

## Dependencies and gaps in sibling packages

| need | status |
|---|---|
| cache | `cache` ✔ |
| county FIPS and names | `fips` ✔ |
| EIA-861 monthly state sales | `eia.Form861mSales` ✔ |
| EIA-861 annual service territory, utility sales, BA files | none; new `territory.py` (or new `eia.Form861` in `eudoxys/eia`, preferred; Open questions) |
| EIA-860 annual plant file with sector codes | none; `eia.Form860m` lacks sector; new `eia860.py` |
| NREL county industrial inventory | `loads.Industry` aggregates NAICS away; new `inventory.py` reads the same source by NAICS |
| agricultural irrigation shape | `loads.Agriculture` (flat today) |

## Known issues to handle

- GHGRP covers facilities emitting ≥25,000 t CO2e; electricity-intensive,
  low-emission facilities (e.g., some fabs, electric arc furnaces with low
  combustion, water pumping) appear only through FRS or as synthetic rows.
- FRS lists many inactive or tiny sites and has no size data; restricting
  to major-source program links is an assumption to review.
- NREL county inventory base year is earlier than 2018; scaling to EIA
  state sales by year keeps totals current but not county mix.
- CBP suppresses employment in small cells; size-class counts are kept.
- CBP excludes most crop and animal production (NAICS 111, 112);
  agricultural synthetic facilities need USDA Census of Agriculture counts.
- A county can have several utilities; decision 11 picks one, which is
  wrong for some facilities. Lat/lon against utility service-area polygons
  (HIFLD) would be better but adds a source.
- Peak and minimum timing comes from the NAICS shape, not the facility;
  facilities sharing a NAICS shape share peak and minimum hours.
- MECS covers manufacturing (31–33) only; mining and agriculture
  electricity intensity comes from the NREL inventory alone.

## Open questions

1. **Threshold metric.** Is ">1 MW" peak, average, or nameplate? Draft uses
   peak (decision 6).
2. **Nameplate.** Keep `nameplate_MW = peak_MW / 0.8` as a labeled
   assumption, or leave NA unless a source reports service capacity?
3. **FRS filter.** Which FRS program links mark a facility as large enough
   to keep (e.g., air major / Title V, NPDES major, TRI)?
4. **Data centers.** Exclude NAICS 518 here (draft) or include them?
5. **EIA-861 and EIA-860 annual files.** Add to `eudoxys/eia` (preferred)
   or read them inside this package?
6. **Utility assignment.** County-level (decision 11) or HIFLD service-area
   polygons with facility lat/lon?
7. **Hourly shapes.** CBP/QPC shift-based synthetic shapes (draft), EPRI
   load shape library (licensing to check), or flat?
