# ADR 008: Driver Dashboard v2 — Wallet Balance Column and Dashboard Count Indexes

## Status

Accepted — 2026-11-28. Approved together with `docs/SPEC-dashboard-v2.md` (D1–D12) and
`docs/PLAN-dashboard-v2.md`. Implemented in revision `214e0f17ac3a`; verified with
`upgrade → check → downgrade → upgrade` on scratch PostgreSQL and on the dev SQLite database.

## Date

2026-11-28

## Context

The driver dashboard v2 (`docs/SPEC-dashboard-v2.md`) shows the driver's wallet balance and three live
counts: available cargos, the driver's current trips, and the driver's completed cargos.

The current schema (`docs/adr/001-data-model.md`, amended by ADR 005 and ADR 007) has:

- `users` — identity, role and the registration-v2 profile columns; **no balance of any kind**.
- `cargos` — `status` is a free `varchar(50)` (`available`, `booked`) with **no index** on `status`;
  `list_cargos` filters by it on every `/cargos` page view.
- `bookings` — `driver_id` (FK) and `status` (`confirmed`), with a partial unique index on
  `cargo_id` for confirmed rows only. There is **no index on `driver_id`**, so every driver-scoped query
  (`current trip`, trip counts) is a sequential scan that grows with total bookings.
- Money already exists as `cargos.price` (`Float`), which is not suitable for a balance.

The dashboard is the first screen that reads a per-driver amount and per-driver aggregates on every page
load, so both the value and its storage shape are now decisions, not implementation details.

The rest of the v2 dashboard (layout, counts, current trip, navigation) changes no schema and is covered
by the SPEC alone.

## Decision

### 1. Add `users.wallet_balance` instead of a `wallets` table

| Column | Type | Null | Default | Constraint |
|---|---|---|---|---|
| `wallet_balance` | `Numeric(14, 0)` | no | `0` (application `default=0`, `server_default="0"`) | `CHECK (wallet_balance >= 0)`, named `ck_users_wallet_balance_non_negative` |

- **Unit:** Iranian Toman, stored as a whole number. `Numeric(14, 0)` supports up to 99,999,999,999,999
  Toman and avoids binary floating-point rounding; the value is read and formatted as `Decimal`, never as
  `float`.
- **Zero decimals** because Toman has no minor unit in this product; if Rial or a fractional unit is ever
  needed, that is a new column type decision.
- **Per user, not per role:** drivers are the only role whose balance is rendered in v2, but every user row
  carries the column with the default. This keeps the schema uniform and lets carriers receive balances
  later without another migration.
- The column is **nullable = false** with `server_default="0"`, so the migration backfills every existing
  row in a single `ALTER TABLE` and direct `User(...)` inserts in tests keep working without changes.
- The check constraint is enforced by both PostgreSQL and SQLite, so the invariant holds in development
  and in the concurrency-test database.

### 2. Add two read indexes

| Index | Table | Columns | Why |
|---|---|---|---|
| `ix_bookings_driver_status` | `bookings` | `(driver_id, status)` | every v2 count and the current-trip lookup filters on both; also helps future trip-history pages |
| `ix_cargos_status` | `cargos` | `(status)` | the dashboard counts `status='available'` on every load, and `/cargos` already filters by `status` |

- The existing `uq_bookings_cargo_confirmed` partial unique index and `uq_slot_driver` unique constraint
  are kept unchanged; `ix_bookings_driver_status` does not weaken the "one confirmed booking per cargo"
  guarantee (ADR 005).
- Both indexes are additive and reversible; they do not change any query result.

### 3. What this ADR does **not** change

- **No new endpoint, no status-code change.** `GET /dashboard` keeps its path, method and `200`; the driver
  branch only gains a richer template context.
- **No API change.** `POST /api/bookings`, `POST /api/cargos`, `/api/documents` and the auth routes are
  untouched. The legacy `POST /api/bookings` and its tests stay byte-identical.
- **No `completed` transition.** `Booking.status` already accepts the string `completed` (it is an
  unconstrained `varchar`), so counting completed trips needs no migration and no new mutation. Nothing in
  this change writes `completed`; a trip-lifecycle feature will define that transition separately. As a
  consequence the "completed cargos" counter reads `0` until that feature exists — it is honest, not
  mocked (SPEC C3/D4).
