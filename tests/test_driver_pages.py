"""Driver pages: trips, wallet, profile, reports (SPEC B.4–B.6; PLAN phase 7).

Written before the implementation (TDD). Selectors follow
``docs/SPEC-driver-pages.md`` §3.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime

import pytest
from sqlalchemy import func

from app.database import SessionLocal
from app.models import (
    Booking,
    DriverProfile,
    SystemLog,
    User,
    WalletTransaction,
)
from tests.support import (
    client_for,
    make_booking,
    make_cargo,
    make_user,
    make_wallet_transaction,
    new_license_number,
    new_national_id,
    new_plate_number,
)

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")

_OPEN_SESSIONS: list = []


@pytest.fixture(autouse=True)
def _close_open_sessions():
    yield
    for session in _OPEN_SESSIONS:
        session.close()
    _OPEN_SESSIONS.clear()


def _session():
    session = SessionLocal()
    _OPEN_SESSIONS.append(session)
    return session


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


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
    return [int(v) for v in re.findall(rf'data-{kind}="(\d+)"', body)]


def _driver_with_cargo(**cargo_overrides):
    driver = make_user("driver")
    cargo = make_cargo(status="booked", **cargo_overrides)
    booking = make_booking(driver, cargo, status="confirmed")
    return driver, cargo, booking


# --------------------------------------------------------------------------- #
# Access
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "path",
    ["/driver/trips", "/driver/wallet", "/driver/profile", "/driver/reports"],
)
def test_driver_pages_are_driver_only(path):
    for role in ("shipper", "carrier", "admin"):
        user = make_user(role)
        assert (
            client_for(user).get(path, follow_redirects=False).status_code == 403
        ), (path, role)
    assert client_for().get(path, follow_redirects=False).status_code == 303


# --------------------------------------------------------------------------- #
# Trips
# --------------------------------------------------------------------------- #


def test_trips_page_lists_only_own_trips_with_counts():
    driver, cargo, booking = _driver_with_cargo(title="بار خودم")
    other_cargo = make_cargo(title="بار دیگری")
    make_booking(make_user("driver"), other_cargo, status="confirmed")
    completed_cargo = make_cargo(title="بار تحویل‌شده")
    make_booking(driver, completed_cargo, status="completed")

    body = client_for(driver).get("/driver/trips").text
    assert "data-driver-trips" in body
    assert booking.id in _row_ids(body, "trip-card")
    assert cargo.title in body
    assert other_cargo.title not in body

    assert _number(body, 'data-trips-count="active"') == 1
    assert _number(body, 'data-trips-count="completed"') == 1

    completed = client_for(driver).get(
        "/driver/trips", params={"tab": "completed"}
    ).text
    assert completed_cargo.title in completed
    assert cargo.title not in completed


def test_trips_empty_state():
    body = client_for(make_user("driver")).get("/driver/trips").text
    assert 'data-trips-empty="1"' in body
    assert 'href="/cargos"' in body


def test_trips_pagination():
    driver = make_user("driver")
    for index in range(3):
        make_booking(driver, make_cargo(title=f"بار {index}"), status="confirmed")

    first = client_for(driver).get(
        "/driver/trips", params={"page_size": 2, "page": 1}
    ).text
    assert len(_row_ids(first, "trip-card")) == 2
    assert "صفحهٔ ۱" in first

    second = client_for(driver).get(
        "/driver/trips", params={"page_size": 2, "page": 2}
    ).text
    assert len(_row_ids(second, "trip-card")) == 1


def test_complete_trip_credits_wallet_and_writes_ledger():
    driver, cargo, booking = _driver_with_cargo(price=2_400_000.0)

    response = client_for(driver).post(
        f"/driver/trips/{booking.id}/complete", follow_redirects=False
    )
    assert response.status_code == 303
    assert "ok=trip_completed" in response.headers["location"]

    db = SessionLocal()
    try:
        assert db.get(Booking, booking.id).status == "completed"
        balance = int(db.get(User, driver.id).wallet_balance)
        entry = (
            db.query(WalletTransaction)
            .filter(WalletTransaction.booking_id == booking.id)
            .one()
        )
        assert entry.tx_type == "credit"
        assert int(entry.amount) == 2_400_000
        assert entry.status == "completed"
        assert entry.reference.startswith("TRP-")
        logs = db.query(SystemLog).filter(SystemLog.action == "booking.completed").all()
    finally:
        db.close()
    assert balance >= 2_400_000
    assert any(log.entity_id == booking.id for log in logs)

    flash = client_for(driver).get("/driver/trips?ok=trip_completed").text
    assert "سفر تکمیل شد" in flash


def test_complete_trip_twice_is_409():
    driver, _, booking = _driver_with_cargo()
    client_for(driver).post(f"/driver/trips/{booking.id}/complete", follow_redirects=False)
    second = client_for(driver).post(
        f"/driver/trips/{booking.id}/complete", follow_redirects=False
    )
    assert second.status_code == 409


def test_cannot_complete_another_drivers_trip():
    _, _, booking = _driver_with_cargo()
    intruder = make_user("driver")
    response = client_for(intruder).post(
        f"/driver/trips/{booking.id}/complete", follow_redirects=False
    )
    assert response.status_code in (403, 404)
    missing = client_for(intruder).post(
        "/driver/trips/999999/complete", follow_redirects=False
    )
    assert missing.status_code == 404


# --------------------------------------------------------------------------- #
# Wallet
# --------------------------------------------------------------------------- #


def _set_balance(user: User, amount: int) -> None:
    db = SessionLocal()
    try:
        db.get(User, user.id).wallet_balance = amount
        db.commit()
    finally:
        db.close()


def test_wallet_page_shows_balance_summary_and_ledger():
    driver = make_user("driver")
    _set_balance(driver, 1_500_000)
    make_wallet_transaction(driver, tx_type="credit", amount=2_000_000)
    entry = make_wallet_transaction(
        driver, tx_type="withdraw", amount=500_000, status="completed"
    )

    body = client_for(driver).get("/driver/wallet").text
    assert "data-driver-wallet" in body
    assert _number(body, "data-wallet-balance") == 1_500_000
    assert _number(body, 'data-wallet-summary="earned"') >= 2_000_000
    assert _number(body, 'data-wallet-summary="withdrawn"') >= 500_000
    assert entry.id in _row_ids(body, "wallet-row")


def test_wallet_empty_state():
    body = client_for(make_user("driver")).get("/driver/wallet").text
    assert 'data-wallet-empty="1"' in body
    assert "هنوز تراکنشی برای این حساب ثبت نشده است." in body


def test_withdraw_deducts_balance_and_creates_pending_entry():
    driver = make_user("driver")
    _set_balance(driver, 800_000)

    response = client_for(driver).post(
        "/driver/wallet/withdraw",
        data={"amount": "300000", "destination": "IR" + "1" * 24},
        follow_redirects=False,
    )
    assert response.status_code == 303

    db = SessionLocal()
    try:
        assert int(db.get(User, driver.id).wallet_balance) == 500_000
        entry = (
            db.query(WalletTransaction)
            .filter(WalletTransaction.user_id == driver.id)
            .one()
        )
        assert entry.tx_type == "withdraw"
        assert int(entry.amount) == 300_000
        assert entry.status == "pending"
        assert entry.reference.startswith("WD-")
    finally:
        db.close()


def test_withdraw_with_16_digit_card_is_accepted():
    driver = make_user("driver")
    _set_balance(driver, 500_000)
    response = client_for(driver).post(
        "/driver/wallet/withdraw",
        data={"amount": "150000", "destination": "6037991234567890"},
        follow_redirects=False,
    )
    assert response.status_code == 303


@pytest.mark.parametrize(
    "payload",
    [
        {"amount": "50000", "destination": "IR" + "1" * 24},
        {"amount": "900000", "destination": "IR" + "1" * 24},
        {"amount": "150000", "destination": "IR123"},
        {"amount": "abc", "destination": "IR" + "1" * 24},
        {"amount": "150000", "destination": "6037"},
    ],
)
def test_withdraw_rejects_invalid_input(payload):
    driver = make_user("driver")
    _set_balance(driver, 700_000)

    response = client_for(driver).post(
        "/driver/wallet/withdraw", data=payload, follow_redirects=False
    )
    assert response.status_code == 422

    db = SessionLocal()
    try:
        assert int(db.get(User, driver.id).wallet_balance) == 700_000
        assert (
            db.query(WalletTransaction)
            .filter(WalletTransaction.user_id == driver.id)
            .count()
            == 0
        )
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Profile
# --------------------------------------------------------------------------- #


def test_profile_page_shows_current_values():
    driver = make_user(
        "driver",
        name="رانندهٔ نمونه",
        national_id=new_national_id(),
        license_number=new_license_number(),
        plate_number=new_plate_number(),
        truck_type="truck",
    )
    body = client_for(driver).get("/driver/profile").text
    assert "data-driver-profile" in body
    assert "رانندهٔ نمونه" in body
    assert driver.national_id in body
    assert "data-profile-nid" in body


def test_profile_update_saves_user_and_profile_row():
    driver = make_user("driver", truck_type="truck")
    new_license = new_license_number()
    new_plate = new_plate_number()

    response = client_for(driver).post(
        "/driver/profile",
        data={
            "full_name": "نام تازه",
            "truck_type": "trailer",
            "plate_number": new_plate,
            "license_number": new_license,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303

    db = SessionLocal()
    try:
        user = db.get(User, driver.id)
        profile = db.get(DriverProfile, driver.id)
        assert user.name == "نام تازه"
        assert user.truck_type == "trailer"
        assert user.plate_number == new_plate
        assert user.license_number == new_license
        assert profile is not None
        assert profile.plate_number == new_plate
        assert profile.license_number == new_license
    finally:
        db.close()


def test_profile_validation_and_duplicate_license():
    first = make_user("driver", license_number=new_license_number())
    second = make_user("driver", license_number=new_license_number())

    duplicate = client_for(second).post(
        "/driver/profile",
        data={
            "full_name": "نام دوم",
            "truck_type": "truck",
            "plate_number": new_plate_number(),
            "license_number": first.license_number,
        },
        follow_redirects=False,
    )
    assert duplicate.status_code == 409

    bad_truck = client_for(second).post(
        "/driver/profile",
        data={
            "full_name": "نام دوم",
            "truck_type": "spaceship",
            "plate_number": new_plate_number(),
            "license_number": new_license_number(),
        },
        follow_redirects=False,
    )
    assert bad_truck.status_code == 422

    short_name = client_for(second).post(
        "/driver/profile",
        data={
            "full_name": "ن",
            "truck_type": "truck",
            "plate_number": new_plate_number(),
            "license_number": new_license_number(),
        },
        follow_redirects=False,
    )
    assert short_name.status_code == 422


# --------------------------------------------------------------------------- #
# Reports
# --------------------------------------------------------------------------- #


def test_reports_page_totals_months_and_routes():
    driver = make_user("driver")
    cargo = make_cargo(
        title="بار گزارش",
        origin="تهران",
        destination="شیراز",
        price=3_000_000.0,
        weight_kg=5_000.0,
        status="booked",
    )
    make_booking(driver, cargo, status="completed")

    body = client_for(driver).get("/driver/reports").text
    assert "data-driver-reports" in body
    assert _number(body, 'data-report-total="revenue"') >= 3_000_000
    assert _number(body, 'data-report-total="trips"') >= 1
    assert _number(body, 'data-report-total="tonnage"') >= 5_000
    assert body.count("data-report-month=") == 6
    assert "تهران ← شیراز" in body


def test_reports_empty_state():
    body = client_for(make_user("driver")).get("/driver/reports").text
    assert 'data-report-empty="1"' in body


# --------------------------------------------------------------------------- #
# Navigation
# --------------------------------------------------------------------------- #


def test_driver_navigation_links_are_real():
    driver = make_user("driver")
    body = client_for(driver).get("/dashboard").text

    assert 'href="/driver/trips"' in body
    assert 'href="/driver/wallet"' in body
    assert 'data-future-route="/driver/trips"' not in body
    assert 'data-future-route="/driver/wallet"' not in body

    for key, href in (("trips", "/driver/trips"), ("reports", "/driver/reports")):
        block = re.search(rf'<a[^>]*data-nav="{key}".*?</a>', body, re.DOTALL).group(0)
        assert f'href="{href}"' in block, key
        assert "data-future-route" not in block, key

    settings = re.search(r'<a[^>]*data-nav="settings".*?</a>', body, re.DOTALL).group(0)
    assert 'data-future-route="/driver/settings"' in settings
