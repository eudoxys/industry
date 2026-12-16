Validation
----------

No validation has been run yet (see `TODO.md`). Planned:

## Industrial load shapes and totals

Question: do catalog loads, summed by balancing authority, reproduce the
level and timing of hourly load in BAs dominated by industrial demand?

### Inputs

| Input | File | Basis |
| ----- | ---- | ----- |
| Catalog | `industry.Catalog(year)` | modeled, local standard time, hour-beginning |
| BA hourly load | `eia.Form930` | EIA-930, UTC hour-beginning |

### Procedure

1. Build the catalog for a year and sum hourly modeled load by `ba`.
2. Compare with EIA-930 load in BAs with a large industrial share.

### Results

None yet. No pass/fail threshold has been set.

### Known gaps

- Catalog loads are a subset of BA load (no residential, commercial, or
  loads under 1 MW).
