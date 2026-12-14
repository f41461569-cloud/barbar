# SPEC: Driver Dashboard v2 — App Shell, Wallet, Live Stats, Current Trip

## Status

**Approved — 2026-11-28** (D1–D12), implemented with ADR 008 in Alembic revision `214e0f17ac3a`.
Implementation record, test counts and the two recorded deviations are in
`docs/PLAN-dashboard-v2.md` §Status.

## 1. Context

`GET /dashboard` renders one role-aware page for every role and anonymous visitors: a white shell card
with a greeting, a role pill, a red logout button, three feature cards (cargos / time slots / BoL) and,
for carrier and admin, a Fleet card (`docs/SPEC-dashboard.md`). It shows no numbers, no identity beyond
name + role, and no navigation.

The new design is a **driver app screen**, not a marketing hub: navy top header with avatar, name, role
badge and a notification bell; a dark glass wallet card; a four-stat row; one large yellow CTA; the
current trip with a details action; a five-item quick-services grid; and a fixed bottom navigation bar
with a prominent yellow search button. The palette is navy `#0a192f`, yellow `#fbbf24`, white cards and a
light gray `#f3f4f6` canvas, with Vazirmatn and inline SVG icons.

This SPEC covers the driver experience only. It **supersedes** `docs/SPEC-dashboard.md` §3–§6 and
`docs/SPEC-theme.md` §11 **for the driver view**; the shipper / carrier / admin / anonymous dashboard
keeps the v1 layout from `docs/SPEC-dashboard.md`. The navy/yellow visual system of
`docs/SPEC-registration-v2.md` §10 remains the base; this SPEC adds the light-gray app canvas and the
dark glass wallet surface.

## 2. Goals

| ID | Goal |
|---|---|
| G1 | A driver sees, on one screen, their identity, wallet balance, live counts, current trip and every main destination. |
| G2 | The screen matches the mockup's hierarchy and palette (navy header, wallet card, stats, yellow CTA, trip card, quick services, bottom nav). |
| G3 | The numbers are real queries against existing tables — no hard-coded demo values. |
| G4 | The wallet balance is persisted per user and survives a reload. |
| G5 | Mobile-first, RTL, Vazirmatn, responsive up to desktop, accessible, and usable with JavaScript disabled. |
| G6 | Non-driver, anonymous and existing pages are untouched in behavior; their tests keep passing. |
| G7 | The change is test-first: RED before any model, migration, service, route or template edit. |

## 3. Non-goals

- Wallet **money movement**: no top-up, withdrawal, settlement, commission, invoice or ledger in v2.
  `wallet_balance` is a display value maintained by admin/ops tooling outside this change.
- Notifications: no `notifications` table, no inbox, no read/unread state, no push.
- Trip lifecycle: no "start trip", "deliver", "complete" action and no transition into `completed`.
  The completed-cargo counter is read-only in v2 (see C3).
- Cargo scheduling: no `delivery_date`, `cargo_type` or ETA columns; the trip card uses existing fields
  and an honest label (C4).
- New JSON API. No change to `POST /api/bookings`, `POST /api/cargos`, or any `/api/*` route.
- New pages for Settings, Support, Trip History, Settlement, Reports or Profile: they are placeholder
  links carrying `data-future-route`, exactly like the v1 cards.
- Global search across cargos: the center bottom-nav button opens the existing `/cargos` list.
- Image avatar upload, dark-mode toggle, charts, animations, service worker, PWA manifest.
- Changing login/registration pages or the shared `templates/base.html` shell.

## 4. Related documents

- `docs/SPEC-dashboard.md` — v1 role-aware dashboard; superseded for the driver view only.
- `docs/SPEC-registration-v2.md` §10 — navy/yellow/white tokens, Vazirmatn, pinned Tailwind 3.4.17.
- `docs/adr/003-auth-jwt-cookie.md` — HttpOnly `access_token` cookie read by the identity resolver.
- `docs/adr/005-cargo-booking-concurrency.md` — `Booking` rows, `confirmed` status, partial unique index.
- `docs/adr/007-registration-v2-user-model.md` — current `users` columns and the nullable-profile rule.
- `docs/adr/008-dashboard-v2-wallet-and-indexes.md` — **required**: wallet column, check constraint, indexes.
- `docs/SRS.md` — FR-3…FR-9 (cargos, slots, BoL, fleet).
- `docs/PLAN-dashboard-v2.md` — TDD phases, test list, migration verification, QA matrix.
- `AGENTS.md` — spec/plan gate, TDD, ADR for model/API changes.

