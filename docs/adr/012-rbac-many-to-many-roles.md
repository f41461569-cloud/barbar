# ADR 012 — Many-to-many roles and permissions (RBAC)

**Status:** Accepted — 2026-12-09 (implemented in migration `9c1d4f7a2b55`)
**Date:** 2026-12-09
**Related:** `docs/role-permission-matrix.md`, `docs/SPEC-professor-checklist.md` (D1–D3, D9),
`docs/PLAN-professor-checklist.md` (Phase 1)

## Context

`users.role` is a single enum column (`driver`, `shipper`, `carrier`, `admin`). Every guard
(`app/auth/guards.py`) and the dashboard dispatcher read that one value. The professor
specification requires a role-permission matrix, assignment of multiple roles to a user, and
permission-based checks on both the backend and the UI. The specification also lists
`roles`, `permissions`, `user_roles`, `role_permissions` and `user_sessions` tables.

## Decision

1. **Keep `users.role` as the primary role.** It stays non-null and keeps driving dashboards
   and existing guards. No existing query changes behaviour.
2. **Add five tables, additively:**
   - `roles (id, code UNIQUE, title_fa, description, is_public_registrable, created_at)`
   - `permissions (id, code UNIQUE, module, title_fa)`
   - `user_roles (user_id, role_id, assigned_by_id, assigned_at)` — composite PK
   - `role_permissions (role_id, permission_id, granted_at)` — composite PK
   - `user_sessions (id, user_id, token_jti UNIQUE, ip_address, user_agent, expires_at,
     revoked_at, created_at)`
3. **Backfill in the same migration:** one `user_roles` row per existing user, derived from
   `users.role`; then seed the four roles and the permission codes listed in
   `docs/role-permission-matrix.md`, and grant them per the matrix.
4. **Effective permissions** are the union of the permissions of all the user's roles.
   The `admin` role is treated as a superuser for every check to remove lockout risk.
5. **Enforcement:** a new `require_permission(code)` dependency raises `Forbidden` (403 HTML /
   JSON `detail.code`). Jinja gets `has_permission(user, code)` to hide menu items and actions.
   Routes keep `require_roles(...)` where role identity (not permission) is what matters.
6. **Session revocation:** each login writes a `user_sessions` row keyed by the JWT `jti`.
   Deactivation by an admin and logout set `revoked_at`; a revoked token gets `401`.

## Consequences

- **Positive:** permission matrix is data, not code; multi-role accounts work; menu and route
  access come from one source; admin cannot lock itself out.
- **Negative:** one extra join per request for permission checks (mitigated by caching the set
  on the request-scoped user object); a second source of truth for "what role is this user"
  (`users.role` vs `user_roles`) — resolved by the rule that `users.role` is always present in
  `user_roles` and is the display default.
- **Migration risk:** backfill must be idempotent (insert only missing pairs) and must run on
  SQLite and PostgreSQL. Verified by an upgrade/downgrade round-trip plus a row-count test.
- **No API break:** JSON shapes and existing status codes are unchanged.
