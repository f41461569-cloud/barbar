# SPEC: Admin Dashboard v2 — Header Bar, 10-Item Sidebar, Growth, Six-Month Charts and Activity Feed

## Status

**Approved — 2026-12-04. Implemented — 2026-12-04.** C1–C17 and D1–D17 were approved together with
`docs/PLAN-admin-dashboard-v2.md` and ADR 011; **Q1 = option A** (complaints / recent-cargos data kept
in the service, no longer rendered) and **C13 = option A** (header inside the content column, shared
layout untouched). Implementation: migration `3b7c9e15d2a4`, `SystemLog`, `users.is_active`,
the extended `admin_dashboard()`, the rewritten page context and nine `templates/admin/**` partials;
**38** admin tests. SQLite suites are green; the PostgreSQL checks are unverified because no
PostgreSQL server exists on the development machine (see the PLAN's §Evidence).

This SPEC **replaces** `docs/SPEC-admin-dashboard.md` (v1, implemented as migration `8f1d2c4b6e70`)
for the `admin` view. The driver view (`docs/SPEC-dashboard-v2.md`), the shipper view
(`docs/SPEC-shipper-dashboard.md`) and the carrier / anonymous v1 views remain in force and are **not**
touched by this work.

## 1. Context

The implemented admin dashboard (v1) ships a navy sidebar + header, four stats cards, a
pending-document card, a CSS-only weekly chart, complaints and recent cargos, and a bottom status bar.
Twenty tests in `tests/test_admin_dashboard.py` pin that structure.

The new mockup is a denser, more "application-like" screen:

- a navy **top header** with a truck illustration, a search field, a message icon with a badge, a
  notification bell with a badge, and the admin's name, role and avatar;
- a right-hand **sidebar with ten destinations** (users, cargos, drivers, **companies (new)**,
  reports, **finance (renamed)**, **complaints + support (merged)**, settings, **activity log (new)**,
  plus the dashboard itself) and logout;
- **four stats cards with growth percentages and sparklines**;
- a **grouped bar chart for the last six months** and a **donut for overall system status**;
- a **recent-activities feed** with relative times and a **quick-management grid of six buttons**;
- a **footer** with the app version, the current date and the time.

The mockup assumes data the schema does not carry: an activity log, a user active/inactive flag and
cargo/income history. This SPEC states every gap and its resolution; none of it is faked.

## 2. Goals

| ID | Goal |
|---|---|
| G1 | The admin screen matches the mockup's structure: header bar, ten-item sidebar, growth stats, six-month chart, donut, activity feed, quick grid, footer. |
| G2 | Every number, badge and bar is derived from a real query. Where history genuinely does not exist, the slot shows a neutral label instead of an invented value. |
| G3 | Growth percentages are computed for every metric whose history exists (`shippers`, `active_drivers`) and neutral otherwise (`income`, `total_cargos`). |
| G4 | New persisted data is introduced only through ADR 011 (`system_logs`, `users.is_active`) and is read-only in this change. |
| G5 | Driver v2, shipper v2, carrier/anonymous v1, `templates/base.html`, `templates/dashboard.html`, `app/auth/**` and every `/api/*` route are unchanged. |
| G6 | RTL, Vazirmatn, 320 px → 1440 px, keyboard accessible, works with JavaScript disabled. |
| G7 | Test-first: the RED is recorded before any model, service, route or template edit. |

## 3. Non-goals

- **Writing activity logs.** `system_logs` gets no producer in this change; the feed renders an honest
  empty state until a writer exists. A follow-up adds writers (login, document review, booking).
- **Toggling `users.is_active`.** No user-management screen or route; the flag defaults to `true`
  (the same documented pattern as `users.wallet_balance` in ADR 008).
- **A global full-text search.** No search table/index or query parameter exists; the header search
  field maps to the existing origin filter of the admin cargo list (D11/C8).
- **Messages / support inbox / notification inbox.** No messages or notifications table; the badges
  count real existing rows (open complaints, pending documents) and are labelled as such (C6/C7).
- **Company entity.** There is no company table; carriers are `users` rows. «مدیریت شرکت‌ها» is a
  placeholder (C9).
- **Real user-management, driver-management, reports, finance, complaints, settings and activity-log
  pages.** All are `href="#"` + `data-future-route` placeholders, as in v1.
- **Income period history / commission / settlement**, `cargos.created_at`, `Cargo.price` → `Numeric`.
- **Chart.js or any client-side chart library**, `<canvas>`, a new CDN, font, image asset or JS file.
- Changing `templates/base.html`, `templates/dashboard.html`, `templates/driver/**`,
  `templates/shipper/**`, `templates/admin/documents.html`, `app/auth/**`, `app/api/**`,
  `app/schemas.py`, `requirements.txt`, or the legacy `POST /api/bookings`.

## 4. Related documents

- `docs/SPEC-admin-dashboard.md` — v1 admin screen; **superseded by this SPEC**.
- `docs/PLAN-admin-dashboard-v2.md` — phases, tests, migration checks, QA matrix (this change).
- `docs/adr/011-admin-dashboard-v2-system-log-and-user-status.md` — **new, required** (C4/C5/D3).
- `docs/SPEC-shipper-dashboard.md` — sidebar shell, chips, placeholder convention reused here.
- `docs/SPEC-dashboard-v2.md` — formatters, timezone and test conventions reused here.
- `docs/SPEC-registration-v2.md` §10 — navy/yellow/white tokens, Vazirmatn, pinned Tailwind 3.4.17.
- `docs/adr/005-cargo-booking-concurrency.md` — `Booking.confirmed` / `completed`; the only
  delivered signal. No `completed_at` column exists.
- `docs/adr/006-driver-documents-and-cargo-api.md` — `driver_documents.status`, `reviewed_at`.
- `docs/adr/007-registration-v2-user-model.md` — `users` shape (`created_at` exists).
- `docs/adr/008`, `009`, `010` — wallet/indexes/complaints decisions that this SPEC builds on.
- `docs/SRS.md` — FR-9 (admin can view all users/cargos/bookings), C5 (ADR for model changes).
- `AGENTS.md` — approved SPEC + PLAN gate, TDD, PostgreSQL concurrency rule, ADR for model changes.

## 5. Constraint conflicts — read before approving

| # | Mockup requirement | Reality in the code today | Resolution |
|---|---|---|---|
| **C1** | Growth `+12 %`, `+8 %`, `+6 %`, `+10 %` on all four cards | `users.created_at` exists (so new shippers per period is real); `driver_documents.reviewed_at` exists (so newly verified drivers per period is real); `cargos` has **no `created_at`**; `bookings` has **no `completed_at`**, so delivered income has no period. | **D4**: growth is the trailing-30-day vs previous-30-day change for `shippers` and `active_drivers` (real percentages). `income` and `total_cargos` show the neutral `data-growth="unavailable"` «بدون مقایسه» chip. The mockup's four literals are never rendered. If the previous window is 0, the card falls back to the neutral chip (no division by zero, no "∞ %"). |
| **C2** | Sparkline on every card | Same as C1: two of the four metrics have no monthly history. | **D5**: a six-month mini bar sparkline for `shippers` and `active_drivers`; `income` and `total_cargos` render `data-sparkline="unavailable"` (a muted dash row + sr-only «بدون داده تاریخی»). No synthetic series. |
| **C3** | «روند فعالیت‌ها در ۶ ماه اخیر» | «Activity» has no single table. `bookings.created_at` and `users.created_at` are real dates; `cargos` has none; `system_logs.created_at` exists but is empty until a producer exists. | **D6**: the chart is a **grouped bar chart of the last six Jalali months** with two real series: «رزروها» (`bookings.created_at`) and «کاربران جدید» (`users.created_at`). Cargo counts and system-log counts are not charted (no date / no data). |
| **C4** | Donut «وضعیت کلی سیستم» over Active / Inactive / Pending users | `users` has **no `is_active`, `last_login` or status column**. There is no way to tell an inactive user today. | **D7 + ADR 011**: add `users.is_active BOOLEAN NOT NULL DEFAULT TRUE`. Segments, with precedence so they always sum to the user total: `inactive` = `is_active = false`; `pending` = `is_active = true` and the user has a `driver_documents` row with `status='pending'`; `active` = the rest. No write path (no user management yet), so until one exists `inactive` is 0 — a real, honest zero, not a fabricated slice. |
| **C5** | «آخرین فعالیت‌ها» with times like «۱۰ دقیقه پیش» | No activity/audit table, no write path, no relative-time formatter. | **D8 + ADR 011**: add `system_logs` (actor, action code, entity, message, `created_at`) and render the five newest with a relative-time label computed from an injectable `now`. **Read-only** in this change: tests insert rows directly, production shows an empty state. |
| **C6** | Message icon with a badge | No messages/support-inbox table exists. | **D11**: the badge is the real count of `complaints` with `status='open'`; the icon is labelled «پیام‌های کاربران» and the accessible name includes «شکایت باز», so the badge is never described as an unread message count. Hidden when 0. Its link is a placeholder (`/admin/complaints`), matching the sidebar item. |
| **C7** | Notification bell with a badge | No notifications table. | **D11**: the bell badge is the real count of `driver_documents.status='pending'` and the bell links to the **real** `/admin/documents`; accessible name «اعلان‌ها: N مدرک در انتظار بررسی». Hidden when 0. |
| **C8** | Header search bar | There is no global search: no `q` parameter, no search index. `/cargos` supports `origin`, `destination`, `min_weight`, `max_weight`, `min_price`, `max_price` and `status`. | **D11**: the search field is a real `GET /cargos` form with `status=all` carried in a hidden input and a text input named `origin`, labelled «جستجوی بار بر اساس مبدأ». It performs a real, existing filter. A global search is a follow-up; a decorative input that pretends to search is rejected. |
| **C9** | Sidebar item «مدیریت شرکت‌ها» (new) | There is no company table or company profile; `UserRole.CARRIER` users are the only "companies". | **D10**: the item exists as a placeholder (`href="#"`, `data-future-route="/admin/companies"`). No carrier count is invented for it; when a company entity exists it gets its own ADR. |
| **C10** | Ten sidebar destinations, «مدیریت مالی» renamed, complaints + support merged, «لاگ فعالیت‌ها» new | v1 has eight items and the existing tests assert exactly 8, with keys `complaints` and `support` and labels «درآمد و تسویه‌حساب» / «تنظیمات». | **D10/§16**: the sidebar becomes ten items with keys `dashboard`, `users`, `cargos`, `drivers`, `companies`, `reports`, `finance`, `complaints_support`, `settings`, `activity_log`; the `complaints`/`support` keys disappear (merged) and the labels change. The v1 nav test is updated in the same commit; no other test may be edited. |
| **C11** | «مدیریت سریع» grid of six icons/buttons | Only `/admin/documents` and `/cargos?status=all` exist as admin destinations. | **D9**: six tiles; two are real links (`/admin/documents`, `/cargos?status=all`), four are placeholders with `data-future-route` (`/admin/users`, `/admin/drivers`, `/admin/companies`, `/admin/reports`). No tile is a dead `<button>`. |
| **C12** | Footer with app version, date and time | No version constant exists in `app/config.py`; the page has no clock in the browser (no JS). | **D12**: add `APP_VERSION` to `app/config.py` (env-overridable, default `0.1.0`). The date/time are the **render-time** Tehran values, captioned «زمان نمایش صفحه» — not a live ticking clock. A live clock would need JavaScript, which this page forbids. |
| **C13** | Header spans the full page width above the sidebar | `templates/layouts/app_shell_sidebar.html` (shared with the shipper page) places `app_header` inside the content column, so the sidebar starts above the header. | **D2 option A (recommended)**: keep the shared layout and render the navy header inside the content column, immediately above `main`, with the sidebar full-height on the right. Extending the shared layout with a full-width header block (option B) changes a shipper template and is **not** part of this change. |
| **C14** | «درآمد کل سیستم» | No payments/settlement/commission table and no `completed_at`; income is gross delivered freight value (`SUM(Cargo.price)` where a `completed` booking exists). | Kept from v1 (`D4`): the value stays the gross delivered sum, captioned «ارزش ناخالص بارهای تحویل‌شده», and its growth stays neutral. Relabelling it as platform revenue is rejected. |
| **C15** | Six-month buckets and relative times | Timestamps are naive UTC; the app uses a fixed `+03:30` Tehran offset (no `tzdata` on this Windows host). Jalali conversion exists only as `_gregorian_to_jalali()` in `app/pages/dashboard.py`. | **D6/D8/D13**: bucket by Tehran month in Python and derive the Jalali `(year, month)` from the existing `_gregorian_to_jalali()` helper imported from `app/pages/dashboard.py` (no new dependency, no duplicated calendar). Relative times are computed in Python from the injected `now`. |
| **C16** | Truck image, avatar, icons | No image assets or static directory. | Kept from v1: the truck is an inline SVG (`aria-hidden`), the avatar is `initials()`, every icon is an inline 24 px stroke SVG. |
| **C17** | v1 admin structure (status bar, weekly chart, pending card) | Four v1 groups are replaced: the bottom status bar (C: replaced by the footer), the seven-day weekly chart (replaced by the six-month chart), the pending-approvals card (replaced by the quick grid + bell badge) and the four «بدون مقایسه» chips (two become real percentages). | **§16**: the exact v1 tests that pin those structures are listed and rewritten. Driver, shipper, auth, concurrency and registration tests are untouched. |

## 6. Decisions

### D1 — Route and role scope (unchanged)

| Visitor | `GET /dashboard` |
|---|---|
| `admin` | the v2 screen in this SPEC, `200` |
| `driver` | unchanged driver v2 |
| `shipper` | unchanged shipper v2 |
| `carrier` | unchanged v1 hub |
| anonymous | unchanged v1 anonymous view, `200` |

Same path, same method, same status code; the admin branch stays ahead of the v1 fallback in
`app/main.py::dashboard`. No new route, no redirect change, no query-scope parameter. Global
aggregates are authorised by the role alone.

### D2 — Layout and shell

`templates/admin/dashboard.html` keeps extending `templates/layouts/app_shell_sidebar.html`:

```
[data-shell-grid]
├── aside[data-sidebar]            (right, navy, 10 nav items + logout)
└── content column
    ├── header[data-admin-header]  (navy: truck, search, messages, bell, name, role, avatar)
    ├── main  (canvas #f3f4f6)
    │   ├── stats row (4 cards: growth chip + sparkline)
    │   ├── grid lg:grid-cols-3  → six-month chart (2) + donut (1)
    │   └── grid lg:grid-cols-2  → activity feed | quick management
    └── footer[data-admin-footer]  (app_version, date, time)   ← app_footer block
```

The header stays inside the content column (C13 option A). `main` remains `flex-1` so the footer
sits at the bottom of the column. The `{% block app_footer %}` hook added by v1 is reused; **no shared
layout file is modified**.

### D3 — Schema: ADR 011 (required before coding)

`docs/adr/011-admin-dashboard-v2-system-log-and-user-status.md` must be accepted before Phase 2.

| Change | Table | Why |
|---|---|---|
| `SystemLog` model + `system_logs` table | new | activity feed (C5) |
| `ix_system_logs_created_at` | `system_logs(created_at)` | latest-five ordering |
| `users.is_active` (`BOOLEAN NOT NULL DEFAULT TRUE`) | `users` | donut active/inactive (C4) |
| `ix_users_created_at` | `users(created_at)` | six-month «کاربران جدید» series and shipper growth |

`system_logs` shape (read-only in this change):

| Column | Type | Rules |
|---|---|---|
| `id` | integer PK | |
| `actor_id` | FK `users.id`, nullable, `ON DELETE SET NULL` | who acted; `NULL` renders «سامانه» |
| `action` | `String(50)`, not null | machine code, e.g. `document.approved`; mapped to a Persian label, unknown codes render escaped as-is |
| `entity_type` | `String(30)`, nullable | `driver`, `cargo`, `complaint`, … (label map with a neutral fallback) |
| `entity_id` | `Integer`, nullable | target row id; never rendered as a link (no detail routes) |
| `message` | `String(300)`, nullable | pre-formatted Persian summary, escaped on render |
| `created_at` | `DateTime`, not null, default `utcnow` | relative time + ordering |

No other column, table, constraint or type changes. `Cargo.price` stays `Float`; no
`cargos.created_at`; no `bookings.completed_at`; no notifications/messages table.

### D4 — Statistics and growth

All values global, read-only, one service call. Window = the **trailing 30 days** ending at `now`
(Tehran) versus the **preceding 30 days**.

| Card | `data-stat` | Value | Growth source | Growth |
|---|---|---|---|---|
| «درآمد کل سیستم» | `income` | `SUM(Cargo.price)` over cargos with a `completed` booking (correlated `EXISTS`, no double count) | none (`bookings` has no `completed_at`) | `unavailable` — «بدون مقایسه» |
| «کل بارها» | `total_cargos` | `COUNT(*)` over all cargos | none (`cargos` has no `created_at`) | `unavailable` — «بدون مقایسه» |
| «رانندگان فعال» | `active_drivers` | drivers with both a `license` and a `national_id` document `approved` | drivers whose **verification instant** (`MAX(reviewed_at)` over their two approved documents) falls in the window | real `(cur-prev)/prev` |
| «صاحبان بار» | `shippers` | `COUNT(*)` of `users WHERE role='shipper'` | `users.created_at` for `role='shipper'` in the window | real `(cur-prev)/prev` |

Growth rendering:

- `data-growth="up|down|flat"` plus a visible signed percentage with Persian digits (e.g. «۱۲٪+» —
  sign first for RTL) and an arrow glyph `aria-hidden`; an `sr-only` sentence reads
  «نسبت به ۳۰ روز قبل: ۱۲٪ افزایش».
- `data-growth="unavailable"` for `income` and `total_cargos`: muted «بدون مقایسه», no number, no arrow.
- If the previous window count is `0`, the card renders `unavailable` (a division by zero or an
  "infinite growth" badge would be dishonest). `0 → 0` is `flat` «بدون تغییر».
- Percentages are integers rounded half-up; the exact counts are also emitted as
  `data-growth-current` / `data-growth-previous` for tests.
- No percentage is fabricated, seeded or hard-coded; the mockup's `+12/+8/+6/+10` never appear.

### D5 — Sparklines

- `shippers`: six buckets (last six Jalali months) of `users.created_at` where `role='shipper'`.
- `active_drivers`: six buckets of driver verification instants (D4).
- `income` / `total_cargos`: `data-sparkline="unavailable"` (muted dashed baseline, `aria-hidden`,
  sr-only «بدون داده تاریخی») — no synthetic curve.
- Rendering: a tiny CSS bar row (six `span[data-sparkline-bar]` items with server-side integer heights,
  minimum 4 % for a non-zero value, max 0 → empty row). `aria-hidden="true"`; the value and the growth
  chip carry the meaning. No `<canvas>`, no SVG path, no JS.

### D6 — Six-month grouped bar chart

- **Window**: the current Jalali month and the five preceding months (six buckets), computed in
  Python from the injected `now`; labels are Jalali month names (فروردین…اسفند) and years only in the
  hidden table.
- **Series** (both real): «رزروها» = `bookings.created_at` count; «کاربران جدید» = `users.created_at`
  count. No cargo series (no date), no log series (no writer).
- **Queries**: one bounded query per series over `>= window_start_utc`, bucketed in Python. No SQL
  date function (SQLite/PostgreSQL differ), no per-month query, no N+1.
- **Rendering**: CSS grouped bars (navy = bookings, yellow = users) with server-side integer heights;
  legend with text labels; a visually hidden `<table data-months-table>` repeats every number; a
  visible summary `data-months-total`. `aria-hidden` plot. No `<canvas>`, no chart library.
- **Empty state**: when both series are zero, `data-months-empty` «در شش ماه گذشته فعالیتی ثبت نشده
  است.» replaces the plot; the table and totals remain.

### D7 — System-status donut

- Segments (precedence, mutually exclusive, sum = all users):
  1. `inactive` — `users.is_active = false`;
  2. `pending` — `is_active = true` **and** the user has at least one `driver_documents` row with
     `status='pending'`;
  3. `active` — every remaining user.
- Rendering: inline SVG donut (`stroke-dasharray` on three circles, no JS), centre shows the total user
  count with the caption «کاربر»; legend rows `data-status-segment="active|inactive|pending"` each with
  a swatch, Persian label («فعال» / «غیرفعال» / «در انتظار»), the count and the percentage.
- Accessibility: the SVG is `aria-hidden`; a visually hidden list repeats label + count + percentage.
- All-zero state (empty database): the donut renders the neutral track with «کاربری ثبت نشده است.»
- Because no screen flips `is_active` yet, `inactive` is expected to be 0 in production today; the
  page does not substitute another meaning for it (C4).

### D8 — Activity feed

- Five newest `system_logs` by `(created_at DESC, id DESC)`, joined to `users` for the actor name.
- Each row `data-activity-row="{id}"` shows: action label (map: `document.approved` →
  «تأیید مدرک», `document.rejected` → «رد مدرک», `user.registered` → «ثبت‌نام کاربر»,
  `cargo.created` → «ثبت بار», `booking.completed` → «تکمیل سفر», `complaint.created` →
  «ثبت شکایت»; unknown → the escaped raw code), the entity label when present, the actor name
  («سامانه» when `actor_id` is `NULL`), the optional `message` (escaped) and the **relative time**.
- Relative time from `now` (injectable): `< 1 min` «همین حالا»; `< 60 min` «N دقیقه پیش»;
  `< 24 h` «N ساعت پیش»; `< 30 d` «N روز پیش»; otherwise the Jalali date. Future timestamps clamp to
  «همین حالا». `datetime` attributes carry the ISO value for tests.
- Empty state `data-activities-empty`: «فعالیتی ثبت نشده است.» No fake rows, no seed.
- No write path in this change; a follow-up wires producers.

### D9 — Quick management grid

`section[data-quick-management]` white card, `grid grid-cols-2 gap-3 sm:grid-cols-3`, six tiles
`a[data-quick-action]` (icon + label, min 44 px, focus ring):

| # | `data-quick-action` | Label | Destination | Real? |
|---|---|---|---|---|
| 1 | `documents` | بررسی مدارک | `/admin/documents` (+ pending count badge) | yes |
| 2 | `cargos` | مدیریت بارها | `/cargos?status=all` | yes |
| 3 | `users` | مدیریت کاربران | `#` + `data-future-route="/admin/users"` | no |
| 4 | `drivers` | مدیریت رانندگان | `#` + `data-future-route="/admin/drivers"` | no |
| 5 | `companies` | مدیریت شرکت‌ها | `#` + `data-future-route="/admin/companies"` | no |
| 6 | `reports` | گزارش‌ها | `#` + `data-future-route="/admin/reports"` | no |

### D10 — Sidebar (ten items)

`aside[data-sidebar]` keeps its v1 classes, brand (`data-brand="smart-freight"`, inline truck SVG,
«باربر هوشمند») and `data-panel-label` «پنل مدیریت».

| # | `data-nav-key` | Label | `href` | Real? |
|---|---|---|---|---|
| 1 | `dashboard` | داشبورد | `/dashboard` | yes; `aria-current="page"`, yellow active |
| 2 | `users` | مدیریت کاربران | `#` + `/admin/users` | no |
| 3 | `cargos` | مدیریت بارها | `/cargos?status=all` | yes |
| 4 | `drivers` | مدیریت رانندگان | `#` + `/admin/drivers` | no |
| 5 | `companies` | مدیریت شرکت‌ها | `#` + `/admin/companies` | no (C9) |
| 6 | `reports` | گزارش‌ها | `#` + `/admin/reports` | no |
| 7 | `finance` | مدیریت مالی | `#` + `/admin/finance` | no (renamed from «درآمد و تسویه‌حساب») |
| 8 | `complaints_support` | شکایات و پشتیبانی | `#` + `/admin/complaints` | no (merged; `support` key retired, `/support/live` remains the quick-support placeholder in the footer-free design only if approved — see D12) |
| 9 | `settings` | تنظیمات سیستم | `#` + `/admin/settings` | no (label extended) |
| 10 | `activity_log` | لاگ فعالیت‌ها | `#` + `/admin/activity` | no (new) |
| — | logout | خروج | `<form method="post" action="/auth/logout">` | yes, exactly one |

- Ten `data-nav-key` items, in this order, each with visible text, an `aria-hidden` icon and ≥ 44 px
  height; placeholders keep `href="#"`, `data-future-route`, normal focus order, no `tabindex="-1"`.
- Below `lg` the same `<aside>` is a horizontally scrollable strip above the header (v1 behaviour);
  brand and panel label stay hidden below `lg`.
- The sidebar scrolls independently on `lg` (ten items + logout must fit 720 px height; `overflow-y-auto`
  is already present).

### D11 — Header

`header[data-admin-header]` navy, inside the content column:

- **Truck**: the v1 inline SVG (`aria-hidden`), hidden below `sm`.
- **Search** (C8): `<form role="search" method="get" action="/cargos" data-admin-search>` with a
  hidden `status=all`, a text `<input type="search" name="origin" maxlength="200">` labelled
  «جستجوی بار بر اساس مبدأ» and a visible submit button «جستجو». Real filter, no JS. On `< sm` the
  field collapses to an icon-sized button that still submits an empty form.
- **Messages** `a[data-header-messages]`: envelope SVG, badge `data-badge="open-complaints"` with the
  count of `complaints.status='open'`; hidden when 0 (`hidden` attribute, not just opacity). Accessible
  name «پیام‌های کاربران: N شکایت باز»; `href="#"` + `data-future-route="/admin/complaints"` (C6).
- **Bell** `a[data-notification-bell]`: badge `data-badge="pending-documents"` with the pending
  document count; hidden when 0. `href="/admin/documents"` (real). Accessible name
  «اعلان‌ها: N مدرک در انتظار بررسی» (C7). The `<a>` also carries `data-notification-count="{n}"`.
- **Identity**: `h1` «سلام، {name}» (the page's only `h1`), role pill `data-role-badge`
  «مدیر سیستم» (orange tokens kept), and the initials avatar `data-avatar` (44 px, yellow ring).
  The admin phone and every other PII stay absent.
- The Jalali date moves to the footer (D12); the header no longer shows it.
- Order in the DOM: truck → search → messages → bell → identity. On `< sm` the header wraps into two
  rows (identity first is **not** required; DOM order is preserved).

### D12 — Footer (replaces the v1 status bar)

`footer[data-admin-footer]` navy, rendered in the `app_footer` block:

- left group: `data-app-version` «نسخه ۰.۱.۰» from `settings.APP_VERSION` (added to `app/config.py`,
  env `APP_VERSION`, default `0.1.0`; formatting through `to_persian`);
- middle group: `data-footer-date` Jalali date and `data-footer-time` Tehran `HH:MM` (Persian digits),
  captioned with `sr-only` «زمان نمایش صفحه» — a static render-time clock, not a live one (C12);
- right group: `<a href="/health">بررسی سلامت</a>` and `data-system-status="online"` «وضعیت سامانه:
  آنلاین» carried over from v1 (a served-request label, not a monitor), plus the placeholder
  «پشتیبانی آنلاین» link `data-cta="support"` `data-future-route="/support/live"`.
- The v1 `_status_bar.html` partial is **deleted**; its bell moves to the header, its support CTA and
  health link move here. The retired `complaints`/`support` nav keys are covered in D10.

### D13 — Formatting, escaping, timezone

- Reuse `format_toman`, `format_number`, `format_jalali`, `to_persian`, `initials` from
  `app/pages/dashboard.py`; import `_gregorian_to_jalali` from the same module for Jalali month
  bucketing (no duplicated calendar, no new dependency).
- Money: `Decimal(str(value or 0))` before `format_toman`. Counts: `format_number`. Percentages:
  integer, Persian digits, explicit sign and `data-growth`.
- Every user-supplied string (`system_logs.message`, `users.name`, complaint/cargo text) is escaped;
  `|safe` is forbidden. Bar heights, donut offsets and relative-time strings are assembled from
  integers/fixed labels only.
- Fixed Tehran offset `+03:30`; `now` is injectable end-to-end (`admin_dashboard(db, now=...)`,
  `admin_dashboard_context(..., now=...)`) so tests can pin the month window, the 30-day windows and
  the relative times.

### D14 — Test strategy and existing-test updates

- The v2 tests extend `tests/test_admin_dashboard.py` (no new file); v1 tests that pin replaced
  structures are rewritten in the same commit (§16).
- Global aggregates on the session-scoped PostgreSQL schema are asserted as **deltas**; growth and
  sparkline maths are asserted through the service with a pinned `now` and seeded `created_at` /
  `reviewed_at` values; empty states are produced by pinning `now` to a month with no data or by
  stubbing the service summary.
- No absolute total is asserted; no test deletes production rows; no assertion is weakened.
- Protected tests stay byte-identical: `tests/test_auth.py`, `tests/test_booking_concurrency.py`,
  `tests/test_cargo_concurrency.py`, `tests/test_registration_*.py`, and every driver/shipper test
  (except the admin guards inside `tests/test_dashboard_v2.py`,
  `tests/test_shipper_dashboard.py` and `tests/test_ui_templates.py`, which already treat admin as a
  non-v1 role and keep working).

### D15 — Performance

- One `admin_dashboard()` call and one session per request; bounded queries only:
  role counts (reused), cargo total, delivered income, verified drivers, pending documents,
  open complaints count, users by status (donut), six-month bookings, six-month new users, shipper
  growth windows, driver verification windows, five system logs, five complaints, five recent cargos.
  No per-row query, no `SELECT *`, no unbounded scan.
- New indexes only from ADR 011: `ix_users_created_at`, `ix_system_logs_created_at`. The month windows
  are range-bounded; counts are aggregates over bounded tables.
- Six-month and 30-day bucketing happens in Python after one range query per series.

### D16 — Rollback

Presentation plus the additive ADR 011 schema. Revert app/template/test commits; on a scratch DB run
`alembic downgrade -1` to drop `system_logs`, its index, `ix_users_created_at` and `users.is_active`
(existing `users` rows keep their data; the flag is dropped, the default is by definition `true`).
Log rows are new data and are dropped by the downgrade. A DB-first rollback is safe because the v1 app
ignores the new objects (and keeps working after `is_active` gains its default).

### D17 — Out of scope / follow-ups

System-log writers (login, document review, booking, complaint), `is_active` toggling and user
management, company entity and page, global search, messages/notifications inboxes and their real
badges, cargo `created_at`, income period history / `completed_at`, `Cargo.price` → `Numeric`,
chart libraries, dark mode, a dashboard auth gate, pagination of the activity feed.

## 7. Page structure

```
GET /dashboard  (role == admin)
└── layouts/app_shell_sidebar.html
    ├── aside[data-sidebar]  (navy, right on lg, strip below lg)
    │   ├── brand (data-brand="smart-freight") + «پنل مدیریت»
    │   ├── nav[aria-label="ناوبری مدیریت"] — 10 × data-nav-key
    │   └── form[action="/auth/logout"] > button[data-sidebar-logout] «خروج»
    └── content column
        ├── header[data-admin-header]: truck | search | messages(badge) | bell(badge) | h1 + role + avatar
        ├── main (#f3f4f6, max-w-6xl)
        │   ├── section[data-stats-row] — 4 × article[data-stat] (value, growth chip, sparkline)
        │   ├── grid lg:grid-cols-3 → section[data-months-chart] (2) + section[data-status-donut] (1)
        │   └── grid lg:grid-cols-2 → section[data-recent-activities] | section[data-quick-management]
        └── footer[data-admin-footer] — version | date + time | health + support
```

One `h1` per page (header greeting). Section titles are `h2`; row titles are `h3`.

## 8. Visual tokens

v1 tokens are kept (navy `#0a192f`, elevated `#112240`, yellow `#fbbf24` / hover `#fcd34d`, canvas
`#f3f4f6`, white cards `rounded-2xl border border-slate-200 shadow-sm`, emerald `#10b981`, amber, red,
slate scale, inline 24 px stroke icons). Additions:

| Token | Value | Use |
|---|---|---|
| Badge red | `bg-red-500 text-white text-[10px] rounded-full min-w-5 h-5 grid place-items-center` | message/bell counts (> 9 renders «۹+») |
| Growth up | `text-emerald-700 bg-emerald-50 border-emerald-200` | positive growth chip |
| Growth down | `text-red-700 bg-red-50 border-red-200` | negative growth chip |
| Growth neutral | `text-slate-500 bg-slate-50 border-slate-200` | flat / unavailable chip |
| Donut active | `#10b981` | active users arc |
| Donut pending | `#f59e0b` | pending users arc |
| Donut inactive | `#94a3b8` | inactive users arc |
| Chart bookings | navy `#0a192f` | six-month series 1 |
| Chart users | yellow `#fbbf24` | six-month series 2 |

No violet/pink/`from-purple-*`, no background gradients (the donut is stroked SVG arcs), no
`rounded-3xl`. Contrast: badge white on `#ef4444` ≥ 4.5:1; chip text AA on its tint; legend labels
are text next to swatches, never colour alone.

## 9. Component contracts

### 9.1 Header

`header[data-admin-header] class="bg-[#0a192f] text-white"`; inner
`mx-auto flex max-w-6xl flex-col gap-3 px-4 py-3 lg:flex-row lg:items-center lg:justify-between lg:px-6`.
Required hooks: `data-admin-header`, `data-admin-search` (with `role="search"`), `name="origin"`,
hidden `status=all`, `data-header-messages` + `data-badge="open-complaints"`,
`data-notification-bell` + `data-badge="pending-documents"` + `data-notification-count`,
`data-role-badge`, `data-avatar`, exactly one `h1`. No phone, no date, no badge when the count is 0.

### 9.2 Sidebar

Unchanged classes from v1 §9.1; ten `data-nav-key` links in D10 order; labels as D10; the active
«داشبورد» item keeps `bg-[#fbbf24] text-[#0a192f] font-bold aria-current="page"`; exactly one logout
form. New icons: drivers (steering wheel), companies (building), activity log (list/pulse).

### 9.3 Stats row

`section[data-stats-row] grid grid-cols-2 gap-3 lg:grid-cols-4`; each card
`article[data-stat="income|total_cargos|active_drivers|shippers"]`:
yellow icon tile, `p[data-stat-value]`, label, caption, growth chip
`span[data-growth]` (+ `data-growth-current` / `data-growth-previous` on the same element) and the
sparkline row `div[data-sparkline="series|unavailable"]` with six `span[data-sparkline-bar]`.
Captions: income «ارزش ناخالص بارهای تحویل‌شده»، total cargos «همه وضعیت‌ها»، active drivers
«تأییدشده»، shippers «ثبت‌نام‌شده». Growth chip text for real values: «۱۲٪+» / «۵٪−» / «بدون تغییر»;
for unavailable: «بدون مقایسه».

### 9.4 Six-month chart

`section[data-months-chart]` white card: `h2` «روند فعالیت‌ها در ۶ ماه اخیر», subtitle «۶ ماه اخیر —
رزروها و کاربران جدید», legend (navy «رزروها», yellow «کاربران جدید»), plot
`div[data-months-plot]` with `tabindex="0"`, `aria-label`, six `div[data-month="{jalali_label}"]`
groups each holding two bars (`data-month-bookings`, `data-month-users`) with server-side heights and
a visible month label; hidden `table[data-months-table]`; visible `p[data-months-total]`; zero state
`div[data-months-empty]`. No `<canvas>`, no `<script>`, no library.

### 9.5 Donut

`section[data-status-donut]` white card: `h2` «وضعیت کلی سیستم», inline SVG
`svg[data-donut]` (`aria-hidden`) with three `circle` arcs sized by `stroke-dasharray`, centre total
and «کاربر»; legend `ul` with three `li[data-status-segment="active|inactive|pending"]` carrying
swatch, label, count (Persian digits) and percentage; `sr-only` list repeats the same numbers;
empty state `data-users-empty` «کاربری ثبت نشده است.»

### 9.6 Activity feed

`section[data-recent-activities]` white card: `h2` «آخرین فعالیت‌ها», link «همه فعالیت‌ها» →
`#` + `data-future-route="/admin/activity"`; five
`article[data-activity-row="{id}"]` rows: icon, action label `h3`, entity label, actor name, optional
message, `<time datetime="…">` relative label (Persian digits); empty
`div[data-activities-empty]` «فعالیتی ثبت نشده است.»

### 9.7 Quick management

`section[data-quick-management]` white card: `h2` «مدیریت سریع`,
`div grid grid-cols-2 gap-3 sm:grid-cols-3` with the six `a[data-quick-action]` tiles of D9 (icon +
label, `min-h-11`, focus ring); the documents tile carries `data-quick-badge` with the pending count
and no badge when 0.

### 9.8 Footer

`footer[data-admin-footer]` navy: inner
`mx-auto flex max-w-6xl flex-col gap-2 px-4 py-3 text-xs sm:flex-row sm:items-center
sm:justify-between lg:px-6`; `data-app-version` (with `sr-only` «نسخه برنامه»), `data-footer-date`,
`data-footer-time`; right group `data-system-status="online"` + `/health` link + `data-cta="support"`.
One row on `sm+`, wrapping on mobile, never fixed.

## 10. Data and queries

### 10.1 Models (ADR 011)

`system_logs` (new), `users.is_active` (new column, default `true`), `ix_users_created_at`,
`ix_system_logs_created_at`. Nothing else changes.

### 10.2 Service — extend `admin_dashboard()` in `app/services/dashboard_service.py`

The driver/shipper functions stay byte-identical. New/extended dataclasses:

```python
@dataclass(frozen=True)
class Growth:
    current: int
    previous: int
    percent: int | None        # None = unavailable (no history source or previous == 0)
    direction: str             # "up" | "down" | "flat" | "unavailable"

@dataclass(frozen=True)
class StatCard:
    key: str                   # income | total_cargos | active_drivers | shippers
    growth: Growth
    sparkline: tuple[int, ...] | None   # None = unavailable

@dataclass(frozen=True)
class MonthPoint:
    label: str                 # Jalali month name
    year: int
    month: int
    bookings: int
    users: int

@dataclass(frozen=True)
class StatusSplit:
    active: int
    inactive: int
    pending: int
    total: int

@dataclass(frozen=True)
class ActivityRow:
    id: int
    action: str
    entity_type: str | None
    actor: str | None
    message: str | None
    created_at: datetime
```

`AdminDashboardSummary` gains `cards`, `months`, `status_split`, `activities`, `open_complaints`,
`app_version_source` (or the page reads `settings.APP_VERSION` directly); the v1 fields
(`stats`, `pending_documents`, `complaints`, `recent_cargos`) stay, `weekly` is **removed** because the
six-month chart replaces it.

Query list (all bounded, read-only):

1. `SELECT role, COUNT(*) FROM users GROUP BY role` → role counts (shippers card, donor of totals);
2. `SELECT COUNT(*) FROM cargos` → total cargos;
3. `SELECT COALESCE(SUM(price),0) FROM cargos WHERE EXISTS (completed booking)` → income;
4. verified drivers via `GROUP BY driver_id HAVING COUNT(DISTINCT doc_type)=2` over approved docs,
   with `MAX(reviewed_at)` as the verification instant;
5. `SELECT COUNT(*) FROM driver_documents WHERE status='pending'` → bell badge / quick badge;
6. `SELECT COUNT(*) FROM complaints WHERE status='open'` → messages badge;
7. user status counts (`is_active` + pending-document `EXISTS`) → donut, three integers with the D7
   precedence (one query using `CASE`, or one aggregate per segment — no per-row query);
8. one range query over `bookings.created_at >= window_start` for the six-month bookings series;
9. one range query over `users.created_at >= window_start` for the six-month new-users series;
10. shipper growth: two counts from `users.created_at` (current/previous 30-day windows);
11. driver growth: two counts of verification instants in the same windows (reuses query 4's rows);
12. five newest `system_logs` joined to `users`;
13. five newest `complaints` (v1);
14. five newest cargos with derived bucket (v1).

`now` (Tehran-aware, default `datetime.now(TEHRAN_TZ)`) drives the 30-day windows, the six-month
window and the relative times. Windows are half-open `[start, end)` on naive-UTC values.

### 10.3 Page context — `app/pages/admin_dashboard.py`

Adds `growth_chip()` (sign, arrow `aria-hidden`, sr-only sentence), `sparkline_bars()` (integer
heights), `month_label()` (Jalali month names), `donut_segments()` (dash offsets that sum to the
circumference), `relative_time()` (D8 buckets) and `action_label()` / `entity_label()` maps. The
template performs no arithmetic.

## 11. Route contract

| Method | Path | Roles | Behaviour |
|---|---|---|---|
| GET | `/dashboard` | all (public) | `admin` → v2 screen, `200`; driver/shipper/carrier/anonymous unchanged |
| GET | `/cargos?status=all&origin=…` | admin | unchanged list; the header search submits here |
| GET | `/admin/documents` | admin | unchanged; bell and quick tile link here |
| GET | `/health` | public | unchanged; footer link |
| POST | `/auth/logout` | unchanged | `302` → `/auth/login` |

No new route, no redirect change, no status-code change.

## 12. Accessibility

- One `h1` (header greeting); `h2` per section; `h3` per row; DOM order sidebar → header → main →
  footer.
- Landmarks: `aside` + `nav[aria-label="ناوبری مدیریت"]`, `header`, `main`, `footer`; each section
  `aria-labelledby` its `h2`.
- Badges always pair with an accessible name that names the counted thing («شکایت باز» /
  «مدرک در انتظار بررسی»); the badge is not the only signal and is `hidden` at 0.
- Charts: plots are `aria-hidden`; the hidden tables/lists and the visible totals carry every number;
  the donut exports label + count + percentage as text; the month plot's scroll container is focusable
  with a visible label.
- Growth: arrow is decorative; the sign and the sr-only sentence carry the meaning; `+` is not the only
  difference between up and down.
- Search: `role="search"`, a visible `<label>` (or `aria-label`), visible submit button.
- Focus ring `focus-visible:ring-2` yellow on light surfaces, white inside navy; never white on white.
  Hit targets ≥ 44×44 px (nav, logout, header icon buttons, quick tiles, support, health).
- JavaScript disabled: layout, charts, donut, feed, search form and logout all work; the only external
  script remains the pinned Tailwind CDN.

## 13. Responsive acceptance

| Width | Expected |
|---|---|
| 320 px | no sidebar column; nav strip scrolls; header wraps (search above icons/identity); stats 1×4→2×2; chart scrolls inside its card; donut and legend stack; feed/quick stack; footer wraps; `scrollWidth == clientWidth` |
| 390 / 430 px | same with breathing room; badges stay inside the header row; no clipping |
| 768 px | stats 2×2; chart full width; donut full width; feed/quick stack |
| 1024 px | sidebar 288 px on the right, sticky; header in-content; chart 2/3 + donut 1/3; feed/quick 1/1 |
| 1440 px | content capped `max-w-6xl`, centered; sidebar unchanged |
| 200 % zoom | effective width below `lg`; strip layout; no overlap |

## 14. Security and privacy

- The v2 branch renders only for an authenticated `admin`; no aggregate, badge count, user name or
  activity row is rendered for any other role or anonymous visitor.
- `system_logs.message` and every name are escaped; `|safe` is forbidden; no HTML from log data.
- No phone, national ID, plate, license, password, admin code, cookie, JWT or environment variable is
  rendered — the new elements (search, badges, feed, footer) add none.
- The search form posts nothing and writes nothing; it is a GET to an existing admin list.
- Global queries are authorised by the role; no user-supplied scope/id parameter.
- No new secret. `APP_VERSION` is public and non-sensitive.

## 15. Acceptance criteria

- **AC-1** An admin's `GET /dashboard` returns `200` from the sidebar shell with the navy header,
  `#f3f4f6` canvas, white rounded cards, yellow accents, Vazirmatn, RTL and one Tailwind script.
- **AC-2** The header contains the truck SVG, a working search form (GET `/cargos`, `status=all`,
  `origin`), a message icon with a real open-complaints badge, a bell with a real pending-document
  badge linking `/admin/documents`, the name, the «مدیر سیستم» pill and the avatar; badges are hidden
  at 0; no phone and no date in the header.
- **AC-3** The sidebar has exactly ten `data-nav-key` items in the D10 order with the D10 labels;
  `dashboard` is active; `cargos` is real; the other eight are placeholders with
  `data-future-route`; exactly one logout form.
- **AC-4** The four cards show real values; `shippers` and `active_drivers` show a computed
  percentage with direction, current/previous counts and `data-growth`; `income` and `total_cargos`
  show `data-growth="unavailable"` and «بدون مقایسه»; no `+12/+8/+6/+10` literal exists.
- **AC-5** Sparklines render six bars for `shippers` and `active_drivers` and
  `data-sparkline="unavailable"` for the other two; no synthetic data.
- **AC-6** The six-month chart has six Jalali months and two real series from `bookings.created_at`
  and `users.created_at`, CSS-only, with a hidden table, a visible total and a zero state.
- **AC-7** The donut splits all users into active / inactive / pending (D7 precedence) with counts and
  percentages that sum to the total; it renders an empty state on an empty database; no fabricated
  inactive slice.
- **AC-8** The activity feed shows the five newest `system_logs` with action/entity labels, actor,
  escaped message and a correct relative time for the pinned `now`, or the empty state; no fake rows.
- **AC-9** The quick-management grid has six tiles, two real links, four placeholders, and the
  documents tile shows the real pending count.
- **AC-10** The footer shows `APP_VERSION`, the Jalali date and the Tehran time (captioned as the
  render time), the online label, the `/health` link and the support placeholder.
- **AC-11** ADR 011 is accepted; `system_logs`, `users.is_active`, `ix_users_created_at` and
  `ix_system_logs_created_at` exist; `upgrade → check → downgrade -1 → upgrade → check` is clean on
  scratch PostgreSQL and on the dev SQLite DB; no other schema change.
- **AC-12** Driver, shipper, carrier and anonymous `GET /dashboard` responses are unchanged; the
  documented v1 admin tests are rewritten; every other test is unmodified and green.
- **AC-13** New tests GREEN on PostgreSQL and SQLite; full PG suite green; SQLite has 0 failures;
  `tests/test_booking_concurrency.py` passes ×3; `test_auth.py` and `test_registration_*` unmodified.
- **AC-14** No new dependency, font, CDN, image asset or JS file; the protected files in §3 are
  untouched.
- **AC-15** No horizontal page scroll at 320/360/390/768/1024/1440 px; 200 % zoom has no overlap; the
  page works with JavaScript disabled.

## 16. Test-suite impact

Baseline: **331 passed** (PostgreSQL), **189 passed / 142 skipped / 0 failed** (SQLite); Alembic head
`8f1d2c4b6e70`.

### Existing v1 admin tests that must change (same commit)

| File / test | v1 assertion | v2 change |
|---|---|---|
| `tests/test_admin_dashboard.py::test_admin_sidebar_nav_items_and_active_state` | 8 `data-nav-key`, keys/labels incl. `complaints` + `support`, labels «درآمد و تسویه‌حساب» / «تنظیمات» | 10 items, D10 keys/labels/order; `complaints_support`, `drivers`, `companies`, `activity_log`; support key removed |
| `…::test_admin_header_identity_date_and_bell` | date in the header; bell has **no** count | date moves to the footer; bell now has `data-badge="pending-documents"` + `data-notification-count`; add search form and message badge |
| `…::test_stats_row_has_four_real_cards` | four cards, growth slot `unavailable` on all | add growth chip + sparkline hooks; `shippers`/`active_drivers` growth is real |
| `…::test_income_is_delivered_sum_and_has_no_fabricated_growth` | no `%` anywhere in the stats | `%` is now expected on the two real cards; the assertion narrows to the income/total cards and to the absence of the mockup literals |
| `…::test_total_cargos_and_role_counts_are_real` | total + role counts | unchanged expectations, plus `total_cargos` growth stays `unavailable` |
| `…::test_active_drivers_counts_only_verified` | verified count | unchanged + real growth from `reviewed_at` |
| `…::test_pending_approvals_maps_to_documents` | `data-pending-approvals` card + CTA | cards replaced: assert the bell badge, the quick tile `/admin/documents` and its badge |
| `…::test_weekly_chart_has_seven_saturday_to_friday_groups`, `…uses_booking_dates_and_values`, `…zero_state`, `…is_css_only_and_accessible` | seven-day chart (`data-weekly-*`) | **replaced** by six-month chart tests (`data-months-*`); `_weekly_day` helper deleted |
| `…::test_recent_complaints_ordered_with_severity`, `…empty_state`, recent-cargo tests | v1 cards rendered in the grid | the v2 grid has no complaints or recent-cargos card; per **Q1** the data and these tests are kept against the service (option A) or removed with the fields (option B) |
| `…::test_admin_status_bar…` (line ≈629) | `data-admin-status-bar`, bell, support CTA | replaced by `data-admin-footer` tests (version/date/time/health/support) |
| `tests/test_core_ui.py::test_dashboard_cargo_link_and_quick_links` | admin `data-pending-approvals` + `/admin/documents` | admin `data-quick-action="documents"` + `/admin/documents`; nav `cargos` unchanged |
| `tests/test_ui_templates.py` admin identity | sidebar/stats/admin-header | unchanged (still present) |

> **Open item for approval (Q1):** the v2 mockup has no complaints card and no recent-cargos card, so
> the v1 read models would disappear from the screen. Options: **(A) recommended** — keep
> `admin_dashboard()`'s `complaints` / `recent_cargos` data and their tests but stop rendering them
> (dead read), or **(B)** remove them from the summary and from the tests. Option A keeps the
> `complaints` table exercised and the follow-up «شکایات و پشتیبانی» page cheap; option B is smaller.
> This SPEC is written for **A**; if B is chosen the three v1 card tests are deleted and the service
> loses two fields.

### New v2 tests (target ≈28, extending `tests/test_admin_dashboard.py`)

| Group | Tests |
|---|---|
| Shell | header/sidebar/canvas/tokens; ten nav items + active state; single logout; strip below `lg` |
| Header | search form (`role=search`, action `/cargos`, `status=all`, `name=origin`); messages badge = open complaints (hidden at 0); bell badge = pending documents (hidden at 0, links `/admin/documents`); identity/role/avatar; no phone/date; one `h1` |
| Stats/growth | four cards real; shipper growth from seeded `created_at` (up/down/flat/prev=0→unavailable); driver growth from `reviewed_at`; income/total `unavailable`; `data-growth-current`/`previous`; no mockup literals |
| Sparkline | six bars for the two series; `unavailable` for the other two; no canvas |
| Six-month chart | six Jalali months ending with the pinned month; per-month bookings/users counts; out-of-window rows excluded; hidden table + total; zero state; CSS-only, no script |
| Donut | three segments with the D7 precedence; percentages sum to 100 (±1); `is_active=false` lands in `inactive`; pending document lands in `pending`; total = user count; empty state |
| Activity feed | five newest by `(created_at, id)`; action/entity/actor labels; `actor_id NULL` → «سامانه»; escaped message; relative-time buckets for a pinned `now`; empty state |
| Quick grid | six tiles, two real hrefs, four `data-future-route`, documents badge |
| Footer | version from settings, Jalali date, Tehran time, `/health`, support placeholder, no live clock |
| Isolation | carrier/anonymous keep v1; driver/shipper unchanged; no PII/secrets anywhere in the admin page |

**Global aggregates use deltas**; growth/relative-time tests seed explicit timestamps relative to the
pinned `now`; empty states pin `now` or stub the summary. No test asserts an absolute total.

## 17. Manual QA

Data: one admin; drivers with approved/both-approved/pending documents and known `reviewed_at`;
shippers with known `created_at`; cargos and bookings in the current and previous month; a few
`system_logs` rows with different actions and ages; one `users.is_active=false`; complaints open/closed.
Use a scratch database if the dev DB lacks the data (do not seed `barbar_smart.db` without approval).

| Area | Check |
|---|---|
| 320/390/768/1024/1440 | No horizontal scroll; nav strip; header wrap; chart scrolls in its card; donut legend readable; footer wraps |
| 200 % zoom | Strip layout, no overlap |
| Keyboard | Tab order: header search → messages → bell → nav items → logout → stats → chart scroll → feed link → quick tiles → footer links; visible rings |
| JS off | Everything renders; search submits; charts/donut/feed correct |
| Growth | Percentages match `(current-previous)/previous` for seeded data; neutral chips on income/total; prev=0 shows «بدون مقایسه» |
| Chart | Six months, correct Jalali labels, bars match the DB, zero state |
| Donut | Segments match `is_active`/pending docs; total = user count; no colour-only meaning |
| Feed | Five newest, correct relative time at the current clock, escaped text |
| Badges | Bell/messages/documents counts match the DB; hidden at 0 |
| Privacy | No phone, national ID, plate, license, password, admin code |
| Regression | driver/shipper/carrier/anonymous `/dashboard`, `/admin/documents`, `/cargos?status=all`, `/health`, `/auth/logout` |

## 18. Approval checklist

1. Approve this SPEC (C1–C17, D1–D17).
2. Approve `docs/PLAN-admin-dashboard-v2.md`.
3. Approve ADR 011 (`system_logs`, `users.is_active`, two indexes).
4. Answer **Q1** (keep or remove the v1 complaints/recent-cargos read models).
5. Confirm the header stays inside the content column (C13 option A) rather than changing the shared
   layout.
