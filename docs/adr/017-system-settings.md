# ADR 017 — Editable system settings in `system_settings`

**Date:** 2026-12-14
**Status:** Accepted
**Phase:** professor checklist phase 9 (`/admin/settings`, `/admin/activity`)

## Context

The admin panel needs a place to change a few operating limits, and the database
design already names a `system_settings` table with `key` as the primary key. The
project also has an append-only `system_logs` table that every phase writes to,
but no page to read it back with filters.

## Decision

1. Add `system_settings(key PK, value, value_type, description, updated_by_id,
   updated_at)` with `value_type IN ('string','integer','boolean','json')`.
   The migration seeds four keys: `min_withdraw_toman` (100000),
   `max_doc_bytes` (5242880), `max_cargo_weight_kg` (40000),
   `admin_registration_enabled` (1).
2. The application owns the list of allowed keys (`SETTING_DEFINITIONS` in
   `app/services/settings_service.py`). Submitted keys outside that list are
   ignored: no row is created and no error is raised.
3. `key` stays a text primary key. `system_logs.entity_id` is therefore `NULL`
   for setting changes; the Persian log message names the changed keys.
4. Values are validated and normalized in the service (`integer` inside a
   per-key range, `boolean` from `1/0/true/false/on/off`), so the database only
   stores canonical text. Invalid input raises `InvalidSettingValue` (422).
5. `GET` inserts missing defaults before rendering, so the page never shows an
   empty table and a fresh database needs no manual seeding.
6. Environment secrets (`SECRET_KEY`, `ADMIN_CODE`) never enter the table and
   are never rendered; the page shows only their purpose.
7. `/admin/activity` reads `system_logs` only. It has no write, edit or delete
   path, which keeps the audit trail append-only.

## Consequences

- A new table and one migration (`f18b3d6c2a71`); no existing table changes.
- The stored values are not yet applied to the existing validation constants in
  `CargoCreate`, `document_storage.MAX_FILE_SIZE` and
  `driver_pages_service.WITHDRAW_MIN`. That wiring is a separate change with its
  own regression risk; the deviation is recorded in
  `docs/SPEC-admin-settings-activity.md` §7.
- Every real change writes one `settings.updated` log row, so the activity page
  immediately shows who changed what.
