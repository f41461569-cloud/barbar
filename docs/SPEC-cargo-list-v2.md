# SPEC: Driver Cargo List v2 — Tabs, Cargo Cards, Countdown

## Status

**Implemented — 2026-12-09.** All phases of `docs/PLAN-cargo-list-v2.md` are done.
Migrations: `d4f1c7a92e30`. Tests: `test_cargo_model_v2.py` (10), `test_cargo_list_service.py` (15),
`test_cargo_list_v2.py` (17). Full suite: 315 passed / 142 skipped / 0 failed on SQLite.
Approved answers to §13: expiry = 48 hours; static city images with a text fallback;
D9 bottom-nav change approved; `cargo_type` nullable and optional in the shipper form.
Data changes need **ADR 014** (`docs/adr/014-cargo-type-and-expiry.md`, Accepted).
Design source: the high-fidelity mockup described in the request of 2026-12-09
(navy header, three tabs, search + sort + filter bar, cargo cards with yellow price tag,
route, details, countdown, thumbnail, accept/details buttons, five-item bottom nav).
Companion plan: `docs/PLAN-cargo-list-v2.md`. Data changes need **ADR 014** (proposed, not written yet).

## 1. Context

`GET /cargos` today renders `templates/cargos/list.html` inside the plain `base.html` card:

- a title, a count, a flash/error block and an unverified-driver notice;
- one visible six-field filter form (`origin`, `destination`, `min_weight`, `max_weight`,
  `min_price`, `max_price`) submitted with GET;
- one card per cargo showing title, origin → destination, weight and price, and a
  «رزرو» POST form to `/cargos/{id}/book` for verified drivers;
- no header identity, no tabs, no sorting, no countdown, no images, no bottom navigation.

The driver dashboard (`SPEC-dashboard-v2`) already has a navy app header with avatar, role pill,
notification bell and a fixed five-item bottom navigation. The new cargo screen must use the same
app shell so the two driver screens look like one app.

## 2. Goals

| ID | Goal |
|---|---|
| G1 | A driver sees cargo offers as cards with price, route, type, weight, expiry and two actions. |
| G2 | Three tabs split the screen: active cargos, suggested cargos, current trips. |
| G3 | One search field plus sort and filter controls find an origin or a destination. |
| G4 | Every value is real data from SQLite — no demo rows. |
| G5 | The screen matches the mockup palette and layout at 360 px, 768 px and 1280 px. |
| G6 | Works with JavaScript disabled. JS only improves the countdown tick. |
| G7 | Admin, carrier and shipper behaviour of `/cargos` stays the same; their tests keep passing. |
| G8 | Test-first: RED tests before any model, migration, route or template edit. |

## 3. Non-goals

- No cargo detail **page** (`/cargos/{id}`). «جزئیات بیشتر» expands the card in place
  (`<details>`), because no page exists and none is added.
- No live GPS, distance, map tiles or routing. Route is origin → destination text.
- No push or in-app notifications; the bell keeps its current behaviour.
- No recommendation engine, scoring model or machine learning. «پیشنهادی» is a fixed rule (§7.3).
- No real city photographs. Thumbnails use a small static city image set with a text fallback (§8.3).
- No change to `POST /api/cargos`, `POST /api/bookings`, `POST /cargos/{id}/book` or the booking rules.
- No new settings/profile/reports pages; existing placeholders stay placeholders.

## 4. Conflicts with the current model (important)

