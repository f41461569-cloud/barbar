# SPEC: Admin Dashboard — Sidebar Shell, Live Aggregates, Weekly Chart and Complaints

## Status

**Approved — 2026-12-03. Implemented — 2026-12-03.** D1–D16 were approved together with
`docs/adr/010-admin-dashboard-complaints-and-indexes.md`; the six contested data decisions were
resolved to the recommended options.

Implementation: migration `8f1d2c4b6e70` (`complaints` + `ix_bookings_created_at` +
`ix_bookings_cargo_completed`), `Complaint` in `app/models.py`, `admin_dashboard()` in
`app/services/dashboard_service.py`, `app/pages/admin_dashboard.py`, the admin branch in
`GET /dashboard`, `app_footer` in `templates/layouts/app_shell_sidebar.html` and nine
`templates/admin/**` files. `tests/test_admin_dashboard.py` has 20 green tests; the full suites are
**331 passed** (PostgreSQL) and **189 passed / 142 skipped / 0 failed** (SQLite). Manual QA (§17)
has not been run; the six implementation deviations are recorded in
`docs/PLAN-admin-dashboard.md` §Deviations.

This SPEC supersedes `docs/SPEC-dashboard.md` **for the `admin` view only**. The driver view
(`docs/SPEC-dashboard-v2.md`), the shipper view (`docs/SPEC-shipper-dashboard.md`) and the
carrier / anonymous v1 views remain in force and are not changed by this work.

## 1. Context

Today an authenticated admin who opens `GET /dashboard` receives the v1 hub
(`templates/dashboard.html` on `templates/base.html`): a name, an orange «مدیر سیستم» pill, a red
logout button, four feature cards (including «مدیریت ناوگان» for admins) and the v1 quick-link row,
which includes «بررسی مدارک» → `/admin/documents`. The dashboard shows **no numbers, no chart, no
complaints and no management navigation**. The only real admin back-office page is the document
review queue at `/admin/documents`.

The new design is a back-office application screen:

- a navy right-hand sidebar with the brand, «پنل مدیریت», eight destinations and logout;
- a navy header with a truck illustration, a greeting, the Jalali date, an avatar and a bell;
- four live stats cards (income, cargos, drivers, shippers);
- a pending-approvals card;
- a CSS-only weekly grouped bar chart (bookings and booking value, Saturday–Friday);
- a recent-complaints card and a recent-cargos card;
- a bottom system-status bar with the bell and an online-support button.

Palette: navy `#0a192f` (sidebar, header, status bar), yellow `#fbbf24` (active nav, accents,
support CTA), white cards, light-gray `#f3f4f6` canvas, Vazirmatn, inline SVG icons. Two columns from
`lg`; one column with a horizontally scrollable nav strip below `lg`.

## 2. Goals

| ID | Goal |
|---|---|
| G1 | An admin sees live global aggregates, pending document reviews, the weekly booking trend, recent complaints and recent cargos on one screen. |
| G2 | The screen matches the mockup's hierarchy and palette (navy sidebar/header/status bar, yellow accents, white cards, light-gray canvas). |
| G3 | Every number is a real database query; no hard-coded demo value, no fabricated growth percentage and no fake complaint. |
| G4 | The admin destinations and logout work or are honestly marked as placeholders. |
| G5 | RTL, Vazirmatn, responsive 320 px → 1440 px, keyboard accessible, usable with JavaScript disabled. |
| G6 | Driver v2, shipper v2, the carrier/anonymous v1 views, `templates/base.html` and every `/api/*` route are unchanged. |
| G7 | Test-first: RED before any model, service, route or template edit. |

## 3. Non-goals

- **User management, cargo management/moderation, reports, finance/settlement, complaint triage,
  support chat, settings and notification inbox**: the sidebar entries are `href="#"` +
  `data-future-route`, the v1 convention. `/admin/documents` stays the only real admin sub-page.
- **Money movement**: no top-up, withdrawal, commission, invoice or payment record. The income figure
  is read-only.
- **Commission / platform revenue**: the schema has no commission rate, invoice or settlement table.
  The card shows **gross delivered freight value**, clearly captioned (C2/D4).
- **Growth percentages**: no historical snapshot, paid-at date or login/activity log exists. The
  mockup's `+12 %`, `+8 %`, `+5 %`, `+7 %` are **not** rendered (C2/C6/D4).
- **Cargo approval / moderation**: no cargo review column or status exists. Pending approvals map to
  the real driver-document queue (C3/D5).
- **Complaint submission, editing, assignment or resolution**: this change adds a **read-only**
  `complaints` table and the recent list (C5/D7); the write path is a follow-up.
- **`cargos.created_at`**: not added. The weekly chart uses `bookings.created_at`; the recent-cargo
  list still orders by `id` and shows no date (C4/D6/D8).
- **`users.is_active`, `last_login`, driver activity tracking**: not added; «رانندگان فعال» is defined
  as verified drivers (C6/D4).
- **Chart.js, any chart CDN, `<canvas>` or client-side chart JavaScript** (D6).
- **Image assets**: the truck is an inline SVG; the avatar is initials. No upload, no external image.
- **Dark mode, animations, PWA, a new auth gate / RBAC redirect.**
- Changing `templates/base.html`, `templates/dashboard.html`, `templates/driver/**`,
  `templates/shipper/**`, `app/auth/**`, `app/api/**`, `requirements.txt`, or the legacy
  `POST /api/bookings`.

## 4. Related documents

- `docs/SPEC-dashboard.md` — v1 dashboard; superseded for the admin view only after approval.
- `docs/SPEC-dashboard-v2.md` — driver v2; visual system, formatters, role-scope rule and test
  conventions reused here.
- `docs/SPEC-shipper-dashboard.md` — shipper v2; sidebar shell, status buckets, chip tokens and
  placeholder convention reused here.
- `docs/SPEC-registration-v2.md` §10 — navy/yellow/white tokens, Vazirmatn, pinned Tailwind 3.4.17.
- `docs/adr/005-cargo-booking-concurrency.md` — `Booking`, `confirmed`, one confirmed booking per
  cargo; `completed` is the only delivered signal.
- `docs/adr/006-driver-documents-and-cargo-api.md` — `driver_documents`, approval queue and
  `verification_status`.
- `docs/adr/007-registration-v2-user-model.md` — current `users` shape.
- `docs/adr/008-dashboard-v2-wallet-and-indexes.md` — `users.wallet_balance`, `ix_cargos_status`.
- `docs/adr/009-shipper-dashboard-cargo-index.md` — `ix_cargos_shipper_status`.
- **`docs/adr/010-admin-dashboard-complaints-and-indexes.md` — accepted 2026-12-03** (complaints
  table, two booking indexes).
- `docs/SRS.md` — FR-9 (admins can view all users, cargos and bookings), C5 (ADR for data-model
  change).
- `docs/PLAN-admin-dashboard.md` — TDD phases, tests, migration checks, QA matrix.
- `AGENTS.md` — approved SPEC + PLAN gate, TDD, PostgreSQL concurrency rule, ADR for model changes.

## 5. Constraint conflicts — read before approving

The mockup assumes data the schema does not have. None of it is faked. Each row states the real
constraint and the approved resolution.

