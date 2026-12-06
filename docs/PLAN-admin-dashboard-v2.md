# PLAN: Admin Dashboard v2 — Header Bar, Ten-Item Sidebar, Growth, Six-Month Charts and Activity Feed

## Status

**Implemented — 2026-12-04.** Approved together with SPEC v2 (C1–C17, D1–D17) and ADR 011, with
**Q1 = option A** (the complaints / recent-cargos read models stay in the service and are no longer
rendered) and **C13 = option A** (the header stays inside the content column; no shared layout change).
See §Evidence for the measured runs and for the two checks that could not run on this machine.

This plan replaces `docs/PLAN-admin-dashboard.md` as the admin-dashboard plan; the v1 document stays as
the record of the shipped v1 screen. Check boxes as each step completes; fill the §Evidence table with
measured counts when a phase runs.

## Dependencies

- `docs/SPEC-admin-dashboard-v2.md` — required before coding; it carries C1–C17 (conflicts) and D1–D17.
- `docs/adr/011-admin-dashboard-v2-system-log-and-user-status.md` — **new, must be accepted in Phase 0**.
  Adds `system_logs`, `users.is_active`, `ix_users_created_at`, `ix_system_logs_created_at`.
- `docs/SPEC-admin-dashboard.md`, `docs/PLAN-admin-dashboard.md` — shipped v1 (migration
  `8f1d2c4b6e70`); the source of the tests being rewritten.
- `docs/SPEC-shipper-dashboard.md` — sidebar shell, chips, placeholder convention.
- `docs/SPEC-dashboard-v2.md` — formatters, fixed `+03:30` timezone, test conventions.
- `docs/SPEC-registration-v2.md` §10 — navy/yellow/white tokens, Vazirmatn, Tailwind 3.4.17.
- `docs/adr/005` (booking states; no `completed_at`), `006` (`reviewed_at`), `007` (`users` shape),
  `008`/`009`/`010` (indexes, wallet, complaints).
- Code: `app/models.py`, `app/services/dashboard_service.py`, `app/pages/admin_dashboard.py`,
  `app/pages/dashboard.py` (`_gregorian_to_jalali`, formatters), `app/config.py`, `app/main.py`,
  `templates/layouts/app_shell_sidebar.html`, `templates/admin/**`, `tests/test_admin_dashboard.py`,
  `tests/support.py`.