| # | Mockup element | Current state | Conflict |
|---|---|---|---|
| C1 | Cargo type «لوازم خانگی» | `cargos` has **no** `cargo_type` column. `users.cargo_type_preference` exists for drivers only. | **Yes.** Needs a new nullable column and a shipper-side field. ADR 014. |
| C2 | «تا پایان آگهی: ۲ ساعت دیگر» | `cargos` has **no** `created_at` and **no** `expires_at`. | **Yes.** Needs two columns; legacy rows have no true timestamp. ADR 014. |
| C3 | City image / thumbnail | No image column, no city table, no `warehouse_id` on `cargos`; `origin`/`destination` are free text. | **Yes.** Static image map + text fallback. No DB change. |
| C4 | «بارهای پیشنهادی» tab | No suggestion logic and no `cargo_type` to match. | **Yes.** Depends on C1; fixed rule in §7.3. |
| C5 | «سفرهای جاری» tab | `bookings` exist (`confirmed`, `completed`) but no driver trip page and no trip DTO for pages. | **Partial.** The tab can read `bookings`; details stay inline. |
| C6 | Bottom nav: خانه، بارهای موجود، سفرهای من، گزارش‌ها، تنظیمات | `SPEC-dashboard-v2` and `test_dashboard_v2` fix five items **with a centre yellow search circle** (خانه، بارها، جستجو، گزارش‌ها، تنظیمات). | **Yes.** Changing the nav changes the approved dashboard SPEC and its tests. Decision D7 below. |
| C7 | Header badge «راننده فعال» | `users.is_active` exists (ADR 011), verification is derived from documents. | **Partial.** «فعال» must not hide a pending/rejected verification. |
| C8 | «مرتب‌سازی» | `list_cargos` always sorts by `id DESC`; no `sort` parameter. | **Yes.** New query parameter and index check. |
| C9 | One search field | Current form has separate `origin` and `destination` fields. | **No conflict** if both fields stay inside the filter panel. |
| C10 | Price «۲۵,۰۰۰,۰۰۰ تومان» | `cargos.price` is a `Float` in Toman. | **No conflict.** Format with Persian digits and «٬» separators. |

## 5. Decisions proposed for approval

| ID | Decision |
|---|---|
| D1 | New driver template `templates/driver/cargos.html` using `layouts/app_shell.html` (same header and bottom nav blocks as the dashboard). Non-driver roles keep `templates/cargos/list.html` unchanged, so admin/carrier/shipper tests and layouts do not move. |
| D2 | Tabs are server-side with `?tab=active\|suggested\|trips`, default `active`. Each tab is a link with `aria-current="page"`; no JavaScript. |
| D3 | ADR 014 adds `cargos.cargo_type` (nullable, one of `CARGO_TYPES`: general/perishable/fragile/bulk/hazardous/heavy). The shipper form gets an optional select. A cargo with no type shows «بار عمومی». |
| D4 | ADR 014 adds `cargos.created_at` and `cargos.expires_at` (both nullable). New cargos set `created_at = now` and `expires_at = now + 48h`. Legacy rows get `created_at = NULL` and `expires_at = NULL` and show «بدون مهلت اعلام‌شده». The migration does not invent timestamps. |
| D5 | Thumbnails come from `static/img/cities/<slug>.webp` (about 8 major cities) plus a deterministic navy/yellow gradient tile with the first letter of the city when no image exists. No table, no upload. |
| D6 | «بارهای موجود» = `cargos.status = 'available'`, not expired (`expires_at IS NULL OR expires_at > now`). |
| D7 | «پیشنهادی» = available cargos where `cargo_type` equals the driver's `cargo_type_preference` when the preference is set; otherwise available cargos with no type filter, sorted by price DESC. Each suggested card shows the reason («مطابق ترجیح شما»). |
| D8 | «سفرهای جاری» = `bookings` of this driver with `status = 'confirmed'`, newest first, showing the cargo route, price and booking date. No trip actions in v2. |
| D9 | Bottom nav changes on **both** driver screens to: خانه `/dashboard`, بارهای موجود `/cargos`, سفرهای من `/cargos?tab=trips`, گزارش‌ها (placeholder), تنظیمات (placeholder). The centre search circle is removed. `SPEC-dashboard-v2` and `test_dashboard_v2` are updated with this SPEC. |
| D10 | Search field matches `origin` **or** `destination` (one `q` parameter, case-insensitive contains). The filter panel keeps all six existing fields, and its submit button is «اعمال فیلتر». Existing `origin`/`destination` parameters keep working for backward compatibility. |
| D11 | Sort options: `newest` (default), `price_desc`, `price_asc`, `weight_desc`. The sort button is a `<select>` inside the same GET form; no JavaScript. |
| D12 | «قبول بار» posts the existing form to `/cargos/{id}/book`. Unverified drivers see the button disabled with the current notice. «جزئیات بیشتر» toggles an inline `<details>` block with type, weight, price, shipper name, expiry and booking terms. |

