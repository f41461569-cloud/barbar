# ADR 015 — Complaint conversation table and the reply flow

**Status:** Accepted — 2026-12-10 (PLAN-professor phase 4)
**Related:** `docs/dashboard-specification.md` §A.7, `docs/role-permission-matrix.md` tables 20–21,
ADR 010 (the read-only complaints read model)

## Context

ADR 010 added `complaints` as a **read-only** read model for the admin dashboard. No route wrote a
row, and no conversation existed. Phase 4 needs:

- `GET/POST /support` for every role, so a user can open a real ticket;
- `GET /admin/complaints` with filters, stats and search;
- `POST /admin/complaints/{id}/reply`, which writes a message and moves the status.

`complaints` already has every needed column (`user_id`, `cargo_id`, `subject`, `description`,
`severity`, `status`, `created_at`, `resolved_at`). Only the conversation table is missing.

## Decision

1. **Add `complaint_comments` only** (additive migration):
   `id`, `complaint_id` (FK → `complaints.id`, `ON DELETE CASCADE`), `author_id`
   (FK → `users.id`, `ON DELETE SET NULL`, nullable), `body` (TEXT, NOT NULL),
   `created_at`, plus `ix_complaint_comments_complaint (complaint_id, id)`.
2. **No change to `complaints`.** No column is added or removed. The model docstring no longer
   says "read-only"; writes come from the new service.
3. **Write rules live in `app/services/support_service.py`:**
   - subject: trimmed, 4–120 characters; description: optional, trimmed, ≤ 1000;
   - severity: one of `low|medium|high`; new tickets start as `open`;
   - reply body: trimmed, 2–1000 characters; status must be `in_progress` or `resolved`;
   - `resolved` stamps `resolved_at`; moving back to `in_progress` clears it;
   - every create and reply writes a `system_logs` row (`complaint.created`, `complaint.replied`).
4. **Permissions:** `support:create` (all four roles) guards `/support`;
   `complaint:resolve` (admin) guards `/admin/complaints` and the reply action.
5. **Cargo link stays nullable and unused by the form.** The column exists for a later phase; the
   form does not guess a cargo.
6. **Users read replies on `/support`.** The ticket row expands to show the full thread; no user
   posting in this phase (a user reply needs its own permission check and is deferred).

## Consequences

- **Positive:** the professor checklist item "real ticket creation + reply + resolve" is met; the
  admin header badge and dashboard count now reflect real work; the conversation is auditable.
- **Negative:** two write paths for one table (user create, admin reply) — both go through the same
  service, so validation cannot drift.
- **Risk:** the `complaints` table has no length CHECK in SQLite (only the old ADR 010 constraints);
  length is enforced in the service, not the database. Recorded, not hidden.
- **No API change:** no `/api/*` route is touched.