| # | Mockup requirement | Reality in the code today | Resolution |
|---|---|---|---|
| **C1** | Admin dashboard replaces the v1 hub | `GET /dashboard` sends `admin` to `templates/dashboard.html` (v1), including the Fleet card and the «بررسی مدارک» quick link. Four existing assertions pin admin to v1. | **D1/D2/D13**: an `admin` branch renders the new sidebar screen at the **same** path/method/`200`. Carrier and anonymous keep v1; driver/shipper are untouched. The four test assertions are updated in the same commit. |
| **C2** | «درآمد کل» with `+12 %` growth | There is no payments, invoice, settlement or commission table, and no historical snapshot. `Cargo.price` is a `Float` asking price; no amount is ever marked as paid, earned or settled. | **D4**: «درآمد کل» = `SUM(Cargo.price)` over cargos with a `completed` booking (gross delivered freight value, not platform revenue). It is captioned «ارزش ناخالص بارهای تحویل‌شده». **No growth percentage**; the growth slot shows a neutral «بدون مقایسه» chip. A percentage would be invented. |
| **C3** | «بارهای درانتظار تایید» count (e.g. 35) | `Cargo` has **no approval/review column or status**. The real pending queue is `driver_documents.status='pending'`, already served by `/admin/documents`. | **D5**: the card is relabelled «مدارک در انتظار بررسی», counts pending **documents**, and its CTA goes to the real `/admin/documents`. Cargo moderation needs a new column/status + write path + ADR and is out of scope. No hard-coded 35. |
| **C4** | Weekly chart: cargo count and income for the last 7 days (Saturday–Friday) | `Cargo` has **no `created_at`** (only `id`). `Booking.created_at` exists. The only trustworthy date is the booking date. | **D6**: the chart is the **current Jalali week** (Saturday–Friday), grouping `bookings.created_at`; the series are **«رزروها»** (booking count) and **«ارزش رزروها»** (`SUM(Cargo.price)` for those bookings), not cargo-creation counts or recognised income. If literal cargo dates are required, `cargos.created_at` needs its own ADR + backfill (follow-up). |
| **C5** | Recent complaints with dates and severity icons | There is **no complaints table, no submission route and no severity concept**. | **D7 (recommended)**: add a **read-only** `complaints` table (subject, severity, status, dates, optional user/cargo) through **ADR 010**. The page reads the five newest; with no rows it renders an honest empty state. No submission UI, no seeded/demo rows in production. Alternative B (no table, empty state only) removes the table but keeps the card contract. |
| **C6** | «رانندگان فعال» with `+5 %` | There is no `is_active` flag, no `last_login` and no activity log. The only real driver state is document verification (`driver_documents`, `verification_status`). | **D4**: «رانندگان فعال» = drivers with both a `license` and a `national_id` document in `approved` state (the existing verified state). The caption says «تأییدشده»; no growth percentage. |
| **C7** | «کل بارها» and «صاحبان بار» with growth | `users.role` and `cargos` are countable, but there is no historical snapshot for a period-over-period percentage. `users.created_at` exists, but cargos and income have no comparable basis, so a mixed calculation would be misleading. | **D4**: show the real current counts; omit all four growth percentages and use a neutral «بدون مقایسه» slot. A growth metric needs a snapshot/event table and its own ADR. |
| **C8** | Recent cargos with status badges «تحویل شده» / «در حال حمل» | `Cargo.status` is written as `available` or `booked` only. `Booking.status` is `confirmed` or `completed`; no cancellation/delivery transition exists. `Cargo` has no date. | **D8**: reuse the shipper D3 buckets: waiting = `available`; in-transit = `booked` with no `completed` booking; delivered = `booked` with a `completed` booking; cancelled = any other status (a real, currently 0 query). Order by `Cargo.id DESC`; **no date**; five rows. |
| **C9** | Bottom bar: «وضعیت سامانه: آنلاین», bell, «پشتیبانی آنلاین» | There is no uptime monitor, notification table/count, chat or support page. `/health` exists. | **D11**: the status is a static «آنلاین» with a link to `/health` (it means this request was served, not 24/7 monitoring); the bell is a placeholder with **no badge/count**; the support button is `href="#"` + `data-future-route`. No fake unread count, no chat widget. |
| **C10** | Eight management destinations | Only `/dashboard`, `/cargos?status=all` (admin-only) and `/admin/documents` exist. There are no user-management, reports, finance, complaints-management, support or settings pages. | **D10**: «داشبورد» and «مدیریت بارها» link for real; the six others are `href="#"` + `data-future-route`. `/admin/documents` is reached from the pending-approvals CTA, not a fake nav item. |
| **C11** | Global admin aggregates on a public page | `GET /dashboard` is public; anonymous and every role can open it. Global counts, complaints and shipper names must not leak. | **D1/D12**: the admin branch is selected only when an authenticated user's role is `admin`; anonymous/carrier keep the v1 page. No aggregate, complaint, cargo row or user name is rendered for another role. No phone, national ID, plate, password or admin code is rendered. |
| **C12** | Existing tests describe the admin dashboard as v1 | Four assertions pin admin to the v1 hub: the Fleet card, no sidebar, no stats row, and the `admin-documents` quick link. | **D13/§16**: update exactly those four assertions in the same commit; keep every other assertion. No unrelated test edits. |
| **C13** | Money displayed as exact Toman | `Cargo.price` is `Float`; `wallet_balance` is `Numeric(14,0)`, but cargo prices are not. | **D4/D12**: sums are converted with `Decimal(str(value))` before formatting; no float arithmetic is used for display beyond the SQL `SUM`. Changing `Cargo.price` to `Numeric` is a separate migration/ADR (follow-up); this SPEC must not silently change the column type. |
| **C14** | Header date and Saturday–Friday buckets | Timestamps are naive UTC (`datetime.utcnow()`), the app has no timezone layer, and Windows Python here has **no `tzdata`** / `Asia/Tehran` zone. | **D6/D9**: use a fixed Tehran offset `+03:30` (Iran has had no DST since 2022) for the header date and week boundaries; display Jalali with the existing `format_jalali`. Historical pre-2022 timestamps near midnight may be off by an hour; documented, no new dependency. |
| **C15** | Admin avatar / truck image | No image assets, no static directory, no avatar upload. | **D9**: initials avatar (reuse `initials()`) and an inline SVG truck (`aria-hidden`, brand text adjacent). No binary asset, no CDN image. |

## 6. Decisions (approved; see §20)

### D1 — Route and role scope

| Visitor | `GET /dashboard` response |
|---|---|
| `admin` | new admin sidebar screen (this SPEC), `200` |
| `driver` | unchanged driver v2 |
| `shipper` | unchanged shipper v2 |
| `carrier` | unchanged v1 hub (Fleet card remains) |
| anonymous | unchanged v1 anonymous view (`200`, generic greeting, three cards) |

No new route, no method/status change. The branch is selected with
`current_user.role.value == "admin"`. The admin login already redirects to `/dashboard`; it keeps
working. `/admin/documents` is unchanged.

### D2 — Layout

Reuse `templates/layouts/app_shell_sidebar.html` and `templates/layouts/_head.html`. Add one optional
block to the layout:

```
      </main>{% block app_footer %}{% endblock %}
    </div>
```

The block is empty for every existing page, so the shipper output is unchanged apart from no content.
The admin template fills it with the bottom status bar. New templates:

- `templates/admin/dashboard.html`;
- `templates/admin/_sidebar.html`;
- `templates/admin/_header.html`;
- `templates/admin/_stats.html`;
- `templates/admin/_pending_approvals.html`;
- `templates/admin/_weekly_chart.html`;
- `templates/admin/_complaints.html`;
- `templates/admin/_recent_cargos.html`;
- `templates/admin/_status_bar.html`.

`templates/base.html`, `templates/dashboard.html`, `templates/driver/**` and `templates/shipper/**`
are not modified. The admin sidebar is the first element in the DOM inside `[data-shell-grid]`; RTL
puts it on the right at `lg`.