## 6. Data and service changes

1. **Migration** (ADR 014): `ALTER TABLE cargos ADD COLUMN cargo_type VARCHAR(20)`, `created_at DATETIME`,
   `expires_at DATETIME`; index `ix_cargos_status_expires (status, expires_at)`. No backfill of fake dates.
2. **`cargo_service.list_cargos`** gains `sort`, `q`, `tab`, `now` and keeps every existing filter.
   Existing callers pass no new argument and keep today's behaviour.
3. **New `cargo_list_service`** (page-only concern): builds tab queries, suggested rule, trips join with
   `Booking`, expiry text and city slug. The JSON API is not touched.
4. **Expiry text** (server): «تا پایان آگهی: ۲ ساعت دیگر», «۳۰ دقیقه دیگر», «منقضی شده».
   Rounded down to minutes; a `data-expires-at` ISO attribute lets optional JS update the text each minute.

## 7. Routes and contract

| Method | Path | Roles | Query / body | Result |
|---|---|---|---|---|
| GET | `/cargos` | any authenticated | `tab`, `q`, `status` (admin only), `sort`, `origin`, `destination`, `min_weight`, `max_weight`, `min_price`, `max_price`, `ok`, `page`, `page_size` | 200 driver template; 200 legacy template for other roles; 422 on an invalid range |
| POST | `/cargos/{id}/book` | verified driver | empty | 303 `/cargos?ok=booked`; 403 unverified; 409 already booked; 404 missing |

Unchanged: `/api/cargos*`, `/api/bookings*`, `/cargos?status=all` for admin.

## 8. UI specification

### 8.1 Header (navy `#0a192f`)
Truck logo + «باربر هوشمند», avatar circle (initials, yellow), name, status badge
(«راننده فعال» only when `is_active` **and** verification is `verified`; otherwise
«در انتظار تأیید مدارک» with an amber tone), notification bell with the existing attention badge,
logout button. Sticky top, `z-30`, same markup as the dashboard header (reuse the block, do not copy-paste
new icons).

### 8.2 Tabs
A three-cell row directly under the header on the light-gray canvas `#f3f4f6`:
«بارهای موجود» (default, count), «بارهای پیشنهادی» (count), «سفرهای جاری» (count).
Active tab: navy text, 2 px yellow bottom border, `aria-current="page"`.
Counts are real counts for that tab, rendered with Persian digits.

### 8.3 Card (1 column < 768 px, 2 columns ≥ 768 px)
```
┌───────────────────────────────────────────────┐
│ [price yellow tag]            [thumbnail 96px]│
│ مبدأ ● تهران                                   │
│ مقصد ● اصفهان                                  │
│ لوازم خانگی · ۱۵ تن                             │
│ تا پایان آگهی: ۲ ساعت دیگر                      │
│ [قبول بار (yellow)] [جزئیات بیشتر (outline)]   │
└───────────────────────────────────────────────┘
```
- White card, `rounded-2xl`, `shadow-sm`, 16 px padding, yellow tag `#fbbf24` with navy text.
- Route pins are inline SVG; origin and destination labels «مبدأ» / «مقصد».
- Thumbnail: 96×96 rounded image; fallback tile with the city's first letter.
- Countdown text uses `data-expires-at`; the expired state is red «منقضی شده» and hides «قبول بار».
- Tap targets ≥ 44 px; focus ring `#fbbf24`; `prefers-reduced-motion` respected.
- Cards carry `data-cargo-card="<id>"` for tests and QA.

