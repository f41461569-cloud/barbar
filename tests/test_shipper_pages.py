"""Shipper pages: track, orders, payments, settings, suggested drivers, cargo edit.

Written before the implementation (TDD). Selectors follow
``docs/SPEC-shipper-pages.md`` §3.
"""

from __future__ import annotations

import re
import uuid

import pytest

from app.database import SessionLocal
from app.models import BillOfLading, Cargo, SystemLog, User
from tests.support import (
    client_for,
    make_booking,
    make_cargo,
    make_invoice,
    make_user,
    make_verified_driver,
    make_wallet_transaction,
)

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")

PAGES = (
    "/shipper/track",
    "/shipper/orders",
    "/shipper/payments",
    "/shipper/settings",
    "/shipper/suggested-drivers",
)


def _number(body: str, selector: str) -> int:
    match = re.search(rf"{selector}[^>]*>\s*([^<]*?)\s*<", body)
    assert match is not None, selector
    text = (
        match.group(1)
        .replace("تومان", "")
        .replace("٬", "")
        .replace(",", "")
        .replace("کیلوگرم", "")
        .strip()
    )
    return int(text.translate(PERSIAN_DIGITS))


def _row_ids(body: str, kind: str) -> list[int]:
    return [int(value) for value in re.findall(rf'data-{kind}="(\d+)"', body)]


def _set_balance(user: User, amount: int) -> None:
    db = SessionLocal()
    try:
        db.get(User, user.id).wallet_balance = amount
        db.commit()
    finally:
        db.close()


def _set_fields(user: User, **values) -> None:
    db = SessionLocal()
    try:
        row = db.get(User, user.id)
        for key, value in values.items():
            setattr(row, key, value)
        db.commit()
    finally:
        db.close()


def _add_bol(booking_id: int, bol_number: str, status: str = "in_transit") -> None:
    db = SessionLocal()
    try:
        db.add(
            BillOfLading(
                booking_id=booking_id, bol_number=bol_number, status=status
            )
        )
        db.commit()
    finally:
        db.close()


def _logs(action: str, entity_id: int) -> int:
    db = SessionLocal()
    try:
        return (
            db.query(SystemLog)
            .filter(SystemLog.action == action, SystemLog.entity_id == entity_id)
            .count()
        )
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Access
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("path", PAGES + ("/shipper/cargos/999999/edit",))
def test_shipper_pages_are_shipper_only(path):
    for role in ("driver", "carrier", "admin"):
        user = make_user(role)
        assert (
            client_for(user).get(path, follow_redirects=False).status_code == 403
        ), (path, role)
    assert client_for().get(path, follow_redirects=False).status_code == 303


# --------------------------------------------------------------------------- #
# Track
# --------------------------------------------------------------------------- #


def test_track_shows_only_own_booked_cargos_with_stages():
    shipper = make_user("shipper")
    driver = make_user("driver")
    cargo = make_cargo(shipper, title="بار پیگیری", status="booked")
    booking = make_booking(driver, cargo, status="confirmed")
    bol_number = "BOL-" + uuid.uuid4().hex[:8].upper()
    _add_bol(booking.id, bol_number)

    foreign = make_cargo(make_user("shipper"), title="بار غریبه", status="booked")
    make_booking(driver, foreign, status="confirmed")

    body = client_for(shipper).get("/shipper/track").text
    assert "data-shipper-track" in body
    assert cargo.id in _row_ids(body, "track-card")
    assert "بار پیگیری" in body
    assert bol_number in body
    assert "بار غریبه" not in body

    assert body.count("data-track-stage=") == 5
    assert 'data-stage-state="done"' in body
    assert "data-track-progress" in body


def test_track_marks_delivered_stage_for_completed_booking():
    shipper = make_user("shipper")
    driver = make_user("driver")
    cargo = make_cargo(shipper, title="بار تحویل‌شده", status="booked")
    make_booking(driver, cargo, status="completed")

    body = client_for(shipper).get("/shipper/track").text
    block = re.search(
        rf'<article[^>]*data-track-card="{cargo.id}".*?</article>', body, re.DOTALL
    )
    assert block is not None
    assert re.search(
        r'data-track-stage="delivered"[^>]*data-stage-state="done"', block.group(0)
    )
    assert "data-track-progress=\"100\"" in block.group(0)


def test_track_empty_state():
    body = client_for(make_user("shipper")).get("/shipper/track").text
    assert 'data-track-empty="1"' in body
    assert "برای پیگیری وجود ندارد" in body


# --------------------------------------------------------------------------- #
# Orders
# --------------------------------------------------------------------------- #


