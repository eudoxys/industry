# Design

- [x] Draft 1 open questions answered (see `DESIGN.md` draft 2, decisions 6, 6b, 11, 12, 15–18)

- [x] Draft 2 review recorded (see `DESIGN.md` draft 3, decisions 6b, 11b, 18–20)

- [x] FRS size filter decided (see `DESIGN.md` draft 4, decision 21)

- [x] Agriculture, mining and water shapes decided (see `DESIGN.md` draft 5, decisions 18, 22)

- [x] NEMS reviewed, not used (see `DESIGN.md` draft 6, decision 23)

- [ ] Agree proposed decisions 24–28 (`DESIGN.md` draft 7)

- [x] Crop and animal production in the catalog as named facilities (see `DESIGN.md` decision 30, `Catalog.energy`)

- [ ] Energy anchor for water and sewage (`DESIGN.md` open question 2)

# Data accessors

- [x] `GHGRP`, `FRS` facility sources (see `industry.ghgrp`, `industry.frs`)
- [x] `eia.Form860`, `eia.Form861*` annual readers (eudoxys/eia PR #54; merge, then unpin `requirements.txt`)
- [x] `Facilities` deduplicated universe (see `industry.facilities`)
- [x] `Inventory` NREL county x NAICS electricity scaled by EIA-861 (see `industry.inventory`; layout checked by CI only)
- [x] `Establishments` Census CBP counts (see `industry.establishments`)
- [x] `Territory` utility from HIFLD polygons, BA from EIA-861 (see `industry.territory`; layer checked by CI only)
- [x] `LoadShape` QPC manufacturing schedules, flat elsewhere (see `industry.loadshape`)
- [ ] NLR GDR 1832 manufacturing schedules (decision 18a; host blocked in the development session)
- [x] `Sites` curated site energy by county and year (`industry/data/sites.csv`, decision 31, #18)
- [x] Arizona sites with published site electricity: Freeport 2018–2025, Capstone Pinto Valley 2020–2025
- [x] WECC sites with published site electricity: CO, ID, MT, NM, NV
- [ ] More sites in `industry/data/sites.csv`: ASARCO (Ray, Hayden, Mission, Silver Bell) and Sibanye-Stillwater (MT) if site electricity is published, Pinto Valley 2018–2019, Kinross 2024–2025 (web data tables), Freeport El Paso (TX; needs a `loads` change for partial states)
- [ ] Use the site energy in the `Inventory` scaling and `Catalog` (rule 1 of #16) and limit shapes by capacity (rule 2)
- [ ] OpenEI 6461 monthly water shape (decision 18c; host blocked in the development session)

# Catalog

- [x] `Catalog(year)` for 2018 on (see `industry.catalog`)
- [x] Package scaffolding, CLI, tests, docs
- [x] Aggregate loads at or below 1 MW by county and NAICS code (decision 6c; see `industry.catalog.aggregate_loads`)
- [ ] Validation against EIA-930 BA load in industrial-dominated BAs (`industry/_validate/`)
- [ ] First national build and release