### D3 — Schema: ADR 010 (accepted)

`docs/adr/010-admin-dashboard-complaints-and-indexes.md` was accepted on 2026-12-03, before any
implementation. It records:

| Change | Table | Why |
|---|---|---|
| `Complaint` model + `complaints` table | new | recent-complaints card; read-only in this change |
| `ix_bookings_created_at` | `bookings(created_at)` | weekly range query |
| `ix_bookings_cargo_completed` (partial: `WHERE status = 'completed'`) | `bookings(cargo_id)` | delivered `EXISTS` / delivered income; the existing partial unique index covers `confirmed` only, not `completed` |
| `ix_complaints_created_at` | `complaints(created_at)` | latest-five ordering |
| `ix_complaints_status` | `complaints(status)` | future triage queue and status filters |

Not changed: no `cargos.created_at`, no `users` column, no cargo status/approval column, no payments,
invoices, notifications, `last_login`, `is_active` or snapshot table. `Cargo.price` stays `Float` in
this change. Rejected alternatives are recorded in the ADR (see also C2/C4/C6/C7).

`complaints` shape (read-only):

| Column | Type | Rules |
|---|---|---|
| `id` | integer PK | |
| `user_id` | FK `users.id`, nullable, `ON DELETE SET NULL` | complainant; optional |
| `cargo_id` | FK `cargos.id`, nullable, `ON DELETE SET NULL` | related cargo; optional |
| `subject` | `String(200)`, not null | e.g. «تاخیر در تحویل بار»; user-supplied text, escaped |
| `description` | `String(1000)`, nullable | escaped; not rendered in the compact card |
| `severity` | `String(20)`, not null, default `medium` | `CHECK severity IN ('low','medium','high')` |
| `status` | `String(20)`, not null, default `open` | `CHECK status IN ('open','in_progress','resolved')` |
| `created_at` | `DateTime`, not null, default `utcnow` | Jalali date in the card |
| `resolved_at` | `DateTime`, nullable | for the future triage feature |

No write route is added. Tests insert rows directly. Production shows the empty state until a
complaint-submission feature exists.

### D4 — Statistics definitions (C2, C6, C7, C13)

All values are global (admin is authorised to see all users/cargos), read-only, and computed in one
service call.

| Card | `data-stat` | Definition | Caption |
|---|---|---|---|
| «درآمد کل» | `income` | `SUM(Cargo.price)` over cargos that have a `completed` booking, using a correlated `EXISTS` so a duplicated `completed` row cannot double-count. **Gross delivered freight value, not platform commission.** | «ارزش ناخالص بارهای تحویل‌شده» |
| «کل بارها» | `total_cargos` | `COUNT(*)` over all cargos, every status. | «همه وضعیت‌ها» |
| «رانندگان فعال» | `active_drivers` | drivers with both `license` and `national_id` documents `approved` (the existing verified state). | «تأییدشده» |
| «صاحبان بار» | `shippers` | `COUNT(*)` of `users WHERE role = 'shipper'`. | «ثبت‌نام‌شده» |

The service also returns `users_by_role` (one `GROUP BY role` query) for completeness and tests, even
though the mockup only displays two role counts. It includes `driver`, `shipper`, `carrier`, `admin`;
normalise the enum to its `.value`.

**Growth**: none of the four cards renders a percentage or a signed number. The growth slot is a muted
chip with `data-growth="unavailable"` and the text «بدون مقایسه». There is no period-over-period
snapshot, and mixing `users.created_at` with cargo/income data would be misleading. A real growth
metric needs a snapshot/event table and its own ADR.

Money is converted from the SQL aggregate with `Decimal(str(value or 0))`; `format_toman` renders
Persian digits. Counts use `format_number`. `Cargo.price` stays `Float`; changing it to `Numeric` is a
follow-up.

### D5 — Pending approvals (C3)

The card is titled «مدارک در انتظار بررسی» and counts `driver_documents` with `status = 'pending'`
(documents, not drivers). It shows the real number, never the mockup's 35. The CTA
`data-cta="pending-details"` links to the existing `/admin/documents` queue and reads
«مشاهده جزئیات». If the count is 0, the card says «موردی در انتظار بررسی نیست» and the CTA remains.

Literal «بارهای در انتظار تایید» is **not** shown: `Cargo` has no approval state. Adding cargo
moderation (a column/status, transitions, write UI and ADR) is out of scope.

### D6 — Weekly chart (C4, C14)

- **Window**: the current Jalali week, Saturday 00:00 through Friday 23:59:59.999999, Tehran time
  (`+03:30` fixed). Days after "today" are included with zero values; the chart always has seven
  groups, in the order شنبه، یکشنبه، دوشنبه، سه‌شنبه، چهارشنبه، پنجشنبه، جمعه.
- **Date source**: `bookings.created_at` (naive UTC) converted to Tehran before bucketing. `Cargo`
  has no `created_at`; the chart does not invent one.
- **Series**:
  - `bookings` = number of bookings created that day, joined to a cargo (slot-only bookings with
    `cargo_id IS NULL` are excluded);
  - `value` = `SUM(Cargo.price)` for those bookings, labelled «ارزش رزروها», not recognised income.
- **Grouping**: one bounded query for the week, bucket in Python. No SQL date function that differs
  between SQLite and PostgreSQL, no per-day query, no N+1.
- **Rendering**: CSS flexbox grouped bars, two bars per day (navy = bookings, yellow = value),
  heights computed server-side as integer percentages of each series' maximum. Non-zero bars have a
  minimum visible height (4 %); a series whose maximum is 0 renders 0-height bars. No `<canvas>`, no
  chart script, no chart dependency.
- **Accessibility**: the plot is decorative (`aria-hidden` on the bars) and every number is repeated
  in a visually hidden `<table data-weekly-table>` plus a visible summary line
  `data-weekly-total` («مجموع رزروها: … | مجموع ارزش: …»). The section has an accessible name and a
  visible legend. The horizontal scroll container is keyboard focusable (`tabindex="0"`) with a
  visible label.
- **Empty state**: if the whole week has zero bookings, render `data-weekly-empty` with
  «در این هفته رزروی ثبت نشده است.» instead of the plot; the seven-day semantic table may remain for
  screen readers, but no fabricated bars are shown.
- If literal cargo-creation counts are required, add `cargos.created_at` with its own ADR/backfill;
  that is explicitly **not** part of this change.

### D7 — Complaints (C5)

**Recommended: Option A** — add the read-only `complaints` table from D3 and render the five newest
by `(created_at DESC, id DESC)`.

Each row (`data-complaint-row="{id}"`, `data-severity="low|medium|high"`) shows:

- a severity icon + visible text label (کم / متوسط / زیاد), never colour alone;
- the subject (escaped user text, e.g. «تاخیر در تحویل بار»);
- the Jalali date of `created_at`;
- optionally the complainant's display name (no phone, no contact data).

Severity tokens: `low` slate/blue, `medium` amber, `high` red. Empty state
`data-complaints-empty`: «شکایتی ثبت نشده است.» and a placeholder link
`data-future-route="/admin/complaints"` «همه شکایات». The same placeholder is the card's header link.

There is **no** submission form, edit, assign or resolve action in this change; the table is a read
model for the dashboard. No demo rows are seeded in production.

If the reviewer prefers **Option B** (no table), the card renders only the empty state and ADR 010
shrinks to the two booking indexes. Option B must be recorded in the approval; it is not the default.

### D8 — Recent cargos (C8)

