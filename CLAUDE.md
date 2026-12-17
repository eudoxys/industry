# CLAUDE.md

Guidance for Claude when working in the `eudoxys/industry` repository.
General Eudoxys package conventions are in the `eudoxys-package` skill; this
file records only what is specific to this package.

## What this is

A catalog of US industrial and agricultural electric loads whose nameplate
exceeds 1 MW, one row per facility per year from 2018 on (plus, by default,
one aggregate row per county and NAICS code for the loads at or below 1 MW,
decision 6c), built from public
data (EPA FRS and GHGRP, EIA-860/861, NREL county industrial inventory,
Census CBP and QPC, HIFLD service territories). Python 3.12, alpha. Every
load value is modeled, never measured.

- Docs site: https://www.eudoxys.com/industry (pdoc from docstrings)
- Maintainer: David P. Chassin
- CLI entry point: `industry` -> `industry.cli:main`

## Where things are

- `MANIFEST.md`: map of every file, a task index, and what not to read.
  Read it first instead of listing folders.
- `DESIGN.md`: agreed design, numbered decisions, and planned modules. Follow
  its decisions; ask before departing from one.

Sibling Eudoxys dependencies:

- `eia`: `Form860`, `Form861Territory`, `Form861Sales` (annual EIA files;
  pinned to the head commit of eudoxys/eia#54 until it is merged)
- `fips`: county FIPS, names, time-zone offsets
- `cache`: the cache entry class

**`industry` must never depend on `eudoxys/loads`** (decision 19): `loads`
reads this catalog.

## Core conventions

- Source readers subclass `pd.DataFrame` (`GHGRP`, `FRS`, `Inventory`,
  `Establishments`, `QPC`, `Facilities`, `Catalog`) and do their work in
  `__init__`; parsers are `build()`/`parse()` class methods that take raw
  bytes, so tests feed them synthetic files.
- Sources are downloaded from their publishers only (not the Eudoxys
  archive) and cached with `industry._cache.cache_entry()`.
- Units in column names (`_MW`, `_MWh`, `_tCO2e`); county as 5-digit FIPS
  text; NAICS as digit text (`industry._naics.clean`).
- Times reported in local standard time, hour-beginning (decision 7); shape
  indexes are UTC.
- `Catalog` and `Territory` accept their inputs as arguments so tests can
  pass synthetic data.

## Style

Compact house style as in `eudoxys/eia`: no spaces after commas in calls,
f-strings in log messages (pylint `logging-fstring-interpolation` disabled).

## Build, test, docs

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install --upgrade pip && pip install -e . pytest
pytest                 # offline, seconds
pytest -m network      # real sources, Delaware 2022; ~600 MB first run
make docs
```

CI runs pylint (informational), the offline tests, then the network tests,
with coverage of both (informational); the docs workflow publishes the
report and the README badge data at `/coverage/` after Validation passes on
`main`.

## Known rough edges (don't "fix" silently; mention or ask)

- Territory polygons come from the NBAM ArcGIS copy of the final HIFLD Open
  release (decision 11c, proposed); HIFLD's own service is gone. The OpenEI
  ZIP code look-up (decision 29, proposed) covers facilities without a point.
  The bare `openei.org` host is not reachable from development sessions
  (`*.openei.org`, `data.openei.org` and `gdr.openei.org` are).
- Manufacturing shapes come from Census QPC until the GDR 1832 reader exists
  (decision 18a); water is flat until the OpenEI 6461 reader exists (18c).
- Water and sewage has no energy anchor, so it is not in the catalog
  (DESIGN.md open question 2). Crop and animal production (111, 112) is in
  the catalog as named facilities only, sharing county energy equally
  (decision 30); `Catalog.energy` reports what no row took.
- Decisions 24–28 are proposed, not yet agreed.

## Working rules

- Never commit caches or downloads; `industry/.gitignore` covers them.
- When a public signature or column changes, update the module docstring,
  `industry/__init__.py`, `README.md`, and `DESIGN.md` in the same PR.
- Update `MANIFEST.md` when adding, moving, or deleting files.
- The conventional small case is Delaware, 2022 (`test_network.py`); avoid
  national builds unprompted (the FRS national file alone is 2.7 GB
  unzipped).
