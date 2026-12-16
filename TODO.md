# Design

- [x] Draft 1 open questions answered (see `DESIGN.md` draft 2, decisions 6, 6b, 11, 12, 15–18)

- [ ] Agree `DESIGN.md` draft 2 and resolve its open questions (FRS filter, nameplate sources, territory ties)

# Data accessors

- [ ] `GHGRP`, `FRS`, `EIA860Industrial` facility sources
- [ ] `Facilities` deduplicated universe
- [ ] `Inventory` NREL county x NAICS electricity scaled by EIA-861
- [ ] `Establishments` Census CBP counts
- [ ] `eia.Form860`, `eia.Form861*` annual readers (eudoxys/eia PR #54)
- [ ] `Territory` utility from HIFLD retail service territory polygons, BA from EIA-861
- [ ] `LoadShape` NAICS hourly shapes from NLR GDR 1832 and Census QPC (EPRI excluded, decision 17)

# Catalog

- [ ] `Catalog(year)` for 2018 on, all US
- [ ] Package scaffolding: replace template placeholders, CLI, tests, docs
