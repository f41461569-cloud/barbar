# SPEC — Auth paths and role dashboards

**Status:** Approved — 2026-12-10 (from the user's "make every button work" request)
**Scope:** connect login/registration to the role dashboards and finish the missing
registration pieces. **No design change:** every existing template keeps its markup, colours
and layout; only the pages listed here are added or extended.

## 1. Goal

| # | Need (user request) | Today | This SPEC |
|---|---|---|---|
| R1 | Role dashboards at `/driver/dashboard`, `/cargo-owner/dashboard`, `/company/dashboard`, `/admin/dashboard` | one path `/dashboard` dispatches by role; carrier gets the v1 page | 4 real routes with a server-side role guard |
| R2 | Login redirects to the role dashboard | always `/dashboard` | the role's own path |
| R3 | Registration redirects to the role dashboard | `/auth/register/success` | auto-login, then the role's path (the success page stays reachable and unchanged) |
| R4 | Registration fields include Confirm Password and a Carrier role | driver/shipper/admin forms have no confirm field; no carrier form | confirm field on all forms; new carrier form + landing card |
| R5 | Show/Hide password | none | toggle button on every password field |
| R6 | Server-side access control | role pages use permission checks | `/driver`, `/cargo-owner`, `/company`, `/admin` dashboards reject other roles with `403` |

## 2. Decisions

- **D1 — `/dashboard` keeps working.** It still dispatches by role, so old links, tests and bookmarks
  stay valid. The four new paths render the same views; no page is redesigned.
- **D2 — Guard is a new dependency `require_role(*codes)`** in `app/auth/permissions.py`:
  anonymous → `303 /auth/login`; wrong role → `403` (the existing `errors/403.html`).
  Roles are read from the JWT/session user loaded from the database, never from the URL.
- **D3 — Login target** comes from one table: driver → `/driver/dashboard`,
  shipper → `/cargo-owner/dashboard`, carrier → `/company/dashboard`, admin → `/admin/dashboard`.
  Admin login (`/auth/admin/login`) uses the same table.
- **D4 — Registration auto-login** uses the existing `create_access_token` + `UserSession` row and
  the HttpOnly `access_token` cookie. The user lands on their dashboard in one step.
- **D5 — Confirm password** is validated in `app/auth/service.py` (`passwords do not match` →
  field error `confirm_password`, `422`). It is not stored.
- **D6 — Carrier registration** collects company name (required), company registration number
  (optional, unique), full name, phone, password + confirm. It creates a `users` row with
  `role=carrier` and a `carrier_profiles` row (ADR 013). Duplicate phone → `409`.
- **D7 — Show/Hide password** is one macro change in `templates/macros/forms.html` plus ~10 lines of
  inline JS in `base.html` (button `data-password-toggle`, `aria-pressed`, label «نمایش رمز عبور»).
  No JavaScript library is added.
- **D8 — Carrier dashboard** renders the existing v1 `dashboard.html` at `/company/dashboard`
  (the design the request says to preserve). Building a carrier-specific dashboard is a later phase.

## 3. Out of scope (reported, not built)

Pages that still do not exist keep their placeholder links: `/admin/reports`, `/admin/finance`,
`/admin/settings`, `/admin/activity`, `/shipper/track`, `/shipper/orders`, `/shipper/payments`,
`/shipper/suggested-drivers`, `/shipper/settings`, `/driver/settings`, `/driver/trips`,
`/driver/wallet`, `/driver/reports`, `/driver/profile`, `/notifications`, `/support/live`.
They are phases 5–9 of `PLAN-professor-checklist.md`. Every link that has a page today is real.

## 4. Tests

`tests/test_role_dashboards.py` — role paths render the right dashboard, wrong role → 403,
anonymous → 303, `/dashboard` unchanged, login redirect per role, registration auto-login and
redirect, confirm-password mismatch → 422, duplicate phone → 409, carrier registration writes both
rows, password toggle markup present on login and on every registration form.
