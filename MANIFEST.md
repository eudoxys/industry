# MANIFEST

Map of the `eudoxys/industry` repository. Every tracked file is covered by
one row or glob below; check with `python .github/check_manifest.py`.
Update this file in the same PR that adds, moves, or deletes a file.

## Start here

1. `CLAUDE.md` — conventions and working rules
2. `DESIGN.md` — agreed design, decisions, planned modules
3. `industry/__init__.py` — package docs and public API
4. `industry/catalog.py` — the catalog build

## Task index

- Add a data source: copy `industry/ghgrp.py` (a `build()` parser plus cached download); export in `industry/__init__.py`; offline test in `industry/_test/test_sources.py`; layout test in `industry/_test/test_network.py`; add rows here
- Change an output column: `industry/catalog.py` (`COLUMNS`, docstring), `industry/__init__.py` Data section, `README.md`, `DESIGN.md` Outputs
- Change the NAICS scope: `industry/_naics.py`, `DESIGN.md` decision 28
- Change a load shape: `industry/loadshape.py`, `industry/_test/test_loadshape.py`
- Change utility or BA assignment: `industry/territory.py`, `industry/_test/test_territory.py`
- Review catalog output: `industry/_review/catalog.py` (`marimo run`), `industry/_review/README.md`
- Add a site to the site data: one row per year in `industry/data/sites.csv` with a source; check it against its utility's EIA-861 sales in `industry/_test/test_sites.py` where possible (see `industry/sites.py`)
- Add a CLI option: `industry/cli.py`, `industry/__init__.py` Syntax section
- Release: `pyproject.toml` version (and unpin `eia` in `requirements.txt`); see the eudoxys-package skill checklist

## Package

| Path | Purpose | Notes |
|---|---|---|
| `industry/__init__.py` | package docs, re-exports | pdoc landing page |
| `industry/catalog.py` | `Catalog`: allocation, shapes, nameplate filter, utility/BA | tested by `_test/test_catalog.py` |
| `industry/facilities.py` | `Facilities`: FRS + GHGRP + EIA-860 merge | tested by `_test/test_catalog.py` |
| `industry/ghgrp.py` | `GHGRP`: EPA GHGRP facilities and reporting years | tested by `_test/test_sources.py` |
| `industry/frs.py` | `FRS`: EPA FRS in-scope facilities | tested by `_test/test_sources.py`; national file 360 MB |
| `industry/inventory.py` | `Inventory`: NREL county electricity scaled to EIA-861 | tested by `_test/test_sources.py` |
| `industry/establishments.py` | `Establishments`: Census CBP size classes | tested by `_test/test_sources.py` |
| `industry/loadshape.py` | `QPC`, `LoadShape`, `statistics()` | tested by `_test/test_loadshape.py` |
| `industry/territory.py` | `Territory`: HIFLD polygons, EIA-861 tie rule and BA | tested by `_test/test_territory.py` |
| `industry/cli.py` | CLI `main()` | entry point `industry`; tested by `_test/test_cli.py` |
| `industry/_naics.py` | NAICS scope and sectors | tested by `_test/test_sources.py` |
| `industry/_cache.py` | cache folder, downloads | |
| `industry/sites.py` | `Sites`: curated site energy by county and year, `check()` | decision 31; tested by `_test/test_sites.py` |
| `industry/_progress.py` | progress reports: `INFO` logs and callbacks (message, optional fraction) | `Catalog(progress=...)`; tested by `_test/test_catalog.py` |
| `industry/.gitignore` | generated-output ignores | |

## Tests, validation, and review

| Path | Purpose | Notes |
|---|---|---|
| `industry/_test/README.md` | how to run tests | |
| `industry/_test/conftest.py` | temporary cache for offline tests | |
| `industry/_test/test_*.py` | tests | offline unless marked `network`; `test_network.py` is Delaware 2022 |
| `industry/_validate/README.md` | planned validation | none run yet |
| `industry/_review/README.md` | how to run the review notebooks | |
| `industry/_review/catalog.py` | marimo notebook: catalog by state, county, and year | `marimo run`; not run by CI |

## Data

All sources are downloaded and cached (see `README.md`), except one curated
file:

| Path | Purpose | Notes |
|---|---|---|
| `industry/data/sites.csv` | site energy by state, county and year, with NAICS code, share, source and notes | curated by hand (decision 31); packaged; read by `industry.Sites` and `eudoxys/loads` |

## Repository

| Path | Purpose | Notes |
|---|---|---|
| `README.md` | user overview | |
| `CLAUDE.md` | assistant guidance | |
| `DESIGN.md` | package design | draft 7 |
| `MANIFEST.md` | this file | |
| `CONTRIBUTING.md` | contributor guide | approved-issue rule |
| `TODO.md` | roadmap | |
| `RELEASE.md` | release checklist | |
| `pyproject.toml` | packaging, pytest and pylint settings | version here |
| `requirements.txt` | dependencies | `eia` pinned to the eudoxys/eia#54 head commit until it merges |
| `Makefile` | `make docs`, `make test` | |
| `LICENSE` | MIT | |
| `COPYRIGHT.md` | copyright notice | |
| `.gitignore` | | |
| `.gitattributes` | | |
| `.github/workflows/*.yaml` | CI: tests, docs, approved-issue check, issue assignment | |
| `.github/check_manifest.py` | checks this file | |

## Don't read

`docs/` (generated), `.venv/`, caches, `**/__marimo__/` session files.