The five newest cargos by `Cargo.id DESC` (the id is the true insertion order; there is no
`created_at`). Each row (`data-cargo-row="{id}"`) shows:

- title, `origin → destination`, `format_toman(price)` and the shipper's display name;
- a status chip derived exactly like the shipper dashboard:
  `waiting = available`, `in_transit = booked without a completed booking`,
  `delivered = booked with a completed booking`, `cancelled = any other status` (currently 0);
- the chip prints its Persian label (در انتظار راننده / در حال حمل / تحویل شده / لغو شده) and uses
  the existing chip tokens; never colour alone;
- **no date**, because no trustworthy cargo date exists.

The card header links «همه بارها» → `/cargos?status=all` (real, admin-only). Empty state
`data-recent-cargos-empty`: «هنوز باری ثبت نشده است.» No phone, national ID or plate is rendered.

### D9 — Header (C14, C15)

Navy `header[data-admin-header]`:

- inline SVG truck (decorative, `aria-hidden`, flat navy/yellow shapes; no image asset);
- a greeting `h1` «سلام، {current_user.name}» (the mockup's «مدیر عزیز» is the generic form; the real
  name is used so the existing identity test keeps its meaning);
- the Jalali date `format_jalali(now_tehran)` (e.g. `۱۴۰۵/۰۹/۱۲`);
- the admin role pill `data-role-badge` with the existing orange tokens
  (`border-orange-200 bg-orange-50 text-orange-700`) and the label «مدیر سیستم»;
- an initials avatar (`initials()`, `aria-hidden`, yellow ring) and a bell
  (`data-notification-bell`, `aria-label="اعلان‌ها"`, `href="#"` +
  `data-future-route="/notifications"`) with **no badge and no count**.

The page has exactly one `h1`. Section titles are `h2`; cargo/complaint rows are `h3`.

### D10 — Sidebar and navigation (C10)

`aside[data-sidebar]` with brand (`data-brand="smart-freight"`, inline truck SVG, «باربر هوشمند»)
and a visible `data-panel-label` «پنل مدیریت».

| # | `data-nav-key` | Label | `href` | Real? |
|---|---|---|---|---|
| 1 | `dashboard` | داشبورد | `/dashboard` | yes, `aria-current="page"`, yellow active state |
| 2 | `users` | مدیریت کاربران | `#` + `data-future-route="/admin/users"` | no |
| 3 | `cargos` | مدیریت بارها | `/cargos?status=all` | yes (admin-only list) |
| 4 | `reports` | گزارش‌ها | `#` + `data-future-route="/admin/reports"` | no |
| 5 | `finance` | درآمد و تسویه‌حساب | `#` + `data-future-route="/admin/finance"` | no |
| 6 | `complaints` | مدیریت شکایات | `#` + `data-future-route="/admin/complaints"` | no (table exists, page does not) |
| 7 | `support` | پشتیبانی | `#` + `data-future-route="/support"` | no |
| 8 | `settings` | تنظیمات | `#` + `data-future-route="/admin/settings"` | no |
| — | logout | خروج | submit in `<form method="post" action="/auth/logout">` | yes |

Exactly one logout form exists in the DOM, at the bottom of the sidebar on `lg` and last in the strip
below `lg`. Every item has visible text and 44 px minimum height. Placeholders keep `href="#"`,
`data-future-route`, normal focus order and no `tabindex="-1"`. `/admin/documents` is linked from the
pending card (D5), not added as a ninth nav item.

Below `lg`, the same `<aside>` is a horizontally scrollable nav strip above the header; no drawer, no
toggle, no JavaScript. The brand and panel label are hidden below `lg`; nav items remain.

### D11 — Bottom status bar (C9)

`footer[data-admin-status-bar]` rendered in the new `app_footer` block, navy, inside the content
column:

- `data-system-status="online"` with a green dot and «وضعیت سامانه: آنلاین»; a link to `/health`
  labelled «بررسی سلامت». This is a static label meaning the request was served; there is no
  background uptime monitor (documented, not a fake live metric).
- `data-notification-bell` placeholder, 44×44, `aria-label="اعلان‌ها"`, `href="#"` +
  `data-future-route="/notifications"`, **no badge/count**.
- `data-cta="support"` yellow button «پشتیبانی آنلاین», `href="#"` +
  `data-future-route="/support/live"`; no chat widget, no JavaScript.
- On mobile the bar wraps into stacked rows; on `lg` it is one row with the status at the start, the
  bell and the support button at the end. It sits at the bottom of the content column (`main` is
  `flex-1`).

### D12 — Formatting, privacy and escaping (C11, C13)

- Reuse `app/pages/dashboard.py`: `format_toman`, `format_number`, `format_jalali`, `to_persian`,
  `initials`. No duplicated formatters.
- Money: `Decimal(str(value))` before `format_toman`; counts: `format_number`; dates:
  `format_jalali` after converting naive UTC to Tehran.
- The page escapes every user-supplied string (`Complaint.subject`, `Cargo.title`, `origin`,
  `destination`, user names). `|safe` is forbidden.
- No phone, national ID, plate, license, password, admin code, cookie, JWT or environment variable is
  rendered.
- No admin id/role is accepted from the query string or form; aggregates are global because the role
  is admin. No scope parameter exists.

### D13 — Test strategy and existing-test updates

New file `tests/test_admin_dashboard.py`, PostgreSQL-gated where the existing dashboard suites are
gated; service tests may run on both databases. Because the PostgreSQL schema is session-scoped,
**global aggregate tests assert deltas** from a pre-seed baseline, not hard-coded totals; weekly zero
states use a service call with a fixed `now` in an empty week. See §16 for the exact list.

Four existing assertions must be updated in the same commit:

| File / test | Current assertion | Required change | Why |
|---|---|---|---|
| `tests/test_ui_templates.py::test_dashboard_role_identity[admin]` and `FLEET_ROLES` | admin sees Fleet; no sidebar/stats | `FLEET_ROLES = ("carrier",)`; admin gets `data-sidebar`, `data-stats-row`, `data-admin-header`; keep name, «مدیر سیستم», orange pill, no phone | admin left v1 |
| `tests/test_dashboard_v2.py::test_non_driver_and_anonymous_keep_v1` | loops `("carrier", "admin")` as v1 | loop `("carrier",)`; add admin has sidebar/stats/admin-header and no bottom-nav | admin left v1 |
| `tests/test_shipper_dashboard.py::test_driver_carrier_admin_anonymous_unchanged` | loops `("carrier", "admin")` as v1 | loop `("carrier",)`; add admin has sidebar/stats/admin-header; keep driver/shipper/anonymous guards | admin left v1 |
| `tests/test_core_ui.py::test_dashboard_cargo_link_and_quick_links` | admin has `data-quick-link="admin-documents"` | assert `data-pending-approvals` and `href="/admin/documents"`; assert `data-nav-key="cargos"` → `/cargos?status=all` | v1 quick-link row is gone for admin; the destination survives in the pending card |

No other test may be edited for this change. `tests/test_auth.py`,
`tests/test_booking_concurrency.py`, `tests/test_cargo_concurrency.py`,
`tests/test_registration_*.py` and every driver/shipper test stay green and unmodified (except the
three shipper/admin guards above).

### D14 — Performance

- One `admin_dashboard()` call, one session, bounded queries: role counts, cargo total, delivered
  income, verified-driver count, pending-document count, weekly rows, five complaints, five cargos.
  No per-row query, no `SELECT *`, no unbounded list.
- Add only the two booking indexes in D3; `ix_driver_documents_status_uploaded` already covers the
  pending-document count. No `ix_users_role` (four low-cardinality values; the planner may ignore it).