## 5. Constraint conflicts — read before approving

The brief assumes data the schema does not have. Each conflict is resolved by a proposal; none is
silently faked in the UI.

| # | Requirement | Reality in the code today | Resolution |
|---|---|---|---|
| **C1** | Wallet balance on a card | No balance column, no wallet/ledger table. `Cargo.price` is `Float`. | **D1**: add `users.wallet_balance` (`Numeric(14,0)`, Toman, `NOT NULL`, `server_default '0'`, `CHECK >= 0`). ADR 008. A ledger table is rejected for v2. |
| **C2** | Bell with a badge count | No notification model, no event log, no read state. | **D7**: the badge is an **attention count** derived from existing data — the driver's `driver_documents` rows with `status = 'pending'` (0–2). No table, no fake number; the bell links to `/driver/documents`. A real inbox is a follow-up. |
| **C3** | "بارهای تکمیل شده" count | `Booking.status` is a free string, set only to `confirmed`; nothing ever sets `completed`, and no completion route or UI exists. | **D4**: count `Booking.status = 'completed'` for the driver. It reads **0** until the trip-completion feature lands; the card is real, not mocked. Adding a completion mutation *with wallet credit* is a money feature and is out of scope. |
| **C4** | Trip card: cargo type + delivery date | `Cargo` has `title`, `weight_kg`, `origin`, `destination`, `price`, `status`. There is no cargo type and no delivery/ETA date; `Booking` has only `created_at`. | **D3**: render `Cargo.title` as «نوع بار» and `Booking.created_at` as «تاریخ ثبت» (labelled honestly, not as a delivery date). Delivery date arrives with the scheduling feature; no columns are added now. |
| **C5** | Header, canvas and bottom nav of a mobile app | `templates/base.html` unconditionally renders the navy brand header and wraps content in a centered white card; the canvas is a navy gradient. A fixed bottom bar cannot live inside it. | **D5**: new `templates/layouts/app_shell.html` for the driver screen; `templates/dashboard.html` selects it for drivers only. `base.html` stays byte-identical for every other page. |
| **C6** | Dark glass wallet card ("glassmorphism") | The v1 shell explicitly forbids `backdrop-blur`/translucent surfaces, and three assertions check for its absence. | Allowed **only** on the driver wallet card (`bg-white/10 backdrop-blur` over navy), documented as a deliberate exception; the driver-page assertions are updated in the same change. No other surface becomes translucent. |

## 6. Decisions (proposed defaults; approval = §20)

### D1 — Wallet storage: column, not table

| Option | Change | Verdict |
|---|---|---|
| **A (recommended)** | `users.wallet_balance Numeric(14,0) NOT NULL DEFAULT 0`, `CHECK (wallet_balance >= 0)`. | One wallet per user, one currency (Toman, zero decimals), one read per page. No join. |
| B | `wallets(user_id PK/FK, balance, currency)` | Enables multiple wallets/currencies and a natural parent for a ledger — both out of scope. Adds a join and a second row to keep consistent for every driver. |
| C | `wallet_transactions` ledger with `SUM(amount)` | Correct long-term accounting, but v2 has no credit/debit operations, so the ledger would only ever mirror a seeded number. Large migration, no user-visible gain now. |

**A.** Money is stored as an integer number of Toman in `Numeric(14,0)` (never `Float`, unlike the legacy
`price` column). The column is per-user, so shippers/carriers/admins also carry `0`; only a driver's own
value is ever rendered. ADR 008 records this and the ledger follow-up.

### D2 — Read path: server-rendered context, no JSON endpoint

`GET /dashboard` already resolves `current_user`. For drivers it also builds a `dashboard` context:
`wallet_balance`, `stats.available_cargos`, `stats.active_trips`, `stats.completed_cargos`,
`stats.attention_documents`, `attention_count`, `current_trip` (cargo + booking) or `None`.
All values are read in one request; nothing is fetched client-side, so the page still works with JS off.

### D3 — Trip card fields (see C4)

Origin, destination, cargo type (`Cargo.title`), date (`Booking.created_at`, labelled «تاریخ ثبت»),
status (`confirmed` → «در حال حمل»), amount (`Cargo.price`) and the details action. No fabricated
delivery date.

### D4 — Completed count (see C3)

`active_trips` = bookings of this driver with `status = 'confirmed'`;
`completed_cargos` = bookings of this driver with `status = 'completed'`;
`available_cargos` = all cargos with `status = 'available'` (the global pool a driver can claim).

### D5 — Layout (see C5)

New `templates/layouts/app_shell.html`:

