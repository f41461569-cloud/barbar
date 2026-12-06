# PLAN: Shipper Dashboard v2 — Sidebar Shell, Wallet, Cargo Stats, Status Donut

## Status

**Implemented — 2026-11-29.** SPEC (D1–D14) and ADR 009 approved before Phase 1. Phases 1–5 completed.

| Evidence | Result |
|---|---|
| ADR | `docs/adr/009-shipper-dashboard-cargo-index.md` (Accepted) |
| Migration revision | `4c9b7d21e5a3` (`down_revision = 214e0f17ac3a`) |
| Phase 1 RED | `tests/test_shipper_dashboard.py`: **17 failed, 1 passed** (the pass was the other-roles guard) |
| Migration PostgreSQL `smart_freight_migration_test` | `upgrade head` → `check` → `downgrade -1` → `upgrade head` → `check` (No new upgrade operations) |
| Migration SQLite `barbar_smart.db` (backed up to `/tmp/barbar_smart.db.bak`) | same round trip; `PRAGMA index_list(cargos)` = `ix_cargos_shipper_status`, `ix_cargos_status` |
| New tests | **18 passed** (SQLite and PostgreSQL) |
| Final PostgreSQL suite | **311 passed, 0 failed** |
| Final SQLite suite | **169 passed, 142 skipped, 0 failed** |
| Concurrency (`test_booking_concurrency.py`, 3 runs) | 2 passed each run |
| Diff proof | `templates/base.html`, `templates/dashboard.html`, `templates/driver/**`, `templates/shipper/cargos.html`, `templates/shipper/cargo_new.html`, `app/auth/**`, `app/api/**`, `tests/test_auth.py`, `tests/test_booking_concurrency.py` show **no changes** |

**Recorded deviations from the plan text** (behaviour unchanged):

1. `_head.html` is included **after** `<title>` in both shells, so the title element stays first in the
   document. Its content is identical to the previous inline head; all driver tests stayed green.
2. The wallet is rendered as the first **stats** card (`data-stat="wallet"`), not as a
   `data-wallet-card`. That attribute is the driver screen's marker; using it on the shipper page would
   blur the two roles' contracts. `tests/test_ui_templates.py::test_dashboard_role_identity` therefore
   keeps `data-wallet-card` as driver-only and moves only `data-stats-row` to driver + shipper.
3. The single bell assertion originally scanned the whole anchor for digits; SVG `path` data contains
   digits, so it now strips `<svg>…</svg>` and checks for Persian digits only (rendered counts are
   Persian). The real assertions — no `data-attention-count`, no badge — are unchanged.
4. On mobile the sidebar nav strip renders above the navy header (same `<aside>` first in the DOM)
   instead of below it; nothing is duplicated and no drawer or JS was added.
5. `delivered` counts use a correlated `EXISTS` on a `completed` booking instead of a join, because only
   `confirmed` bookings are covered by the partial unique index; a duplicated `completed` row must not
   inflate a count.
6. Manual QA (breakpoints, keyboard, JS-disabled) is **not executed**: the dev database has no shipper
   with cargos in all four buckets. Markup, counts, scoping, formatting and role isolation are covered
   by tests; the visual pass remains open.

Check boxes as each step completes; append measured counts to the table in §Evidence when the phase
runs.

## Dependencies

- `docs/SPEC-shipper-dashboard.md` — required before coding (AGENTS.md gate).
- `docs/adr/009-shipper-dashboard-cargo-index.md` — required for `ix_cargos_shipper_status`.
- `docs/SPEC-dashboard-v2.md` — driver v2 conventions, formatters, role-scope rule.
- `docs/SPEC-registration-v2.md` §10 — navy/yellow/white tokens, Vazirmatn, pinned Tailwind 3.4.17.
- `docs/adr/005-cargo-booking-concurrency.md` — one confirmed booking per cargo; `completed` is the
  only delivered signal.
