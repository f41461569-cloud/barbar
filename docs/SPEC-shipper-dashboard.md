# SPEC: Shipper Dashboard v2 — Sidebar Shell, Wallet, Cargo Stats, Status Donut

## Status

**Approved — 2026-11-29** (D1–D14), implemented with ADR 009 in Alembic revision `4c9b7d21e5a3`.
Evidence, test counts and the recorded implementation deviations are in
`docs/PLAN-shipper-dashboard.md` §Evidence and §Status.

Implementation notes that refine §9/§15 without changing a decision:

- The wallet is the **first stats card** (`data-stat="wallet"`), not a separate
  `data-wallet-card`; that marker belongs to the driver screen only, so a page can never be mistaken
  for the driver's.
- On mobile the sidebar strip renders **above** the navy header (same `<aside>` first in the DOM) rather
  than below it; the two navy surfaces read as one band, and no element is duplicated or hidden from
  assistive technology.
- `delivered` is computed with a correlated `EXISTS` on a `completed` booking, because the schema's
  partial unique index covers `confirmed` bookings only — a duplicated `completed` row must not be able
  to double a count.

Implementation plan: `docs/PLAN-shipper-dashboard.md`.

Supersedes `docs/SPEC-dashboard.md` **for the `shipper` view only**. Driver v2
(`docs/SPEC-dashboard-v2.md`) and the carrier / admin / anonymous views remain in force and are not
touched by this change.

## 1. Context

Today `GET /dashboard` is one role-aware page (`templates/dashboard.html` on `templates/base.html`):
a white shell card with the user's name, a role pill, a red logout button, three feature cards and a
quick-links row. Since ADR 008 the driver gets a separate app screen
(`templates/driver/dashboard.html` on `templates/layouts/app_shell.html`); the shipper still gets the
v1 hub, which shows **no numbers, no cargo list, no chart and no navigation**.

The shipper already has two real pages, `/shipper/cargos` («بارهای من») and `/shipper/cargos/new`
(«ثبت بار جدید»), both on the v1 shell. The new design is a small back-office application screen for a
shipper: a navy right-hand sidebar with the brand, nine destinations and logout; a navy content header
with a truck illustration, avatar, name and bell; a four-card stats row; a yellow primary CTA; a recent
cargos list; a status donut; an income card and a support card.

Palette: navy `#0a192f` (sidebar + header), yellow `#fbbf24` (active nav, CTA, chart accent), white
cards, light gray `#f3f4f6` canvas, Vazirmatn, inline SVG icons. Layout is two columns from `lg`,
one column with a horizontally scrollable nav strip below `lg`.

## 2. Goals

| ID | Goal |
|---|---|
| G1 | A shipper sees identity, wallet balance, cargo counts, recent cargos, a status breakdown, total income and support on one screen. |
| G2 | The screen matches the mockup's hierarchy and palette (navy sidebar/header, yellow CTA and active nav, white cards, light gray canvas). |
| G3 | Every number is a real query scoped to `current_user.id` — no hard-coded or demo values. |
| G4 | The nine sidebar destinations and the logout work or are honestly marked as placeholders. |
| G5 | RTL, Vazirmatn, responsive 320 px → 1440 px, keyboard accessible, usable with JavaScript disabled. |
| G6 | Driver v2, the carrier/admin/anonymous v1 views, `templates/base.html` and every `/api/*` route are unchanged. |
| G7 | Test-first: RED before any service, route or template edit. |

## 3. Non-goals

- **Money movement**: no top-up, withdrawal, settlement, commission, invoice or payment record. The
  wallet is read-only, exactly as for the driver.
- **Income history**: no revenue table, no monthly series, no growth calculation (see C4).
- **Cargo cancellation, moderation, delivery or in-transit state machines**: no new cargo statuses.
- **Track cargo**, **suggested drivers**, **order history**, **payments/invoices**, **support**,
  **settings** pages: sidebar entries carry `href="#"` + `data-future-route`, the v1 convention.
- **Notifications**: no table, no unread state, no badge count (see C2).
- **New JSON API**, new endpoint or status-code change on any existing route.
- **New tables, columns or a `Cargo.created_at`** (see C3): only one index (D2 / ADR 009).
- **Chart.js or any chart CDN**: the donut is CSS-only (D7).
- **Image assets**: the header truck is an inline SVG (C8). No upload, no external image.
- **Dark mode, animations, PWA, dashboard auth gate.**
- Changing `templates/base.html`, `templates/dashboard.html`, `templates/driver/**`,
  `templates/shipper/cargos.html`, `templates/shipper/cargo_new.html`, `app/api/**` or `app/auth/**`.

## 4. Related documents

- `docs/SPEC-dashboard.md` — v1 dashboard; superseded for the shipper view only.
- `docs/SPEC-dashboard-v2.md` — driver v2; the visual system, formatting helpers, role-scope rule and
  test conventions are reused here.
- `docs/SPEC-registration-v2.md` §10 — navy/yellow/white tokens, Vazirmatn, pinned Tailwind 3.4.17.
- `docs/adr/005-cargo-booking-concurrency.md` — `Booking`, `confirmed`, one confirmed booking per cargo.
- `docs/adr/007-registration-v2-user-model.md` — current `users` shape.
- `docs/adr/008-dashboard-v2-wallet-and-indexes.md` — `users.wallet_balance`, `ix_cargos_status`.
- `docs/adr/009-shipper-dashboard-cargo-index.md` — **to be written and approved with this SPEC**.
- `docs/SRS.md` — FR-3…FR-9 (cargos, slots, BoL, fleet).
- `docs/PLAN-shipper-dashboard.md` — TDD phases, tests, migration checks, QA matrix.
- `AGENTS.md` — spec/plan gate, TDD, PostgreSQL concurrency rule, ADR for model changes.

## 5. Constraint conflicts — read before approving

The mockup assumes features the schema does not have. None of them is faked in the UI; each is either
mapped onto real data or shown as an honest empty/placeholder state.

