# Design

- [x] Draft 1 open questions answered (see `DESIGN.md` draft 2, decisions 6, 6b, 11, 12, 15–18)

- [x] Draft 2 review recorded (see `DESIGN.md` draft 3, decisions 6b, 11b, 18–20)

- [x] FRS size filter decided (see `DESIGN.md` draft 4, decision 21)

- [ ] Agree `DESIGN.md` draft 4 and resolve its open question (agriculture/mining/water shapes)

# Data accessors

- [ ] `GHGRP`, `FRS`, `EIA860Industrial` facility sources
- [ ] `Facilities` deduplicated universe
- [ ] `Inventory` NREL county x NAICS electricity scaled by EIA-861
- [ ] `Establishments` Census CBP counts
- [ ] `eia.Form860`, `eia.Form861*` annual readers (eudoxys/eia PR #54)
- [ ] `Territory` utility from HIFLD retail service territory polygons, BA from EIA-861
- [ ] `LoadShape` NAICS hourly shapes from NLR GDR 1832 and Census QPC (EPRI excluded, decision 17; no `loads` dependency, decision 19)

# Catalog

- [ ] `Catalog(year)` for 2018 on, all US
- [ ] Package scaffolding: replace template placeholders, CLI, tests, docs
