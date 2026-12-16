# Design

- [x] Draft 1 open questions answered (see `DESIGN.md` draft 2, decisions 6, 6b, 11, 12, 15–18)

- [x] Draft 2 review recorded (see `DESIGN.md` draft 3, decisions 6b, 11b, 18–20)

- [x] FRS size filter decided (see `DESIGN.md` draft 4, decision 21)

- [x] Agriculture, mining and water shapes decided (see `DESIGN.md` draft 5, decisions 18, 22)

- [ ] Agree `DESIGN.md` draft 5 (no open questions)

# Data accessors

- [ ] `GHGRP`, `FRS`, `EIA860Industrial` facility sources
- [ ] `Facilities` deduplicated universe
- [ ] `Inventory` NREL county x NAICS electricity scaled by EIA-861
- [ ] `Establishments` Census CBP counts
- [ ] `eia.Form860`, `eia.Form861*` annual readers (eudoxys/eia PR #54)
- [ ] `Territory` utility from HIFLD retail service territory polygons, BA from EIA-861
- [ ] `LoadShape` NAICS hourly shapes from NLR GDR 1832, Census QPC, and OpenEI 6461 (water) (EPRI excluded, decision 17; no `loads` dependency, decision 19)

# Catalog

- [ ] `Catalog(year)` for 2018 on, all US
- [ ] Package scaffolding: replace template placeholders, CLI, tests, docs