- The weekly query is range-bounded by `created_at`; the delivered `EXISTS` uses the partial
  `ix_bookings_cargo_completed`; the recent cargos use the primary key order.

### D15 — Rollback

Presentation plus an additive schema change. Revert the app/template/test commits; on a scratch
database run `alembic downgrade -1` to drop `complaints` and the two indexes. Existing `users`,
`cargos`, `bookings` and `driver_documents` rows are untouched. Complaints rows (a new feature) are
dropped by the downgrade; this is documented in the ADR. A DB-first rollback leaves the new table and
indexes unused by the old app and is safe; an app-first rollback with the new schema present is also
safe because the old app ignores it.

### D16 — Out of scope / follow-ups

User-management list/detail, cargo management and moderation, reports, finance/settlement/commission,
complaint submission/triage/resolution, support chat, settings, notification inbox and badge, real
growth/period comparisons, `cargos.created_at`, `users.is_active`/`last_login`/activity tracking,
`Cargo.price` → `Numeric`, a chart library, dark mode, and a dashboard auth gate.

## 7. Page structure

```
GET /dashboard  (role == admin)
└── layouts/app_shell_sidebar.html
    ├── aside[data-sidebar]  (navy #0a192f, right on lg, horizontal strip below lg)
    │   ├── brand: truck mark + «باربر هوشمند» (data-brand="smart-freight")
    │   ├── «پنل مدیریت» (data-panel-label)
    │   ├── nav[aria-label="ناوبری مدیریت"] (8 items, data-nav-key=...)
    │   └── form[action="/auth/logout"] > button[data-sidebar-logout] «خروج»
    └── content column
        ├── header[data-admin-header] (navy): truck SVG, greeting+name, date, avatar, admin pill, bell
        ├── main (canvas #f3f4f6, max-w-6xl)
        │   ├── stats row (data-stats-row, 4 cards: income|total_cargos|active_drivers|shippers)
        │   ├── grid lg:grid-cols-3
        │   │   ├── pending approvals (data-pending-approvals)
        │   │   └── weekly chart (data-weekly-chart, 2/3)
        │   └── grid lg:grid-cols-2
        │       ├── recent complaints (data-recent-complaints)
        │       └── recent cargos (data-recent-cargos)
        └── footer[data-admin-status-bar] (app_footer block)
```

One `h1` per page: the greeting in the header. Section titles are `h2`; row titles are `h3`.

## 8. Visual tokens

| Token | Value | Use |
|---|---|---|
| Navy | `#0a192f` | sidebar, header, status bar, chart count bars, primary text on yellow |
| Navy elevated | `#112240` | sidebar hover surface, inactive strip item |
| Yellow | `#fbbf24` | active nav, accents, chart value bars, support CTA, avatar ring |
| Yellow hover | `#fcd34d` | CTA hover |
| Canvas | `#f3f4f6` | page background |
| Card | `#ffffff` + `rounded-2xl border border-slate-200 shadow-sm` | every card |
| Emerald | `#10b981` / emerald tokens | online dot, delivered chip |
| Amber | `#f59e0b` / amber tokens | medium severity, in-transit chip |
| Red | `#ef4444` / red tokens | high severity |
| Slate 400/500 | `#94a3b8` / `#64748b` | muted text, low severity, waiting chip |
| Slate 200 | `#e2e8f0` | borders, zero bars |

- Sidebar: `bg-[#0a192f] text-white`; active item `bg-[#fbbf24] text-[#0a192f] font-bold` with
  `aria-current="page"`; inactive `text-slate-300 hover:bg-[#112240] hover:text-white`.
- Cards `rounded-2xl`, controls `rounded-xl`, pills `rounded-full`; no `rounded-3xl`.
- Icons: inline 24 px stroke SVGs (`stroke-width="1.8"`, `aria-hidden="true"`) for every nav item,
  the bell, each stat, the pending CTA, severity icons and support. No icon font.
- No violet/pink/`from-purple-*` tokens; the only "gradient" is the truck's flat shapes, not a
  background gradient.
- Contrast: white on navy ≥ 12:1; navy on yellow ≥ 8:1; `text-slate-500` on white ≥ 4.6:1;
  severity/chip text on tinted backgrounds AA.

## 9. Component contracts

### 9.1 Sidebar

- `aside[data-sidebar]` classes: `bg-[#0a192f] px-3 py-3 text-white lg:sticky lg:top-0
  lg:flex lg:h-screen lg:w-72 lg:shrink-0 lg:flex-col lg:overflow-y-auto lg:px-5 lg:py-6`.
- Brand row: white/yellow truck SVG 32 px + «باربر هوشمند» `text-base font-bold text-white`,
  `data-brand="smart-freight"`; below it `data-panel-label` «پنل مدیریت» in `text-xs text-slate-300`.
- Nav: `flex gap-2 overflow-x-auto pb-2 lg:flex-1 lg:flex-col lg:gap-1 lg:overflow-visible`, same
  element at every width. Items: `flex min-h-11 items-center gap-2 rounded-xl px-3 py-2 text-sm
  whitespace-nowrap`, icon + label.
- Logout: `mt-3 border-t border-white/10 pt-3 lg:mt-6 lg:pt-4`; button
  `w-full rounded-xl bg-white/10 px-3 py-2.5 text-sm font-bold text-white hover:bg-white/20` with a
  logout SVG, the text «خروج», and `data-sidebar-logout`. One form only.

### 9.2 Header

- `header[data-admin-header] class="bg-[#0a192f] text-white"`, inner
  `mx-auto flex max-w-6xl flex-col gap-4 px-4 py-5 sm:flex-row sm:items-center sm:justify-between lg:px-6`.
- Truck SVG at the start, `h-16 w-auto` (decorative, `aria-hidden`).
- Greeting block: `p` date (`text-xs text-slate-300`), `h1` «سلام، {name}» (`text-base font-bold`),
  admin pill (`data-role-badge`, orange tokens, «مدیر سیستم»).
- Identity at the end: initials avatar 44 px (`data-avatar`, `aria-hidden`, yellow ring), then the bell
  (44×44, white icon, no badge). No phone.

### 9.3 Stats row

`section[data-stats-row]` with `grid grid-cols-2 gap-3 lg:grid-cols-4`.

| # | `data-stat` | Label | Value | Icon |
|---|---|---|---|---|
| 1 | `income` | درآمد کل | `format_toman(income)` | wallet/coins |
| 2 | `total_cargos` | کل بارها | `format_number(total_cargos)` | stack |
| 3 | `active_drivers` | رانندگان فعال | `format_number(active_drivers)` | steering wheel/user-check |
| 4 | `shippers` | صاحبان بار | `format_number(shippers)` | users |

Card: `rounded-2xl border border-slate-200 bg-white p-4 shadow-sm`; yellow icon tile
(`bg-[#fbbf24]/15 text-[#0a192f]`); value `p[data-stat-value="..."] text-xl font-bold
text-[#0a192f] break-words`; label `text-xs text-slate-500`; caption `text-[11px] text-slate-500`;
growth slot `span[data-growth="unavailable"] text-[11px] text-slate-400` «بدون مقایسه». No `%` in the
stats text.

### 9.4 Pending approvals

`section[data-pending-approvals]` white card with a yellow accent border/icon:

- `h2` «مدارک در انتظار بررسی»;
- `p[data-pending-count]` big count in `text-3xl font-bold text-[#0a192f]` (Persian digits);
- caption «مدرک در انتظار بررسی»;
- `<a data-cta="pending-details" href="/admin/documents">مشاهده جزئیات</a>` in yellow-outline style;
- zero state text «موردی در انتظار بررسی نیست» but the CTA stays.

