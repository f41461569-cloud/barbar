# ADR 010: Admin Dashboard — Complaints Read Model and Booking Indexes

## Status

Accepted — 2026-12-03. Approved together with `docs/SPEC-admin-dashboard.md` (D1–D16) and
`docs/PLAN-admin-dashboard.md`. **Implemented — 2026-12-03**: `Complaint` in `app/models.py`, the two
booking indexes on `Booking.__table_args__`, and migration
`alembic/versions/8f1d2c4b6e70_admin_dashboard_complaints_and_indexes.py` (`down_revision =
"4c9b7d21e5a3"`), which round-trips clean on PostgreSQL and SQLite and matches the model under
`alembic check`.

## Date

2026-12-03

## Context

The admin dashboard (`docs/SPEC-admin-dashboard.md`) reads, on every `GET /dashboard` for an
authenticated admin:

- global role counts, total cargos and the delivered-freight sum;
- verified drivers and pending driver documents;
- one week of booking rows for the Saturday–Friday chart;
- the five newest complaints;
- the five newest cargos with their derived status bucket.

The current schema (ADR 001, amended by ADR 005–009) has three concrete gaps:

1. **No complaints entity.** There is no table, submission route or severity concept, so the
   «آخرین شکایات» card has no honest data source. Rendering fake rows or a permanently empty card would
   either misrepresent the product or postpone the read model the page is specified around.
2. **`bookings.created_at` has no index.** The weekly chart performs one range query
   `created_at >= week_start AND created_at < week_end`. The existing booking indexes are
   `ix_bookings_driver_status`, `uq_slot_driver` and the partial unique
   `uq_bookings_cargo_confirmed`; none starts with `created_at`.
3. **`completed` bookings have no lookup index.** The delivered-income sum and the delivered bucket
   both use an `EXISTS` predicate on `bookings.cargo_id` with `status = 'completed'`. The existing
   partial unique index `uq_bookings_cargo_confirmed` covers `status = 'confirmed'` only, and is also
   unique; it cannot serve the completed lookup and must not be changed.

The data the dashboard does **not** invent is equally important. There is no `cargos.created_at`, no
`users.is_active` or `last_login`, no payments/invoice/settlement/commission table, no notifications
table, no cargo approval column and no status-history table. Those absences are recorded in SPEC
C2–C7 and are out of scope here.

## Decision

### 1. Add a read-only `complaints` table

The table is a read model for the dashboard in this change. No submission, edit, assignment or
resolution route is added; a future complaints feature owns the write path.

| Column | Type | Rules |
|---|---|---|
| `id` | integer primary key | |
| `user_id` | FK `users.id`, nullable, `ON DELETE SET NULL` | complainant; optional |
| `cargo_id` | FK `cargos.id`, nullable, `ON DELETE SET NULL` | related cargo; optional |
| `subject` | `String(200)`, not null | short user-supplied subject, escaped in templates |
| `description` | `String(1000)`, nullable | escaped; not rendered in the compact dashboard card |
| `severity` | `String(20)`, not null, default `medium` | `CHECK severity IN ('low', 'medium', 'high')` |
| `status` | `String(20)`, not null, default `open` | `CHECK status IN ('open', 'in_progress', 'resolved')` |
| `created_at` | `DateTime`, not null, default `utcnow` | the dashboard's Jalali date |
| `resolved_at` | `DateTime`, nullable | reserved for the future triage feature |

Indexes:

| Index | Table | Columns | Why |
|---|---|---|---|
| `ix_complaints_created_at` | `complaints` | `(created_at)` | latest-five ordering |
| `ix_complaints_status` | `complaints` | `(status)` | future triage queue and status filters |

The model is `Complaint` in `app/models.py`; the table name is `complaints`. It is additive and does
not touch `users`, `cargos`, `bookings` or `driver_documents`.

### 2. Add two booking indexes

| Index | Table | Columns / predicate | Why |
|---|---|---|---|
| `ix_bookings_created_at` | `bookings` | `(created_at)` | bounded weekly range query for the chart |
| `ix_bookings_cargo_completed` | `bookings` | `(cargo_id)` where `status = 'completed'` | delivered `EXISTS` and delivered-income sum |

- `ix_bookings_cargo_completed` is **non-unique**: this change does not assert that a cargo can never
  have more than one historical `completed` row. The income query still uses a correlated `EXISTS`, so
  even a duplicate completed row cannot double-count a cargo.
- `uq_bookings_cargo_confirmed` is **kept unchanged**. It remains the ADR 005 backstop against double
  booking; the new completed index is separate and does not weaken it.
- Both indexes are portable: `postgresql_where` and `sqlite_where` are declared for the partial index.

