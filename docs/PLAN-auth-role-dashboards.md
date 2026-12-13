# PLAN — Auth paths and role dashboards

Implements `docs/SPEC-auth-role-dashboards.md`. TDD: each step starts with a failing test.

**Status: DONE (phases 1–6).** `tests/test_role_dashboards.py` 30 passed; full suite
**374 passed / 142 skipped / 0 failed**; live server check: 4 role logins → correct path,
wrong role → 403, anonymous → 303, bad password → 401, logout → 303.

## Phase 0 — Decisions (done)

- ADR not needed: no data-model change (carrier rows use the existing `carrier_profiles` table),
  no public API change, no test is deleted. `/dashboard` stays as a compatible alias (D1).

## Phase 1 — Role-guarded dashboard routes (R1, R6)

1. [x] `tests/test_role_dashboards.py`: each path renders its role's dashboard markers; wrong
   role → `403`; anonymous → `303 /auth/login`; `/dashboard` still works.
2. [x] `app/auth/permissions.py`: `require_role(*codes)`.
3. [x] `app/main.py`: `/driver/dashboard`, `/cargo-owner/dashboard`, `/company/dashboard`,
   `/admin/dashboard` reuse `render_driver_dashboard`, `render_shipper_dashboard`,
   `dashboard.html`, `render_admin_dashboard`.

## Phase 2 — Redirects (R2, R3)

1. [x] Login tests: driver/shipper/carrier → role path; admin login → `/admin/dashboard`.
2. [x] `ROLE_DASHBOARDS` map + `_login_response(user, db, target=...)`.
3. [x] Registration tests: response is `303` to the role path and sets `access_token`.
4. [x] Registration routes reuse `_login_response` after a successful insert.

## Phase 3 — Confirm password (R4)

1. [x] Service tests: mismatch → `AuthValidationError` on `confirm_password`; match passes.
2. [x] `validate_driver/shipper/admin` + carrier validator check the field.
3. [x] Route form params and templates: one more `field("confirm_password", …)` per form.

## Phase 4 — Carrier registration (R4, D6)

1. [x] Service test: carrier row + profile row; duplicate phone → `409`.
2. [x] `validate_carrier`, `register_carrier`; `/auth/register/carrier` GET/POST;
   `templates/auth/register_carrier.html`; fourth landing card; `SUCCESS_ROLES["carrier"]`.

## Phase 5 — Show/Hide password (R5)

1. [x] Template test: login and every registration page contain `data-password-toggle`.
2. [x] `templates/macros/forms.html` password branch; `base.html` click handler (no new library).

## Phase 6 — Checks

1. [x] `pytest tests/test_role_dashboards.py` green (30 passed).
2. [x] Full suite green (374 passed / 142 skipped / 0 failed); old assertions in `test_auth.py`
   and `test_registration_ui.py` were updated for the new redirects and the confirm field.
3. [x] Manual (live server, port 8011): four accounts → login, dashboard 200, wrong-role URL → 403,
   anonymous → 303, bad password → 401, logout → cookie cleared → 303.
4. [x] Update `docs/SPEC-professor-checklist.md` status line.

**Known gaps (not built, reported to the user):** every `href="#"` that remains points to a page
that does not exist yet — see §3 of the SPEC (phases 5–9 of `PLAN-professor-checklist.md`).