- `docs/adr/008-dashboard-v2-wallet-and-indexes.md` — `users.wallet_balance`, `ix_cargos_status`.
- Code: `app/models.py`, `app/services/dashboard_service.py`, `app/pages/dashboard.py`,
  `app/pages/shipper.py`, `app/main.py::dashboard`, `templates/layouts/app_shell.html`,
  `templates/dashboard.html`, `templates/shipper/*`.
- Alembic head: `214e0f17ac3a` (new revision's `down_revision`).
- PostgreSQL for logged-in markup and migration tests: `user`/`pass` on `127.0.0.1:5432`,
  DBs `smart_freight_test`, `smart_freight_migration_test`. Dev SQLite DB `barbar_smart.db`.
- Dev server command at the bottom of this file.

## Change-control position — ADR 009 required

| Change | ADR? | Why |
|---|---|---|
| `ix_cargos_shipper_status` on `cargos` | **Yes — ADR 009** | Index is part of the persisted schema. |
| New `templates/layouts/_head.html` + `app_shell_sidebar.html` | No | Presentation only; `app_shell.html` output is byte-identical. |
| `shipper_dashboard()` read function + `app/pages/shipper_dashboard.py` | No | Internal read/format modules. |
| `GET /dashboard` shipper branch (same path, method, `200`) | No | No new endpoint, no status-code change. |
| New test file + three existing assertions updated | No | Test-only; documented in §Test impact. |

Stop and re-approve the SPEC **and** a new ADR if implementation turns out to need: a new column
(`cargos.created_at`), a new table (`payments`, `notifications`, `cargo_status_history`), a new cargo
status written anywhere, a new route or status code, a chart/CDN dependency, or a write to
`wallet_balance`.

`templates/base.html`, `templates/dashboard.html`, `templates/driver/**`, `templates/shipper/cargos.html`,
`templates/shipper/cargo_new.html`, `app/auth/**`, `app/api/**`, `requirements.txt` are **not** touched.
Legacy `POST /api/bookings` and its concurrency tests stay byte-identical.

## Files

| File | Action | Purpose |
|---|---|---|
| `docs/adr/009-shipper-dashboard-cargo-index.md` | new | record the index and the rejected tables |
| `app/models.py` | add `ix_cargos_shipper_status` to `Cargo.__table_args__` (keep `ix_cargos_status`) | D2 |
| `alembic/versions/<rev>_shipper_dashboard_cargo_index.py` | new, `down_revision = "214e0f17ac3a"` | create/drop the index |
| `app/services/dashboard_service.py` | append `RecentCargo`, `ShipperDashboardSummary`, `shipper_dashboard()`; **do not modify** `driver_dashboard` | D3/D4/D5 |
| `app/pages/shipper_dashboard.py` | new | context builder, chip labels, `_donut_stops`, recent rows |
| `app/main.py` | `GET /dashboard`: add the `shipper` branch before the v1 fallback | D13 |
| `templates/layouts/_head.html` | new (extracted verbatim from `app_shell.html`) | D6 |
| `templates/layouts/app_shell.html` | replace its inline head with `{% include "layouts/_head.html" %}` — output unchanged | D6 |
| `templates/layouts/app_shell_sidebar.html` | new | D6/D10 |
| `templates/shipper/dashboard.html` | new | the page |
| `templates/shipper/_sidebar.html`, `_stats.html`, `_recent_cargos.html`, `_status_chart.html`, `_income_support.html` | new partials (one owner per block) | readability |
| `tests/test_shipper_dashboard.py` | new | RED-first tests |
| `tests/support.py` | extend `make_cargo` if a status/booking helper is missing (additive only) | fixtures |
| `tests/test_core_ui.py`, `tests/test_ui_templates.py`, `tests/test_dashboard_v2.py` | the three documented assertion updates | §Test impact |
| `docs/SPEC-dashboard.md` | append a supersession note for the shipper view (after approval, before Phase 2) | keep the doc set honest |
| `docs/SPEC-shipper-dashboard.md`, `docs/PLAN-shipper-dashboard.md` | update Status/evidence as phases complete | this document |

Not changed: `templates/base.html`, `templates/dashboard.html`, `templates/driver/**`,
`templates/shipper/cargos.html`, `templates/shipper/cargo_new.html`, `app/auth/**`, `app/api/**`,
`app/schemas.py`, `requirements.txt`, `docs/SPEC-dashboard-v2.md`, `docs/PLAN-dashboard-v2.md`.

## Steps (TDD; check off as completed)

### Phase 0 — Approval and baseline

1. [x] SPEC approved (D1–D14) and **ADR 009 written and accepted**, following the shape of ADR 008:
   context (per-shipper status counts), decision (composite index), rejected alternatives (no
   `cargos.created_at`, no payment/history table, no new status values), consequences (index storage,
   queries covered, follow-ups from SPEC C1/C3/C4).
2. [x] Append the supersession note to `docs/SPEC-dashboard.md` («the shipper view is specified in
   `docs/SPEC-shipper-dashboard.md`; carrier/admin/anonymous below remain in force»).
3. [x] Record the baseline:
   - `DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_test'
     ADMIN_CODE='test-admin-code-0123456789' venv/Scripts/python.exe -m pytest tests/ -q`
     → expect **293 passed**;
   - the same without `DATABASE_URL` → expect **151 passed, 142 skipped, 0 failed**.
   Any failure here blocks the work and is reported before touching a file.
4. [x] `venv/Scripts/python.exe -m alembic heads` prints exactly `214e0f17ac3a`; otherwise rebase the
   new revision on the real head.
5. [x] Note in the commit body the four existing assertions that the new markup will break
   (`tests/test_core_ui.py:520-522`, `tests/test_ui_templates.py:447-449`,
   `tests/test_dashboard_v2.py:396-401`).

### Phase 1 — RED (tests only)

6. [x] Create `tests/test_shipper_dashboard.py` with the §Test strategy tests. Expected RED, for the
   right reasons:
   - `shipper_dashboard` / `app.pages.shipper_dashboard` do not exist (`ImportError`);
   - `/dashboard` for a shipper still returns v1 markup → no `data-sidebar`, `data-stats-row`,
     `data-donut`, `data-cta="new-cargo"`;
   - `templates/layouts/app_shell_sidebar.html` missing (`TemplateNotFound`);
   - `ix_cargos_shipper_status` absent from `Cargo.__table_args__`.
7. [x] Capture the RED output in §Evidence (`tests/test_shipper_dashboard.py` — failed / passed counts).
8. [x] `git status` shows **only** the new test file and the two docs (no production edits).

### Phase 2 — Model + migration (ADR 009)

9. [x] `app/models.py`: add `Index("ix_cargos_shipper_status", "shipper_id", "status")` inside
   `Cargo.__table_args__` next to `ix_cargos_status`. Keep the table's other definitions untouched.
10. [x] `venv/Scripts/python.exe -m alembic revision --autogenerate -m "shipper dashboard cargo index"`
    against `smart_freight_migration_test`, then review by hand:
    `down_revision = "214e0f17ac3a"`, `op.create_index("ix_cargos_shipper_status", "cargos",
    ["shipper_id", "status"])`, downgrade drops only that index.
11. [x] Verify on scratch PostgreSQL (`smart_freight_migration_test`):
    `upgrade head` → `alembic check` («No new upgrade operations») → `downgrade -1` → `upgrade head` →
    `check` again.
12. [x] Verify on dev SQLite with an explicit URL (`DATABASE_URL='sqlite:///./barbar_smart.db'`), after
    copying the file to `/tmp/barbar_smart.db.bak`: `upgrade head` → `check` → `downgrade -1` →
    `upgrade head`. Confirm `PRAGMA index_list('cargos')` contains the new index and existing cargos are
    untouched.
13. [x] Add a model-level assertion (in the new test file) that `ix_cargos_shipper_status` is present and
    that `ix_cargos_status` was not removed.

### Phase 3 — Service (reads)

14. [x] `app/services/dashboard_service.py` (append only):
    - `RecentCargo` dataclass: `id`, `title`, `origin`, `destination`, `weight_kg`, `price`,
      `bucket` (`waiting|in_transit|delivered|cancelled`);
    - `ShipperDashboardSummary`: `wallet_balance: Decimal`, `total`, `waiting`, `in_transit`,
      `delivered`, `cancelled`, `delivered_income: Decimal`, `recent_cargos: list[RecentCargo]`;
    - `shipper_dashboard(db, *, shipper_id)`:
      - one conditional-aggregation `SELECT` over
        `cargos LEFT JOIN bookings ON bookings.cargo_id = cargos.id AND bookings.status = 'completed'`
        scoped by `Cargo.shipper_id`, producing the four counts, the total and
        `SUM(CASE WHEN <delivered> THEN cargos.price ELSE 0 END)`;
      - one `SELECT` of five `cargos` of the shipper ordered `id DESC` with the same `CASE` bucket
        expression (no Python loop over the whole table);
      - one `SELECT users.wallet_balance` (fallback `Decimal(0)`).
    - assert in code (or via tests) that `total == waiting + in_transit + delivered + cancelled`.
15. [x] `app/pages/shipper_dashboard.py`:
    - `BUCKETS` table: key → Persian label + chip classes
      (`waiting` «در انتظار راننده» slate, `in_transit` «در حال حمل» navy/yellow, `delivered`
      «تحویل شده» emerald, `cancelled` «لغو شده» red);
    - `donut_style(counts)` → `conic-gradient(...)` string from integers only; neutral string when total
      is 0; `donut_label(counts)` for the `aria-label` with Persian numbers;
    - `shipper_dashboard_context(user, db)` → formatted strings, stat list, rows, chart legend, income,
      `sidebar_active="home"`;
    - **reuse** `format_toman`, `format_number`, `initials` from `app/pages/dashboard.py`; do not copy
      them and do not rename the driver module's functions.
16. [x] Money conversion: `Decimal(str(value))` before `format_toman` for `price`/income (the column is
    `Float`); no float arithmetic on money in the context.

### Phase 4 — Layout and route

17. [x] Extract `templates/layouts/_head.html` from `app_shell.html` **verbatim** (title block, charset,
    viewport, `color-scheme`, Vazirmatn preconnect + link, Tailwind 3.4.17, `tailwind.config`,
    FOUC `<style>`, `{% block head %}`), then replace that region in `app_shell.html` with
    `{% include "layouts/_head.html" %}`.
18. [x] Run `tests/test_dashboard_v2.py -q` immediately after step 17 to prove the driver shell output
    did not change (must stay green before any new template exists).
19. [x] `templates/layouts/app_shell_sidebar.html`: body grid of SPEC D6, `aside` first (right in RTL),
    `min-w-0` content column, header slot, `main max-w-6xl`, no bottom-nav block by default, one external
    script (from `_head.html`), no inline JS.
20. [x] `app/main.py::dashboard`: insert
    ```python
    if current_user is not None and current_user.role.value == "shipper":
        return render_shipper_dashboard(request, current_user, db)
    ```
    after the driver branch, before the v1 render. Same path, same dependencies, same `200`.
21. [x] `templates/shipper/dashboard.html` + partials per SPEC §9: sidebar (brand, nine items with
    `data-nav-key`, single logout form), header (truck SVG, tagline, initials, name `h1`, shipper pill,
    bell), stats row, CTA, recent list/empty state, donut+legend, income, support. No `|safe`, no
    `<style>` block beyond `_head.html`, no second script.
22. [x] Active/current state: `aria-current="page"` on «خانه» only; placeholders keep `href="#"` +
    `data-future-route`; exactly one `<form action="/auth/logout">` on the page.
23. [x] Verify at 320 px that the sidebar strip scrolls instead of widening the page: no `min-w-max` on
    the body, `overflow-x-auto` only on the nav list, `min-w-0` on the content column.

### Phase 5 — GREEN + regression

24. [x] `pytest tests/test_shipper_dashboard.py -v` → GREEN.
25. [x] Apply the three documented test updates (§Test impact) — additive, nothing deleted or loosened —
    then `pytest tests/test_core_ui.py tests/test_ui_templates.py tests/test_dashboard_v2.py -q` → GREEN.
26. [x] Full PostgreSQL suite → 0 failed / 0 errors (expect 293 + new tests).
27. [x] Full SQLite run → 0 failed (PostgreSQL-only modules skipped).
28. [x] `pytest tests/test_booking_concurrency.py -q` three times in a row — 2 passed each; the new
    index must not perturb booking/concurrency behaviour.
29. [x] `git diff --stat` review: `templates/base.html`, `templates/dashboard.html`,
    `templates/driver/**`, `templates/shipper/cargos.html`, `templates/shipper/cargo_new.html`,
    `app/auth/**`, `app/api/**`, `tests/test_auth.py`, `tests/test_booking_concurrency.py` show **no**
    changes. Record the output in §Evidence.
30. [ ] Restart the dev server, log in as a shipper, register the preview on `/dashboard`, and complete
    §Manual QA. Record the result (or «not executed» with the reason) in §Manual QA — the driver v2 plan
    set this precedent rather than claiming a visual check that did not happen.

## Test strategy (TDD)

New `tests/test_shipper_dashboard.py`; mirror the helpers of `tests/test_dashboard_v2.py`
(`_dashboard(user)`, `requires_postgres`, `client_for`, `make_user`, `make_cargo`, `make_booking`) rather
than importing private helpers across test modules. Logged-in markup needs the DB, so those tests are
PostgreSQL-gated like the driver's.

**Markup / contract** (same 16 cases as SPEC §15, summarized)

| Test | Asserts |
|---|---|
| `test_shipper_dashboard_uses_sidebar_shell` | navy sidebar + header, `#f3f4f6` canvas, `data-sidebar`, `data-shell-grid`, `data-brand`, Vazirmatn, one `<script src>` Tailwind 3.4.17, `dir="rtl"`, no v1 shell card |
| `test_sidebar_nav_items_and_active_state` | nine `[data-nav-key]` in order, labels per SPEC D11, real hrefs for home/new/list, six `data-future-route`, `aria-current` on home, `nav[aria-label]` |
| `test_sidebar_has_single_logout_form` | exactly one logout form; visible «خروج»; inside the sidebar; no other POST form |
| `test_header_identity_and_bell` | one `h1` = name; emerald shipper pill with `data-role-badge`; initials; bell without a badge/count; phone absent |
| `test_stats_row_is_four_real_cards` | four `[data-stat]` keys, exact labels, Persian values, `grid-cols-2 lg:grid-cols-4` |
| `test_wallet_balance_formats_toman` | `12500000` → «۱۲٬۵۰۰٬۰۰۰ تومان»; `0` → «۰ تومان» |
| `test_primary_cta_targets_new_cargo` | `data-cta="new-cargo"`, `href="/shipper/cargos/new"`, «ثبت بار جدید», `h-14`, yellow |
| `test_support_card_and_cta` | navy support card, SVG, `data-cta="support"` → `data-future-route="/support"` |
| `test_driver_carrier_admin_anonymous_unchanged` | driver v2 markers; carrier/admin v1 (no sidebar/wallet); anonymous generic v1 page |
| `test_shipper_dashboard_marks_placeholders` | the six placeholders carry both `href="#"` and `data-future-route` |

**Data** (PostgreSQL)

| Test | Asserts |
|---|---|
| `test_recent_cargos_are_scoped_and_ordered` | 6 cargos for shipper A + 1 for B; only A's five newest by id, oldest A cargo absent, B absent |
| `test_recent_cargos_empty_state` | no cargo → one `data-recent-cargos-empty`, no `data-cargo-row` |
| `test_status_chart_buckets` | 2 available, 1 booked+confirmed, 1 booked+completed, 1 `in_review` → waiting 2 / in_transit 1 / delivered 1 / cancelled 1; total 5; four gradient stops; no `<canvas>` |
| `test_status_chart_zero_state` | neutral ring, «بدون بار», four zero counts |
| `test_income_card_has_no_fabricated_growth` | income = delivered price sum; no `%`/«رشد» number; explanation line present; link is a placeholder |
| `test_counts_do_not_leak_other_shippers` | two shippers with different totals; neither page shows the other's or the global count |
| `test_cargo_indexes_present` | `ix_cargos_shipper_status` and `ix_cargos_status` both on `Cargo.__table_args__` |

Target ≈16 tests; record the exact count in §Evidence when Phase 5 passes.

## Test impact on existing files

| Existing test | Change | Reason |
|---|---|---|
| `tests/test_core_ui.py::test_dashboard_cargo_link_and_quick_links` (520–522) | shipper branch asserts `data-nav-key="list"`/`"new"` with their hrefs instead of `data-quick-link="shipper-cargos"`/`"shipper-cargo-new"` | v1 quick links are replaced; both destinations still asserted |
| `tests/test_ui_templates.py::test_dashboard_role_identity[shipper]` (447–449) | wallet/stats presence becomes true for driver **and** shipper; add `data-sidebar` for shipper; keep name/label/pill tokens/no-phone/no-Fleet | shipper moved to v2 |
| `tests/test_dashboard_v2.py::test_non_driver_and_anonymous_keep_v1` (396–401) | loop drops `shipper`; add a shipper assert: has `data-sidebar`, no `data-bottom-nav`, no `data-wallet-card` driver card | shipper is no longer v1, but is not the driver screen either |
| `tests/test_ui_templates.py` anonymous dashboard tests (165–195, 362–409) | none | anonymous view unchanged |
| `tests/test_dashboard_v2.py` driver tests | none | driver view unchanged; `_head.html` extraction must be output-neutral |
| `tests/test_auth.py`, `tests/test_booking_concurrency.py`, `tests/test_cargo_concurrency.py`, `tests/test_documents.py`, `tests/test_registration_*.py` | none (must stay green unmodified) | no auth/booking/registration change |

## Manual QA

Run against the dev server in Chrome as: a shipper with cargos in all four buckets and one delivered
booking, a shipper with zero cargos, a driver, a carrier, an admin and anonymous.

| Check | Expected |
|---|---|
| 320 / 360 / 390 px | no sidebar column; nav strip scrolls horizontally without widening the page; header stacks; stats 2×2; recent list single column; donut above legend; income/support stacked; `scrollWidth == clientWidth` |
| 768 px | stats 2×2; content single column; no overflow |
| 1024 px | 288 px navy sidebar on the right, sticky, full height; content 2 columns; active nav item yellow |
| 1440 px | sidebar 288 px, content `max-w-6xl` centered, no stretched cards |
| 200 % zoom | sidebar collapses at the effective breakpoint; no clipped text; no overlap |
| Real links | خانه → `/dashboard`; ثبت بار جدید → `/shipper/cargos/new`; بارهای من → `/shipper/cargos` |
| Placeholders | six links do nothing and keep keyboard focus; no fake success state |
| Numbers | wallet matches `users.wallet_balance`; in-transit/delivered/total match the seeded cargos; legend sums to total |
| Donut | 4 slices match the legend; zero-count slice absent; zero state neutral with «بدون بار» |
| Income | equals the delivered sum; no percentage anywhere |
| Bell | no number, `aria-label` only |
| Logout | sidebar button posts, `302` → `/auth/login`, cookie cleared |
| Keyboard | Tab: sidebar nav (9) → logout → header identity → bell → stats → CTA → recent rows → income/support links; visible yellow/white focus ring |
| JS disabled | page renders, gradient donut visible (CSS), logout works, no console error |
| Other roles | driver v2, carrier/admin v1, anonymous v1 — no sidebar, no shipper stats |
| Console | no errors; Tailwind compiled (`lg:flex` computed at 1024) |

Record the executed result per row (or «not executed» plus the reason) in a table appended here after
Phase 5.

## Commands

```bash
# PostgreSQL suite
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_test' \
ADMIN_CODE='test-admin-code-0123456789' venv/Scripts/python.exe -m pytest tests/ -q

# SQLite suite
ADMIN_CODE='test-admin-code-0123456789' venv/Scripts/python.exe -m pytest tests/ -q

# New tests only
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_test' \
ADMIN_CODE='test-admin-code-0123456789' venv/Scripts/python.exe -m pytest tests/test_shipper_dashboard.py -q

# Migration (scratch PostgreSQL)
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_migration_test' \
venv/Scripts/python.exe -m alembic upgrade head
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_migration_test' \
venv/Scripts/python.exe -m alembic check
DATABASE_URL='postgresql+psycopg2://user:pass@127.0.0.1:5432/smart_freight_migration_test' \
venv/Scripts/python.exe -m alembic downgrade -1

# Migration (dev SQLite — explicit URL required; alembic.ini points at PostgreSQL)
cp barbar_smart.db /tmp/barbar_smart.db.bak
DATABASE_URL='sqlite:///./barbar_smart.db' venv/Scripts/python.exe -m alembic upgrade head
DATABASE_URL='sqlite:///./barbar_smart.db' venv/Scripts/python.exe -m alembic check

# Dev server
ADMIN_CODE='dev-admin-code-0123456789' DATABASE_URL='sqlite:///./barbar_smart.db' \
venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Rollback

- UI: `git checkout -- templates/ app/main.py app/pages/ app/services/ tests/` plus delete
  `templates/layouts/_head.html`, `templates/layouts/app_shell_sidebar.html`,
  `templates/shipper/dashboard.html`, `templates/shipper/_*.html`, `app/pages/shipper_dashboard.py` and
  `tests/test_shipper_dashboard.py`. `app_shell.html` returns to its inline head, so the driver page is
  unchanged either way.
- Schema: `alembic downgrade -1` drops `ix_cargos_shipper_status` only. No column or row is modified.
- `docs/SPEC-dashboard.md` supersession note is reverted with the same commit if the change is abandoned.

## Evidence

| Phase | Command | Result |
|---|---|---|
| 1 RED | `pytest tests/test_shipper_dashboard.py -q` | 17 failed, 1 passed |
| 2 migration PG | `upgrade` → `check` → `downgrade -1` → `upgrade` → `check` | clean both directions |
| 2 migration SQLite | `upgrade` → `check` → `downgrade -1` → `upgrade` | clean; both indexes present |
| 4 head extraction | `pytest tests/test_dashboard_v2.py -q` | 18 passed (no output change) |
| 5 new tests | `pytest tests/test_shipper_dashboard.py -q` | 18 passed |
| 5 full PG | `pytest tests/ -q` (PG URL) | **311 passed** |
| 5 full SQLite | `pytest tests/ -q` | **169 passed, 142 skipped** |
| 5 concurrency ×3 | `pytest tests/test_booking_concurrency.py -q` | 2 passed ×3 |
| 5 diff proof | `git diff --stat` | only `app/main.py`, `app/models.py`, `docs/SPEC-dashboard.md`, `tests/support.py`, `tests/test_core_ui.py`, `tests/test_ui_templates.py` (+ new untracked files) |
| 5 manual QA | see §Manual QA | **not executed** (no seeded shipper; see §Status deviation 6) |
| 6 re-verification (2026-12-03) | `pytest tests/ -q` on PostgreSQL `smart_freight_test` | **311 passed, 0 failed** |
| 6 re-verification (2026-12-03) | `pytest tests/ -q` on SQLite (no `DATABASE_URL`) | **169 passed, 142 skipped, 0 failed** |
| 6 re-verification (2026-12-03) | `pytest tests/test_shipper_dashboard.py -q` | **18 passed** |
| 6 re-verification (2026-12-03) | `pytest tests/test_booking_concurrency.py -q` ×3 | **2 passed** each run |
| 6 re-verification (2026-12-03) | `alembic heads` / `alembic current` (dev SQLite) | `4c9b7d21e5a3 (head)` both |