### 9.5 Weekly chart

`section[data-weekly-chart]` white card:

- `h2` «روند هفتگی رزروها»; subtitle «۷ روز اخیر — شنبه تا جمعه»;
- legend: navy swatch + «تعداد رزرو», yellow swatch + «ارزش رزروها»;
- plot container `data-weekly-plot` `flex h-44 items-end gap-2 overflow-x-auto` with `tabindex="0"`
  and an `aria-label`; each day `data-weekly-day="0..6"` is a column with two bars
  (`data-weekly-count` navy, `data-weekly-value` yellow) and a visible day label;
- bars use `style="height: X%"` computed in Python; `aria-hidden="true"`; no inline user text;
- hidden `<table data-weekly-table>` with rows day / bookings / value (Persian digits, `format_toman`
  for value);
- visible summary `p[data-weekly-total]` «مجموع رزروها: … | مجموع ارزش: …»;
- zero week: `div[data-weekly-empty]` «در این هفته رزروی ثبت نشده است.» replaces the plot; the
  summary remains `۰`.
- no `<canvas>`, no `<script>`, no chart library.

### 9.6 Recent complaints

`section[data-recent-complaints]` white card:

- `h2` «آخرین شکایات»; header link «همه شکایات» → `href="#"` +
  `data-future-route="/admin/complaints"`;
- five rows `article[data-complaint-row="{id}"]` with `data-severity`; each row:
  severity icon (`aria-hidden`) + visible label (کم/متوسط/زیاد), subject `h3` (escaped), date
  `format_jalali`, optional complainant name; `border-b border-slate-100 last:border-0 py-3`;
- empty `div[data-complaints-empty]` «شکایتی ثبت نشده است.» with the same placeholder link.
- no description body in the compact card; no phone.

### 9.7 Recent cargos

`section[data-recent-cargos]` white card:

- `h2` «آخرین بارها»; header link «همه بارها» → `/cargos?status=all`;
- five rows `article[data-cargo-row="{id}"]`:
  title `h3` (escaped, `line-clamp-1`), route `origin ← destination`, shipper name, weight
  (`format_number(round(weight_kg))` + «کیلوگرم»), amount `format_toman(price)`, status chip
  (`data-status="waiting|in_transit|delivered|cancelled"`) with the label and the existing shipper
  chip tokens;
- empty `div[data-recent-cargos-empty]` «هنوز باری ثبت نشده است.»
- no date, no phone.

### 9.8 Bottom status bar

`footer[data-admin-status-bar]` navy:

- inner `mx-auto flex max-w-6xl flex-col gap-3 px-4 py-3 text-sm text-white sm:flex-row
  sm:items-center sm:justify-between lg:px-6`;
- status group: green dot (`aria-hidden`), «وضعیت سامانه: آنلاین»,
  `<a href="/health">بررسی سلامت</a>` with a white underline/focus ring;
- bell 44×44, `data-notification-bell`, `aria-label="اعلان‌ها"`, no count;
- support `<a data-cta="support" href="#" data-future-route="/support/live">پشتیبانی آنلاین</a>`
  yellow, navy text, rounded-xl, min 44 px;
- wraps on mobile; no fixed positioning over content.

## 10. Data and queries

### 10.1 Model changes (ADR 010)

| Item | Change |
|---|---|
| `complaints` | new table (D3/D7), read-only in this change |
| `bookings` | add `ix_bookings_created_at` and partial `ix_bookings_cargo_completed` |
| `users` | none |
| `cargos` | none (no `created_at`, no moderation column) |
| everything else | none |

### 10.2 Service

Append to `app/services/dashboard_service.py` (the driver and shipper functions are untouched):

```python
@dataclass(frozen=True)
class AdminStats:
    income: Decimal
    total_cargos: int
    active_drivers: int
    shippers: int
    users_by_role: dict[str, int]

@dataclass(frozen=True)
class WeeklyPoint:
    day: date
    label: str
    bookings: int
    value: Decimal

@dataclass(frozen=True)
class ComplaintRow:
    id: int
    subject: str
    severity: str
    created_at: datetime
    complainant: str | None

@dataclass(frozen=True)
class AdminRecentCargo:
    id: int
    title: str
    origin: str
    destination: str
    weight_kg: float
    price: float
    shipper_name: str
    bucket: str

@dataclass(frozen=True)
class AdminDashboardSummary:
    stats: AdminStats
    pending_documents: int
    weekly: list[WeeklyPoint]
    complaints: list[ComplaintRow]
    recent_cargos: list[AdminRecentCargo]

def admin_dashboard(
    db: Session, *, now: datetime | None = None
) -> AdminDashboardSummary
```

- `now` is an injectable Tehran-aware datetime (default `datetime.now(TEHRAN_TZ)`) so tests can pin
  the week; the route calls it without arguments.
- `TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))` defined in the service/page module; no
  `tzdata` dependency.
- Queries (all read-only, bounded):
  1. `SELECT role, COUNT(*) FROM users GROUP BY role` → `users_by_role`;
  2. `SELECT COUNT(*) FROM cargos` → `total_cargos`;
  3. `SELECT COALESCE(SUM(price), 0) FROM cargos WHERE EXISTS (completed booking)` → `income`;
  4. verified drivers: `GROUP BY driver_id HAVING COUNT(DISTINCT doc_type) = 2` over
     `driver_documents` with `status='approved'` → `active_drivers`;
  5. `SELECT COUNT(*) FROM driver_documents WHERE status='pending'` → `pending_documents`;
  6. one `SELECT bookings.created_at, cargos.price` for the week range, joined to `cargos`;
  7. `SELECT ... FROM complaints ORDER BY created_at DESC, id DESC LIMIT 5` with an outer join for
     the complainant name;
  8. five newest cargos with the derived bucket (`CASE` in SQL or a correlated `EXISTS`) and the
     shipper name.
- No writes. No `SELECT *`. No per-row query. Money conversion happens once in the page context.

### 10.3 Page context

`app/pages/admin_dashboard.py` builds:

- formatted stat strings (Persian digits, `format_toman`/`format_number`);
- `pending_count_fa`;
- weekly day list with labels, integer bar percentages, formatted totals, hidden-table rows;
- complaint rows with Jalali dates, severity labels/icons;
- recent cargo rows with status labels/classes;
- header date, initials, greeting.

It imports the formatters from `app/pages/dashboard.py` and does not duplicate them. The template does
no arithmetic.

## 11. Route contract

| Method | Path | Roles | Behavior |
|---|---|---|---|
| GET | `/dashboard` | all (public) | `admin` → `admin/dashboard.html` on `layouts/app_shell_sidebar.html`, `200`; `driver` → driver v2 (unchanged); `shipper` → shipper v2 (unchanged); `carrier`/anonymous → v1 (unchanged). |
| GET | `/admin/documents` | admin | unchanged queue; linked from the pending card. |
| GET | `/cargos?status=all` | admin | unchanged cargo list; linked from the sidebar. |
| POST | `/auth/logout` | unchanged | `302` → `/auth/login` (ADR 003/004 untouched). |

No new route. The admin screen reuses `/dashboard` so the existing admin login redirect keeps working
and the public/anonymous contract is unchanged.

## 12. Accessibility

- One `h1` (header greeting); section titles `h2`; row titles `h3`; DOM order sidebar → header → main
  → footer.
- Landmarks: `aside` + `nav aria-label="ناوبری مدیریت"`, `header`, `main`, `footer`; sections use
  `aria-labelledby` pointing at their `h2`.
