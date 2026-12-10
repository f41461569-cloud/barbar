# PLAN: Driver Cargo List v2

## Status

**Implemented — 2026-12-09. Phases 0–5 done.**
Answers §Phase 0.3 recorded: expiry 48h; static images in `static/images/cities/`; D9 bottom nav approved;
`cargo_type` optional and nullable. ADR 014 is Accepted.
Reference: `docs/SPEC-cargo-list-v2.md` (AC-1…AC-15), ADR 014 (to be written), ADR 013 (last migration).

## Ground rules

- TDD in every phase: write the failing test, run it, then implement.
- After each phase: full SQLite suite, plus a migration round-trip if a model changed.
- Reuse `layouts/app_shell.html`, the dashboard header block and the existing `/cargos/{id}/book`
  route. Do not duplicate the header markup or the booking logic.
- Do not touch `/api/*`, `/shipper/*`, `/admin/*` page output.
- PostgreSQL stays blocked (machine crash `0xC0000142`); record it, do not hide it.

## Phase 0 — Gate

1. [ ] Backup `barbar_smart.db` to `backups/barbar_smart-<timestamp>.db`.
2. [ ] Record baseline: full suite (expected 272 passed / 142 skipped) and `alembic heads`
       (expected `b7e2c8a41d90`).
3. [ ] Confirm the four open questions in SPEC §13.
4. [ ] Write ADR 014 (`cargo_type`, `created_at`, `expires_at`) and mark it Accepted.

**Gate:** baseline recorded, answers written into this PLAN, ADR 014 accepted.

## Phase 1 — Data layer (ADR 014) — ✅ done

**Tests first:** `tests/test_cargo_model_v2.py` (10 passed)
**Migration:** `d4f1c7a92e30` (revises `b7e2c8a41d90`); SQLite round-trip clean; Alembic `check` clean.

- `test_cargo_has_type_created_and_expires_columns`
- `test_new_cargo_sets_created_at_and_default_expiry` (48h)
- `test_cargo_type_must_be_in_cargo_types` (422 at the service boundary, `NULL` allowed)
- `test_expiry_helper_counts_down_in_persian` (minutes, hours, «منقضی شده», «بدون مهلت اعلام‌شده»)
- `test_expired_cargo_is_hidden_from_available_list`
- `test_migration_does_not_invent_legacy_timestamps`

**Implementation**
- `app/models.py`: three nullable columns + `ix_cargos_status_expires`.
- Migration `<rev>_cargo_list_v2.py` revises `b7e2c8a41d90`; `downgrade` drops the index and columns.
- `app/services/cargo_service.create_cargo`: `cargo_type`, `created_at`, `expires_at`.
- New `app/services/cargo_expiry.py`: `remaining_text(expires_at, now)` and `is_expired(...)` — pure functions.

**Gate:** new tests green, full suite green, SQLite round-trip clean.

## Phase 2 — Query service — ✅ done

**Tests first:** `tests/test_cargo_list_service.py` (15 passed)
**Implementation:** `app/services/cargo_list_service.py` (`active_cargos`, `suggested_cargos`,
`current_trips`, `tab_counts`, `city_slug`, `weight_label`, `price_fa`); `list_cargos` gained
`q`, `sort`, `cargo_type` with unchanged defaults.

- `test_active_tab_excludes_expired_and_booked`
- `test_search_matches_origin_or_destination_case_insensitive`
- `test_sort_newest_price_weight`
- `test_suggested_tab_uses_driver_preference_and_reason`
- `test_suggested_tab_falls_back_to_all_available`
- `test_trips_tab_returns_only_this_drivers_confirmed_bookings`
- `test_admin_status_all_still_works`

**Implementation**
- `list_cargos` gains `sort`, `q`, `now`; default behaviour unchanged.
- New `app/services/cargo_list_service.py`: `tab_counts`, `active_cargos`, `suggested_cargos`,
  `current_trips`, `city_slug`, `weight_label`, `price_fa`.
- No template change yet.

**Gate:** service tests green; `tests/test_cargos.py` and `test_core_ui.py` filter tests still green.

## Phase 3 — Driver page and template — ✅ done

**Tests first:** `tests/test_cargo_list_v2.py` (17 passed)
**Implementation:** `app/pages/cargos.py` (driver branch), `templates/driver/cargos.html`,
`templates/driver/_app_header.html`, `templates/driver/_bottom_nav.html`,
`static/images/cities/*.svg` (8 files), `/static` mount in `app/main.py`, optional `cargo_type`
select in `templates/shipper/cargo_new.html` + `app/pages/shipper.py`.

- `test_driver_view_has_header_tabs_search_sort_and_bottom_nav`
- `test_default_tab_lists_available_cargos`
- `test_suggested_tab_and_reason`
- `test_trips_tab_lists_confirmed_bookings`
- `test_card_shows_price_route_type_weight_countdown_and_actions`
- `test_card_thumbnail_fallback_when_no_image`
- `test_accept_button_posts_to_book_endpoint` (303)
- `test_unverified_driver_sees_disabled_accept_and_notice`
- `test_details_toggle_is_native_details_element`
- `test_empty_state_per_tab`
- `test_admin_and_shipper_list_unchanged`