| # | Mockup requirement | Reality in the code today | Resolution |
|---|---|---|---|
| **C1** | Donut: تحویل شده / در حال حمل / در انتظار راننده / لغو شده | `Cargo.status` is a free string and **only** `available` or `booked` is ever written (`cargo_service.create_cargo`, `cargo_booking_service.book_cargo`). There is no cancellation, no moderation, no delivery transition. `Booking.status` is set to `confirmed` on booking and `completed` by nothing. | **D3**: derive four buckets. `waiting = Cargo.status='available'`; `in_transit = Cargo.status='booked'` with no `completed` booking; `delivered = Cargo.status='booked'` with a `completed` booking; `cancelled = Cargo.status NOT IN ('available','booked')` (a real, currently **0** query, kept for the mockup's fourth slice). The «لغو شده» slice stays 0 until a cancellation feature exists, and the legend prints the real count. |
| **C2** | Notification bell (with a count) | The driver's badge came from `driver_documents`; shippers have no documents, no events and no notifications. | **D8**: the bell is an `<a>` with `aria-label="اعلان‌ها"`, **no badge and no number**, and `href="#"` + `data-future-route="/notifications"`. A decorative 0 would be a fake count. |
| **C3** | Recent cargos list, "recent" | `Cargo` has **no `created_at`** (only `id`). `Booking.created_at` exists but a cargo may have no booking. | **D4**: order by `Cargo.id DESC` (`LIMIT 5`) — the id is monotonic, so this is the true insertion order. The card is titled «تازه‌ترین بارها» and shows **no date**. Adding `cargos.created_at` needs its own ADR and backfill; listed as a follow-up. |
| **C4** | Income card **with a growth percentage** | There is no payments, invoice or settlement table and no historical snapshot. `Cargo.price` is a `Float` asking price; no amount is ever marked as earned or paid. | **D5**: total income = `SUM(Cargo.price)` over the shipper's **delivered** cargos (C1 bucket, currently 0). The growth chip is **omitted**, replaced by «داده تاریخی موجود نیست» on the same line. A percentage cannot be computed from a schema with no paid-at or period data, and is not invented. |
| **C5** | Wallet balance | `users.wallet_balance Numeric(14,0)` already exists for **all** roles (ADR 008); shippers carry `0`. | **D1**: read `users.wallet_balance` for `current_user.id`. **No column, no migration for the wallet**; no new ADR for it. Nothing writes it from the shipper UI. |
| **C6** | Per-shipper counts by status | `ix_cargos_status` is on `status` alone; every shipper query filters `shipper_id` **and** groups by `status`, so it would scan all cargos. | **D2**: add `Index("ix_cargos_shipper_status", "shipper_id", "status")`. A schema change ⇒ **ADR 009** (AGENTS.md). |
| **C7** | Twelve-column dashboard with a right sidebar | The existing app shell is single-column `max-w-3xl` with a bottom-nav slot (`templates/layouts/app_shell.html`); it cannot host a full-height sidebar. | **D6**: new `templates/layouts/app_shell_sidebar.html`. The `<head>` contract is extracted to `templates/layouts/_head.html` and `app_shell.html` is switched to include it — byte-identical output, so every driver test stays green. `base.html` untouched. |
| **C8** | Header truck image | The repo ships no image assets (`uploads/` is user uploads only) and no static directory. | **D9**: inline SVG truck illustration (navy/yellow, `role="img"` + `aria-label="باربر هوشمند"`). No new binary asset, no CDN image. |
| **C9** | Donut chart (CSS **or Chart.js**) | Chart.js would be a new CDN `<script>`; driver v2's contract is one external script and no client JS. | **D7**: CSS `conic-gradient` donut with an inline `style` attribute whose four stop angles are computed **server-side** from the counts, plus an accessible legend that prints every count as text. Full pie when total is 0 renders as a neutral ring with «بدون بار» in the middle. |
| **C10** | Sidebar collapses on mobile (JS or CSS) | No client JS is allowed (G5, C9). | **D10**: below `lg` the same `<aside>` element becomes a horizontally scrollable, RTL nav strip under the header (10 items incl. logout). No drawer, no toggle, no JS; nothing is hidden from the DOM. |
| **C11** | «در حال بررسی» / «تأیید شده» cargo states | There is no cargo moderation or approval column; those labels exist nowhere in the code. | **D3**: the list and the legend use only the four real states above («در انتظار راننده», «در حال حمل», «تحویل شده», «لغو شده»). The mockup's review/approve wording is dropped; introducing moderation is a separate feature. |
| **C12** | «رانندگان پیشنهادی» (suggested drivers) | No matching, ranking, rating or driver-discovery feature exists; `/cargos` lists cargos, not drivers. | **D12**: placeholder `data-future-route="/shipper/suggested-drivers"`. No half-built list of all drivers (that would leak phone numbers — see §14). |
| **C13** | Nine nav destinations | Only three exist: `/dashboard`, `/shipper/cargos/new`, `/shipper/cargos`. | **D11**: the three real ones link normally; the other six are `href="#"` + `data-future-route`, keyboard reachable, announcing their real label. |
| **C14** | Existing tests describe the shipper dashboard as v1 | Four assertions currently pin the shipper to v1 markup. | **D13** and §15: update exactly those, keep every other assertion, add no deletion. |

## 6. Decisions (proposed defaults; approval = §20)

### D1 — Wallet read

`users.wallet_balance` (already `Numeric(14,0)`, `NOT NULL DEFAULT 0`, `CHECK >= 0`) is read for the
signed-in user only. No shipper-specific wallet, no ledger, no write path. The card is hidden when the
value cannot be read (`None` → `Decimal(0)`), never rendered for another role.

### D2 — One new index, no new table (ADR 009)

`Index("ix_cargos_shipper_status", "shipper_id", "status")` on `Cargo.__table_args__`, keeping
`ix_cargos_status`. It serves the four bucket counts, the total count and the «تازه‌ترین بارها» list
(`shipper_id` prefix, then status grouping, then `id DESC`).

| Option | Change | Verdict |
|---|---|---|
| **A (recommended)** | composite `(shipper_id, status)` index | Every dashboard query is per-shipper; one migration, no new table. |
| B | reuse `ix_cargos_status` only | Counts still scan all cargos of all shippers; the driver wallet/available-cargo query keeps its index. |
| C | new `cargo_status_history` / `payments` tables | Needed for real income/growth and for delivered/cancelled states; explicitly out of scope here. |

ADR 009 records the index, the rejected tables, and the C4/C1 follow-ups. **No other schema change** —
`Cargo.created_at`, moderation columns and payment tables each need their own ADR.

### D3 — Status buckets (see C1, C11)

One `SELECT` over `cargos` left-joined to `bookings`, conditional aggregation:

```
total       = count(*)                                    where shipper_id = :uid
waiting     = count(*) where status = 'available'
in_transit  = count(*) where status = 'booked' and completed_booking = 0
delivered   = count(*) where status = 'booked' and completed_booking = 1
cancelled   = count(*) where status not in ('available','booked')
```

`completed_booking = 1` means a `bookings` row for that cargo with `status = 'completed'`. Because at
most one confirmed booking exists per cargo (ADR 005), a `LEFT JOIN` on
`bookings.cargo_id = cargos.id AND bookings.status = 'completed'` cannot fan out rows.
`total = waiting + in_transit + delivered + cancelled` is asserted by a test; if a future status is
added without updating this expression, that test fails rather than the chart silently lying.

### D4 — Recent cargos (see C3)

Five latest cargos of the shipper by `id DESC`: `title`, `origin → destination`, weight (`kg`), status
chip, and amount (`Cargo.price` via `toman`). No date is shown, because no trustworthy date exists. If
the shipper has no cargos, one empty state card («هنوز باری ثبت نکرده‌اید») with a yellow «ثبت بار
جدید» link replaces the list.

### D5 — Income card (see C4)

- Amount: `SUM(Cargo.price)` over the **delivered** bucket, formatted with `format_toman`
  (`Decimal`-safe: `price` is `Float`, so it is converted with `Decimal(str(value))` before
  formatting; it is never used for arithmetic beyond the SUM).
- Growth: **not rendered**. The card's secondary line reads «رشد درآمد پس از فعال‌شدن پرداخت‌ها
  نمایش داده می‌شود.» — an explanation, not a number.
- Label «درآمد کل» and a link to `data-future-route="/shipper/payments"` («مشاهده پرداخت‌ها»),
  marked as a placeholder like the sidebar entry.

### D6 — Layout (see C7)

`templates/layouts/_head.html` holds the existing head contract (charset, viewport,
`color-scheme: light`, Vazirmatn preconnect + stylesheet, pinned Tailwind `3.4.17`, `tailwind.config`
with `vazir`, FOUC guard). `app_shell.html` includes it and keeps its current markup; the new
`app_shell_sidebar.html` includes the same partial and renders:

```
<body class="min-h-screen bg-[#f3f4f6] font-vazir text-slate-900 antialiased" data-app-shell>
  <div class="lg:flex lg:min-h-screen" data-shell-grid>
    <aside data-sidebar> … brand, nav (9), logout … </aside>
    <div class="flex min-w-0 flex-1 flex-col">
      {% block app_header %}…{% endblock %}
      <main class="mx-auto w-full max-w-6xl flex-1 px-4 pb-10 pt-5 lg:px-6">
        {% block content %}{% endblock %}
      </main>
    </div>
  </div>
</body>
```

RTL is document-level, so `aside` first in DOM renders on the **right**. `min-w-0` on the content column
is required so long cargo titles cannot widen the page.

`templates/base.html` and `templates/dashboard.html` are not modified. Carrier/admin/anonymous keep the
v1 dashboard byte-identically.

### D7 — Donut (see C9)

- One `<div data-donut role="img" aria-label="…">` with `background: conic-gradient(#0a192f 0deg Xdeg,
  #fbbf24 Xdeg Ydeg, #94a3b8 Ydeg Zdeg, #e2e8f0 Zdeg 360deg)` in an inline `style` attribute; angles are
  computed in Python (`_donut_stops`), not in JS and not in the template.
- Four slices, clockwise from 12 o'clock in the order in-transit, delivered, waiting, cancelled.
  A zero-count slice gets 0° and therefore no colour.
- Inner hole: an absolutely positioned white circle (`rounded-full`) with the total and the label
  «کل سفارش‌ها».
- Legend: `<ul data-donut-legend>` with one `<li data-legend="in_transit|delivered|waiting|cancelled">`
  each, a coloured swatch (`aria-hidden`), the label and the **Persian count as text**. The chart is
  decorative; the legend carries the data, so a screen reader never needs the aria-label to be parsed.
- Total 0: neutral `conic-gradient(#e2e8f0 0deg 360deg)` ring, «بدون بار» in the hole.
- No `<canvas>`, no `<script>`, no chart dependency in `requirements.txt`.

### D8 — Bell (see C2)

44×44 `<a data-notification-bell href="#" data-future-route="/notifications">`, white bell SVG,
`aria-label="اعلان‌ها"`, **no badge element**. When a notifications feature lands, the badge and count
arrive with it (follow-up).

### D9 — Truck header art

Navy header (`bg-[#0a192f]`), inline SVG truck (≤ 220 px wide, `aria-hidden="true"` because the brand
name is adjacent text), a short line «خلاصهٔ بارهای شما» as `h2`, then the identity block: avatar
initials (reuse `initials()`), name, and the existing shipper pill tokens
(`border-emerald-200 bg-emerald-50 text-emerald-700`, `data-role-badge`, label «صاحب کالا / انبار») so
the existing identity test keeps its tokens; the pill is restyled for navy (solid `bg-emerald-50`
still reads > 7:1 with `text-emerald-700`), bell, logout entry is in the sidebar (D11).

### D10 — Mobile collapse (see C10)

| Width | Sidebar | Header | Content |
|---|---|---|---|
| `< lg` | one horizontal strip under the header: `flex overflow-x-auto` with `snap-x`, 44 px items, brand hidden | shown, compact | one column, `px-4` |
| `lg` (1024) | sticky right column `lg:w-72`, full height, `lg:h-screen`, `lg:overflow-y-auto` | inside the content column | two columns, `lg:px-6` |
| `xl` / 1440 | same 288 px sidebar, content `max-w-6xl` centered | same | same |

The strip order is the DOM order of the sidebar: brand is `lg:block`, nav items stay. Active item keeps
`aria-current="page"` and the yellow marker in both presentations.

### D11 — Navigation targets

| # | Label | `href` | Real? |
|---|---|---|---|
| 1 | خانه | `/dashboard` | yes, `aria-current="page"`, yellow marker |
| 2 | ثبت بار جدید | `/shipper/cargos/new` | yes |
| 3 | بارهای من | `/shipper/cargos` | yes |
| 4 | پیگیری بار | `#` + `data-future-route="/shipper/track"` | no |
| 5 | رانندگان پیشنهادی | `#` + `data-future-route="/shipper/suggested-drivers"` | no |
| 6 | سوابق سفارش‌ها | `#` + `data-future-route="/shipper/orders"` | no |
| 7 | پرداخت‌ها و فاکتورها | `#` + `data-future-route="/shipper/payments"` | no |
| 8 | پشتیبانی | `#` + `data-future-route="/support"` | no |
| 9 | تنظیمات | `#` + `data-future-route="/shipper/settings"` | no |
| 10 | خروج | submit inside `<form method="post" action="/auth/logout">` | yes |

Every item is a real link with visible text; placeholders keep `href="#"`, `data-future-route` and a
visible «به‌زودی» dot? **No** — no extra decorative badge; the v1 convention (href `#` +
`data-future-route`) is enough and is what the existing tests know. Logout is the only `<button>` in the
sidebar, at the bottom on `lg` and last in the strip below `lg`; it is navy-on-white at rest with the
same accessible name «خروج». Exactly one logout form exists in the DOM.

### D12 — Suggested drivers and tracking (see C12)

Placeholders only. Listing drivers would expose `users.phone`/`plate_number` to a shipper without any
authorisation model, so it is explicitly refused here, not deferred silently.

### D13 — Which roles change

| Visitor | Response |
|---|---|
| `shipper` | new sidebar screen (this SPEC), `200`, same path `GET /dashboard` |
| `driver` | unchanged driver v2 |
| `carrier`, `admin` | unchanged v1 dashboard (Fleet card for both) |
| anonymous | unchanged v1 anonymous view (`200`, generic greeting, three cards) |

`/dashboard` stays public, same path/method/status; only the shipper branch's template and context
change. The shipper branch is selected with `current_user.role.value == "shipper"`.

### D14 — Formatting and privacy

Reuse `app/pages/dashboard.py`'s `format_toman`, `format_jalali` (not needed in v2, no dates are shown),
`format_number`, `initials`. Money is rendered from `Decimal(str(...))` with Persian digits and
`٬`; counts with `format_number`. The page never renders a phone, national ID or plate (§14). No
`|safe`; `Cargo.title`, `origin`, `destination` are shipper-supplied text and stay escaped.

## 7. Page structure

```
GET /dashboard  (role == shipper)
└── layouts/app_shell_sidebar.html
    ├── aside[data-sidebar]  (navy #0a192f, right on lg, horizontal strip below lg)
    │   ├── brand: truck mark + «باربر هوشمند» (data-brand="smart-freight")
    │   ├── nav[aria-label="ناوبری اصلی"] (9 items, data-nav-key=home|new|list|track|drivers|orders|payments|support|settings)
    │   └── form[action="/auth/logout"] > button[data-sidebar-logout] «خروج»
    └── content column
        ├── header[data-shipper-header] (navy): truck SVG, «خلاصهٔ بارهای شما», avatar+name+shipper pill, bell
        └── main (canvas #f3f4f6, max-w-6xl)
            ├── stats row        (data-stats-row, 4 cards, data-stat=wallet|in_transit|delivered|total)
            ├── primary CTA      (data-cta="new-cargo", «ثبت بار جدید» → /shipper/cargos/new)
            ├── grid lg:grid-cols-3
            │   ├── recent cargos (data-recent-cargos, up to 5) or empty state
            │   └── status donut  (data-status-chart: donut + legend)
            └── grid lg:grid-cols-2
                ├── income card   (data-income-card)
                └── support card  (data-support-card)
```

One `h1` per page: the shipper's name in the header. Section titles are `h2`; cargo rows are `h3`.

## 8. Visual tokens

| Token | Value | Use |
|---|---|---|
| Navy | `#0a192f` | sidebar, header, primary text on yellow, donut slice |
| Navy elevated | `#112240` | sidebar hover surface, inactive strip item |
| Yellow | `#fbbf24` | active nav marker, CTA, avatar ring, donut slice |
| Yellow hover | `#fcd34d` | CTA hover |
| Canvas | `#f3f4f6` | page background |
| Card | `#ffffff` + `rounded-2xl border border-slate-200 shadow-sm` | every card |
| Slate 400/500 | `#94a3b8` / `#64748b` | waiting slice, muted text |
| Slate 200 | `#e2e8f0` | cancelled slice, empty ring |

- Sidebar: `bg-[#0a192f] text-white`; active item `bg-[#fbbf24] text-[#0a192f] font-bold` with
  `aria-current="page"`; inactive `text-slate-300 hover:bg-[#112240] hover:text-white`.
- Cards `rounded-2xl`, controls `rounded-xl`, pills `rounded-full`; no `rounded-3xl`.
- Icons: inline 24 px stroke SVGs (`stroke-width="1.8"`, `aria-hidden="true"`) for all nine nav items,
  the bell, each stat, the CTA and support. No icon font.
- No violet/pink/`from-purple-*` tokens; the only gradient allowed is the truck illustration's flat
  navy/yellow shapes (no gradient backgrounds).
- Contrast: white on navy ≥ 12:1; navy on yellow ≥ 8:1; `text-slate-500` on white ≥ 4.6:1;
  slate-300 on navy for inactive labels ≥ 7:1.

## 9. Component contracts

### 9.1 Sidebar

- `aside data-sidebar class="bg-[#0a192f] lg:sticky lg:top-0 lg:h-screen lg:w-72 lg:shrink-0
  lg:overflow-y-auto"`, inner padding `p-4 lg:p-5`.
- Brand row (visible `lg` only): white truck SVG 32 px + «باربر هوشمند» `text-base font-bold text-white`,
  `data-brand="smart-freight"`.
- Nav: `flex gap-2 overflow-x-auto pb-2 lg:flex-col lg:overflow-visible` — same element at every width.
  Each item `flex min-h-11 items-center gap-2 rounded-xl px-3 py-2 text-sm whitespace-nowrap`.
- Logout: separated by `mt-4 border-t border-white/10 pt-4` on `lg`; button
  `w-full rounded-xl bg-white/10 px-3 py-2.5 text-sm font-bold text-white hover:bg-white/20` with a
  logout SVG and the text «خروج»; `data-sidebar-logout`. Below `lg` it is the last item of the strip
  (min 44 px).

### 9.2 Header

- `header data-shipper-header class="bg-[#0a192f] text-white"`, inner
  `mx-auto flex max-w-6xl flex-col gap-4 px-4 py-5 sm:flex-row sm:items-center sm:justify-between lg:px-6`.
- Truck SVG at the start, `h-16 w-auto` (decorative), `<h2 class="text-sm text-slate-300">خلاصهٔ
  بارهای شما</h2>` above the identity row on mobile.
- Identity: avatar 44 px (`bg-[#fbbf24]/15 text-[#fbbf24] ring-2 ring-[#fbbf24]/40`, initials,
  `aria-hidden`), `<h1 data-shipper-name>` = name, and the shipper pill (`data-role-badge`,
  «صاحب کالا / انبار», `border-emerald-200 bg-emerald-50 text-emerald-700`, `px-2 py-0.5 text-[11px]`).
- Bell per D8, 44×44, white icon, placed after the identity block.

### 9.3 Stats row

`grid grid-cols-2 gap-3 lg:grid-cols-4`.

| # | `data-stat` | Label | Value | Icon |
|---|---|---|---|---|
| 1 | `wallet` | موجودی کیف پول | `format_toman(wallet_balance)` | wallet |
| 2 | `in_transit` | بارهای در حال حمل | D3 `in_transit` | truck |
| 3 | `delivered` | بارهای تحویل شده | D3 `delivered` | check circle |
| 4 | `total` | کل بارهای ثبت شده | D3 `total` | stack |

Card: `rounded-2xl border border-slate-200 bg-white p-4 shadow-sm`, yellow icon tile
(`bg-[#fbbf24]/15 text-[#0a192f]`), value `text-xl font-bold text-[#0a192f]` (wallet value may wrap to
two lines at 320 px — `break-words`), label `text-xs leading-5 text-slate-500`. Every value is text with
Persian digits; no value is conveyed by colour alone.

### 9.4 Primary CTA

`<a href="/shipper/cargos/new" data-cta="new-cargo">` — full width, `h-14`, yellow `#fbbf24`, navy
`text-base font-bold`, box-plus icon and «ثبت بار جدید», `shadow-lg shadow-amber-500/20`,
`focus-visible:ring-2 focus-visible:ring-[#fbbf24] focus-visible:ring-offset-2`.

### 9.5 Recent cargos

`<section data-recent-cargos>` white card, `h2` «تازه‌ترین بارها» + a small «همه بارها» link to
`/shipper/cargos`. Each row (`<article data-cargo-row="{id}">`, `border-b border-slate-100 last:border-0 py-3`):

| Element | Source |
|---|---|
| title | `Cargo.title` (`text-sm font-bold`, truncate with `line-clamp-1`) |
| route | `Cargo.origin` ← `Cargo.destination` (`text-xs text-slate-500`) |
| weight | `format_number(round(weight_kg))` + «کیلوگرم» |
| amount | `format_toman(price)` |
| status chip | D3 bucket → label + chip tokens; never a colour-only signal (label text inside) |

Empty state: `<div data-recent-cargos-empty>` with muted icon, «هنوز باری ثبت نکرده‌اید.» and a yellow
link «ثبت اولین بار» to `/shipper/cargos/new`. It replaces the list block exactly once.

### 9.6 Status chart

`<section data-status-chart>` white card, `h2` «وضعیت سفارش‌ها». Layout
`flex flex-col items-center gap-4 sm:flex-row sm:items-center`. Donut 140 px with legend beside it on
`sm+`, under it at 320 px. Contracts per D7. Each legend row: swatch, label, count; `data-legend` keys
`in_transit`, `delivered`, `waiting`, `cancelled`; the counts use `format_number`. A caption under the
list states «مجموع: {total}» so the donut total is available as text.

### 9.7 Income and support

- `data-income-card`: white card, `h2` «درآمد کل», amount in `text-2xl font-bold text-[#0a192f]`
  (D5, `format_toman(delivered_income)`), and the explanatory line of D5 in `text-xs text-slate-500`.
  A yellow-outline link «مشاهده پرداخت‌ها» → `data-future-route="/shipper/payments"`.
- `data-support-card`: navy card (`bg-[#0a192f] text-white`), inline SVG operator/headset illustration
  (no photo asset), `h2` «پشتیبانی», one line «همیشه در کنار شما», and a yellow button
  `<a data-cta="support" href="#" data-future-route="/support">تماس با پشتیبانی</a>` —
  `bg-[#fbbf24] text-[#0a192f]`, full width on mobile.

## 10. Data and queries

New/changed model (ADR 009 only):

| Item | Change |
|---|---|
| `cargos` | add `Index("ix_cargos_shipper_status", "shipper_id", "status")`; keep `ix_cargos_status`. |
| `users` | none — `wallet_balance` exists from ADR 008. |
| everything else | none. |

New function in `app/services/dashboard_service.py` (the driver function is untouched):

```python
@dataclass(frozen=True)
class ShipperDashboardSummary:
    wallet_balance: Decimal
    total: int
    waiting: int
    in_transit: int
    delivered: int
    cancelled: int
    delivered_income: Decimal
    recent_cargos: list[RecentCargo]

def shipper_dashboard(db: Session, *, shipper_id: int) -> ShipperDashboardSummary
```

- one `SELECT` with conditional aggregation over `cargos LEFT JOIN bookings` for the four buckets, the
  total and `SUM(CASE WHEN delivered THEN price ELSE 0 END)`;
- one `SELECT` of the five latest cargos (`id DESC`, `limit 5`) with a derived status per row (same
  expression, evaluated in SQL as a `CASE` so Python never loops over all cargos);
- one `SELECT users.wallet_balance`.
No writes, no `SELECT *`, no N+1, no per-row query.

`app/pages/shipper_dashboard.py` builds the context: formatted strings, chip labels/classes, the donut
`style` string from `_donut_stops(counts)`, and the recent-cargo rows. It imports the formatters from
`app/pages/dashboard.py` rather than duplicating them.

## 11. Route contract

| Method | Path | Roles | Behavior |
|---|---|---|---|
| GET | `/dashboard` | all (public) | `shipper` → `shipper/dashboard.html` on `layouts/app_shell_sidebar.html`, `200`; `driver` → driver v2 (unchanged); carrier/admin/anonymous → v1 (unchanged). |
| POST | `/auth/logout` | unchanged | `302` → `/auth/login` (ADR 003/004 untouched). |
| GET | `/shipper/cargos`, `/shipper/cargos/new` | unchanged | Existing pages keep `base.html` and their current markup in this change. |

No new route. `/shipper/cargos` and `/shipper/cargos/new` are only **linked**; redesigning them is a
follow-up so the change stays reviewable.

## 12. Accessibility

- One `h1` (shipper name); header tagline, stats labels, section titles, cargo titles and chart title are
  `h2`/`h3` in DOM order.
- Landmarks: `aside` + `nav aria-label="ناوبری اصلی"`, `header`, `main`; the chart section has
  `aria-labelledby` pointing at its `h2`.
- Active nav item `aria-current="page"`; every nav item has visible text; placeholders are still links
  with text and keep focus order (no `tabindex="-1"`).
- Donut is `role="img"` with a composed `aria-label` («توزیع سفارش‌ها: در حال حمل ۲، تحویل شده ۱، …»);
  the legend repeats every number as text; the hole text is not the only source of the total.
- Status chips print their label, not just a colour; the four legend swatches are `aria-hidden` because
  the label text is adjacent.
- Focus ring: `focus-visible:ring-2 focus-visible:ring-[#fbbf24] focus-visible:ring-offset-2` on light
  surfaces, white ring inside the navy sidebar/header; never white on white.
- Hit targets ≥ 44×44 px (nav 44, CTA 56, bell 44, logout 44, chart has no interactive parts).
- Horizontally scrolling nav strip is keyboard reachable and scrolls with the arrow keys (native
  overflow scroll), with `scrollbar-width: thin`; no `overflow: hidden` on the page body.
- Works with JavaScript disabled: zero scripts added by this change; the only form is logout.
- 200 % zoom: sidebar collapses by width (CSS), no overlap, cards reflow.

## 13. Responsive acceptance

| Width | Expected |
|---|---|
| 320 px | no sidebar column; one horizontal nav strip (scrolls, no page overflow), header stacks, stats 2×2, recent list single column, donut above legend, income/support stacked, `scrollWidth == clientWidth` |
| 390 / 430 px | same, more breathing room; wallet value stays on one line |
| 768 px | stats 2×2, chart and list side by side inside the 3-column grid start (`md` keeps list full width until `lg`), no page overflow |
| 1024 px | sidebar 288 px on the right, sticky full height, content 2 columns (`lg:grid-cols-3` for list+chart), header inside content column |
| 1440 px | same sidebar, content capped `max-w-6xl` and centered |
| 200 % zoom | sidebar collapses when the effective width drops below `lg`; nothing clipped |

## 14. Security and privacy

- Queries are keyed by `current_user.id`; no shipper id is accepted from the query string or form.
- No phone, national ID, plate, license or password field is rendered — the existing identity test's
  no-phone assertion is repeated for the new page.
- No suggested-driver list and no tracking detail: both would expose other users' contact data or
  cargo ownership without an authorisation model (D12).
- `Cargo.title`, `origin`, `destination` are user-supplied; Jinja autoescaping stays on and `|safe` is
  forbidden. The donut's inline `style` is assembled from integers only, never from user text.
- Amounts are formatted from `Decimal`; no float arithmetic for money display.
- No secret, cookie, JWT or environment variable is added or read.

## 15. Test-suite impact

Baseline before this change: **293 passed** (PostgreSQL), **151 passed / 142 skipped / 0 failed**
(SQLite).

New file `tests/test_shipper_dashboard.py` (PostgreSQL-gated for logged-in markup, like
`tests/test_dashboard_v2.py`).

**Existing tests that this change breaks — all must be updated in the same commit**

| File / test | Current assertion | Required change | Why |
|---|---|---|---|
| `tests/test_core_ui.py::test_dashboard_cargo_link_and_quick_links` (lines 520–522) | shipper dashboard contains `data-quick-link="shipper-cargos"` and `data-quick-link="shipper-cargo-new"` | assert `data-nav-key="list"` → `/shipper/cargos` and `data-nav-key="new"` → `/shipper/cargos/new` | the v1 quick-link row is replaced for the shipper; the two destinations are preserved, so the intent of the test survives |
| `tests/test_ui_templates.py::test_dashboard_role_identity[shipper]` (lines 413–452) | name, «صاحب کالا / انبار», emerald pill tokens, no Fleet, **and** `data-wallet-card`/`data-stats-row` must be absent for shipper | keep name/label/pill-tokens/no-phone/no-Fleet; move the wallet/stats assertions to `role == "driver" or role == "shipper"` and add `data-sidebar` for shipper | the shipper card is now v2 and carries a wallet card and stats row |
| `tests/test_dashboard_v2.py::test_non_driver_and_anonymous_keep_v1` (lines 396–401) | loops over `("shipper", "carrier", "admin")` asserting no wallet/stats/bottom-nav | loop over `("carrier", "admin")`; add the shipper to a new assert that it has **no** `data-bottom-nav` but **has** `data-sidebar` | shipper left the v1 set; carrier/admin/anonymous stay v1 |
| `tests/test_ui_templates.py::test_dashboard_uses_same_shell_and_destructive_logout` (lines 184–194) | anonymous: `bg-white`, no `backdrop-blur`, red logout button | **unchanged** (anonymous path untouched) | anti-regression: proves the v1 dashboard still renders for anonymous |
| `tests/test_ui_templates.py::test_dashboard_grid_and_container`, `test_dashboard_shows_three_cards_anonymously`, `test_dashboard_header_single_h1_generic_greeting_and_logout`, `test_dashboard_ignores_invalid_cookie` | anonymous v1 markup | **unchanged** | anonymous view is not modified |
| `tests/test_dashboard_v2.py` driver tests (all) | driver v2 | **unchanged** — including `body.count("backdrop-blur") == 1` (the shipper page has no glass surface) and `"max-w-6xl" not in body` (driver only) | `_head.html` extraction must not alter output; the shipper page is a different URL response |

New tests (target ≈16):

| Test | Asserts |
|---|---|
| `test_shipper_dashboard_uses_sidebar_shell` | `200`; navy `bg-[#0a192f]` sidebar and header; `#f3f4f6` canvas; `data-sidebar`, `data-shell-grid`, `data-brand`; Vazirmatn; one `<script src>` = Tailwind 3.4.17; `dir="rtl"`; no `base.html` shell card |
| `test_sidebar_nav_items_and_active_state` | 9 `[data-nav-key]` items in the mockup order with the D11 labels; real hrefs for home/new/list; `data-future-route` for the other six; `aria-current="page"` on «خانه»; `nav` has `aria-label` |
| `test_sidebar_has_single_logout_form` | exactly one `form[action="/auth/logout"]`, a submit button with visible «خروج», inside the sidebar; no second logout form on the page |
| `test_header_identity_and_bell` | one `h1` = name; shipper pill `data-role-badge` with emerald tokens; avatar initials; `data-notification-bell` with **no** count/badge; phone absent; truck SVG marked `aria-hidden` |
| `test_stats_row_is_four_real_cards` | four `[data-stat]` (`wallet`, `in_transit`, `delivered`, `total`), labels exactly as §9.3, Persian-digit values matching seeded data, `grid-cols-2` + `lg:grid-cols-4` |
| `test_wallet_balance_formats_toman` | `12500000` → «۱۲٬۵۰۰٬۰۰۰ تومان»; `0` → «۰ تومان» |
| `test_primary_cta_targets_new_cargo` | `data-cta="new-cargo"`, `href="/shipper/cargos/new"`, text «ثبت بار جدید», `h-14` + yellow |
| `test_recent_cargos_are_scoped_and_ordered` | five newest by id; another shipper's cargo absent; title/origin/destination/weight shown; status chip label present; a sixth cargo is not rendered |
| `test_recent_cargos_empty_state` | shipper with no cargo → `data-recent-cargos-empty` once, no `data-cargo-row`, link to `/shipper/cargos/new` |
| `test_status_chart_buckets` | seeded: 2 available, 1 booked+confirmed, 1 booked+completed, 1 with a future status → legend `waiting=2`, `in_transit=1`, `delivered=1`, `cancelled=1`; "total = sum" assertion; conic-gradient string present with 4 stops; no `<canvas>`/`<script>`; accessible label contains the numbers |
| `test_status_chart_zero_state` | no cargos → ring `#e2e8f0`, «بدون بار», counts 0 |
| `test_income_card_has_no_fabricated_growth` | amount equals SUM(price) of delivered; no `%` and no «رشد» number; the explanatory line is present; link is a `data-future-route` placeholder |
| `test_support_card_and_cta` | navy card, operator SVG, `data-cta="support"` → `data-future-route="/support"` |
| `test_counts_do_not_leak_other_shippers` | two shippers with different totals; the rendered numbers differ and neither equals the global count |
| `test_driver_carrier_admin_anonymous_unchanged` | driver still has driver v2 markers; carrier/admin still v1 (no sidebar, no wallet); anonymous still the generic v1 page (this is the mirror of the updated guard) |
| `test_shipper_dashboard_marks_placeholders` | the six placeholder links all carry `href="#"` **and** `data-future-route`; no placeholder is styled as a success/disabled control |

Also: `ix_cargos_shipper_status` existence and PostgreSQL migration round-trip are verified manually in
Phase 2 (evidence recorded in the PLAN), not in the suite.

`tests/test_auth.py`, `tests/test_booking_concurrency.py`, `tests/test_cargo_concurrency.py`,
`tests/test_documents.py`, `tests/test_registration_*.py` and every driver test must stay green
**unmodified**.

## 16. Acceptance criteria

- **AC-1** A logged-in shipper's `GET /dashboard` returns `200` from the sidebar shell: navy sidebar and
  header, `#f3f4f6` canvas, white rounded cards, yellow CTA/active nav, Vazirmatn, one external script,
  RTL, no v1 shell card.
- **AC-2** The sidebar shows the brand, the nine destinations in the mockup order, exactly one logout
  form posting to `/auth/logout`, and a visible active state on «خانه».
- **AC-3** Three of nine destinations are real (`/dashboard`, `/shipper/cargos/new`, `/shipper/cargos`);
  the other six are `href="#"` + `data-future-route`. No placeholder claims to work.
- **AC-4** The header shows the inline truck art, avatar initials, the shipper name as the only `h1`, and
  the shipper role pill with its existing tokens; the bell has no numeric badge; the phone is absent.
- **AC-5** The four stats are real and scoped: wallet from `users.wallet_balance`, in-transit, delivered
  and total from the shipper's own cargos; no count includes another shipper's cargo.
- **AC-6** The yellow CTA «ثبت بار جدید» links to `/shipper/cargos/new` and is a full-width 56 px control.
- **AC-7** The recent list shows the five newest cargos (id desc) with title, route, weight, amount and a
  real status label; with no cargos one empty state renders instead.
- **AC-8** The donut is CSS-only (no canvas, no chart script), reflects the four D3 buckets, prints every
  count in the legend, has an accessible label with the numbers, and renders a neutral zero state.
- **AC-9** The income card shows the delivered sum, renders **no** growth percentage, and explains why;
  the support card has an inline illustration and a `data-future-route` CTA.
- **AC-10** Driver, carrier, admin and anonymous `GET /dashboard` responses are structurally unchanged;
  driver v2 and v1 tests stay green (with the three documented shipper-aware updates).
- **AC-11** `ix_cargos_shipper_status` exists; `alembic upgrade head` → `alembic check` →
  `downgrade -1` → `upgrade head` passes on scratch PostgreSQL and on the dev SQLite DB. No other schema
  change; no new table or column.
- **AC-12** New tests are GREEN; the PostgreSQL suite is fully green; the SQLite run has 0 failures;
  `tests/test_auth.py`, `tests/test_booking_concurrency.py` and `tests/test_registration_*` are
  unmodified and green.
- **AC-13** `templates/base.html`, `templates/dashboard.html`, `templates/driver/**`, `app/auth/**`,
  `app/api/**` and `POST /api/bookings` are untouched (`git diff` proof in the PLAN).
- **AC-14** No new dependency, font, CDN, image asset or JS file; Tailwind stays pinned at 3.4.17.
- **AC-15** No horizontal page scroll at 320/360/390/768/1024/1440 px; sidebar collapses to the nav
  strip below 1024 px; 200 % zoom has no overlap; the page works with JavaScript disabled.

## 17. Manual QA matrix

320 / 360 / 390 / 768 / 1024 / 1440 px; 200 % zoom; keyboard-only; JS disabled; a shipper with cargos in
all four buckets plus one delivered booking; a shipper with zero cargos; a driver; carrier; admin;
anonymous. Expected values are tabulated in `docs/PLAN-shipper-dashboard.md` §Manual QA.

## 18. Rollback

Presentation-only plus one additive index. `git checkout -- templates/ app/ tests/` (and delete the new
layout, page module, partial and test file) restores the previous UI; `alembic downgrade -1` drops
`ix_cargos_shipper_status`. No data is modified, no column is dropped, `users.wallet_balance` stays.

## 19. Out of scope / follow-ups

- `cargos.created_at` (real "recent" ordering and a date in the list) — own ADR + backfill.
- Cargo lifecycle: cancellation, moderation/approval, in-transit and delivered transitions; they would
  populate the `cancelled` and `delivered` buckets from something other than bookings.
- Payments/invoices/settlement table and any income history or growth metric.
- Track-cargo page, order history, suggested drivers (needs a driver-authorisation model), support,
  settings, notifications inbox and its badge.
- Redesigning `/shipper/cargos` and `/shipper/cargos/new` onto the same sidebar shell.
- Dashboard auth gate / RBAC redirect for anonymous visitors.

## 20. Decisions requiring approval

| ID | Decision | Proposed default |
|---|---|---|
| D1 | Wallet | read `users.wallet_balance` (exists, ADR 008); no new column, no write path |
| D2 | Schema | one composite index `ix_cargos_shipper_status` (`shipper_id`, `status`), ADR 009; no table, no column |
| D3 | Status buckets | 4 buckets derived from `cargos.status` + a `completed` booking; `cancelled` is a real 0 query |
| D4 | Recent list | 5 newest by `id DESC`, no date shown; empty state |
| D5 | Income | delivered `SUM(Cargo.price)`; **no** growth percentage, explanatory line instead |
| D6 | Layout | new `app_shell_sidebar.html` + shared `_head.html`; `base.html` and `dashboard.html` untouched |
| D7 | Donut | server-computed CSS `conic-gradient` + accessible legend; no canvas/Chart.js |
| D8 | Bell | decorative link, no count, `data-future-route="/notifications"` |
| D9 | Header art | inline SVG truck; no image asset or external image |
| D10 | Mobile | same sidebar element becomes a horizontal nav strip below `lg`; no JS drawer |
| D11 | Nav targets | home/new/list real; six placeholders with `data-future-route`; single logout form in the sidebar |
| D12 | Suggested drivers | placeholder only; no driver list exposed to shippers |
| D13 | Role scope | v2 for `shipper` only; driver/carrier/admin/anonymous unchanged |
| D14 | Formatting | reuse `format_toman`/`format_number`/`initials`; escaped text only, no `|safe` |

Approving this SPEC approves D1–D14 and authorises **ADR 009** and the three test updates in §15. Any
change to the bucket definition, the counted statuses, the index, the role scope, the layout strategy or
the placeholder set needs this SPEC (and ADR 009 where schema is concerned) updated before coding.
