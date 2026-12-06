# ADR 011: Admin Dashboard v2 — Activity Log Table and User Active Flag

## Status

**Accepted — 2026-12-04. Implemented — migration `3b7c9e15d2a4`.** Approved together with
`docs/SPEC-admin-dashboard-v2.md` (D3) and `docs/PLAN-admin-dashboard-v2.md`. The upgrade/downgrade
round-trip and `alembic check` are verified on SQLite; the PostgreSQL round-trip is unverified because
no PostgreSQL server is installed on the development machine.

## Date

2026-12-04

## Context

The v2 admin dashboard reads, on every `GET /dashboard` for an authenticated admin:

- a six-month activity chart from `bookings.created_at` and `users.created_at`;
- growth percentages for shippers (`users.created_at`) and verified drivers
  (`driver_documents.reviewed_at`);
- a system-status donut over **active / inactive / pending** users;
- a recent-activity feed with relative times.

Two of those have no data source today (v1 SPEC C4/C5):

1. **No activity/audit table.** The feed «آخرین فعالیت‌ها» has nothing to read, so it would render an
   empty card forever with no path to real data. No table records who did what and when.
2. **No user status.** `users` has no `is_active`, no `last_login` and no status column, so "inactive
   user" cannot be computed. Deriving it from document verification would silently rename a different
   concept (verified vs unverified drivers) and would also mislabel shippers and carriers.

The dashboard also performs two monthly range queries (`bookings.created_at`, `users.created_at`).
`bookings` already has `ix_bookings_created_at` (ADR 010); `users.created_at` has no index.

## Decision

### 1. Add a read-only `system_logs` table

| Column | Type | Rules |
|---|---|---|
| `id` | integer primary key | |
| `actor_id` | FK `users.id`, nullable, `ON DELETE SET NULL` | actor; `NULL` = system event |
| `action` | `String(50)`, not null | machine code (`document.approved`, `user.registered`, …); the UI maps it to a Persian label and falls back to the escaped raw code |
| `entity_type` | `String(30)`, nullable | `driver`, `cargo`, `booking`, `complaint`, `user`, … |
| `entity_id` | `Integer`, nullable | target row id; never rendered as a link |
| `message` | `String(300)`, nullable | pre-formatted Persian summary; escaped on render |
| `created_at` | `DateTime`, not null, default `utcnow` | ordering + relative time |

Index: `ix_system_logs_created_at` on `(created_at)` for the five-newest query.

**No writer is added by this ADR.** The table is a read model for the dashboard, exactly like
`complaints` in ADR 010. A follow-up wires producers (login/logout, document review, cargo creation,
booking completion, complaint submission) with their own tests. Until then production shows an honest
empty state and tests insert rows directly. The dashboard route itself must never write.

### 2. Add `users.is_active`

`is_active BOOLEAN NOT NULL DEFAULT TRUE` on `users`.

- The donut uses it with a precedence that always partitions the user table: `inactive` =
  `is_active = false`; `pending` = `is_active = true` **and** at least one pending `driver_documents`
  row; `active` = the remainder.
- No write path exists yet (there is no user-management screen), so every existing row is `true` and
  `inactive` is 0. That is a real, documented zero — the same pattern as `users.wallet_balance`
  (ADR 008), which was added before any ledger existed.
- The column is additive with a server default, so existing inserts/fixtures that do not name it keep
  working on both databases.

### 3. Add `ix_users_created_at`

`users(created_at)` serves the six-month «کاربران جدید» series and the trailing-30-day shipper growth
counts. The six-month bookings series already uses `ix_bookings_created_at` (ADR 010).

### 4. What this ADR does not change

- **No `cargos.created_at`** — the cargo series and cargo growth stay unavailable (SPEC C1/C3).
- **No `bookings.completed_at`** — income stays a point-in-time gross sum with no period comparison.
- **No notifications, messages, support, company or growth-snapshot table.** The header badges count
  existing rows (open complaints, pending documents) and say so.
- **No change to `Cargo.price`** (still `Float`) or any existing column type.
- **No new route, API, status code or redirect.** `GET /dashboard` keeps its path and `200`.
- **No concurrency behaviour change.** `POST /api/bookings`, its lock and `uq_bookings_cargo_confirmed`
  are untouched.

### Migration shape

- `down_revision = "8f1d2c4b6e70"` (current head: the complaints/booking-index revision from ADR 010).
- `upgrade()`: `create_table("system_logs")` + `ix_system_logs_created_at`; `add_column("users",
  "is_active", Boolean, nullable=False, server_default=…)`; `create_index("ix_users_created_at",
  "users", ["created_at"])`.
- `downgrade()`: drop the users index, drop the column, drop the log index, drop the table — reverse
  order.
- Server default must be portable: `sa.true()` (PostgreSQL) and `1` (SQLite) are both accepted by
  Alembic/SQLAlchemy; the round-trip is verified on both databases and `alembic check` must report
  «No new upgrade operations».
- Deploy order: migration first, then the app. The v1 app ignores both objects. A DB-first rollback is
  safe; app-first rollback is safe because v1 does not read either object (and `is_active` has a
  default).

## Rejected alternatives

| Alternative | Why rejected |
|---|---|
| Render the activity feed with fake or seeded rows | AGENTS.md forbids fabricated data; production would show invented events. |
| Derive "activity" from `bookings.created_at` only | Answers "how many bookings", not "what happened"; the mockup's feed is an event list with actors. |
| Add `users.last_login` instead of `is_active` | `last_login` requires a write on every login (touch `app/auth/**`, which this change must not modify) and still cannot express "administratively disabled". |
| Derive active/inactive from document verification | Conflates verification with account status and cannot classify shippers/carriers; would be fabricated semantics. |
| Add `is_active` **and** a toggle route now | A toggle needs user management, permissions, audit and its own tests — a separate feature and ADR. |
| Add `cargos.created_at` to make the chart "fuller" | Requires a backfill for existing rows; the booking/user series are honest as they are. A separate ADR can add it. |
| Add a notifications table for the bell badge | No producer, no inbox, no read-state model. The bell counts real pending documents instead. |
| Store pre-aggregated monthly counts (snapshot table) | Duplicates derivable data, needs a refresh strategy and creates stale values; the range queries are bounded by the new index. |
| A materialised view for the six-month series | No refresh strategy; two indexed range queries over six months are cheap. |
| `action` as a free-text string instead of a code | Codes allow a Persian label map and future filtering; free text would be user-visible untranslated strings. |

## Consequences

- The feed and the donut have real data sources. Until writers/toggles exist, the feed is empty and
  `inactive` is 0 — both visible as honest empty/zero states, never as fabricated values.
- New data is additive: existing users, cargos, bookings, documents and complaints are unaffected.
  `alembic downgrade -1` drops `system_logs` rows (new data with no writer) and the `is_active` column
  (all-true default), which is acceptable before any producer or toggle ships.
- One extra column on `users` (small write cost, defaulted server-side) and two indexes (write cost on
  user insert and log insert; both small, both bounded tables).
- Any future change to the log columns, the action codes, the status precedence, or the indexes requires
  updating this ADR, `docs/SPEC-admin-dashboard-v2.md` and `docs/PLAN-admin-dashboard-v2.md` before
  coding.