- same `<head>` contract as `base.html` (charset, viewport, `color-scheme: light`, Vazirmatn preconnect +
  stylesheet, pinned `https://cdn.tailwindcss.com/3.4.17`, inline `tailwind.config` with `vazir`,
  FOUC guard `html{background:#f3f4f6}`), `lang="fa" dir="rtl"`;
- `<body class="min-h-screen bg-[#f3f4f6] font-vazir text-slate-900 antialiased">`;
- `{% block app_header %}` (navy header) and `<main class="mx-auto w-full max-w-3xl px-4 pb-28 pt-4">`;
- a single fixed bottom-nav slot `{% block bottom_nav %}`;
- **no** double-submit script (the driver screen has exactly one POST form — logout — which is not
  guarded); the page therefore has exactly one external `<script src>` and no inline JS.

`templates/base.html` is not touched. `app_shell.html` is driver-only; every other page keeps `base.html`.
A test asserts both layouts pin Tailwind 3.4.17, load Vazirmatn, are `lang="fa" dir="rtl"` and have one
external script.

### D6 — Which roles get the v2 screen

| Visitor | Response |
|---|---|
| `driver` | v2 app shell screen (this SPEC). |
| `shipper`, `carrier`, `admin` | Unchanged v1 dashboard (`base.html`, role cards, Fleet for carrier/admin). |
| anonymous | Unchanged v1 anonymous view: `200`, generic greeting, three cards, no badge. |

`/dashboard` stays public and keeps its path, method and status codes, so existing tests for the
anonymous/shipper/carrier/admin views keep passing unmodified. No redirect, no auth gate (that stays a
follow-up, as in `docs/SPEC-dashboard.md` §D3).

### D7 — Notification badge (see C2)

`attention_count` = pending `driver_documents` of this driver (0–2 today). The bell is an `<a
href="/driver/documents">` with `aria-label` «اعلان‌ها؛ {n} مورد در انتظار» and a yellow badge showing the
Persian numeral. With `attention_count == 0` the bell renders without a badge (no "0" chip) and its
`aria-label` is «اعلان‌ها». Because a rejected document also needs action, rejected documents are counted
too: `status IN ('pending', 'rejected')` → range 0–2. No fake number, no new table.

### D8 — Bottom navigation targets

**Amended by `SPEC-cargo-list-v2` D9 (2026-12-09).** The centre yellow search circle is removed. Both
driver screens share `templates/driver/_bottom_nav.html`:

| Slot | Label | `href` | Real? |
|---|---|---|---|
| 1 | خانه | `/dashboard` | yes, `aria-current="page"` on the dashboard |
| 2 | بارهای موجود | `/cargos` | yes |
| 3 | سفرهای من | `/driver/trips` | yes — real trips page (`SPEC-driver-pages`, phase 7) |
| 4 | گزارش‌ها | `/driver/reports` | yes — real reports page (`SPEC-driver-pages`, phase 7) |
| 5 | تنظیمات | `#` + `data-future-route="/driver/settings"` | no |

The former 5th item «پروفایل» (`/driver/profile`) is no longer in the nav; the quick-services grid still
links the profile-style tiles.

Placeholders follow the v1 convention (`href="#"` + `data-future-route`), are keyboard reachable and
announce their visible text; they never fake a success state.

### D9 — Quick services targets

| Item | `href` | Real? |
|---|---|---|
| تنظیمات | `#` + `data-future-route="/driver/settings"` | no |
| پشتیبانی | `#` + `data-future-route="/support"` | no |
| تاریخچه سفرها | `/driver/trips` | yes (`SPEC-driver-pages`, phase 7) |
| تسویه حساب و درآمد | `/driver/wallet` | yes (`SPEC-driver-pages`, phase 7) |
| مدارک و اطلاعات خودرو | `/driver/documents` | yes (existing driver page) |

### D10 — Currency formatting

`wallet_balance` and cargo amounts render with Persian digits and a thousands separator, e.g.
`۱۲٬۵۰۰٬۰۰۰ تومان`, via one Jinja filter (`toman`) registered in the dashboard module. Raw digits, `+98`
phones, national IDs and plates are never added to this view.

### D11 — Logout stays reachable

The mockup's header has no logout, but `/dashboard` is currently the only screen with a logout control.
The header therefore keeps a compact **icon** submit button (`bg-white/10`, white icon, accessible name
«خروج») inside `POST /auth/logout`, placed at the inline end after the bell. Text labels on controls are
required elsewhere; here the icon carries `aria-label`, which is an accepted exception to the "visible
text label" rule of the v1 SPEC.

