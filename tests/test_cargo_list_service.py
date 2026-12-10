"""Cargo list query service: tabs, search, sort, current trips (PLAN phase 2).

Written before the implementation (TDD).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import pytest

from app.database import SessionLocal
from app.services.cargo_list_service import (
    active_cargos,
    city_slug,
    current_trips,
    price_fa,
    suggested_cargos,
    tab_counts,
    weight_label,
)
from tests.support import make_booking, make_cargo, make_user


def _db():
    return SessionLocal()


def _cargoes(items):
    """Accept (cargo, reason) tuples or plain cargos and return the cargos."""

    return [item[0] if isinstance(item, tuple) else item for item in items]


# --------------------------------------------------------------------------- #
# Active tab
# --------------------------------------------------------------------------- #


def test_active_tab_excludes_expired_and_booked():
    shipper = make_user("shipper")
    marker = f"active-tab-{uuid.uuid4().hex[:8]}"

    open_cargo = make_cargo(shipper, origin=marker, cargo_type="general")
    expired = make_cargo(shipper, origin=marker)
    booked = make_cargo(shipper, origin=marker, status="booked")

    db = _db()
    try:
        expired_row = db.get(type(expired), expired.id)
        expired_row.expires_at = datetime.utcnow() - timedelta(hours=2)
        db.commit()

        items, total = active_cargos(db, q=marker)
    finally:
        db.close()

    ids = [cargo.id for cargo in _cargoes(items)]
    assert open_cargo.id in ids
    assert expired.id not in ids
    assert booked.id not in ids
    assert total == 1


def test_search_matches_origin_or_destination_case_insensitive():
    shipper = make_user("shipper")
    origin_hit = make_cargo(shipper, origin="Bandar Abbas qq1", destination="Mashhad")
    destination_hit = make_cargo(shipper, origin="Tabriz", destination="TEHRAN qq1")
    no_hit = make_cargo(shipper, origin="Shiraz", destination="Yazd")

    db = _db()
    try:
        items, _ = active_cargos(db, q="qq1")
    finally:
        db.close()

    ids = [cargo.id for cargo in _cargoes(items)]
    assert origin_hit.id in ids
    assert destination_hit.id in ids
    assert no_hit.id not in ids


def test_active_tab_keeps_existing_filters():
    shipper = make_user("shipper")
    marker = f"filter-{uuid.uuid4().hex[:8]}"
    light = make_cargo(shipper, origin=marker, weight_kg=500)
    heavy = make_cargo(shipper, origin=marker, weight_kg=9000)

    db = _db()
    try:
        items, total = active_cargos(db, q=marker, min_weight=1000)
    finally:
        db.close()

    ids = [cargo.id for cargo in _cargoes(items)]
    assert heavy.id in ids
    assert light.id not in ids
    assert total == 1


def test_sort_orders_and_is_stable():
    shipper = make_user("shipper")
    marker = f"sort-{uuid.uuid4().hex[:8]}"
    cheap = make_cargo(shipper, origin=marker, price=1_000_000, weight_kg=100)
    middle = make_cargo(shipper, origin=marker, price=5_000_000, weight_kg=5000)
    dear = make_cargo(shipper, origin=marker, price=9_000_000, weight_kg=2000)

    db = _db()
    try:
        by_price_desc, _ = active_cargos(db, q=marker, sort="price_desc")
        by_price_asc, _ = active_cargos(db, q=marker, sort="price_asc")
        by_weight, _ = active_cargos(db, q=marker, sort="weight_desc")
        newest, _ = active_cargos(db, q=marker, sort="newest")
    finally:
        db.close()

    assert [c.id for c in _cargoes(by_price_desc)][:3] == [dear.id, middle.id, cheap.id]
    assert [c.id for c in _cargoes(by_price_asc)][:3] == [cheap.id, middle.id, dear.id]
    assert [c.id for c in _cargoes(by_weight)][:3] == [middle.id, dear.id, cheap.id]
    assert newest[0].id is not None


def test_invalid_sort_and_page_size_fall_back():
    shipper = make_user("shipper")
    marker = f"fallback-{uuid.uuid4().hex[:8]}"
    make_cargo(shipper, origin=marker)

    db = _db()
    try:
        items, total = active_cargos(db, q=marker, sort="bogus", page_size=1000)
        first, _ = active_cargos(db, q=marker, page_size=1)
        second, _ = active_cargos(db, q=marker, page_size=1, page=2)
    finally:
        db.close()

    assert total == 1
    assert len(items) == 1
    assert len(first) == 1
    assert second == []


def test_pagination_does_not_overlap():
    shipper = make_user("shipper")
    marker = f"page-{uuid.uuid4().hex[:8]}"
    for _ in range(5):
        make_cargo(shipper, origin=marker)

    db = _db()
    try:
        page1, total = active_cargos(db, q=marker, page_size=2, page=1)
        page2, _ = active_cargos(db, q=marker, page_size=2, page=2)
    finally:
        db.close()

    ids1 = {c.id for c in _cargoes(page1)}
    ids2 = {c.id for c in _cargoes(page2)}
    assert total >= 5
    assert len(ids1) == 2
    assert ids1.isdisjoint(ids2)


# --------------------------------------------------------------------------- #
# Suggested tab
# --------------------------------------------------------------------------- #


def test_suggested_uses_driver_preference_and_reason():
    shipper = make_user("shipper")
    driver = make_user("driver", cargo_type_preference="perishable")

    match = make_cargo(shipper, cargo_type="perishable")
    other = make_cargo(shipper, cargo_type="heavy")

    db = _db()
    try:
        items, total = suggested_cargos(db, driver=driver)
    finally:
        db.close()

    by_id = {cargo.id: reason for cargo, reason in items}
    assert match.id in by_id
    assert by_id[match.id] == "preference"
    assert other.id not in by_id
    assert total >= 1


def test_suggested_falls_back_to_all_available():
    shipper = make_user("shipper")
    driver = make_user("driver", cargo_type_preference=None)
    marker = f"fallback-suggest-{uuid.uuid4().hex[:8]}"

    cargo = make_cargo(shipper, origin=marker, cargo_type="bulk")

    db = _db()
    try:
        items, _ = suggested_cargos(db, driver=driver, q=marker)
    finally:
        db.close()

    assert [(item[0].id, item[1]) for item in items] == [(cargo.id, "all")]


def test_suggested_excludes_expired():
    shipper = make_user("shipper")
    driver = make_user("driver", cargo_type_preference="general")
    marker = f"suggest-expired-{uuid.uuid4().hex[:8]}"

    cargo = make_cargo(shipper, origin=marker, cargo_type="general")
    db = _db()
    try:
        row = db.get(type(cargo), cargo.id)
        row.expires_at = datetime.utcnow() - timedelta(minutes=5)
        db.commit()
        items, total = suggested_cargos(db, driver=driver, q=marker)
    finally:
        db.close()

    assert items == []
    assert total == 0


# --------------------------------------------------------------------------- #
# Trips tab
# --------------------------------------------------------------------------- #


def test_trips_tab_returns_only_this_drivers_confirmed_bookings():
    driver = make_user("driver")
    other = make_user("driver")

    mine = make_booking(driver, status="confirmed")
    done = make_booking(driver, status="completed")
    theirs = make_booking(other, status="confirmed")

    db = _db()
    try:
        rows, total = current_trips(db, driver=driver)
    finally:
        db.close()

    booking_ids = [booking.id for booking, _cargo in rows]
    assert mine.id in booking_ids
    assert done.id not in booking_ids
    assert theirs.id not in booking_ids
    assert total >= 1
    assert all(cargo is not None for _booking, cargo in rows)


def test_trips_are_newest_first():
    driver = make_user("driver")
    old = make_booking(driver, created_at=datetime(2026, 1, 1, 10, 0, 0))
    new = make_booking(driver, created_at=datetime(2026, 6, 1, 10, 0, 0))

    db = _db()
    try:
        rows, _ = current_trips(db, driver=driver, page_size=100)
    finally:
        db.close()

    ids = [booking.id for booking, _cargo in rows]
    assert ids.index(new.id) < ids.index(old.id)


# --------------------------------------------------------------------------- #
# Counts and formatting helpers
# --------------------------------------------------------------------------- #


def test_tab_counts_shape():
    driver = make_user("driver")

    db = _db()
    try:
        counts = tab_counts(db, driver=driver)
    finally:
        db.close()

    assert set(counts) == {"active", "suggested", "trips"}
    assert all(isinstance(value, int) for value in counts.values())
    assert counts["trips"] >= 0


def test_weight_label_uses_tons_and_kg():
    assert weight_label(15000) == "۱۵ تن"
    assert weight_label(1500) == "۱٫۵ تن"
    assert weight_label(800) == "۸۰۰ کیلوگرم"
    assert weight_label(1000) == "۱ تن"


def test_price_fa_formats_toman():
    assert price_fa(25_000_000) == "۲۵٬۰۰۰٬۰۰۰ تومان"
    assert price_fa(0) == "۰ تومان"


def test_city_slug_mapping_and_fallback():
    assert city_slug("تهران") == "tehran"
    assert city_slug(" بندرعباس ") == "bandar-abbas"
    assert city_slug("اصفهان") == "isfahan"
    assert city_slug("شهر ناموجود") is None
    assert city_slug(None) is None