def _order_cargos(shipper: User, driver: User) -> dict[str, Cargo]:
    waiting = make_cargo(shipper, title="بار در انتظار", status="available")
    travelling = make_cargo(shipper, title="بار در راه", status="booked")
    make_booking(driver, travelling, status="confirmed")
    delivered = make_cargo(shipper, title="بار تحویل", status="booked")
    make_booking(driver, delivered, status="completed")
    cancelled = make_cargo(shipper, title="بار لغو", status="cancelled")
    return {
        "waiting": waiting,
        "in_transit": travelling,
        "delivered": delivered,
        "cancelled": cancelled,
    }


def test_orders_lists_only_own_cargos():
    shipper = make_user("shipper")
    cargos = _order_cargos(shipper, make_user("driver"))
    foreign = make_cargo(make_user("shipper"), title="بار غریبه", status="available")

    body = client_for(shipper).get("/shipper/orders").text
    assert "data-shipper-orders" in body
    assert set(_row_ids(body, "order-row")) == {cargo.id for cargo in cargos.values()}
    assert "بار غریبه" not in body
    assert foreign.id not in _row_ids(body, "order-row")


@pytest.mark.parametrize(
    "status, key",
    [
        ("waiting", "waiting"),
        ("in_transit", "in_transit"),
        ("delivered", "delivered"),
        ("cancelled", "cancelled"),
    ],
)
def test_orders_filters_by_bucket(status, key):
    shipper = make_user("shipper")
    cargos = _order_cargos(shipper, make_user("driver"))

    body = client_for(shipper).get("/shipper/orders", params={"status": status}).text
    assert _row_ids(body, "order-row") == [cargos[key].id]


def test_orders_search_and_pagination():
    shipper = make_user("shipper")
    for index in range(3):
        make_cargo(shipper, title=f"محمولهٔ {index}", status="available")

    search = client_for(shipper).get(
        "/shipper/orders", params={"status": "waiting", "q": "محمولهٔ"}
    ).text
    assert len(_row_ids(search, "order-row")) == 3

    first = client_for(shipper).get(
        "/shipper/orders", params={"page_size": 2, "page": 1}
    ).text
    assert len(_row_ids(first, "order-row")) == 2
    assert "صفحهٔ ۱" in first

    second = client_for(shipper).get(
        "/shipper/orders", params={"page_size": 2, "page": 2}
    ).text
    assert len(_row_ids(second, "order-row")) == 1


def test_orders_marks_locked_cargos_with_active_booking():
    shipper = make_user("shipper")
    cargos = _order_cargos(shipper, make_user("driver"))

    body = client_for(shipper).get("/shipper/orders").text
    assert f'data-order-locked="1"' in body
    assert (
        f'/shipper/cargos/{cargos["waiting"].id}/edit' in body
    )
    assert f'/shipper/cargos/{cargos["in_transit"].id}/edit' not in body


# --------------------------------------------------------------------------- #
# Payments
# --------------------------------------------------------------------------- #


def test_payments_shows_invoices_ledger_and_summary():
    shipper = make_user("shipper")
    cargo = make_cargo(shipper, title="بار فاکتور", status="booked")
    invoice = make_invoice(shipper, cargo, amount=2_500_000, status="unpaid")
    _set_balance(shipper, 750_000)
    entry = make_wallet_transaction(shipper, tx_type="credit", amount=1_000_000)

    body = client_for(shipper).get("/shipper/payments").text
    assert "data-shipper-payments" in body
    assert _number(body, "data-payments-balance") == 750_000
    assert _number(body, 'data-payments-summary="unpaid"') >= 2_500_000
    assert invoice.id in _row_ids(body, "invoice-row")
    assert "بار فاکتور" in body
    assert entry.id in _row_ids(body, "payment-row")


def test_payments_does_not_show_another_shippers_data():
    owner = make_user("shipper")
    other = make_user("shipper")
    invoice = make_invoice(other, make_cargo(other), amount=9_000_000)

    body = client_for(owner).get("/shipper/payments").text
    assert invoice.id not in _row_ids(body, "invoice-row")


def test_payments_empty_state():
    body = client_for(make_user("shipper")).get("/shipper/payments").text
    assert 'data-payments-empty="1"' in body
    assert "فاکتوری برای حساب شما صادر نشده است" in body


# --------------------------------------------------------------------------- #
# Settings
# --------------------------------------------------------------------------- #


def test_settings_shows_profile_and_editor():
    shipper = make_user("shipper", name="صاحب بار نمونه")
    body = client_for(shipper).get("/shipper/settings").text
    assert "data-shipper-settings" in body
    assert "صاحب بار نمونه" in body
    assert "data-settings-phone" in body
    assert shipper.phone in body
    assert 'data-shipper-settings-form' in body


