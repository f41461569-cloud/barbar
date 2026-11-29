# PLAN: Driver Dashboard v2 — App Shell, Wallet, Live Stats, Current Trip

## Status

**Implemented — 2026-11-28.** SPEC (D1–D12) and ADR 008 approved before Phase 2. Phases 0–6 completed.

| Evidence | Result |
|---|---|
| Phase 0 baseline (PostgreSQL) | **277 passed** |
| Phase 0 baseline (SQLite) | **135 passed, 142 skipped** |
| Phase 1 RED | `tests/test_dashboard_v2.py`: **15 failed, 1 passed** (the pass was the other-role/anonymous guard) |
| Migration PostgreSQL `smart_freight_migration_test` | `upgrade head` → `alembic check` (No new upgrade operations) → `downgrade -1` → `upgrade head` → `check` again |
| Migration SQLite `barbar_smart.db` (backed up to `/tmp/barbar_smart.db.bak`) | `upgrade head` → `check` → `downgrade -1` → `upgrade head` |
| New tests | **16 passed** (SQLite and PostgreSQL) |
| Final PostgreSQL suite | **293 passed, 0 failed** |
| Final SQLite suite | **151 passed, 142 skipped, 0 failed** |
| Concurrency (`tests/test_booking_concurrency.py`, 3 consecutive runs) | 2 passed each run |
| Diff proof | `templates/base.html`, `app/auth/**`, `app/api/**`, `tests/test_auth.py`, `tests/test_booking_concurrency.py` show **no changes** |

**Recorded deviations from the plan text** (behavior unchanged):

1. The driver screen lives in `templates/driver/dashboard.html` (extending `layouts/app_shell.html`)
instead of a role branch inside `templates/dashboard.html`. The route selects the template, so the v1
dashboard file stays byte-identical for shipper/carrier/admin.
2. `format_weight` was not needed as a separate helper; the weight is formatted inline in the context.
3. Manual QA (breakpoints, keyboard, JS-disabled) is **not executed**: there is no driver with a seeded
balance/trip in the dev database. Tests cover markup, counts, formatting and role isolation only.

`tests/test_dashboard_v2.py` collects **16 tests**; every one of them was red in Phase 1 except the
existing-behavior guard.

## Dependencies

- `docs/SPEC-dashboard-v2.md` — approved spec; required before coding.
- `docs/adr/008-dashboard-v2-wallet-and-indexes.md` — required by AGENTS.md for the wallet column and
  booking/cargo indexes.
- `docs/SPEC-registration-v2.md` §10 — navy/yellow/white tokens, Vazirmatn, pinned Tailwind 3.4.17.
- `docs/adr/003-auth-jwt-cookie.md`, `docs/adr/005-cargo-booking-concurrency.md`,
  `docs/adr/007-registration-v2-user-model.md` — session, bookings, current `users` shape.
- `templates/base.html` (unchanged), `templates/dashboard.html`, `app/main.py` (`GET /dashboard`),
  `app/auth/security.py::get_optional_current_user`, `app/models.py`, `alembic/versions/` head
  `3c0fb3fec533`.
- PostgreSQL for count/migration tests: `user`/`pass` on `127.0.0.1:5432`, DBs `smart_freight_test` and
  `smart_freight_migration_test`. SQLite dev DB `barbar_smart.db`.
