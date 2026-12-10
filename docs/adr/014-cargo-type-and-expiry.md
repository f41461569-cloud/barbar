# ADR 014 — Cargo type and cargo expiry

**Status:** Accepted — 2026-12-09 (SPEC/PLAN for the cargo list v2 approved by the user)
**Related:** `docs/SPEC-cargo-list-v2.md` (C1, C2, D3, D4), `docs/PLAN-cargo-list-v2.md` (Phase 1)

## Context

The approved cargo list v2 shows a cargo type («لوازم خانگی») and a countdown («تا پایان آگهی:
۲ ساعت دیگر»). The `cargos` table has neither a type column nor any timestamp:

```
cargos(id, shipper_id, title, weight_kg, origin, destination, price, status)
```

The JSON API (`GET /api/cargos`, `CargoResponse`) and every existing page read this table, so the
change must be additive and must not change API output.

## Decision

1. **Add three nullable columns to `cargos`:**
   - `cargo_type VARCHAR(20) NULL` — one of `CARGO_TYPES` (`general`, `perishable`, `fragile`,
     `bulk`, `hazardous`, `heavy`). `NULL` means "not stated"; the UI shows «بار عمومی».
   - `created_at DATETIME NULL`
   - `expires_at DATETIME NULL`
2. **Add `ix_cargos_status_expires (status, expires_at)`** for the "available and not expired" query.
3. **New cargos** get `created_at = now` and `expires_at = now + 48h` (TTL constant
   `CARGO_TTL_HOURS = 48` in `app/services/cargo_expiry.py`).
4. **Legacy rows are not backfilled.** Their timestamps stay `NULL`; the UI shows
   «بدون مهلت اعلام‌شده». The migration does not invent dates.
5. **`CargoCreate` gains an optional `cargo_type`** (validated against `CARGO_TYPES`, empty string
   becomes `None`). The shipper form field and the API pass-through follow in Phase 3.
6. **`GET /cargos` / `list_cargos` with `status="available"` excludes expired cargos.** Other
   statuses (`booked`, `all`) are not filtered. The JSON API is out of scope for this filter in
   Phase 1; when added, it needs its own decision because it changes API results.
7. **`CargoResponse` and `/api/cargos` are unchanged.** New columns are internal.

## Consequences

- **Positive:** the card can show a real type and a real countdown; the "available" list stops
  showing expired offers; no table rewrite, no API break.
- **Negative:** legacy cargos have no countdown. `list_cargos` now depends on the current clock,
  which makes "available" time-dependent; tests therefore set `expires_at` explicitly.
- **Risk:** the admin dashboard counts available cargos with its own query and still includes
  expired rows until Phase 2 aligns the counters. Recorded as a known gap.
- **Portability:** three `ADD COLUMN` statements and one index; SQLite and PostgreSQL both accept
  them. PostgreSQL was not reachable on this machine (`0xC0000142`), so the PG round-trip is
  still pending.

## Implementation

Migration `<rev>_cargo_list_v2.py` revises `b7e2c8a41d90`. `downgrade` drops the index and the
three columns.