- Active nav item `aria-current="page"`; every nav item has visible text; placeholders remain links
  with text and normal focus order.
- Weekly chart: the visual bars are `aria-hidden`; the hidden table and visible summary carry every
  number; the scroll container is focusable with a visible label; the legend is text, not colour
  only.
- Stats and chips print labels; severity is text + icon, not colour only.
- Focus ring: `focus-visible:ring-2 focus-visible:ring-[#fbbf24] focus-visible:ring-offset-2` on
  light surfaces; white ring inside the navy sidebar/header/status bar; never white on white.
- Hit targets ≥ 44×44 px (nav 44, logout 44, bell 44, support 44, pending CTA 44).
- Works with JavaScript disabled: the only external script is the pinned Tailwind CDN; zero scripts
  are added by this change; the only form is logout.
- 200 % zoom: sidebar collapses by width, cards reflow, chart scrolls inside its card, no overlap.

## 13. Responsive acceptance

| Width | Expected |
|---|---|
| 320 px | no sidebar column; one horizontal nav strip (scrolls, no page overflow); header stacks; stats 2×2; pending/chart stacked; chart scrolls inside its card; complaints/cargos stacked; status bar wraps; `scrollWidth == clientWidth` |
| 390 / 430 px | same, more breathing room; stat values wrap only if needed; chart still readable |
| 768 px | stats 2×2; pending full width; chart full width; complaints/cargos full width; no page overflow |
| 1024 px | sidebar 288 px on the right, sticky full height; content `lg:grid-cols-3` (pending 1, chart 2); complaints/cargos `lg:grid-cols-2`; header inside content column |
| 1440 px | same sidebar, content capped `max-w-6xl` and centered |
| 200 % zoom | effective width drops below `lg`; strip layout; nothing clipped |

## 14. Security and privacy

- The admin branch renders only for an authenticated `admin`; anonymous/carrier/driver/shipper never
  receive the aggregates, complaints or global cargo rows.
- Queries are global because the admin role authorises them; no user-supplied admin id/scope.
- No phone, national ID, plate, license, password, admin code, cookie, JWT or environment variable is
  rendered. Complaints show an optional display name; recent cargos show the shipper's display name;
  no contact data.
- `Complaint.subject`/`description`, `Cargo.title`/`origin`/`destination` and names are escaped;
  `|safe` is forbidden. Bar heights and the complaint severity mapping are assembled from integers /
  fixed labels, never from user text.
- Money is formatted from `Decimal(str(float))`; no float arithmetic for display.
- No new secret or environment variable; the admin code is not read by this page.
- `/dashboard` remains public, but the admin data branch is unreachable without an admin cookie.

## 15. Acceptance criteria

- **AC-1** A logged-in admin's `GET /dashboard` returns `200` from the sidebar shell: navy sidebar and
  header, `#f3f4f6` canvas, white rounded cards, yellow active nav/accents, Vazirmatn, one external
  script (Tailwind 3.4.17), RTL, no v1 shell card.
- **AC-2** The sidebar shows the brand, «پنل مدیریت», the eight destinations in the mockup order,
  exactly one logout form posting to `/auth/logout`, and a visible active state on «داشبورد».
- **AC-3** Two destinations are real (`/dashboard`, `/cargos?status=all`); the six others are
  `href="#"` + `data-future-route`; the pending card links the real `/admin/documents`. No placeholder
  claims to work.
- **AC-4** The header shows the inline truck, «سلام، {name}» as the only `h1`, the Jalali date, the
  initials avatar, the «مدیر سیستم» orange pill and a bell with no numeric badge; the phone is absent.
- **AC-5** The four stats are real: gross delivered income, total cargos, verified drivers and
  shippers; no value is hard-coded or scoped to another role.
- **AC-6** No card renders a fabricated growth percentage; the growth slot is a neutral «بدون مقایسه»
  and the income card explains that it is gross delivered freight value.
- **AC-7** The pending card counts real pending driver documents, is labelled «مدارک در انتظار
  بررسی» and links `/admin/documents`; it does not claim cargo approvals.
- **AC-8** The weekly chart has seven Saturday–Friday groups from `bookings.created_at`, shows bookings
  and booking value with a CSS-only plot, repeats every number in a hidden table and a visible summary,
  and has a zero state.
- **AC-9** The complaints card shows the five newest rows from the new table with Jalali dates and
  severity text/icons, or an honest empty state; no fake rows.
- **AC-10** The recent-cargos card shows the five newest cargos with derived status labels and shipper
  names; no phone and no fabricated date; empty state.
- **AC-11** The bottom bar shows the static online status + `/health` link, a bell with no count and a
  placeholder online-support CTA; it adds no JavaScript.
- **AC-12** Driver, shipper, carrier and anonymous `GET /dashboard` responses are structurally
  unchanged; the four documented admin assertions are updated and every other test stays green.
- **AC-13** ADR 010 is accepted; `complaints`, `ix_bookings_created_at` and
  `ix_bookings_cargo_completed` exist; `alembic upgrade head` → `check` → `downgrade -1` → `upgrade
  head` passes on scratch PostgreSQL and on the dev SQLite DB. No other schema change.
- **AC-14** New tests are GREEN; the PostgreSQL suite is fully green; the SQLite run has 0 failures;
  `tests/test_auth.py`, `tests/test_booking_concurrency.py` and `tests/test_registration_*` are
  unmodified and green; concurrency passes ×3.
- **AC-15** No new dependency, font, CDN, image asset or JS file; Tailwind stays pinned at 3.4.17;
  `templates/base.html`, `templates/dashboard.html`, `templates/driver/**`, `templates/shipper/**`,
  `app/auth/**`, `app/api/**` and `POST /api/bookings` are untouched.
- **AC-16** No horizontal page scroll at 320/360/390/768/1024/1440 px; the sidebar collapses to the
  nav strip below 1024 px; the chart scrolls inside its card; 200 % zoom has no overlap; the page works
  with JavaScript disabled.

## 16. Test-suite impact

Baseline before this change: **311 passed** (PostgreSQL), **169 passed / 142 skipped / 0 failed**
(SQLite). Alembic head: `4c9b7d21e5a3`.

New file `tests/test_admin_dashboard.py` (target ≈20 tests):