### D12 — Avatar

Initials derived from `current_user.name` (first character of the first two words, uppercased) on a
yellow-tinted circle, `aria-hidden="true"`, with the driver's name rendered as text next to it. No image
upload, no external asset.

## 7. Page structure

```
GET /dashboard  (role == driver)
└── layouts/app_shell.html
    ├── app_header  (navy, border-b border-white/10, sticky top-0 z-30)
    │   ├── brand: white truck SVG + «باربر هوشمند» (data-brand="smart-freight")
    │   ├── avatar (initials) · name · role badge «راننده» (data-role-badge)
    │   ├── bell link with optional badge (data-notification-bell, data-attention-count)
    │   └── logout icon form → POST /auth/logout
    ├── main (mx-auto w-full max-w-3xl px-4 pb-28 pt-4 space-y-4)
    │   ├── wallet card      (data-wallet-card)
    │   ├── stats row        (data-stats-row, 4 items)
    │   ├── primary CTA      (data-cta="view-cargos", yellow, full width, h-14)
    │   ├── current trip     (data-current-trip) or empty state (data-current-trip-empty)
    │   └── quick services   (data-quick-services, 5 tiles)
    └── bottom nav (fixed bottom-0, bg-white, border-t, data-bottom-nav, 5 items)
        └── center item: yellow circle button (data-nav="search")
```

Exactly one `h1` per page: the driver's name (or «راننده عزیز» if the name were empty). Section titles are
`h2`. The wallet balance, the four stats and the trip fields are text, never an image.

## 8. Visual tokens

| Token | Value | Classes |
|---|---|---|
| Navy | `#0a192f` | `bg-[#0a192f]` — header, wallet card base, primary text on yellow |
| Navy elevated | `#112240` | `bg-[#112240]` — wallet card gradient end |
| Yellow | `#fbbf24` | `bg-[#fbbf24]`, `text-[#fbbf24]`, `border-[#fbbf24]` — CTA, active nav, bell badge, stats icons |
| Yellow hover | `#fcd34d` | `hover:bg-[#fcd34d]` |
| Canvas | `#f3f4f6` | `bg-[#f3f4f6]` — page background |
| Card | `#ffffff` | `bg-white` + `rounded-2xl border border-slate-200 shadow-sm` |
| Muted text | slate-500 | `text-slate-500` |
| Error / success | red / emerald 50–700 | unchanged from the shell |
| Focus ring | yellow on light, white on navy | `focus-visible:ring-2 focus-visible:ring-[#fbbf24]` / `focus-visible:ring-white` |

- Wallet card: `rounded-2xl bg-gradient-to-br from-[#0a192f] to-[#112240] p-5 text-white shadow-lg` plus a
  translucent inner surface (`bg-white/10 ring-1 ring-white/15 backdrop-blur`) — the only glass surface
  in the product (C6).
- Radius: cards `rounded-2xl`, controls `rounded-xl`, nav/pills `rounded-full`.
- Typography: Vazirmatn 400/500/700/800 (already loaded). Balance `text-3xl font-bold`, stat value
  `text-2xl font-bold`, section `h2` `text-base font-bold`, body `text-sm`.
- Icons: inline 24 px stroke SVGs (`stroke-width="1.8"`, `aria-hidden="true"`), one per stat, quick
  service, nav item, bell, and a truck mark in the header. No icon font, no external images.
- No violet/pink tokens, no `from-blue-*`/`to-purple-*`, no `text-white/` outside the header and wallet
  card, no `rounded-3xl`.

## 9. Component contracts

### 9.1 Header

- `sticky top-0 z-30 bg-[#0a192f] border-b border-white/10`, inner
  `mx-auto flex max-w-3xl items-center gap-3 px-4 py-3`.
- Brand: white inline truck SVG (32 px) + «باربر هوشمند» `text-base font-bold text-white`,
  `data-brand="smart-freight"` (kept so the shell test still finds it).
- Identity block: avatar circle 40 px with initials, then a stacked name (`text-sm font-bold text-white`,
  `data-driver-name`) and role badge «راننده» `data-role-badge` with the existing driver pill tokens
  `border-blue-200 bg-blue-50 text-blue-700` (keeps the v1 identity assertion true; pill size
  `px-2 py-0.5 text-[11px]`).
- Bell: 44×44 link, white icon, badge `absolute -top-0.5 -left-0.5 min-w-[18px] rounded-full
  bg-[#fbbf24] px-1 text-[11px] font-bold text-[#0a192f]` with the Persian count.