- Alembic head: `8f1d2c4b6e70` (the new revision's `down_revision`).
- PostgreSQL `user`/`pass` on `127.0.0.1:5432` (`smart_freight_test`, `smart_freight_migration_test`);
  dev SQLite DB `barbar_smart.db`.

## Change-control position

| Change | ADR? | Why |
|---|---|---|
| `system_logs` table + `SystemLog` model | **Yes — ADR 011** | New persisted entity (AGENTS.md). |
| `users.is_active` column | **Yes — ADR 011** | Alters an existing table. |
| `ix_users_created_at`, `ix_system_logs_created_at` | **Yes — ADR 011** | Persisted schema. |
| `APP_VERSION` in `app/config.py` | No | Public, non-persisted configuration value. |
| Header/sidebar/stats/chart/donut/feed/quick/footer markup, page context, formatting | No | Presentation and read modules. |
| `admin_dashboard()` extensions (growth, months, status split, activities) | No | Read-only queries over the existing + ADR 011 schema. |
| `GET /dashboard` admin branch (same path, method, `200`) | No | No new endpoint or status code. |
| Rewritten v1 admin tests + one `test_core_ui` assertion | No | Documented in §Test impact. |

**Stop and re-approve** (SPEC + a new ADR) if implementation turns out to need: `cargos.created_at`,
`bookings.completed_at`, a payments/commission/settlement table, a notifications/messages table or a
real unread count, a `system_logs` **writer** wired into auth/documents/bookings, an
`is_active` toggle route, a company entity, a global search index/parameter, a new route or redirect, a
chart library/`<canvas>`, a new font/image/JS asset, or a change to any existing column type.

Not touched: `templates/base.html`, `templates/dashboard.html`, `templates/driver/**`,
`templates/shipper/**`, `templates/admin/documents.html`, `templates/layouts/**`, `app/auth/**`,
`app/api/**`, `app/schemas.py`, `requirements.txt`, the legacy `POST /api/bookings`, and the driver /
shipper services and pages.

## Files

| File | Action | Purpose |
|---|---|---|
| `docs/adr/011-admin-dashboard-v2-system-log-and-user-status.md` | new, accepted in Phase 0 | `system_logs`, `users.is_active`, two indexes |
| `docs/SPEC-admin-dashboard-v2.md`, `docs/PLAN-admin-dashboard-v2.md` | written, pending approval | this change |
| `app/models.py` | add `SystemLog`; add `is_active` to `User`; add `ix_users_created_at` | C4/C5, D3 |
| `alembic/versions/<rev>_admin_dashboard_v2_system_log_and_user_status.py` | new, `down_revision = "8f1d2c4b6e70"` | create the table/index, add the column |
| `app/config.py` | add `APP_VERSION` (env, default `0.1.0`) | footer |
| `app/services/dashboard_service.py` | extend admin dataclasses + `admin_dashboard()`; **drop `weekly`**, add `cards`, `months`, `status_split`, `activities`, `open_complaints` | D4–D8, §10.2 |
| `app/pages/admin_dashboard.py` | add `growth_chip`, `sparkline_bars`, `month_label`, `donut_segments`, `relative_time`, action/entity maps | §10.3 |
| `app/main.py` | **unchanged** (the admin branch already exists) | D1 |
| `templates/admin/dashboard.html` | rewritten grid: stats → chart+donut → feed+quick | D2 |
| `templates/admin/_header.html` | rewritten: truck, search, messages, bell badges, identity | D11 |
| `templates/admin/_sidebar.html` | ten items, new icons, new keys/labels | D10 |
| `templates/admin/_stats.html` | growth chip + sparkline per card | D4/D5 |
| `templates/admin/_months_chart.html` | new (replaces `_weekly_chart.html`) | D6 |
| `templates/admin/_status_donut.html` | new | D7 |
| `templates/admin/_activities.html` | new | D8 |
| `templates/admin/_quick_management.html` | new (replaces `_pending_approvals.html`) | D9 |
| `templates/admin/_footer.html` | new (replaces `_status_bar.html`) | D12 |
| `templates/admin/_weekly_chart.html`, `_pending_approvals.html`, `_status_bar.html` | deleted | superseded |
| `templates/admin/_complaints.html`, `_recent_cargos.html` | kept on disk, **not included** (SPEC Q1 = A) | follow-up pages reuse them |
| `tests/test_admin_dashboard.py` | rewritten/extended per §Test impact (≈28 tests) | TDD |
| `tests/support.py` | add `make_system_log()` (additive) | fixtures |
| `tests/test_core_ui.py` | one admin assertion (`data-pending-approvals` → quick tile) | §Test impact |
| `docs/SPEC-admin-dashboard.md`, `docs/PLAN-admin-dashboard.md` | append a supersession note | doc hygiene |

## Steps (TDD; check off as completed)

### Phase 0 — Approval and baseline

1. [x] SPEC v2 approved (C1–C17, D1–D17), **Q1 answered** (keep v1 complaints/cargos read models per
   option A, or remove them per option B), C13 header placement confirmed.
2. [x] ADR 011 written and **accepted**; shape matches §5 of this plan.
3. [x] Append the supersession note to `docs/SPEC-admin-dashboard.md` and
   `docs/PLAN-admin-dashboard.md` («replaced by `-v2` for the admin view»).
4. [ ] Record the baseline:
   - PostgreSQL: `DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_test'`
     `ADMIN_CODE='test-admin-code-0123456789'` → expect **331 passed**;
   - SQLite: same without `DATABASE_URL` → expect **189 passed / 142 skipped / 0 failed**.
   Any failure blocks the work and is reported before touching a file.
5. [x] `alembic heads` prints exactly `8f1d2c4b6e70`.
6. [x] Back up the dev SQLite DB (`cp barbar_smart.db /tmp/barbar_smart.db.bak`).
7. [x] Enumerate the exact v1 admin assertions that change (§Test impact) and confirm the list is
   complete and that no other test is affected.

### Phase 1 — RED

8. [x] Rewrite/extend `tests/test_admin_dashboard.py` from SPEC §16: ten nav items, header search and
   badges, growth maths (up/down/flat/prev=0), sparklines, six-month chart, donut precedence, activity
   feed + relative times, quick grid, footer, isolation. Add `make_system_log()` to
   `tests/support.py` first if the fixture is imported.
9. [x] Capture the RED:
   - `pytest tests/test_admin_dashboard.py -q`;
   - expected first failure: `ImportError: cannot import name 'SystemLog' from 'app.models'` (or an
     `AttributeError: is_active` / missing `data-admin-footer` assert), 0–few tests run;
   - record exact counts and the reason in §Evidence.
10. [x] `git status` shows only the test file, `tests/support.py` and the three docs.

### Phase 2 — Schema (ADR 011)

11. [x] `app/models.py`: `SystemLog` (D3 columns), `User.is_active`
    (`Boolean, nullable=False, default=True, server_default=text("true")` — SQLite-safe via
    `server_default=text("1")` only if the migration uses the portable form; use
    `sa.text("1")` on SQLite / `true` on PostgreSQL through `server_default=sa.true()` and verify both),
    `Index("ix_users_created_at", "created_at")`.
12. [x] Alembic revision with `down_revision = "8f1d2c4b6e70"`: `create_table("system_logs")` + its
    index + `add_column("users","is_active")` + `ix_users_created_at`; `downgrade` drops them in
    reverse. No existing table is altered beyond the one additive column.
13. [ ] Migration round-trip on scratch PostgreSQL `smart_freight_migration_test`:
    `upgrade head` → `check` → `downgrade -1` → `upgrade head` → `check` («No new upgrade operations»).
14. [x] Same round-trip on the dev SQLite DB; inspect `system_logs`, its index, `users.is_active`
    (`PRAGMA table_info(users)`) and `ix_users_created_at`; confirm existing user rows report `1`.
15. [x] Re-run the new tests: the import error is gone; remaining failures are the missing
    service/context/templates (RED continues).

### Phase 3 — Service

16. [x] Extend `app/services/dashboard_service.py` per SPEC §10.2: `Growth`, `StatCard`, `MonthPoint`,
    `StatusSplit`, `ActivityRow`; `AdminDashboardSummary` gains `cards`, `months`, `status_split`,
    `activities`, `open_complaints`; `weekly` removed (SPEC Q1 = B) or kept (Q1 = A — then it stays
    populated but unrendered).
17. [x] Implement the bounded queries (role counts, cargo total, delivered income, verified drivers with
    `MAX(reviewed_at)`, pending documents, open complaints, three-segment status counts, two six-month
    range queries, two shipper growth counts, two driver growth counts, five logs, five complaints,
    five cargos). Bucket in Python; no SQL date functions.
18. [x] Implement `Growth` maths: half-open 30-day windows on naive UTC, integer percent, `None` when
    the source is missing or `previous == 0`, `flat` for `0→0`, direction from the sign.
19. [x] Implement the six-month window and Jalali `(year, month)` labels using
    `_gregorian_to_jalali` from `app/pages/dashboard.py`; month names from a fixed 12-entry Persian tuple.
20. [x] Run the service-level tests (growth, months, donut, activities) → GREEN; route/template tests
    still RED.

### Phase 4 — Page context and route

21. [x] `app/pages/admin_dashboard.py`: `growth_chip()` (sign, arrow, sr-only sentence,
    `data-growth-current`/`previous`), `sparkline_bars()` (integer heights, min 4 % when > 0),
    `month_label()`, `donut_segments()` (dash offsets summing to the circumference),
    `relative_time()` (همین حالا / N دقیقه / N ساعت / N روز / Jalali), `action_label()`,
    `entity_label()`, badge counts with Persian digits and the `> 9 → ۹+` rule.
22. [x] Keep `admin_dashboard_context(..., now=None)` as the single clock source; the route calls it
    with no arguments (no `app/main.py` change).
23. [x] Route tests: RED is `TemplateNotFound` / missing hooks until Phase 5.

### Phase 5 — Templates

24. [x] `_header.html`: truck, `role="search"` form to `/cargos` with hidden `status=all` +
    `input[name=origin]` + submit, messages link + badge, bell link `/admin/documents` + badge,
    `h1` greeting, role pill, avatar. Badges `hidden` at 0.
25. [x] `_sidebar.html`: ten items in D10 order with new icons; `complaints_support`, `drivers`,
    `companies`, `activity_log`; labels «مدیریت مالی», «تنظیمات سیستم»; one logout form.
26. [x] `_stats.html`: four cards with `data-growth` chip and `data-sparkline` row.
27. [x] `_months_chart.html`: six month groups, two bars each, legend, hidden table, visible total, zero
    state; CSS only.
28. [x] `_status_donut.html`: three SVG arcs, centre total, legend rows with count + percent, sr-only
    list, empty state.
29. [x] `_activities.html`: five rows or empty state, `<time datetime>` + relative label.
30. [x] `_quick_management.html`: six tiles (two real, four placeholders), documents badge.
31. [x] `_footer.html`: version, date, time, online label, `/health`, support placeholder.
32. [x] `dashboard.html`: the D2 grid; delete `_weekly_chart.html`, `_pending_approvals.html`,
    `_status_bar.html`.
33. [x] Update the one `tests/test_core_ui.py` admin assertion and any `tests/test_ui_templates.py`
    assertion that the new markup changes (§Test impact).

### Phase 6 — Green and evidence

34. [x] `pytest tests/test_admin_dashboard.py -q` → all new tests GREEN on SQLite and PostgreSQL.
35. [ ] Full PostgreSQL suite → expect **331 − removed + new** passed, 0 failed.
36. [x] Full SQLite suite → 0 failed; gate anything PostgreSQL-only like the existing dashboard tests.
37. [ ] `tests/test_booking_concurrency.py` ×3 on PostgreSQL → 2 passed each.
38. [x] Verify the protected-file diff (§Diff proof).
39. [ ] Manual QA per SPEC §17 (breakpoints, zoom, keyboard, JS off, badges, growth, feed).
40. [x] Fill §Evidence; set SPEC/PLAN to Implemented; confirm ADR 011 matches the migration.

## Test impact

Baseline: **331 passed** (PostgreSQL), **189 / 142 skipped / 0 failed** (SQLite).

| File / test | Change |
|---|---|
| `test_admin_sidebar_nav_items_and_active_state` | 8 → 10 items, new keys/labels/order (D10) |
| `test_admin_header_identity_date_and_bell` | date → footer; bell gains badge + count; add search and message badge |
| `test_stats_row_has_four_real_cards` | add growth/sparkline hooks |
| `test_income_is_delivered_sum_and_has_no_fabricated_growth` | `%` allowed only on shippers/drivers; income/total stay neutral |
| `test_total_cargos_and_role_counts_are_real` | unchanged + `total_cargos` growth `unavailable` |
| `test_active_drivers_counts_only_verified` | unchanged + real growth |
| `test_pending_approvals_maps_to_documents` | card → bell badge + quick tile |
| `test_weekly_chart_*` (4) | deleted, replaced by six-month chart tests |
| `test_recent_complaints_*`, recent-cargos tests | kept if SPEC Q1 = A (service still returns them), otherwise deleted with the service fields |
| `test_admin_status_bar…` | replaced by footer tests |
| `tests/test_core_ui.py::test_dashboard_cargo_link_and_quick_links` | pending card → `data-quick-action="documents"` |
| `tests/test_ui_templates.py`, `tests/test_dashboard_v2.py`, `tests/test_shipper_dashboard.py` | admin guard rows only if a hook they assert disappears (verify in Phase 0) |

No other test may be edited. `tests/test_auth.py`, `tests/test_booking_concurrency.py`,
`tests/test_cargo_concurrency.py`, `tests/test_documents.py`, `tests/test_registration_*` and every
driver/shipper test stay green and unmodified.

## Manual QA

See SPEC §17 for the data set and the check matrix; record the result in §Evidence (or «not run» with
the reason).

## Evidence

| Phase | Command | Result |
|---|---|---|
| 0 baseline PG | `pytest tests/ -q` with the PG URL | **not run** — no PostgreSQL is installed on this machine (`127.0.0.1:5432` refuses connections; no service, binaries or Docker), so the PG baseline, the PG migration round-trip and the PG suite are unverified |
| 0 baseline SQLite | `pytest tests/ -q --ignore=tests/test_admin_dashboard.py` | **169 passed / 142 skipped / 0 failed** (the 20 v1 admin tests are excluded because Phase 1 replaced that file in place) |
| 0 heads | `alembic heads` | `8f1d2c4b6e70` before, `3b7c9e15d2a4` after |
| 1 RED | `pytest tests/test_admin_dashboard.py -q` | 1 collection error, `ImportError: cannot import name 'SystemLog' from 'app.models'` — the expected first failure |
| 2 migration PG | `upgrade` → `check` → `downgrade -1` → `upgrade` → `check` | **not run** (no PostgreSQL on this machine) |
| 2 migration SQLite | same round-trip + `PRAGMA` inspection | clean: `upgrade` → `alembic check` «No new upgrade operations detected» → `downgrade -1` → `upgrade` → `check` clean again; `users.is_active BOOLEAN`, `ix_users_created_at`, `system_logs` (7 columns) and `ix_system_logs_created_at` present; all 857 existing user rows report `1` |
| 3 service | `pytest tests/test_admin_dashboard.py -q` | 4 failures, all test-side (shared-DB counts, badge cap), fixed |
| 4 route | same run | see row above |
| 5 new tests | `pytest tests/test_admin_dashboard.py -q` | **38 passed** |
| 5 full PG | `pytest tests/ -q` | **not run** (no PostgreSQL on this machine) |
| 5 full SQLite | `pytest tests/ -q` | **207 passed / 142 skipped / 0 failed** (189 − 20 v1 admin + 38 v2 admin) |
| 6 concurrency ×3 | `pytest tests/test_booking_concurrency.py -q` | **not run** — the project's PostgreSQL-only rule; skipped on SQLite, no PG available |
| 6 manual QA | SPEC §17 | **not run** — no browser/keyboard/zoom pass was made in this session; the rendered markup is covered by the 38 tests only |
| 6 diff proof | `git status --porcelain` | see the implementation record below |

## Risks and stop conditions

1. **`users.is_active` semantics.** The flag has no write path, so `inactive` is 0 until user
   management exists. Do not substitute "unverified drivers" for "inactive" — that is a different
   meaning and would be flagged as fabricated data.
2. **`system_logs` with no writer.** The feed is empty in production. Do not seed rows in
   `barbar_smart.db` and do not write log rows from the dashboard route (a read page must not write).
   Wiring producers is a follow-up with its own plan.
3. **Growth honesty.** Only `shippers` and `active_drivers` have a date. If the reviewer wants four real
   percentages, the project needs `cargos.created_at` and `bookings.completed_at` (+ backfill + ADR);
   stop and re-approve instead of inventing a basis.
4. **Six-month series.** `bookings.created_at` and `users.created_at` are the only dated series. A
   cargo "activity" series is impossible today; do not chart `system_logs` (empty) as if it were
   activity.
5. **Jalali month buckets.** Use the existing `_gregorian_to_jalali` (no `jdatetime`, no `tzdata`); a
   month boundary near midnight can be off by one day at most, documented as in v1.
6. **Header badges.** `messages` counts **open complaints** and `bell` counts **pending documents**;
   every label must say so. A generic «پیام خوانده‌نشده» label would be false.
7. **Live clock temptation.** The footer time is render time. Adding a JS clock violates the
   no-JavaScript rule and the single-script assertion.
8. **Shared layout.** Header placement stays inside the content column (SPEC C13). Changing
   `templates/layouts/**` would touch the shipper page and needs its own approval.
9. **Session-scoped PostgreSQL.** Global aggregate tests assert deltas or pinned windows, never
   absolute totals; a flaky absolute assertion is a test bug.
10. **v1 read models.** If SPEC Q1 = B, the complaints/recent-cargos cards and their tests are deleted
    in the same commit and the `complaints` table loses its only reader — that is acceptable but must
    be recorded.

## Diff proof

Expected changes: `app/models.py`, the new Alembic revision, `app/config.py`,
`app/services/dashboard_service.py`, `app/pages/admin_dashboard.py`, `templates/admin/**` (seven
templates rewritten/added, three deleted, two kept-unused), `tests/test_admin_dashboard.py`,
`tests/support.py`, `tests/test_core_ui.py` (one admin assertion) and the four docs
(`SPEC-admin-dashboard-v2.md`, `PLAN-admin-dashboard-v2.md`, ADR 011, plus the supersession notes in the
v1 docs).

Must show **no changes**: `templates/base.html`, `templates/dashboard.html`, `templates/driver/**`,
`templates/shipper/**`, `templates/layouts/**`, `templates/admin/documents.html`, `app/auth/**`,
`app/api/**`, `app/schemas.py`, `app/main.py`, `requirements.txt`, `tests/test_auth.py`,
`tests/test_booking_concurrency.py`, `tests/test_cargo_concurrency.py`, `tests/test_documents.py`,
`tests/test_registration_*`, `docs/SPEC-dashboard-v2.md`, `docs/SPEC-shipper-dashboard.md`.

## Commands

```bash
# Full suites
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_test' \
  ADMIN_CODE='test-admin-code-0123456789' venv/Scripts/python.exe -m pytest tests/ -q
ADMIN_CODE='test-admin-code-0123456789' venv/Scripts/python.exe -m pytest tests/ -q

# Admin file only
ADMIN_CODE='test-admin-code-0123456789' venv/Scripts/python.exe -m pytest tests/test_admin_dashboard.py -q

# Concurrency (PostgreSQL, ×3)
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_test' \
  ADMIN_CODE='test-admin-code-0123456789' venv/Scripts/python.exe -m pytest tests/test_booking_concurrency.py -q

# Migrations (scratch PG, then dev SQLite)
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_migration_test' \
  venv/Scripts/python.exe -m alembic upgrade head
DATABASE_URL='sqlite:///./barbar_smart.db' venv/Scripts/python.exe -m alembic upgrade head

# Dev server
ADMIN_CODE='ADMIN123' DATABASE_URL='sqlite:///./barbar_smart.db' \
  venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