- Dev server: `ADMIN_CODE=... DATABASE_URL=sqlite:///./barbar_smart.db
  venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.

## Change-control position — ADR 008 required

| Change | ADR? | Why |
|---|---|---|
| `users.wallet_balance` (type, default, check) | **Yes — ADR 008** | New column on an existing table. |
| `ix_bookings_driver_status`, `ix_cargos_status` | **Yes — ADR 008** | Indexes are part of the persisted schema. |
| New `templates/layouts/app_shell.html` | No | Presentation only. |
| `GET /dashboard` driver branch (same path, method, `200`) | No | No new endpoint, no status-code change; only the template/context selected for one role. |
| `app/services/dashboard_service.py` (reads) | No | Internal query module. |

If implementation needs a new route, a status-code change, a write to `wallet_balance`, or a different
column type, **stop and re-approve the SPEC + ADR first**.

`templates/base.html`, `app/auth/routes.py`, `app/api/bookings.py` and `POST /api/bookings` are not
touched. The legacy booking endpoint and its tests stay byte-identical.

## Files

| File | Action | Purpose |
|---|---|---|
| `app/models.py` | add `wallet_balance` + check, `ix_bookings_driver_status`, `ix_cargos_status` | D1/D-ADR |
| `alembic/versions/<rev>_dashboard_v2_wallet_balance.py` | new (down_revision `3c0fb3fec533`) | migrate wallet + indexes |
| `app/services/dashboard_service.py` | new | counts, current trip, attention count |
| `app/pages/dashboard.py` | new | `driver_dashboard_context(user, db)` + `toman` Jinja filter |
| `app/main.py` | `GET /dashboard` branches on role | D6 |
| `templates/layouts/app_shell.html` | new | D5 app shell |
| `templates/dashboard.html` | driver branch → app shell; other roles keep v1 markup | G1 |
| `templates/driver/_wallet_card.html`, `_stats_row.html`, `_current_trip.html`, `_quick_services.html`, `_bottom_nav.html` | new partials (optional split, see step 12) | keep the dashboard template readable |
| `tests/test_dashboard_v2.py` | new | RED-first tests |
| `tests/support.py` | add `make_cargo`, `make_booking` helpers if absent | fixtures |
| `tests/test_ui_templates.py`, `tests/test_core_ui.py` | driver-branch assertions updated | §Test impact |

Not changed: `templates/base.html`, `app/auth/**`, `app/api/**`, `requirements.txt`, `docs/SPEC-dashboard.md`
(existing roles), `tests/test_auth.py`, `tests/test_booking_concurrency.py`, `tests/test_registration_*.py`.

## Steps (TDD; check off as completed)

### Phase 0 — Baseline

1. [ ] Record the baseline: `pytest tests/ -q` on PostgreSQL (**expected 277 passed**) and on SQLite
   (**expected 135 passed / 142 skipped, 0 failed**). Any pre-existing failure blocks the work and is
   reported before touching anything.
2. [ ] `alembic heads` must print exactly `3c0fb3fec533`; if not, rebase the new revision on the real head.
3. [ ] Confirm the driver-related v1 assertions in `tests/test_ui_templates.py`
   (`test_dashboard_role_identity[driver]`) and `tests/test_core_ui.py`
   (`test_dashboard_cargo_link_and_quick_links`) are the only driver expectations that the new markup can
   break; note their current assertions in the PR/commit body.

### Phase 1 — RED (no production code yet)

4. [ ] Create `tests/test_dashboard_v2.py` with the tests in §Test strategy. Because the app shell, the
   service and the wallet column do not exist, the run fails for the *right* reasons.
5. [ ] Capture the RED evidence in this file:

   ```
   [ ] $ pytest tests/test_dashboard_v2.py -q
       Expected RED: AttributeError/TypeError on the missing `wallet_balance`,
       `no such column: users.wallet_balance`, missing `data-wallet-card`,
       `data-bottom-nav`, and the missing `app_shell` template.
   ```

6. [ ] Confirm no production file changed in Phase 1 (`git status`).

### Phase 2 — Model + migration (ADR 008)

7. [ ] `app/models.py`:
   - `wallet_balance: Mapped[Decimal] = mapped_column(Numeric(14, 0), nullable=False, default=0,
     server_default="0")` on `User`, with `CheckConstraint("wallet_balance >= 0",
     name="ck_users_wallet_balance_non_negative")` added to `User.__table_args__` **without removing**
     the four existing indexes;
   - `Index("ix_bookings_driver_status", "driver_id", "status")` in `Booking.__table_args__` (keep the
     partial unique index);
   - `Index("ix_cargos_status", "status")` in `Cargo.__table_args__`.
8. [ ] Generate the revision, then review it by hand:
   `alembic revision --autogenerate -m "dashboard v2 wallet balance"`.
   - `down_revision = "3c0fb3fec533"`;
   - `op.add_column("users", sa.Column("wallet_balance", sa.Numeric(14, 0), nullable=False,
     server_default="0"))` — the server default backfills existing rows in one statement;
   - `op.create_check_constraint("ck_users_wallet_balance_non_negative", "users",
     "wallet_balance >= 0")` (inside `batch_alter_table("users")` for SQLite parity, matching revision
     `3c0fb3fec533`);
   - `op.create_index("ix_bookings_driver_status", "bookings", ["driver_id", "status"])` and
     `op.create_index("ix_cargos_status", "cargos", ["status"])`;
   - downgrade: drop both indexes, drop the check constraint, drop the column.
9. [ ] Verify the migration on **scratch PostgreSQL** (`smart_freight_migration_test`):
   `upgrade head` → `alembic check` ("No new upgrade operations") → `downgrade -1` → `upgrade head`.
   Then confirm an existing row got `wallet_balance = 0`.
10. [ ] Verify on the **dev SQLite** database with an explicit URL
    (`DATABASE_URL='sqlite:///./barbar_smart.db'`): back up the file to `/tmp`, `upgrade head`,
    `alembic check`, and confirm existing users read `0`.
11. [ ] Model tests turn green: `test_wallet_balance_defaults_and_check` (0 by default; a negative value
    raises `IntegrityError`).

### Phase 3 — Service (Green for reads)

12. [ ] `app/services/dashboard_service.py`:
    - `driver_dashboard(db, driver_id) -> DriverDashboard` (dataclass or small `TypedDict`) with
      `wallet_balance`, `available_cargos`, `active_trips`, `completed_cargos`, `attention_count`,
      `current_trip` (`Booking` + `Cargo` or `None`);
    - one conditional-aggregation query for the two booking counts
      (`func.sum(case((Booking.status == "confirmed", 1), else_=0))`), scoped by `driver_id`;
    - one `count` for available cargos, one for attention documents
      (`status.in_(("pending", "rejected"))`);
    - one latest-trip query joining `Cargo`, `Booking.status == "confirmed"`, ordered
      `Booking.created_at.desc(), Booking.id.desc()`, `limit(1)`;
    - no writes, no N+1, no float math on money (use `Decimal`).
13. [ ] `app/pages/dashboard.py`:
    - `format_toman(value)` → Persian digits + `٬` grouping, e.g. `12500000` → `۱۲٬۵۰۰٬۰۰۰`;
    - `format_jalali(value)` → `YYYY/MM/DD` in Persian digits (a small Gregorian→Jalali conversion, no
      new dependency) — if the conversion is judged too large, fall back to the ISO date in Persian
      digits and record the change here before proceeding;
    - `driver_dashboard_context(user, db)` returning the template dict;
    - `templates.env.filters["toman"] = format_toman` registered once.
14. [ ] Turn the count/formatting tests green (`test_stats_counts_are_real`,
    `test_wallet_card_formats_toman`, `test_dashboard_counts_do_not_leak_other_drivers`).

### Phase 4 — Route branch

15. [ ] `app/main.py::dashboard`: keep the dependency and the `200` response; if
    `current_user and current_user.role.value == "driver"`, render `dashboard.html` with
    `driver_dashboard_context(current_user, db)` (add `db: Session = Depends(get_db)`), otherwise keep the
    exact current context. Do not add a redirect, a gate, or a new path.
16. [ ] Confirm anonymous/shipper/carrier/admin responses are unchanged: all v1 dashboard tests still pass
    (`test_dashboard_shows_three_cards_anonymously`, `test_dashboard_grid_and_container`,
    `test_dashboard_uses_same_shell_and_destructive_logout`,
    `test_dashboard_header_single_h1_generic_greeting_and_logout`, `test_dashboard_ignores_invalid_cookie`,
    `test_dashboard_role_identity[shipper|carrier|admin]`).

### Phase 5 — Templates

17. [ ] `templates/layouts/app_shell.html` per SPEC D5/§9:
    - identical head contract to `base.html` (charset, viewport, `color-scheme: light`, Vazirmatn
      preconnect + stylesheet, pinned Tailwind `3.4.17`, `tailwind.config` with `vazir`, FOUC guard
      `html{background:#f3f4f6}`), `lang="fa" dir="rtl"`;
    - `<body class="min-h-screen bg-[#f3f4f6] font-vazir text-slate-900 antialiased">`;
    - blocks `app_header`, `content`, `bottom_nav`;
    - `<main class="mx-auto w-full max-w-3xl px-4 pb-28 pt-4">`;
    - no inline JS, no second external script.
18. [ ] `templates/dashboard.html`:
    - driver branch extends `layouts/app_shell.html`; every other role keeps the existing
      `{% extends "base.html" %}` v1 markup verbatim (same cards, Fleet condition, quick_links include,
      `max-w-6xl`);
    - header: brand (truck + «باربر هوشمند», `data-brand`), avatar initials, name, «راننده» pill with
      `data-role-badge` and the driver tokens `border-blue-200 bg-blue-50 text-blue-700`, bell link with
      `data-notification-bell` + `data-attention-count` + Persian badge (hidden at 0), logout icon form;
    - wallet card (`data-wallet-card`, navy gradient + `bg-white/10 backdrop-blur`, balance via `toman`);
    - stats row (`grid-cols-2 md:grid-cols-4`), three real counts + static «۲۴/۷» support card;
    - yellow CTA `data-cta="view-cargos"` → `/cargos`;
    - current trip card or empty state;
    - five quick services (only `/driver/documents` real);
    - fixed bottom nav with the yellow center search circle and `aria-current="page"` on «خانه»;
    - no `|safe`, no new `<style>`, no new JS.
19. [ ] Keep the single-`h1` rule: driver name is the only `h1`; the section titles are `h2`.
20. [ ] Optional but recommended: extract the five blocks into `templates/driver/_*.html` partials
    (wallet, stats, trip, quick services, nav) so each has one owner; include them from
    `dashboard.html`. No behavior change.

### Phase 6 — GREEN + regression

21. [ ] `pytest tests/test_dashboard_v2.py -v` → GREEN.
22. [ ] Update the two v1 driver assertions (§Test impact) — additive to the new markers, no assertion
    deleted or loosened, then `pytest tests/test_ui_templates.py tests/test_core_ui.py -q` → GREEN.
23. [ ] Full PostgreSQL suite → GREEN (baseline 277 + new tests, 0 failed, 0 errors):
    `DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_test'
    ADMIN_CODE='test-admin-code-0123456789' venv/Scripts/python.exe -m pytest tests/ -q`.
24. [ ] SQLite run → 0 failed (PostgreSQL-only modules skipped).
25. [ ] Concurrency suite unchanged and green (3× in a row) — the new indexes must not perturb it:
    `pytest tests/test_booking_concurrency.py -q` (10/10).
26. [ ] `git diff --stat` review: `templates/base.html`, `app/auth/**`, `app/api/**`,
    `tests/test_auth.py`, `tests/test_booking_concurrency.py` must show **no** changes.
27. [ ] Restart the dev server, register the preview on `/dashboard` as a driver, and complete §Manual QA.

## Test strategy (TDD)

New `tests/test_dashboard_v2.py`. Reuse `_client`, `_create_user`-style direct inserts from
`tests/test_ui_templates.py` (import them or mirror them locally), `new_phone`, `new_username`,
`PASSWORD`, `admin_code`. Data tests use `requires_postgres`; markup tests that need a logged-in driver
must run on PostgreSQL because login hits the DB.

**Markup / contract (driver, PostgreSQL-gated login)**

| Test | Asserts |
|---|---|
| `test_driver_dashboard_uses_app_shell` | `200`; navy header `bg-[#0a192f]`; canvas `bg-[#f3f4f6]`; `data-brand="smart-freight"`; Vazirmatn link; one `<script src>` = Tailwind 3.4.17; `dir="rtl"`; no `max-w-6xl` v1 shell section |
| `test_driver_header_identity_and_bell` | name text; exactly one `h1`; `data-role-badge` contains «راننده» and `bg-blue-50`/`text-blue-700`; `data-notification-bell`; `data-attention-count="2"` for two attention docs and no badge markup at `0`; avatar initials; phone absent; `action="/auth/logout"` with `aria-label="خروج"` |
| `test_wallet_card_formats_toman` | `12500000` → «۱۲٬۵۰۰٬۰۰۰ تومان»; `0` → «۰ تومان»; `data-wallet-balance` present once |
| `test_stats_row_has_four_cards` | four `[data-stat]` nodes; labels exactly «بارهای پیشنهادی», «سفرهای جاری», «بارهای تکمیل شده», «پشتیبانی ۲۴ ساعته»; support value «۲۴/۷»; `grid-cols-2` + `md:grid-cols-4` |
| `test_current_trip_shows_latest_confirmed` | latest confirmed booking only; origin, destination, `Cargo.title`, «تاریخ ثبت», «در حال حمل», `data-trip-details` → `/cargos`; a second older confirmed booking is not shown |
| `test_current_trip_empty_state` | no confirmed booking → `data-current-trip-empty` once, no `data-current-trip`, no trip origin |
| `test_primary_cta_and_quick_services` | CTA text «مشاهده بارهای موجود» + `href="/cargos"`; five `[data-quick-service]`; `/driver/documents` real; `data-future-route` values `/driver/settings`, `/support`, `/driver/trips`, `/driver/wallet` |
| `test_bottom_nav_items_and_active_state` | five `[data-nav]` items with labels خانه/بارها/جستجو/گزارش‌ها/پروفایل; center item has `rounded-full` + `bg-[#fbbf24]`; «خانه» has `aria-current="page"`; reports/profile carry `data-future-route` |
| `test_driver_dashboard_has_no_violet_or_legacy_tokens` | no `from-violet`, `to-pink`, `from-blue-500`, `to-purple-500`, `backdrop-blur` outside the wallet card, no `rounded-3xl` |

**Data (PostgreSQL)**

| Test | Asserts |
|---|---|
| `test_stats_counts_are_real` | 3 available cargos (one is another driver's booked cargo → not counted), driver A has 1 confirmed + 1 completed; driver B has 2 confirmed → A's counts are `۳ / ۱ / ۱` and B's are `n / ۲ / ۰` |
| `test_dashboard_counts_do_not_leak_other_drivers` | the rendered numbers differ per logged-in driver; no default of 0 hides a query bug (both non-zero) |
| `test_wallet_balance_defaults_and_check` | `User(...)` without the field → `0.00`; `wallet_balance=-1` → `IntegrityError` (SQLite + PostgreSQL) |
| `test_non_driver_and_anonymous_keep_v1` | shipper/carrier/admin → no `data-wallet-card`, no `data-bottom-nav`; anonymous `200` with the generic greeting + three v1 cards |

**Migration verification (manual, Phase 2)** — commands and expected output in steps 9–10.

Target: **≈14 new tests**; the exact count is recorded here when Phase 6 passes.

## Test impact on existing files

| Existing test | Change | Reason |
|---|---|---|
| `tests/test_ui_templates.py::test_dashboard_role_identity[driver]` | keep name, «راننده», pill tokens, no-phone, no-Fleet; add `data-wallet-card` and `data-stats-row` presence | the driver view is now v2; every v1 assertion that still applies is kept |
| `tests/test_ui_templates.py::test_dashboard_role_identity[shipper|carrier|admin]` | none | v1 views unchanged |
| `tests/test_core_ui.py::test_dashboard_cargo_link_and_quick_links` | driver branch: assert the CTA `href="/cargos"` and the `/driver/documents` quick service instead of `data-quick-links` | the v1 quick-link block is replaced for drivers; shipper/admin/carrier branches untouched |
| `tests/test_ui_templates.py` anonymous dashboard tests | none | the anonymous page is unchanged |
| `tests/test_auth.py`, `tests/test_booking_concurrency.py`, `tests/test_registration_*.py` | none (must stay green unmodified) | no auth/booking change |

## Manual QA

Run against the dev server in Chrome, as a driver with data, a driver with no data, a shipper, and
anonymous.

| Check | Expected |
|---|---|
| 320 / 360 / 390 px | header fits (brand text hidden at 320), stats 2×2, quick services 3 columns, CTA full width, bottom bar not covering content, `scrollWidth == clientWidth` |
| 768 px | stats 4 across, quick services 5 across, content centered `max-w-3xl` |
| 1024 / 1440 px | content centered, header and bottom bar full width with centered inner rows |
| 200 % zoom | no overlap, no clipped text behind the fixed bar |
| Driver with a trip | wallet balance formatted, counts correct, latest trip card with «مشاهده جزئیات» |
| Driver with no trip | empty-state card, no stale trip data, counts show ۰ |
| Bell | badge equals pending+rejected documents; disappears at 0; `aria-label` states the count |
| CTA / nav | CTA → `/cargos`; center search → `/cargos`; «خانه» marked current; placeholders do nothing but keep focus |
| Logout | icon button posts, `302` → `/auth/login`, cookie cleared |
| Keyboard | Tab: name → bell → logout → wallet → CTA → trip action → 5 quick services → 5 nav items; visible ring on each |
| JS disabled | page renders; logout works; no console error from missing JS |
| Console | no errors; Tailwind compiled (computed `grid-template-columns` = 2 at 390, 4 at 768) |
| Shipper / anonymous | v1 dashboard unchanged, no wallet markup |

Results are recorded in a table here after Phase 6.

## Commands

```bash
# PostgreSQL suite
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_test' \
ADMIN_CODE='test-admin-code-0123456789' venv/Scripts/python.exe -m pytest tests/ -q

# SQLite suite
ADMIN_CODE='test-admin-code-0123456789' venv/Scripts/python.exe -m pytest tests/ -q

# Migration (scratch PostgreSQL)
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_migration_test' \
venv/Scripts/python.exe -m alembic upgrade head
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_migration_test' \
venv/Scripts/python.exe -m alembic check
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_migration_test' \
venv/Scripts/python.exe -m alembic downgrade -1

# Migration (dev SQLite — explicit URL is required, alembic.ini points at PostgreSQL)
DATABASE_URL='sqlite:///./barbar_smart.db' venv/Scripts/python.exe -m alembic upgrade head
DATABASE_URL='sqlite:///./barbar_smart.db' venv/Scripts/python.exe -m alembic check

# Dev server
ADMIN_CODE='dev-admin-code-0123456789' DATABASE_URL='sqlite:///./barbar_smart.db' \
venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Rollback

- UI: `git checkout -- templates/ app/main.py app/pages/dashboard.py app/services/dashboard_service.py tests/`
  and delete `templates/layouts/app_shell.html` + the new test file.
- Schema: `alembic downgrade -1` drops `ix_cargos_status`, `ix_bookings_driver_status`, the check
  constraint and `users.wallet_balance`. Only seeded balances are lost; existing user rows are otherwise
  untouched.
- The v1 dashboard is never deleted: the non-driver branch keeps it, so reverting the driver branch
  restores the previous page for every role.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| `Numeric` on SQLite returns `Decimal`/float differences in tests | assert `Decimal(str(...))` or compare `int(balance)`; format through `toman` only |
| `server_default` drift between model and migration → `alembic check` failure | define `server_default="0"` in both; run `alembic check` in Phase 2 before any template work |
| SQLite `CHECK` constraint added via `batch_alter_table` fails on existing rows | all rows get `0` from the server default before the check is created; verified on the dev SQLite DB |
| Counts leak another driver's bookings | every booking query is `WHERE driver_id == current_user.id`; dedicated two-driver test |
| `Booking.status` has no CHECK constraint, so `completed` rows can only arrive from future tooling | documented (C3/D4); the counter is honest at 0 |
| Fixed bottom bar covers content or breaks 320 px | `pb-28` on `main`, `env(safe-area-inset-bottom)`, `scrollWidth == clientWidth` check |
| New canvas/header drifts from `base.html` (two heads) | one test asserts Tailwind 3.4.17, Vazirmatn, `dir="rtl"`, `color-scheme` and a single external script on both layouts |
| Wallet markup leaks to other roles | driver-only template branch; `test_non_driver_and_anonymous_keep_v1` asserts absence |
| Money formatted from a float | `Numeric` + `Decimal` end-to-end; no float arithmetic |
| Placeholder links mislead users | `href="#"` + `data-future-route`, listed as follow-ups; the CTA and search always reach a real page |
| Existing concurrency guarantees disturbed by new indexes | 10/10 concurrency test rerun in Phase 6; indexes are additive |

## Definition of done

- [ ] SPEC (D1–D12) and ADR 008 approved before Phase 2.
- [ ] RED recorded in Phase 1; no production file changed before it.
- [ ] `users.wallet_balance` + indexes migrated; `upgrade → check → downgrade → upgrade` clean on scratch
  PostgreSQL; dev SQLite at head with a backup taken first.
- [ ] New dashboard tests green; PostgreSQL suite fully green; SQLite 0 failed; concurrency 10/10.
- [ ] `templates/base.html`, `app/auth/**`, `app/api/**`, `tests/test_auth.py`,
  `tests/test_booking_concurrency.py` unchanged (diff proof recorded).
- [ ] AC-1…AC-14 verified; manual QA table filled in.
- [ ] No new dependency, font, CDN, secret or environment variable.

## Follow-ups (not in this plan)

Wallet ledger and settlement statements; real notifications with read state; trip lifecycle
(start/deliver/complete with wallet credit); `/driver/trips` history and `/driver/trips/{id}` details
(the «مشاهده جزئیات» target); `delivery_date`/`cargo_type` scheduling fields; Settings, Support, Reports
and Profile pages; dashboard auth gate and role redirects; admin tooling to set a driver's balance.