- Logout: 44×44 icon submit (`<svg>` arrow-out), `bg-white/10 hover:bg-white/20`, white focus ring,
  `aria-label="خروج"`, inside `<form method="post" action="/auth/logout">`.
- At 320 px the row must not overflow: the brand text may be hidden below `sm` (`hidden sm:inline`) while
  the truck mark, avatar, name, bell and logout stay.

### 9.2 Wallet card

- `data-wallet-card`, label «موجودی کیف پول» (`text-sm text-white/70`), balance
  `<p data-wallet-balance>` with `toman` formatting + «تومان», and a small decorative wallet icon tile.
- No action button (settlement is a quick service). No balance is rendered for non-drivers.

### 9.3 Stats row

`grid grid-cols-2 gap-3 md:grid-cols-4` — 2×2 on mobile (four cards fit at 320 px), 4 across from 768 px.

| # | Label | Value | Icon |
|---|---|---|---|
| 1 | بارهای پیشنهادی | `available_cargos` | box |
| 2 | سفرهای جاری | `active_trips` | truck/route |
| 3 | بارهای تکمیل شده | `completed_cargos` | check-badge |
| 4 | پشتیبانی ۲۴ ساعته | «۲۴/۷» (static text, `data-stat="support"`) | headset |

Each card: `rounded-2xl border border-slate-200 bg-white p-3 shadow-sm`, yellow icon tile
(`bg-[#fbbf24]/15 text-[#0a192f]`), value `text-2xl font-bold text-[#0a192f]`, label
`text-xs leading-5 text-slate-500`. Values use Persian digits and `data-stat="available|active|completed"`.

### 9.4 Primary CTA

`<a href="/cargos" data-cta="view-cargos">` — `flex h-14 w-full items-center justify-center gap-2
rounded-2xl bg-[#fbbf24] text-base font-bold text-[#0a192f] shadow-lg shadow-amber-500/20
hover:bg-[#fcd34d] focus-visible:ring-2 focus-visible:ring-[#fbbf24] focus-visible:ring-offset-2`
with a box icon and the text «مشاهده بارهای موجود».

### 9.5 Current trip card

Rendered when the driver has a `confirmed` booking; the latest by `created_at DESC, id DESC`.

| Row | Source | Label |
|---|---|---|
| Header | `Cargo.title` | «سفر جاری» + status chip «در حال حمل» |
| Route | `Cargo.origin` → `Cargo.destination` | with a small route icon |
| Cargo type | `Cargo.title` | «نوع بار» |
| Weight | `Cargo.weight_kg` (formatted, `kg`) | «وزن» |
| Date | `Booking.created_at` (Jalali-style `YYYY/MM/DD`) | «تاریخ ثبت» |
| Amount | `Cargo.price` via `toman` | «مبلغ» |
| Action | `<a href="/cargos" data-trip-details>` | «مشاهده جزئیات» |

- The action points at `/cargos`: there is no per-trip page and none is added (non-goal). A driver's
  booked cargo is no longer in the available list, so a dedicated `GET /driver/trips/{id}` page is listed
  as a follow-up; the button must not 404.
- Empty state (`data-current-trip-empty`): white card with a muted truck icon, «سفر فعالی ندارید» and
  «برای شروع، یکی از بارهای موجود را انتخاب کنید.» — no button (the CTA directly above is the action).

### 9.6 Quick services

`grid grid-cols-3 gap-3 sm:grid-cols-5` — five square-ish tiles (`rounded-2xl border border-slate-200
bg-white p-3 text-center shadow-sm`), each: icon in a yellow-tinted tile, label `text-xs font-medium
text-slate-700`, whole tile is the link (`h-full`, min 44 px). Items and targets per D9.
«مدارک و اطلاعات خودرو» wraps to two lines at 320 px; no truncation of the icon.

### 9.7 Bottom navigation

- `fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)]`.
- Inner `mx-auto flex max-w-3xl items-end justify-around px-2`.
- Each item: 56 px min height, icon 22 px + `text-[10px]` label; active (`خانه` on this page) is
  `text-[#0a192f]` with a 2 px yellow top bar and `aria-current="page"`; inactive `text-slate-400`.
- **Amended by `SPEC-cargo-list-v2` D9:** no centre circle. Five equal items: خانه، بارهای موجود،
  سفرهای من، گزارش‌ها، تنظیمات. Both driver screens render the same include
  (`templates/driver/_bottom_nav.html`) with `active_nav` = `home` or `cargos`.
- Main content reserves `pb-28` so the bar never covers the last tile.