**Implementation**
- `app/pages/cargos.py`: branch on driver role → new template and service; keep the legacy branch.
- `templates/driver/cargos.html`: header block reuse, tabs, GET form (search, sort, `<details>` filters),
  cards, inline details, empty states.
- `static/img/cities/*.webp` set + `city_slug` fallback.
- Small optional JS (`static/js/countdown.js`) that rewrites `[data-expires-at]` text each minute;
  the page works without it.

**Gate:** new tests green, `test_core_ui.py` updated and green, no admin/shipper change.

## Phase 4 — Bottom navigation — ✅ done

**Tests first:** `tests/test_dashboard_v2.py` (nav test rewritten + shared-include test)
**Implementation:** `templates/driver/dashboard.html` includes `driver/_bottom_nav.html`;
`render_driver_dashboard` passes `active_nav="home"`; `SPEC-dashboard-v2` D8 and §9.7 amended.

- five items: خانه، بارهای موجود، سفرهای من، گزارش‌ها، تنظیمات
- no centre search circle; active state on both screens
- «سفرهای من» points to `/cargos?tab=trips`

**Implementation**
- `templates/driver/dashboard.html` and `templates/driver/cargos.html` use one shared include
  `templates/driver/_bottom_nav.html` (new) with `active_nav` context.
- Update `docs/SPEC-dashboard-v2.md` (nav section and AC) and its PLAN evidence line.

**Gate:** dashboard tests green; visual diff of both driver screens matches the mockup order.

## Phase 5 — QA and documentation — ✅ done

1. [x] Full suite: SQLite → **315 passed / 142 skipped / 0 failed**.
2. [x] Migration `upgrade → check → downgrade -1 → upgrade → check` on SQLite: clean, head back at
       `d4f1c7a92e30`, all three columns and `ix_cargos_status_expires` present. (The downgrade drops
       the new columns, so row values written by tests are lost; that is expected.)
3. [x] Browser at 360 / 768 / 1280 px: 1 column / 2 columns / 2 columns, no horizontal scroll
       (scrollWidth 343/751/1263 vs 360/768/1280). Bottom nav: 5 items on both driver screens.
       **Limit:** JavaScript was not disabled in the browser. The page adds no JS of its own, but
       Tailwind loads from a CDN by a `<script>`, so with JS off the app would render unstyled. This is
       a pre-existing app-wide choice, not new in this change.
4. [x] `docs/SPEC-cargo-list-v2.md` (Implemented), this PLAN, `docs/dashboard-specification.md` §B.2
       and `docs/SPEC-dashboard-v2.md` (D8, §9.7) updated.
5. [x] PostgreSQL block recorded: local server crashes with `0xC0000142` on every connection, so the
       PG suite, PG migration round-trip and concurrency tests did not run.

**Gate:** every AC in SPEC §10 has a named test or a recorded manual check.

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Legacy cargos have no expiry | Countdown shows «بدون مهلت اعلام‌شده»; some QA rows look odd | State the limit in the UI and the SPEC; do not backfill fake dates |
| Suggested rule is thin (only `cargo_type`) | Weak «پیشنهادی» tab | Keep the reason visible; extend later with capacity/distance in a new ADR |
| Removing the centre search circle breaks approved dashboard tests | Test churn | Do it in one phase, update SPEC and tests together (D9) |
| Duplicate mailto/duplicate card markup | Maintenance cost | One template per role, shared `_bottom_nav.html`, shared expiry helper |
| Static city images add weight | Slower first paint | Serve ~8 webp files under 30 KB, lazy load, text fallback |
| SQLite dev data has old test cargos | Pagination looks noisy | Query by `id DESC` and filter by tab; never delete user data |

## Files (expected)

| Area | Files |
|---|---|
| Model + migration | `app/models.py`, `alembic/versions/<rev>_cargo_list_v2.py` |
| Services | `app/services/cargo_service.py`, `app/services/cargo_list_service.py`, `app/services/cargo_expiry.py` |
| Page + templates | `app/pages/cargos.py`, `templates/driver/cargos.html`, `templates/driver/_bottom_nav.html`, `templates/driver/dashboard.html` |
| Assets | `static/img/cities/*.webp`, `static/js/countdown.js` |
| Tests | `tests/test_cargo_model_v2.py`, `tests/test_cargo_list_service.py`, `tests/test_cargo_list_v2.py`, updates to `test_core_ui.py`, `test_ui_templates.py`, `test_dashboard_v2.py` |
| Docs | `docs/adr/014-cargo-type-and-expiry.md`, this PLAN, `docs/SPEC-cargo-list-v2.md`, `docs/SPEC-dashboard-v2.md` |