| Test | Asserts |
|---|---|
| `test_admin_dashboard_uses_sidebar_shell` | `200`; navy sidebar/header; `#f3f4f6` canvas; `data-sidebar`, `data-shell-grid`, `data-brand`, `data-panel-label`; Vazirmatn; one Tailwind `<script src>`; `dir="rtl"`; no v1 shell card |
| `test_admin_sidebar_nav_items_and_active_state` | 8 `[data-nav-key]` in the D10 order/labels; real hrefs for dashboard/cargos; six `data-future-route`; `aria-current="page"` on dashboard; `nav` has `aria-label` |
| `test_admin_sidebar_has_single_logout_form` | exactly one `form[action="/auth/logout"]`, a submit button with visible «خروج», inside the sidebar; no second logout form |
| `test_admin_header_identity_date_and_bell` | one `h1` with the admin name/greeting; Jalali date present; admin pill with orange tokens and «مدیر سیستم»; initials avatar; truck SVG `aria-hidden`; bell with no badge/count; phone absent |
| `test_stats_row_has_four_real_cards` | four `[data-stat]` (`income`, `total_cargos`, `active_drivers`, `shippers`); labels/captions; Persian-digit values; `grid-cols-2` + `lg:grid-cols-4` |
| `test_income_is_delivered_sum_and_has_no_fabricated_growth` | seed a completed booking + price; rendered income increases by that price (delta); no `%` in the stats text; neutral growth slot; caption present; a duplicated completed booking does not double-count |
| `test_total_cargos_and_role_counts_are_real` | seed a cargo/shipper; deltas match; `users_by_role` includes all four roles; no hard-coded 35 |
| `test_active_drivers_counts_only_verified` | verified driver with both docs approved increments; pending/unverified does not; caption «تأییدشده» |
| `test_pending_approvals_maps_to_documents` | pending/approved docs seed; delta matches pending documents; label «مدارک در انتظار بررسی»; CTA `href="/admin/documents"`; no «بارهای در انتظار تایید» claim |
| `test_weekly_chart_has_seven_saturday_to_friday_groups` | seven `[data-weekly-day]` in the Persian week order; full labels; two bars per day; `data-weekly-table` has 7 rows; `data-weekly-total` present |
| `test_weekly_chart_uses_booking_dates_and_values` | seed a booking at a known current-week day with a price; that day's booking/value delta matches; a booking outside the week and a cargo with no booking are excluded; labels «رزروها»/«ارزش رزروها» |
| `test_weekly_chart_zero_state` | service call with a fixed `now` in an empty week → `data-weekly-empty`, 0 totals, no bars/division by zero |
| `test_weekly_chart_is_css_only_and_accessible` | no `<canvas>`, no chart `<script>`, no chart dependency; bars `aria-hidden`; hidden table + legend + summary carry numbers; scroll container focusable |
| `test_recent_complaints_ordered_with_severity` | seed 6 complaints across severities/dates; five newest by date/id; subject/date/severity label+icon; no phone; `data-severity` values |
| `test_recent_complaints_empty_state` | no rows → `data-complaints-empty`, placeholder link `/admin/complaints`, no fabricated rows |
| `test_recent_cargos_ordered_and_status_badges` | seed 6 cargos + bookings; five newest by id; status labels waiting/in_transit/delivered/cancelled; shipper name shown; no phone/date |
| `test_recent_cargos_empty_state` | no cargos → `data-recent-cargos-empty`, no rows |
| `test_status_bar_online_bell_and_support` | `data-system-status="online"`, `/health` link, bell no badge, support `data-future-route="/support/live"`, no JS |
| `test_admin_dashboard_isolated_from_other_roles` | carrier/anonymous keep v1 (no admin stats/sidebar); driver/shipper unchanged; admin has no v1 quick links/Fleet card |
| `test_admin_dashboard_has_no_pii_or_secrets` | no phone, national ID, plate, license, password, admin code; no `data-quick-link="admin-documents"`; no `|safe` output markers |

**Global aggregate tests use deltas**: the PostgreSQL schema is session-scoped, so tests seed a row,
read the page before and after, and assert the delta (or compare with a direct query). They never
assert an absolute total. Weekly zero states call `admin_dashboard(now=fixed)` directly.

Also verified manually in Phase 2 (evidence in the PLAN, not in the suite): the two indexes and the
`complaints` table exist and the migration round-trips on PostgreSQL and SQLite.

`tests/test_auth.py`, `tests/test_booking_concurrency.py`, `tests/test_cargo_concurrency.py`,
`tests/test_documents.py`, `tests/test_registration_*.py` and every driver/shipper test stay green
**unmodified** except the four documented admin assertions in D13.

## 17. Manual QA matrix

320 / 360 / 390 / 768 / 1024 / 1440 px; 200 % zoom; keyboard-only; JavaScript disabled. Data:
one admin, at least one verified driver, one pending document, complaints of each severity, bookings
across the current week, cargos in waiting/in-transit/delivered states, another shipper, a carrier, a
driver, a shipper and an anonymous visitor. Expected values are tabulated in
`docs/PLAN-admin-dashboard.md` §Manual QA.

## 18. Rollback

Presentation plus an additive schema change. Revert the app/template/test commits. On a scratch
database, `alembic downgrade -1` drops `complaints` and the two indexes. Existing users, cargos,
bookings and documents are untouched. Complaints rows (new feature) are dropped; documented in ADR
010. A DB-first rollback leaves the new table/indexes unused by the old app and is safe; an app-first
rollback with the new schema present is also safe.

## 19. Out of scope / follow-ups

- Admin user-management list/detail (FR-9), cargo management/moderation, reports, finance/settlement
  and commission, complaint submission/triage/resolution, support chat, settings, notification inbox
  and badge.
- Real growth/period comparisons (needs a snapshot/event table), `cargos.created_at`,
  `users.is_active`/`last_login`, `Cargo.price` → `Numeric`.
- Chart library/dark mode/PWA; dashboard auth gate and RBAC redirect.

## 20. Approved decisions

| ID | Decision | Approved choice |
|---|---|---|
| D1 | Route/role scope | admin at `/dashboard`; carrier/anonymous v1; driver/shipper unchanged; no new route |
| D2 | Layout | reuse `app_shell_sidebar.html` + `_head.html`; add optional `app_footer` block; new admin templates |
| D3 | Schema (ADR 010) | `complaints` table; `ix_bookings_created_at`; partial `ix_bookings_cargo_completed`; no other schema change |
| D4 | Stats | income = gross delivered sum; total cargos; verified drivers; shippers; role counts; **no growth percentages** |
| D5 | Pending approvals | pending driver documents; label «مدارک در انتظار بررسی»; link `/admin/documents`; no cargo approval |
| D6 | Weekly chart | current Jalali week Sat–Fri; `bookings.created_at`; bookings + booking value; CSS-only; accessible table; zero state |
| D7 | Complaints | **A (approved)**: read-only `complaints` table, five newest, severity/dates, empty state; alternative B is not selected |
| D8 | Recent cargos | five newest by `id DESC`; derived status; shipper name; no date; link `/cargos?status=all` |
| D9 | Header | truck SVG; «سلام، {name}»; Jalali date; initials; orange admin pill; bell no count |
| D10 | Sidebar/nav | 8 items; dashboard/cargos real; six placeholders; one logout; mobile strip |
| D11 | Bottom bar | static online + `/health`; bell placeholder; support placeholder; `app_footer` |
| D12 | Formatting/privacy | reuse formatters; `Decimal(str(...))`; Persian digits; no PII/secrets; escaped text, no `|safe` |
| D13 | Tests | new `tests/test_admin_dashboard.py`; four documented existing assertions updated; no unrelated edits |
| D14 | Performance | bounded queries; two booking indexes; no `ix_users_role`; no N+1 |
| D15 | Rollback | revert app/templates/tests; `alembic downgrade -1` drops complaints/indexes; existing data untouched |
| D16 | Out of scope | user/cargo management pages, reports, finance, complaint writes, support chat, settings, notifications, growth, `cargos.created_at`, activity tracking, `Numeric` migration, auth gate |

The approval recorded on 2026-12-03 covers D1–D16 and **ADR 010**, and authorises the four test
updates in D13 once implementation starts. Any change to the stats definitions, the counted statuses,
the schema, the complaint table, the weekly chart basis, the route scope, the layout strategy or the
placeholder set needs this SPEC (and ADR 010 where schema is concerned) updated before coding.


## Superseded — 2026-12-04

The `admin` view defined by this SPEC was replaced by
`docs/SPEC-admin-dashboard-v2.md` (header bar, ten-item sidebar, growth, six-month chart, donut,
activity feed, quick grid, footer) and ADR 011. The driver, shipper, carrier and anonymous views in
this SPEC remain in force. This document stays as the record of the shipped v1 admin screen
(migration `8f1d2c4b6e70`).