- **No ledger, no transactions table, no currency column.** No money moves in v2.
- **No change to `cargos.price`.** Migrating it from `Float` to `Numeric` is a separate, larger decision
  that would touch the cargo API contract; it is listed as a follow-up.

### 4. Migration shape

- Revision `down_revision = "3c0fb3fec533"` (current head, registration v2).
- `op.add_column("users", sa.Column("wallet_balance", sa.Numeric(14, 0), nullable=False,
  server_default="0"))`, then the check constraint through `batch_alter_table("users")` so SQLite can
  recreate the table, then the two `create_index` calls.
- `downgrade()` drops both indexes, the check constraint and the column. Existing users keep every other
  column; only seeded balances are lost.
- Deploy order: migration first, then the app, matching the registration-v2 release.

## Rejected alternatives

| Alternative | Why rejected |
|---|---|
| `wallets` table (`user_id` PK, `balance`, `currency`) | Enables multiple wallets and a natural ledger parent, but v2 has one wallet per user in one currency. It adds a join to every dashboard load and a row that must be created for every driver, with no user-visible benefit now. A future ledger can introduce `wallets`/`wallet_entries` and backfill from this column. |
| `wallet_entries` ledger with `SUM(amount)` | Correct accounting, but there are no credit/debit operations in v2, so the ledger would only mirror a seeded number. It also implies idempotency, audit and reversal rules that belong to the settlement feature. |
| `Float` balance | Binary floating point cannot represent decimal money exactly; `cargos.price` already demonstrates the problem. |
| `Integer` balance | Works for whole Toman, but `Numeric(14,0)` keeps the SQL type explicit about being a money column and leaves room for a fractional unit decision without changing the column class. |
| Balance stored in a settings/JSON blob | Unqueryable, unvalidatable, and impossible to constrain with a `CHECK`. |
| Derive the balance from cargo prices at read time | Summing `Cargo.price` computed only *potential* revenue and would silently change when a cargo is edited or deleted; a balance must be a stored, authoritative value. |
| Count `completed` from a new cargo status (`delivered`) | Would require a cargo/bookings status state machine, a transition endpoint and a wallet-credit rule — a money feature, out of scope for a dashboard redesign. |
| Compute counts with three separate `SELECT count(*)` statements | Three round trips per dashboard load. One conditional-aggregation query over `bookings` plus one for cargos is cheaper and simpler to reason about. |
| Skip the indexes and optimize later | The dashboard is the highest-traffic screen and reads per-driver aggregates on every load; adding the two indexes in the same migration is cheap and reversible, whereas a later index migration is a second deploy. |
| Add `delivery_date` / `cargo_type` columns now | They belong to cargo scheduling and the shipper cargo form (a public form contract change) — a separate SPEC and ADR. The dashboard renders existing fields with honest labels instead. |

## Consequences

- `users` gains one non-null column with a default; every existing row becomes `0` during the migration,
  and no application code path needs to handle `NULL`.
- Only admin/ops tooling can change a balance in v2; there is no self-service top-up, and the dashboard
  shows whatever is stored. Seeding a balance for QA requires a direct `UPDATE users SET wallet_balance=...`.
- The balance has no history in v2: an incorrect value cannot be reconstructed from a ledger, so changes
  must be audited externally until the ledger exists (follow-up).
- `Numeric` returns `Decimal` on PostgreSQL and on SQLite (with a warning-free converter in SQLAlchemy 2),
  so formatting code must accept `Decimal` and never assume `float`.
- Downgrade fails on no data (the column simply drops); re-upgrading resets every balance to `0`. This is
  acceptable because v2 has no money movement, and is called out in the rollback section of the PLAN.
- The two indexes add a small write cost to booking/cargo writes and are irrelevant to the
  double-booking guarantee, which remains the row lock + guarded update + partial unique index of ADR 005.
- If Rial, multi-currency, or fractional amounts are needed later, a new ADR must change the column type
  and formatting; the `toman` filter isolates most of the display impact.
- `docs/SPEC-dashboard-v2.md` and `docs/PLAN-dashboard-v2.md` depend on this ADR; changing the column
  type, the counted statuses or the index set requires updating all three documents before coding.
