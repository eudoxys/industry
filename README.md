[![Validation](https://github.com/eudoxys/industry/actions/workflows/validate.yaml/badge.svg)](https://github.com/eudoxys/industry/actions/workflows/validate.yaml)
[![Documentation](https://github.com/eudoxys/industry/actions/workflows/deploy-pages.yaml/badge.svg)](https://github.com/eudoxys/industry/actions/workflows/deploy-pages.yaml)
[![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fwww.eudoxys.com%2Findustry%2Fcoverage%2Fbadge.json)](https://www.eudoxys.com/industry/coverage/)

Catalog of US industrial and agricultural electric loads

`industry` builds a catalog of US industrial and agricultural electric loads
whose nameplate load exceeds 1 MW, for each year from 2018 on. Each row is a
named facility (EPA FRS, EPA GHGRP, EIA-860) or a synthetic facility (Census
County Business Patterns establishments), with its NAICS code, location,
years of operation, modeled nameplate, average, peak and minimum load (with
the day and hour of the peak and minimum), serving utility, and balancing
authority. Loads at or below 1 MW are included by default as one aggregate
row per county and NAICS code (`AGGREGATED <NAICS> LESS THAN 1MW`, at the
county centroid; `--no-aggregate` leaves them out). **Every load value is a model estimate, not a measurement.** The
design, data sources, and decisions are in [DESIGN.md](DESIGN.md).

# Documentation

See https://www.eudoxys.com/industry

# Installation

Install using Eudoxys Package Manager:

    pip install --upgrade eudoxys
    epm install industry

Install using `pip`:

    pip install git+https://github.com/eudoxys/industry

# Maintenance

## Update docs

    make docs

## Run tests

    pip install -e . pytest
    pytest                 # offline tests (seconds)
    pytest -m network      # downloads the sources (~600 MB on the first run)

See [`industry/_test/README.md`](industry/_test/README.md).

## Cache

Downloads and derived tables are cached under `{cache_dir}/industry/1/`, where
`cache_dir` is `INDUSTRY_CACHEDIR` if set, else the user cache folder (e.g.,
`~/.cache/eudoxys`). EIA data are cached by `eudoxys/eia` (`EIA_CACHE_DIR`).
Delete the folder or pass `refresh=True` (`--refresh`) to download again. A
first national build downloads the FRS national file (360 MB), the GHGRP
summary (30 MB), the EIA-860 annual files 2013 on, the CBP county file (100
MB), the NREL inventory, the HIFLD territories (NBAM copy), the OpenEI ZIP
code utility look-up, and the Census county boundaries.

# Examples

## Command line

    industry catalog -y 2022 -S DE -o catalog_DE_2022.csv

Add `-v|--verbose` to report the progress of each stage (downloads, row
counts, elapsed time) on standard error.

## Python

    from industry import Catalog
    catalog = Catalog(2022,states="DE")
    print(catalog[["name","naics","nameplate_MW","peak_MW","peak_doy","peak_hour","utility","ba"]])

Pass `progress` to receive the same progress messages as `industry -v`,
e.g., to update a marimo spinner:

    import marimo as mo
    with mo.status.spinner(title="Building catalog") as spinner:
        catalog = Catalog(2022,states="DE",progress=lambda x: spinner.update(subtitle=x))

A function with a second argument also receives the approximate fraction of
the build completed (0 to 1, or `None` for messages that do not change it),
e.g., for a progress bar:

    with mo.status.progress_bar(total=100,title="Building catalog") as bar:
        done = [0]
        def progress(message,fraction=None):
            step = 0 if fraction is None else round(100*fraction)-done[0]
            done[0] += step
            bar.update(increment=step,subtitle=message)
        catalog = Catalog(2022,states="DE",progress=progress)

## Site data

`industry/data/sites.csv` is a curated table of the reported electricity of
large single sites by state, county and year (decision 31), read with

    from industry import Sites
    print(Sites(2018,states="AZ")[["county","site","energy_GWh"]])

Each row gives the NAICS code of the site, the share of that code's county
inventory energy the site stands for, a source and notes. It holds the
sites in the WECC states whose operators publish their electricity:

| State | Sites | Years |
|---|---|---|
| AZ | Morenci, Safford/Lone Star, Bagdad, Sierrita, Miami (Freeport); Pinto Valley (Capstone) | 2018–2025; 2020–2025 |
| CO | Climax, Henderson (Freeport) | 2018–2025 |
| ID | Lucky Friday (Hecla) | 2023–2025 |
| MT | REC Silicon Butte | 2021–2022 |
| NM | Chino/Cobre, Tyrone (Freeport) | 2018–2025 |
| NV | Round Mountain, Bald Mountain (Kinross) | 2023 |

California, Oregon, Utah, Washington and Wyoming have no rows: no site
there publishes its delivered electricity (see `DESIGN.md` decision 31).
In each year, Morenci plus Safford
matches the EIA-861 industrial sales of Morenci Water and Electric, whose
only two industrial customers they are (2021: 1.0%; the other years within
0.2%). `eudoxys/loads` uses the table in
`Total` to put these sites in their own counties; the catalog does not use it
yet.