## 10. Data and queries

New/changed model (ADR 008):

| Item | Change |
|---|---|
| `users.wallet_balance` | `Numeric(14,0)`, `nullable=False`, `default=0`, `server_default="0"`, `CheckConstraint("wallet_balance >= 0", name="ck_users_wallet_balance_non_negative")` |
| `bookings` | new index `ix_bookings_driver_status` on `(driver_id, status)` |
| `cargos` | new index `ix_cargos_status` on `(status)` |

Reads in `app/services/dashboard_service.py` (new):

```python
def driver_dashboard(db, driver_id) -> DashboardSummary
```

- one `SELECT` with conditional aggregation over `bookings` for `active_trips` and `completed_cargos`
  (avoids two round trips);
- one `SELECT count(*)` over `cargos` where `status='available'`;
- one `SELECT count(*)` over `driver_documents` where `driver_id=...` and `status IN ('pending','rejected')`;
- one `SELECT` joining `bookings` and `cargos` for the latest `confirmed` trip, ordered
  `created_at DESC, id DESC`, `limit 1`.

No writes. No `SELECT *`. No per-row Python loop over all bookings.

## 11. Route contract

| Method | Path | Roles | Behavior |
|---|---|---|---|
| GET | `/dashboard` | all (public) | `driver` → `dashboard.html` on `layouts/app_shell.html` with the v2 context; everyone else unchanged v1 render. `200`. |
| POST | `/auth/logout` | unchanged | `302` → `/auth/login` (ADR 003/004 untouched). |

No other route is added or changed. `GET /dashboard` keeps its path, method and `200` for anonymous
visitors; only the driver branch's template and context change.

## 12. Accessibility

- One `h1` (driver name); wallet/stat/trip/quick-service titles are `h2`/`h3` in DOM order.
- Landmarks: `header`, `main`, `nav` (`aria-label="ناوبری پایین"`).
- Bell `aria-label` includes the attention count; the badge itself is `aria-hidden="true"` so the count
  is not announced twice.
- Active bottom-nav item has `aria-current="page"`; each item is a link with visible text.
- Logout uses `aria-label="خروج"`; every other control has a visible label.
- Stat values are not colour-coded only: each has a visible label and its number as text.
- Focus: yellow 2 px ring with 2 px offset on light surfaces; white ring on navy. Never white-on-white.
- Contrast: on navy, white text ≥ 12:1 and yellow ≥ 8:1; on white, `text-[#0a192f]` ≥ 14:1 and
  `text-slate-500` ≥ 4.6:1. `text-white/70` on the wallet card ≥ 7:1.
- Hit targets ≥ 44×44 px (nav 56, bell/logout 44, CTA 56, tiles ≥ 44).
- `prefers-reduced-motion`: no transform transitions (`motion-reduce:transition-none
  motion-reduce:transform-none`).
- Works with JavaScript disabled (one POST form, no client logic).
- 200 % zoom: no overlap; the fixed bar stays reachable with `pb-28`.

## 13. Responsive acceptance

| Width | Expected |
|---|---|
| 320 px | header fits (brand text hidden), wallet card full width, stats 2×2, CTA full width, quick services 3 columns, nav 5 items, `scrollWidth == clientWidth` |
| 390 / 430 px | same, more breathing room; name not truncated |
| 768 px | stats 4 across, quick services 5 across, content capped at `max-w-3xl` and centered |
| 1024 / 1440 px | content centered at `max-w-3xl`, navy header full width, bottom bar full width with centered inner row |
| 200 % zoom | text reflows, nothing clipped under the fixed bar |

## 14. Security and privacy

- Only the signed-in driver's own `wallet_balance`, counts and trip are rendered. Another user's id is
  never accepted from the client; the query key is `current_user.id`.
- No phone, national ID, license or plate on the dashboard (the v1 identity test already asserts the
  phone is absent; the v2 tests repeat it for the driver screen).
- Amounts are formatted server-side from `Decimal`; no float arithmetic for money.
- Jinja autoescaping stays on; `|safe` is forbidden. `Cargo.title`, `origin`, `destination` are
  user-provided (shippers) and must be escaped — no `|safe` anywhere in this template.
- The wallet value is not exposed in any JSON response, cookie or JWT.
- No new secret, no new environment variable.

## 15. Test-suite impact

Baseline before this change: **277 passed** on PostgreSQL; on SQLite **135 passed / 142 skipped**.

New file `tests/test_dashboard_v2.py` (markup + PostgreSQL-gated data):

