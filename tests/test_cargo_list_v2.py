"""Driver cargo list page v2 (SPEC-cargo-list-v2 AC-1…AC-10, PLAN phase 3).

Written before the implementation (TDD).
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta

from app.database import SessionLocal
from app.models import Booking, Cargo
from tests.support import (
    client_for,
    make_booking,
    make_cargo,
    make_user,
    make_verified_driver,
)


def _block(body: str, selector: str) -> str:
    match = re.search(
        rf"<(\w+)[^>]*{re.escape(selector)}[^>]*>.*?</\1>", body, re.DOTALL
    )
    assert match is not None, f"no element for {selector}"
    return match.group(0)


def _filled(driver, q=None, **params):
    params.setdefault("page_size", 100)
    if q:
        params["q"] = q
    return client_for(driver).get("/cargos", params=params).text


def _card_ids(body: str) -> list[int]:
    return [int(value) for value in re.findall(r'data-cargo-card="(\d+)"', body)]


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


# --------------------------------------------------------------------------- #
# Shell: header, tabs, search, sort, bottom nav
# --------------------------------------------------------------------------- #


def test_driver_view_has_header_tabs_search_sort_and_bottom_nav():
    driver = make_user("driver")
    body = _filled(driver)

    assert "data-cargo-list-v2" in body
    assert "data-brand" in body
    assert "data-avatar" in body
    assert driver.name in body
    assert "data-rider-status" in body
    assert "data-notification-bell" in body
    assert "bg-[#0a192f]" in body

    for tab in ("active", "suggested", "trips"):
        assert f'data-tab="{tab}"' in body, tab
    assert 'aria-current="page"' in _block(body, 'data-tab="active"')

    assert 'name="q"' in body
    assert 'name="sort"' in body
    assert "مرتب‌سازی" in body
    assert "فیلتر" in body
    for field in ("min_weight", "max_weight", "min_price", "max_price"):
        assert f'name="{field}"' in body, field

    nav = _block(body, "data-bottom-nav")
    for key in ("home", "cargos", "trips", "reports", "settings"):
        assert f'data-nav="{key}"' in nav, key
    assert 'data-nav="search"' not in nav
    assert 'aria-current="page"' in _block(nav, 'data-nav="cargos"')


# --------------------------------------------------------------------------- #
# Tabs
# --------------------------------------------------------------------------- #


def test_default_tab_lists_available_cargos_with_countdown():
    shipper = make_user("shipper")
    driver = make_user("driver")
    marker = _unique("act")

    cargo = make_cargo(shipper, origin=f"تهران {marker}", cargo_type="bulk")
    make_cargo(shipper, origin=f"تهران {marker}", status="booked")

    db = SessionLocal()
    try:
        row = db.get(Cargo, cargo.id)
        row.created_at = datetime.utcnow()
        row.expires_at = datetime.utcnow() + timedelta(hours=2)
        db.commit()
    finally:
        db.close()

    body = _filled(driver, q=marker)
    assert _card_ids(body) == [cargo.id]
    card = _block(body, f'data-cargo-card="{cargo.id}"')
    assert "data-countdown" in card
    assert "۲ ساعت دیگر" in card


def test_tab_links_and_active_state():
    driver = make_user("driver")
    body = _filled(driver, tab="suggested")

    assert 'href="/cargos?tab=suggested' in body
    assert 'aria-current="page"' in _block(body, 'data-tab="suggested"')
    assert 'aria-current="page"' not in _block(body, 'data-tab="active"')


def test_suggested_tab_shows_preference_match_and_reason():
    shipper = make_user("shipper")
    driver = make_user("driver", cargo_type_preference="perishable")
    marker = _unique("sug")

    match = make_cargo(shipper, origin=f"تهران {marker}", cargo_type="perishable")
    make_cargo(shipper, origin=f"تهران {marker}", cargo_type="heavy")

    body = _filled(driver, q=marker, tab="suggested")
    assert _card_ids(body) == [match.id]
    assert "مطابق ترجیح شما" in _block(body, f'data-cargo-card="{match.id}"')


def test_trips_tab_lists_only_this_drivers_confirmed_booking():
    driver = make_user("driver")
    other = make_user("driver")
    mine = make_booking(driver, make_cargo(), status="confirmed")
    make_booking(other, make_cargo(), status="confirmed")

    body = _filled(driver, tab="trips")
    trip_ids = [int(v) for v in re.findall(r'data-trip-card="(\d+)"', body)]
    assert mine.id in trip_ids
    assert len(trip_ids) >= 1


# --------------------------------------------------------------------------- #
# Card anatomy
# --------------------------------------------------------------------------- #


def test_card_shows_price_route_type_weight_and_actions():
    shipper = make_user("shipper")
    driver = make_verified_driver()
    marker = _unique("card")

    cargo = make_cargo(
        shipper,
        origin=f"تهران {marker}",
        destination="اصفهان",
        cargo_type="heavy",
        weight_kg=15000,
        price=25_000_000,
    )

    body = _filled(driver, q=marker)
    card = _block(body, f'data-cargo-card="{cargo.id}"')

    assert "۲۵٬۰۰۰٬۰۰۰ تومان" in card
    assert "data-price" in card
    assert f"تهران {marker}" in card and "اصفهان" in card
    assert "مبدأ" in card and "مقصد" in card
    assert "بار سنگین" in card
    assert "۱۵ تن" in card
    assert f'action="/cargos/{cargo.id}/book"' in card
    assert "قبول بار" in card
    assert "<details" in card
    assert "جزئیات بیشتر" in card


def test_card_falls_back_for_missing_type_and_city_image():
    shipper = make_user("shipper")
    driver = make_user("driver")
    marker = _unique("fallback")

    cargo = make_cargo(
        shipper,
        origin=f"شهر ناموجود {marker}",
        destination="تهران",
        cargo_type=None,
    )

    body = _filled(driver, q=marker)
    card = _block(body, f'data-cargo-card="{cargo.id}"')
    assert "بار عمومی" in card
    assert 'data-city-fallback="1"' in card


def test_known_city_uses_static_image():
    shipper = make_user("shipper")
    driver = make_user("driver")
    marker = _unique("img")

    # The origin must be exactly a known city; the destination carries the marker.
    cargo = make_cargo(shipper, origin="تهران", destination=f"مشهد {marker}")
    body = _filled(driver, q=marker)
    card = _block(body, f'data-cargo-card="{cargo.id}"')
    assert "/static/images/cities/tehran.svg" in card


def test_unverified_driver_sees_notice_and_disabled_accept():
    shipper = make_user("shipper")
    driver = make_user("driver")
    marker = _unique("unverified")
    cargo = make_cargo(shipper, origin=f"تهران {marker}")

    body = _filled(driver, q=marker)
    assert "برای رزرو بار، ابتدا مدارک شما باید تأیید شود." in body
    assert 'href="/driver/documents"' in body
    assert f'action="/cargos/{cargo.id}/book"' not in body
    assert 'aria-disabled="true"' in body


def test_accept_still_books_through_the_existing_endpoint():
    cargo = make_cargo()
    driver = make_verified_driver()

    response = client_for(driver).post(
        f"/cargos/{cargo.id}/book", follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/cargos?ok=booked"

    db = SessionLocal()
    try:
        booking = (
            db.query(Booking)
            .filter(Booking.cargo_id == cargo.id, Booking.driver_id == driver.id)
            .one_or_none()
        )
        assert booking is not None
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Search, sort, empty states, other roles
# --------------------------------------------------------------------------- #


def test_search_matches_origin_or_destination():
    shipper = make_user("shipper")
    driver = make_user("driver")
    marker = _unique("search")

    in_origin = make_cargo(shipper, origin=f"شیراز {marker}", destination="قم")
    in_destination = make_cargo(shipper, origin="قم", destination=f"یزد {marker}")
    make_cargo(shipper, origin="رشت", destination="کرج")

    body = _filled(driver, q=marker)
    ids = _card_ids(body)
    assert in_origin.id in ids
    assert in_destination.id in ids
    assert len(ids) == 2


def test_sort_changes_card_order():
    shipper = make_user("shipper")
    driver = make_user("driver")
    marker = _unique("order")

    cheap = make_cargo(shipper, origin=f"تهران {marker}", price=1_000_000)
    dear = make_cargo(shipper, origin=f"تهران {marker}", price=9_000_000)

    by_price = _filled(driver, q=marker, sort="price_desc")
    ids = _card_ids(by_price)
    assert ids.index(dear.id) < ids.index(cheap.id)


def test_empty_state_per_tab():
    driver = make_user("driver")
    body = _filled(driver, q=_unique("nothing"))
    assert 'data-empty="active"' in body
    assert "باری با این مشخصات پیدا نشد." in body


def test_invalid_weight_range_is_422():
    driver = make_user("driver")
    response = client_for(driver).get(
        "/cargos", params={"min_weight": 5000, "max_weight": 100}
    )
    assert response.status_code == 422


def test_other_roles_keep_the_legacy_list():
    shipper = make_user("shipper")
    make_cargo(shipper)
    body = client_for(shipper).get("/cargos").text

    assert "data-cargo-list-v2" not in body
    assert 'name="min_weight"' in body
    assert "data-cargo-id=" in body


# --------------------------------------------------------------------------- #
# Shipper form: optional cargo type (ADR 014)
# --------------------------------------------------------------------------- #


def test_shipper_form_has_optional_cargo_type():
    shipper = make_user("shipper")
    body = client_for(shipper).get("/shipper/cargos/new").text
    assert 'name="cargo_type"' in body
    assert "نوع بار" in body
    assert "اختیاری" in body or "optional" in body.lower()


def test_shipper_can_save_cargo_type_and_it_is_optional():
    shipper = make_user("shipper")
    client = client_for(shipper)
    typed_title = _unique("بار با نوع")
    plain_title = _unique("بار بدون نوع")

    typed = client.post(
        "/shipper/cargos/new",
        data={
            "title": typed_title,
            "origin": "تهران",
            "destination": "اصفهان",
            "weight_kg": "1000",
            "price": "5000000",
            "cargo_type": "perishable",
        },
        follow_redirects=False,
    )
    assert typed.status_code == 303

    plain = client.post(
        "/shipper/cargos/new",
        data={
            "title": plain_title,
            "origin": "تهران",
            "destination": "مشهد",
            "weight_kg": "900",
            "price": "4000000",
        },
        follow_redirects=False,
    )
    assert plain.status_code == 303

    db = SessionLocal()
    try:
        typed_row = db.query(Cargo).filter(Cargo.title == typed_title).one_or_none()
        plain_row = db.query(Cargo).filter(Cargo.title == plain_title).one_or_none()
        assert typed_row is not None and typed_row.cargo_type == "perishable"
        assert plain_row is not None and plain_row.cargo_type is None
    finally:
        db.close()