### 3. What this ADR does not change

- **No `cargos.created_at`.** The chart uses booking dates; the recent-cargo list uses `id DESC` and
  shows no fabricated date.
- **No `users` column**, including `is_active`, `last_login` or activity tracking. «رانندگان فعال» is
  defined as document-verified drivers (SPEC D4).
- **No cargo approval/moderation column or status.** Pending approvals remain driver documents
  (SPEC D5).
- **No payments, invoices, commission, settlement, growth-snapshot or notification table.** Income is
  gross delivered freight value, not platform revenue, and no growth percentage is rendered
  (SPEC C2/C7/D4).
- **No write path for complaints** and no seeded production rows.
- **No API, route or status-code change.** `GET /dashboard` keeps its path and `200`; `/admin/documents`
  and `/cargos?status=all` are unchanged.
- **No type change** to `Cargo.price` (still `Float`) or any existing column.
- **No concurrency behaviour change.** `POST /api/bookings`, the booking lock and the confirmed-booking
  backstop are untouched.

### Migration shape

- `down_revision = "4c9b7d21e5a3"` (current head at the time of approval).
- `upgrade()` creates `complaints` plus `ix_complaints_created_at` and `ix_complaints_status`, then
  creates `ix_bookings_created_at` and the partial `ix_bookings_cargo_completed`.
- `downgrade()` drops the two booking indexes, the two complaints indexes and the `complaints` table,
  in reverse order.
- No existing table is altered.

Deploy order: migration first, then the app. The old app ignores the new table and indexes. A DB-first
rollback leaves them unused by the old app and is safe; an app-first rollback with the new schema
present is also safe because the old app does not read it.

## Rejected alternatives

| Alternative | Why rejected |
|---|---|
| Render only an empty complaints card; add no table | The approved SPEC D7 = A requires a real read model. A future submission feature would need this migration anyway, and the card would remain permanently unexercised. |
| Add `cargos.created_at` and chart cargo-creation counts | Requires a new column, a backfill for existing rows and a presentation contract (a date in the recent list). Booking dates are the only trustworthy event date today; a separate ADR is required if literal cargo dates are wanted. |
| Add a payments/invoices/commission/settlement table for income | Real platform revenue needs a commission rate, payment states and settlement rules. The approved card shows gross delivered freight value and is not relabelled as commission. |
| Add a growth-snapshot/event table now | The mockup's `+12 %`–`+7 %` values have no historical basis. A real period comparison is a separate feature and ADR; the SPEC renders a neutral «بدون مقایسه» slot. |
| Add a notifications table and unread badge | No notification producer or inbox exists. The bell is a placeholder with no count (SPEC D11). |
| Add cargo approval/moderation columns | Needs a state machine, write UI, permissions and tests; the real pending queue is driver documents. Out of scope (SPEC D5). |
| Add `users.is_active` / `last_login` / an activity table | A login/activity feature with its own privacy and retention rules; the verified-driver proxy is the approved definition. |
| Index `users(role)` | Four low-cardinality values; the planner may ignore it, and the role counts are small aggregates over a bounded table. |
| Use `uq_bookings_cargo_confirmed` for completed lookups | Its predicate is `status = 'confirmed'` and it is unique. It neither covers `completed` rows nor permits the non-unique completed history this read model must tolerate. |
| Use a materialised view for the dashboard aggregates | No refresh strategy, and the page's queries are already bounded by primary-key/range/index lookups. A dashboard read does not justify one. |
| SQL date functions to bucket the week | SQLite and PostgreSQL differ; the approved design fetches one bounded week and buckets in Python. |
| Make the completed index unique | The schema has no rule that a cargo has at most one historical `completed` booking; adding one would be a new constraint and could reject legitimate future data. |

## Consequences

- The complaints card has a real table to read; until a submission/triage feature exists, production
  shows the empty state and tests insert rows directly. No demo rows are seeded.
- Complaint rows are new data. `alembic downgrade -1` drops the table and therefore those rows; this is
  acceptable for a feature that has no production write path yet. Existing users, cargos, bookings and
  documents are not affected.
- The two booking indexes add a small write cost on booking insert/update and speed the weekly range
  scan and the delivered `EXISTS`. The confirmed-booking backstop is unchanged.
- The chart and income remain honest: booking dates are the only real date, and income is gross
  delivered freight value. Growth, commission, cargo dates and activity tracking remain follow-ups.
- Any change to the complaint columns, severity/status values, the chart basis, the income definition,
  the counted statuses or the index shape requires updating this ADR, `docs/SPEC-admin-dashboard.md`
  and `docs/PLAN-admin-dashboard.md` before coding.