- `test_driver_dashboard_uses_app_shell` — navy header, `bg-[#f3f4f6]` canvas, one external script,
  Vazirmatn, `data-brand="smart-freight"`, no `base.html` white shell card.
- `test_driver_header_identity_and_bell` — name, role badge «راننده» with the driver pill tokens,
  `data-attention-count`, avatar initials, phone absent, logout posts to `/auth/logout` with
  `aria-label="خروج"`.
- `test_wallet_card_formats_toman` — balance `12500000` → «۱۲٬۵۰۰٬۰۰۰ تومان»; zero → «۰ تومان».
- `test_stats_counts_are_real` — 3 available cargos, 1 confirmed, 1 completed for this driver plus a
  second driver's rows that must not leak into the counts → `۳ / ۱ / ۱`; support card shows «۲۴/۷».
- `test_current_trip_shows_latest_confirmed` — origin, destination, title, «تاریخ ثبت», «در حال حمل»,
  and `data-trip-details` href `/cargos`.
- `test_current_trip_empty_state` — no confirmed booking → empty card, no `data-current-trip`.
- `test_primary_cta_and_quick_services` — CTA href/text; five quick services with the D9 targets
  (`/driver/documents` real, the rest `data-future-route`).
- `test_bottom_nav_items_and_active_state` — five items, center search circle, `aria-current="page"` on
  «خانه», `data-future-route` on reports/profile.
- `test_non_driver_and_anonymous_keep_v1` — driver-only regressions: shipper/carrier/admin get no
  `data-wallet-card`; anonymous `200` with the generic greeting and three v1 cards.
- `test_dashboard_has_no_violet_tokens` — no `from-violet`, `to-pink`, `text-white/` outside
  header/wallet (assert by section, not globally).
- `test_wallet_balance_defaults_and_check` — new user has `0`; a negative balance raises
  `IntegrityError` on SQLite and PostgreSQL.
- `test_dashboard_counts_do_not_leak_other_drivers` — two drivers, separate counts (PostgreSQL).

Updated files (no assertion deleted; each change recorded in the PLAN):

| File | Change |
|---|---|
| `tests/test_support` / `tests/support.py` | add `make_booking`/`make_cargo` helpers if missing (reuse existing fixtures where possible). |
| `tests/test_ui_templates.py` | `test_dashboard_role_identity[driver]` switches to the v2 markers (wallet, stats) while keeping the name/label/pill/no-phone/no-Fleet assertions; other roles untouched. |
| `tests/test_core_ui.py` | `test_dashboard_cargo_link_and_quick_links` driver branch asserts the CTA and `/driver/documents` tile instead of the v1 quick-link block. |
| `tests/test_ui_templates.py` `test_navy_yellow_white_shell` | unchanged (it visits `/dashboard` as anonymous). |

`tests/test_auth.py`, `tests/test_booking_concurrency.py` and `tests/test_registration_*.py` must stay
green **unmodified**.

## 16. Acceptance criteria

- **AC-1** A logged-in driver's `GET /dashboard` returns `200` from the app shell: navy `#0a192f`
  header, `#f3f4f6` canvas, white rounded cards, yellow `#fbbf24` CTA/nav accents, Vazirmatn, one
  external script, RTL, no `base.html` white shell wrapper.
- **AC-2** The header shows the truck mark + «باربر هوشمند», avatar initials, the driver's name, a
  «راننده» role badge with `data-role-badge`, a bell whose `data-attention-count` equals the number of
  pending/rejected documents, and a logout form posting to `/auth/logout`.
- **AC-3** The wallet card shows the driver's `wallet_balance` as Persian-digit Toman with a thousands
  separator; it is absent for every other role and for anonymous visitors.
- **AC-4** The stats row shows real counts: available cargos (global), this driver's confirmed bookings,
  this driver's completed bookings, and the static «۲۴/۷» support card. Counts never include another
  driver's bookings.
- **AC-5** The primary CTA «مشاهده بارهای موجود» links to `/cargos` and is a full-width 56 px yellow
  control with navy text.
- **AC-6** The current-trip card shows origin, destination, cargo title, weight, `created_at` labelled
  «تاریخ ثبت», amount, a «در حال حمل» chip and a «مشاهده جزئیات» link; with no confirmed booking the
  empty state renders exactly once and no trip data is shown.
- **AC-7** Five quick services render with the D9 targets; «مدارک و اطلاعات خودرو» reaches the existing
  `/driver/documents` page.
- **AC-8** The fixed bottom bar renders five items, the center search item is a yellow circle, «خانه» is
  marked `aria-current="page"`, and content is not hidden behind the bar at 320 px.
