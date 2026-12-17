Review
------

Notebooks for looking at catalog output. They are not part of the package API,
are not run by CI, and do not change the cache format.

## `catalog.py`: catalog by state, county, and year

A [marimo](https://marimo.io) notebook that builds `industry.Catalog` for one
state and year and shows it by county:

- **Controls:** year (2018 on), state, and whether to assign the utility and
  balancing authority (off is faster). Press **Build catalog** to build.
  The county list is then filled from the counties present in the catalog;
  changing the county does not rebuild. **Include agriculture (NAICS 11)**
  adds agricultural facilities (`agricultural` true) to every view; they are
  left out by default. Crop and animal production (111, 112) has no energy
  anchor yet, so it is not in the catalog (DESIGN.md open question 2).
- **Summary:** number of facilities (named and synthetic), total nameplate,
  total average load, sum of facility peaks (non-coincident), and annual
  energy.
- **Charts:**
  - average load by NAICS subsector;
  - facility locations (named facilities with coordinates only; synthetic
    facilities have none) over the state's county and state borders (Census
    cartographic boundaries, the file `industry.Territory` caches), with the
    chosen county shaded;
  - **hourly load** for the whole year: the sum of each facility's
    `average_MW` times its NAICS load shape (`industry.loadshape.LoadShape`,
    as the catalog builds it), in each facility's local standard time,
    hour-beginning. Drag on the overview to zoom, hover for the values, and
    switch **By sector** to split it into manufacturing, mining, agriculture,
    warehousing, and water. Its mean equals the total `average_MW`. The
    hourly table can be downloaded as CSV;
  - the hour of facility peak load (local standard time, hour-beginning).
- **Facilities:** a searchable table of the main columns, with CSV download of
  all columns for the chosen county (or the whole state).
- **Compare years:** builds the same state for several years and plots the
  facility count, average load, and annual energy for the chosen county.

A progress bar shows each build, advanced by the fraction of the build that
`industry.Catalog` reports to its `progress` callback, with the current stage
or download as its subtitle; **Compare years** shows one bar across all the
years chosen. Each catalog is built once per year, state, and utility setting
in a session.
**Every load value is a model estimate, not a measurement.**

### Running

```bash
pip install -e . marimo altair
marimo run industry/_review/catalog.py
```

To open with a catalog already built (e.g., the conventional small case):

```bash
marimo run industry/_review/catalog.py -- --year 2022 --state DE
```

Add `--utilities false` to skip utility and BA assignment. Use `marimo edit`
instead of `marimo run` to change the notebook.

The first build of a state downloads the source data (the FRS national file
is 360 MB; see the README Cache section); later builds read the cache. A
first build of one year takes minutes, so building many years at once in
**Compare years** is slow.
