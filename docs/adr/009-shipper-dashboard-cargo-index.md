# ADR 009: Shipper Dashboard v2 — Per-Shipper Cargo Status Index

## Status

Accepted — 2026-11-29. Approved together with `docs/SPEC-shipper-dashboard.md` (D1–D14) and
`docs/PLAN-shipper-dashboard.md`. Implemented in the Alembic revision that adds
`ix_cargos_shipper_status`; verified with `upgrade → check → downgrade → upgrade` on scratch PostgreSQL
and on the dev SQLite database.

## Date

2026-11-29

## Context

The shipper dashboard v2 (`docs/SPEC-shipper-dashboard.md`) reads, on every `GET /dashboard`:

- four cargo counts for the signed-in shipper (`available`, `booked` without a completed booking,
  `booked` with a completed booking, and "other"), plus the total;
- the delivered-price sum for the income card;
- the five newest cargos of the shipper (`id DESC`).

Every one of these statements filters on `cargos.shipper_id` **and** groups or filters on
`cargos.status`. The schema today (ADR 001, amended by ADR 005–008) has:

- `cargos.shipper_id` — foreign key with **no index**;
- `cargos.status` — free `varchar(50)`, indexed by `ix_cargos_status` **alone** (ADR 008).

`ix_cargos_status` helps the driver's global "available cargos" count, but a shipper-scoped query cannot
use it: the planner either scans every cargo of every shipper by status and filters `shipper_id`
afterwards, or seq-scans `cargos`. Neither is bounded by the shipper's own data.

`bookings.cargo_id` needs no new index for v2: the delivered/in-transit split joins
`bookings.cargo_id = cargos.id AND bookings.status = 'completed'`, and the existing unique index
`uq_bookings_cargo_confirmed` on `cargo_id` already provides the lookup path.

The rest of the dashboard (layout, navigation, donut, income card) changes no schema and is covered by
the SPEC alone.

## Decision

Add one composite index to `cargos`:

| Index | Table | Columns | Why |
|---|---|---|---|
| `ix_cargos_shipper_status` | `cargos` | `(shipper_id, status)` | every dashboard aggregate and the recent-cargo list is scoped to one shipper; `status` is the grouping/filter column |

- The index serves all four shapes: `shipper_id` equality (total and recent list), `(shipper_id, status)`
  equality (each bucket), and `(shipper_id)` + `id DESC` ordering after a status filter.
- `ix_cargos_status` is **kept**: the driver dashboard's `COUNT(*) WHERE status='available'` and
  `/cargos?status=` still filter on status alone and would otherwise lose their index.
- Additive and reversible; it changes no query result and no uniqueness guarantee. In particular it does
  **not** touch `uq_bookings_cargo_confirmed` (the double-booking backstop of ADR 005).

### What this ADR does not change

- **No column, no table.** `cargos.created_at` is still absent; the recent list orders by the monotonic
  `id` and shows no date (SPEC C3/D4). Payment, invoice, notification and status-history tables remain
  follow-ups (SPEC C4, §19).
- **No new status values.** `available` / `booked` stay the only statuses written; the dashboard derives
  its four buckets from those plus `bookings.status = 'completed'` (SPEC D3).
- **No API change.** `POST /api/cargos`, `POST /api/cargos/{id}/book`, `POST /api/bookings` and the auth
  routes are untouched.
- **No route change.** `GET /dashboard` keeps its path, method and `200`; only the shipper branch's
  template and context change.
- **No money movement.** `users.wallet_balance` (ADR 008) is read, never written.

### Migration shape

- `down_revision = "214e0f17ac3a"` (current head, driver dashboard v2 wallet).
- `op.create_index("ix_cargos_shipper_status", "cargos", ["shipper_id", "status"], unique=False)`.
- `downgrade()` drops only that index.
- Deploy order: migration first, then the app; the old app ignores the extra index.

## Rejected alternatives

| Alternative | Why rejected |
|---|---|
| Rely on `ix_cargos_status` only | Shipped counts would scan every cargo of every shipper. The dashboard is a per-shipper screen; the index must start with `shipper_id`. |
| Index `(shipper_id)` alone | Helps the total and the recent list but leaves the four bucket counts scanning all of a large shipper's cargos; `(shipper_id, status)` covers both. |
| Index `(status, shipper_id)` | Same size, but the leading column does not match the equality predicate the dashboard always has; the planner cannot use it for the recent-cargo list. |
| Add `cargos.created_at` and index `(shipper_id, created_at DESC)` | "Recent" would be more explicit, but it is a new column with a backfill and a presentation contract (a date in the list) — its own ADR. `id DESC` is already insertion order. |
| Add a `cargo_status_history` table | Needed for real delivered/cancelled transitions and for audit, not for counting the current state. Out of scope; SPEC §19. |
| Add a `payments` table for income and growth | Money feature with settlement rules. The income card shows the delivered-price sum and no growth percentage until it exists (SPEC C4/D5). |
| `materialized view` of per-shipper counts | No refresh strategy, and a dashboard read does not justify one; the counts are cheap with the index. |
| Skip the index and optimize later | The dashboard is a high-traffic per-user screen; adding one reversible index in the same release is cheaper than a second deploy. |

## Consequences

- Small write cost on cargo insert/update and on booking's `status='booked'` update; negligible next to
  the booking row lock.
- Query plans for the shipper dashboard change from seq scan to index scan as the table grows; no result
  changes, so no test expectation changes.
- Downgrade removes the index only; no data is lost.
- If a cancellation/moderation status is introduced later, the same index keeps serving the new buckets
  without another migration — but the four-bucket `CASE` expression in the service must be updated and
  the "total = sum of buckets" test must stay green.
- Changing the index columns, the counted statuses or the bucket definition requires updating this ADR,
  `docs/SPEC-shipper-dashboard.md` and `docs/PLAN-shipper-dashboard.md` before coding.
