Testing
-------

From the repository root:

	python3.12 -m venv .venv
	. .venv/bin/activate
	python3 -m pip install --upgrade pip
	pip install -e . pytest
	pytest                # offline tests only (default)
	pytest -m network     # network tests
	pytest --cov                                  # offline coverage
	pytest -m network --cov --cov-append --cov-report=html   # add network tests

Coverage is informational (no threshold). CI measures the offline and
network tests together and publishes the report at
https://www.eudoxys.com/industry/coverage/ (the README badge).

No credentials are needed. Offline tests use synthetic files and an empty
temporary cache, and run in a few seconds. Network tests download the real
sources into the cache (first run about 600 MB, mostly the FRS national file
and the EIA-860 annual files; later runs read the cache).

Environment variables:

  - `INDUSTRY_CACHEDIR`: cache folder for network tests (default: the user
    cache folder, e.g., `~/.cache/eudoxys`)
  - `EIA_CACHE_DIR`: cache folder of `eudoxys/eia`

test_cli.py
-----------

Package import, version, and the CLI's `--help`, `--version`, unknown
command, and missing year. Offline, under a second.

test_sources.py
---------------

NAICS scope helpers and the GHGRP, FRS, CBP and NREL inventory parsers on
small synthetic files: reporting years, county FIPS forms, program links,
suppressed size classes, unit conversion, scaling to state sales, and the
layout error. Offline.

test_loadshape.py
-----------------

QPC group expansion and lookup, workbook parsing, shape normalization and
length (including leap years), the weekly schedule and quarterly
utilization, flat shapes, and local-time statistics. Offline.

test_territory.py
-----------------

Utility assignment on two synthetic counties and territories: single and
overlapping territories (decision 11b fields and tie rule), county fallback
by area share, no service, point-to-county lookup, GeoJSON parsing, and
county name matching. Offline.

test_catalog.py
---------------

Facility merge of FRS, GHGRP and EIA-860 records, and the catalog contract
on synthetic inputs: columns, unique keys, threshold, load invariants,
allocation order and energy, synthetic facilities, reported nameplates,
measured-load override, utility checks, and year validation. Offline.

test_network.py
---------------

The conventional small case, Delaware 2022, on the real sources: one test
per source layout (GHGRP, FRS, CBP, QPC, NREL inventory, HIFLD territories)
and the full catalog. Marked `network`:

	pytest -m network industry/_test/test_network.py