def test_settings_update_saves_name_and_preference():
    shipper = make_user("shipper")
    response = client_for(shipper).post(
        "/shipper/settings",
        data={"full_name": "انبار مرکزی", "cargo_type_preference": "perishable"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "ok=shipper_profile_saved" in response.headers["location"]

    db = SessionLocal()
    try:
        user = db.get(User, shipper.id)
        assert user.name == "انبار مرکزی"
        assert user.cargo_type_preference == "perishable"
    finally:
        db.close()
    assert _logs("shipper.profile_updated", shipper.id) == 1


@pytest.mark.parametrize(
    "payload",
    [
        {"full_name": "x", "cargo_type_preference": "general"},
        {"full_name": "نام درست", "cargo_type_preference": "spaceship"},
    ],
)
def test_settings_rejects_invalid_input(payload):
    shipper = make_user("shipper", name="نام اصلی")
    response = client_for(shipper).post(
        "/shipper/settings", data=payload, follow_redirects=False
    )
    assert response.status_code == 422

    db = SessionLocal()
    try:
        assert db.get(User, shipper.id).name == "نام اصلی"
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Cargo edit
# --------------------------------------------------------------------------- #


def test_cargo_edit_page_shows_current_values():
    shipper = make_user("shipper")
    cargo = make_cargo(shipper, title="بار قابل ویرایش", status="available")

    response = client_for(shipper).get(f"/shipper/cargos/{cargo.id}/edit")
    assert response.status_code == 200
    assert "data-cargo-edit" in response.text
    assert "بار قابل ویرایش" in response.text


def test_cannot_edit_another_shippers_cargo():
    cargo = make_cargo(make_user("shipper"), status="available")
    intruder = make_user("shipper")
    response = client_for(intruder).get(
        f"/shipper/cargos/{cargo.id}/edit", follow_redirects=False
    )
    assert response.status_code in (403, 404)
    missing = client_for(intruder).get(
        "/shipper/cargos/999999/edit", follow_redirects=False
    )
    assert missing.status_code == 404


def test_cargo_edit_updates_fields_and_writes_log():
    shipper = make_user("shipper")
    cargo = make_cargo(shipper, status="available")

    response = client_for(shipper).post(
        f"/shipper/cargos/{cargo.id}/edit",
        data={
            "title": "عنوان تازه",
            "origin": "کرج",
            "destination": "رشت",
            "weight_kg": "2500",
            "price": "7000000",
            "cargo_type": "fragile",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "ok=cargo_updated" in response.headers["location"]

    db = SessionLocal()
    try:
        row = db.get(Cargo, cargo.id)
        assert row.title == "عنوان تازه"
        assert row.origin == "کرج"
        assert row.destination == "رشت"
        assert row.cargo_type == "fragile"
        assert int(row.weight_kg) == 2500
    finally:
        db.close()
    assert _logs("cargo.updated", cargo.id) == 1


def test_cargo_edit_is_blocked_by_active_booking():
    shipper = make_user("shipper")
    cargo = make_cargo(shipper, status="booked")
    make_booking(make_user("driver"), cargo, status="confirmed")

    page = client_for(shipper).get(
        f"/shipper/cargos/{cargo.id}/edit", follow_redirects=False
    )
    assert page.status_code == 409

    response = client_for(shipper).post(
        f"/shipper/cargos/{cargo.id}/edit",
        data={
            "title": "عنوان تازه",
            "origin": "کرج",
            "destination": "رشت",
            "weight_kg": "2500",
            "price": "7000000",
            "cargo_type": "general",
        },
        follow_redirects=False,
    )
    assert response.status_code == 409

    db = SessionLocal()
    try:
        assert db.get(Cargo, cargo.id).title == cargo.title
    finally:
        db.close()


def test_delivered_cargo_cannot_be_edited_or_cancelled():
    shipper = make_user("shipper")
    cargo = make_cargo(shipper, status="booked")
    make_booking(make_user("driver"), cargo, status="completed")

    page = client_for(shipper).get(
        f"/shipper/cargos/{cargo.id}/edit", follow_redirects=False
    )
    assert page.status_code == 409

    cancel = client_for(shipper).post(
        f"/shipper/cargos/{cargo.id}/delete", follow_redirects=False
    )
    assert cancel.status_code == 409

    db = SessionLocal()
    try:
        assert db.get(Cargo, cargo.id).status == "booked"
    finally:
        db.close()


def test_cargo_edit_validation_keeps_form_values():
    shipper = make_user("shipper")
    cargo = make_cargo(shipper, status="available")

    response = client_for(shipper).post(
        f"/shipper/cargos/{cargo.id}/edit",
        data={
            "title": "x",
            "origin": "کرج",
            "destination": "رشت",
            "weight_kg": "0",
            "price": "7000000",
            "cargo_type": "general",
        },
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert "data-cargo-edit" in response.text


# --------------------------------------------------------------------------- #
# Cargo cancel
# --------------------------------------------------------------------------- #


def test_cargo_cancel_sets_status_and_writes_log():
    shipper = make_user("shipper")
    cargo = make_cargo(shipper, status="available")

    response = client_for(shipper).post(
        f"/shipper/cargos/{cargo.id}/delete", follow_redirects=False
    )
    assert response.status_code == 303
    assert "ok=cargo_cancelled" in response.headers["location"]

    db = SessionLocal()
    try:
        assert db.get(Cargo, cargo.id).status == "cancelled"
    finally:
        db.close()
    assert _logs("cargo.cancelled", cargo.id) == 1

    flash = client_for(shipper).get("/shipper/orders?ok=cargo_cancelled").text
    assert "بار لغو شد" in flash


def test_cargo_cancel_blocked_by_active_booking_and_repeat():
    shipper = make_user("shipper")
    cargo = make_cargo(shipper, status="booked")
    make_booking(make_user("driver"), cargo, status="confirmed")
    response = client_for(shipper).post(
        f"/shipper/cargos/{cargo.id}/delete", follow_redirects=False
    )
    assert response.status_code == 409

    free = make_cargo(shipper, status="available")
    first = client_for(shipper).post(
        f"/shipper/cargos/{free.id}/delete", follow_redirects=False
    )
    assert first.status_code == 303
    second = client_for(shipper).post(
        f"/shipper/cargos/{free.id}/delete", follow_redirects=False
    )
    assert second.status_code == 409


def test_cannot_cancel_another_shippers_cargo():
    cargo = make_cargo(make_user("shipper"), status="available")
    intruder = make_user("shipper")
    response = client_for(intruder).post(
        f"/shipper/cargos/{cargo.id}/delete", follow_redirects=False
    )
    assert response.status_code in (403, 404)

    db = SessionLocal()
    try:
        assert db.get(Cargo, cargo.id).status == "available"
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Suggested drivers
# --------------------------------------------------------------------------- #


def test_suggested_drivers_lists_verified_drivers_only():
    shipper = make_user("shipper")
    verified = make_verified_driver()
    _set_fields(verified, truck_type="truck")
    unverified = make_user("driver", truck_type="truck")

    body = client_for(shipper).get("/shipper/suggested-drivers").text
    assert "data-suggested-drivers" in body
    assert verified.id in _row_ids(body, "driver-card")
    assert unverified.id not in _row_ids(body, "driver-card")
    assert verified.phone not in body
    assert "data-driver-trips" in body


def test_suggested_drivers_filters_by_truck_type():
    shipper = make_user("shipper")
    truck = make_verified_driver()
    _set_fields(truck, truck_type="truck")
    trailer = make_verified_driver()
    _set_fields(trailer, truck_type="trailer")

    body = client_for(shipper).get(
        "/shipper/suggested-drivers", params={"truck_type": "trailer"}
    ).text
    assert trailer.id in _row_ids(body, "driver-card")
    assert truck.id not in _row_ids(body, "driver-card")


def test_suggested_drivers_counts_completed_trips():
    shipper = make_user("shipper")
    driver = make_verified_driver()
    _set_fields(driver, truck_type="truck")
    make_booking(driver, make_cargo(), status="completed")

    body = client_for(shipper).get("/shipper/suggested-drivers").text
    assert 'data-driver-trips="1"' in body


def test_suggested_drivers_empty_state():
    body = client_for(make_user("shipper")).get("/shipper/suggested-drivers").text
    if "data-driver-card=" in body:
        pytest.skip("shared dev database already contains verified drivers")
    assert 'data-drivers-empty="1"' in body


# --------------------------------------------------------------------------- #
# Navigation
# --------------------------------------------------------------------------- #


def test_shipper_sidebar_links_are_real():
    body = client_for(make_user("shipper")).get("/dashboard").text
    links = {
        "track": "/shipper/track",
        "drivers": "/shipper/suggested-drivers",
        "orders": "/shipper/orders",
        "payments": "/shipper/payments",
        "settings": "/shipper/settings",
    }
    for key, href in links.items():
        block = re.search(
            rf'<a[^>]*data-nav-key="{key}".*?</a>', body, re.DOTALL
        )
        assert block is not None, key
        assert f'href="{href}"' in block.group(0), key
        assert "data-future-route" not in block.group(0), key
