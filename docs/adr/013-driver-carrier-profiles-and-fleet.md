# ADR 013 — Driver/carrier profiles and fleet vehicles

**Status:** Accepted — 2026-12-09 (implemented in migration `b7e2c8a41d90`)
**Related:** `docs/role-permission-matrix.md` (tables 7, 9, 12), `docs/SPEC-professor-checklist.md`
(D4), `docs/PLAN-professor-checklist.md` (Phase 3)

## Context

The professor specification needs three tables that do not exist yet: `driver_profiles`,
`carrier_profiles` and `fleet_vehicles`. The current `users` table already stores the driver
columns (`national_id`, `license_number`, `truck_type`, `plate_number`) and the carrier's
display name, so the new tables must not break the existing registration flow or the 244
passing tests.

## Decision

1. **Add three tables, additively.** No column of `users` changes or is removed.
   - `driver_profiles (user_id PK/FK, national_id, license_number, truck_type, plate_number, updated_at)`
   - `carrier_profiles (user_id PK/FK, national_id, company_name, company_reg_number UNIQUE,
     declared_fleet_size, updated_at)`
   - `fleet_vehicles (id, carrier_id FK, driver_name, driver_phone, plate_number, truck_type,
     capacity_kg, status, current_location, created_at)` with
     `UNIQUE (carrier_id, plate_number)`, `CHECK capacity_kg BETWEEN 1 AND 60000` and
     `CHECK status IN ('available','on_trip','maintenance')`.
2. **`company_reg_number` is nullable.** Legacy carrier accounts were created before the field
   existed, so the backfill cannot invent a value. The admin page shows «ثبت نشده» and lets an
   admin fill it in. A duplicate value is rejected with `409`.
3. **Backfill in the same migration:** one `driver_profiles` row per driver that has any of the
   legacy columns, and one `carrier_profiles` row per carrier (`company_name` = `users.name`).
   Both inserts are idempotent (`NOT EXISTS`).
4. **Fleet rules live in one service** (`app/services/fleet_service.py`) so the admin page now
   and the carrier panel in Phase 6 share validation, per-carrier plate uniqueness, ownership
   checks (`403` for another carrier's vehicle) and the audit trail
   (`fleet.vehicle_created|updated|deleted`).
5. **Permissions:** `driver:manage` guards `/admin/drivers`; `company:manage` guards
   `/admin/companies` and every fleet write. `fleet:manage` stays for the carrier panel.

## Consequences

- **Positive:** the specification's tables exist; driver and company pages read real data;
  fleet CRUD is ready for the carrier panel without duplication; every write is audited.
- **Negative:** driver data is duplicated between `users` and `driver_profiles` until a later
  cleanup. The admin pages read `users` (source of truth today) and the profile table is filled
  by the backfill only. This is recorded as a known duplication, not a silent one.
- **Risk:** the unique plate constraint is per carrier, so the same plate can exist in two
  companies. That matches the specification's `UNIQUE (carrier_id, plate_number)`.
- **No API break:** no existing endpoint or JSON shape changes.