- **AC-9** `shipper`, `carrier`, `admin` and anonymous responses are byte-comparable in structure to the
  v1 dashboard (v1 shell, v1 cards, Fleet only for carrier/admin) and contain no wallet or stats markup.
- **AC-10** No horizontal scroll at 320/360/390/768/1024/1440 px; 200 % zoom has no overlap; the screen
  works with JavaScript disabled; Tab order is header → content → bottom nav with visible focus.
- **AC-11** `users.wallet_balance` exists with `Numeric(14,0)`, `NOT NULL DEFAULT 0` and a
  non-negative `CHECK`; `booking`/`cargo` count indexes exist; `alembic upgrade head` → `alembic check`
  → `downgrade -1` → `upgrade head` passes on scratch PostgreSQL, and the dev SQLite DB is migrated.
- **AC-12** New dashboard tests are GREEN, the PostgreSQL suite is fully green, the SQLite run has no
  failures, and `tests/test_auth.py`, `tests/test_booking_concurrency.py`, `tests/test_registration_*`
  are unmodified and green.
- **AC-13** `POST /api/bookings`, `/api/cargos`, `/api/documents`, the auth routes and
  `templates/base.html` are untouched (`git diff` proof recorded in the PLAN).
- **AC-14** No new secret, dependency, font, CDN or JS file; Tailwind stays pinned at 3.4.17.

## 17. Manual QA matrix

320 / 360 / 390 / 768 / 1024 / 1440 px; 200 % zoom; keyboard-only; JS disabled; a driver with a wallet
and a confirmed trip; a driver with zero data; a shipper; anonymous. Expected values are in
`docs/PLAN-dashboard-v2.md` §Manual QA.

## 18. Rollback

Presentation-only except the additive column/indexes. `git checkout -- templates/ app/ tests/` restores
the UI; `alembic downgrade -1` drops the check constraint, the column and the two indexes. No existing
data is modified, so the rollback loses only seeded wallet balances.

## 19. Out of scope / follow-ups

- Wallet ledger, top-up/withdrawal, commission, settlement statements, invoices.
- Real notifications (table, unread state, per-event badges, push).
- Trip lifecycle: start/deliver/complete, proof of delivery, completion crediting the wallet.
- `GET /driver/trips` (history) and `GET /driver/trips/{id}` (details), plus the «مشاهده جزئیات» target.
- `delivery_date` / `cargo_type` / ETA columns on cargos and their shipper form fields.
- Settings, Support, Reports and Profile pages.
- Dashboard auth gate, RBAC redirect, `/dashboard` for anonymous visitors.
- Search UI improvements on `/cargos` (the center nav button reuses the list as-is).

## 20. Decisions requiring approval

| ID | Decision | Proposed default |
|---|---|---|
| D1 | Wallet storage | `users.wallet_balance Numeric(14,0)` Toman, `NOT NULL DEFAULT 0`, `CHECK >= 0`; no wallet table, no ledger (ADR 008). |
| D2 | Read path | Server-rendered `/dashboard` context from a new `dashboard_service`; no JSON endpoint. |
| D3 | Trip card fields | `Cargo.title` as cargo type, `Booking.created_at` as «تاریخ ثبت»; no fabricated delivery date. |
| D4 | Completed count | `Booking.status = 'completed'` (reads 0 until the trip lifecycle exists); no completion mutation in v2. |
| D5 | Layout | New `templates/layouts/app_shell.html` for drivers only; `templates/base.html` untouched. |
| D6 | Role scope | v2 for `driver` only; shipper/carrier/admin/anonymous keep the v1 dashboard. |
| D7 | Bell badge | Attention count = pending + rejected driver documents (0–2); bell links to `/driver/documents`. |
| D8 | Bottom nav targets | Home `/dashboard`, Cargos `/cargos`, Search `/cargos`, Reports and Profile placeholders with `data-future-route`. |
| D9 | Quick services | Only «مدارک و اطلاعات خودرو» is real (`/driver/documents`); the other four are placeholders. |
| D10 | Money formatting | Server-side `toman` Jinja filter: Persian digits, thousands separator, «تومان». |
| D11 | Logout | Compact icon submit in the header with `aria-label="خروج"` inside `POST /auth/logout`. |
| D12 | Avatar | Initials from the driver's name; no image upload or asset. |

Approving this SPEC approves D1–D12 and ADR 008. Any change to the column type, the counted statuses, the
role scope, the layout split, or any route needs this SPEC and ADR 008 updated before implementation.