### 8.4 Bottom navigation
Fixed, white, `border-t`, five items: خانه، بارهای موجود، سفرهای من، گزارش‌ها، تنظیمات.
Active item: navy text with yellow top border and `aria-current="page"`.
Matches D9 and replaces the centre search circle.

### 8.5 States
- Empty tab: dashed card with a message per tab and a «بازنشانی فیلترها» link.
- Error (bad range): red alert at the top, list still renders with the current filters.
- Loading: the page is server-rendered, so no skeleton. The countdown JS only updates text.
- Unverified driver: amber notice above the cards, «قبول بار» disabled (`aria-disabled`).

## 9. Accessibility

- Tabs are links inside `<nav aria-label="بخش‌های بار">`; the active one has `aria-current`.
- Search has a visible label; the sort control has a label; icon-only buttons have `aria-label`.
- Color contrast: navy on white 15:1, navy on yellow 11:1, yellow border on navy ≥ 3:1.
- No information is carried by color alone: status badges always include text.
- Countdown is not announced repeatedly (no `aria-live` on the timer).

## 10. Acceptance criteria

- **AC-1** `/cargos` for a driver renders the navy header, three tabs, search bar, sort control,
  filter button and five-item bottom nav.
- **AC-2** The default tab is «بارهای موجود» and lists only `available` cargos that are not expired.
- **AC-3** «پیشنهادی» follows D7 and shows the match reason; empty state when nothing matches.
- **AC-4** «سفرهای جاری» lists the driver's `confirmed` bookings only, never another driver's.
- **AC-5** Search matches origin or destination, case-insensitive, partial text.
- **AC-6** Sort changes order for newest, price_desc, price_asc, weight_desc.
- **AC-7** The filter panel keeps all six existing fields and the 422 range validation.
- **AC-8** Each card shows formatted price (Persian digits, «تومان»), route, type or «بار عمومی»,
  weight in tons (or kg below 1 ton), countdown or «بدون مهلت اعلام‌شده», and a thumbnail or fallback.
- **AC-9** «قبول بار» posts to `/cargos/{id}/book` and returns 303; unverified drivers see a disabled button.
- **AC-10** «جزئیات بیشتر» expands inline; it needs no JavaScript.
- **AC-11** Admin/carrier/shipper `/cargos` output is unchanged.
- **AC-12** `/api/cargos` responses are byte-identical before and after the change.
- **AC-13** Layout has one column at 360 px, two at ≥ 768 px; no horizontal scroll.
- **AC-14** With JavaScript disabled every feature in AC-1…AC-10 still works.
- **AC-15** The full SQLite suite and the migration round-trip pass; PostgreSQL stays blocked (§11).

## 11. Known limits

- PostgreSQL concurrency tests cannot run on this machine (server crash `0xC0000142`, see
  `PLAN-professor-checklist.md`). The migration is written to be portable and will be checked when PG works.
- Legacy cargos have no expiry and no type; the UI states this instead of inventing values.
- «سفرهای من» has no dedicated page; the tab is the destination until phase 7 builds the trip pages.

## 12. Test impact

| File | Change |
|---|---|
| `tests/test_core_ui.py` | `/cargos` driver view: `data-cargo-id` → keep; assert new card attributes, search label, tabs. |
| `tests/test_ui_templates.py` | card route check must accept the driver template's `/cargos` links. |
| `tests/test_dashboard_v2.py` | bottom nav items and the removed centre search circle. |
| `tests/test_admin_dashboard.py` | unchanged (admin `/cargos?status=all`). |
| New | `tests/test_cargo_list_v2.py`, `tests/test_cargo_model_v2.py` |

## 13. Answered questions

1. Expiry window for new cargos: **48 hours**.
2. City images: **static images** in `static/images/cities/` with a generic text tile fallback.
3. Bottom nav: **D9 approved** (remove the centre search circle on driver screens).
4. `cargo_type`: **optional**, nullable in the database, optional in the shipper form.
