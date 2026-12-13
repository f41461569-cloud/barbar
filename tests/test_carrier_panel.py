"""Carrier company panel (SPEC D; PLAN phase 6).

Written before the implementation (TDD). Selectors follow
``docs/SPEC-carrier-panel.md`` §3.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime

import pytest
from sqlalchemy import func, or_

from app.database import SessionLocal
from app.models import (
    Booking,
    Cargo,
    CarrierProfile,
    FleetVehicle,
    SystemLog,
    User,
    WalletTransaction,
)
from tests.support import (
    client_for,
    make_booking,
    make_cargo,
    make_invoice,  # noqa: F401 - keeps the shared helpers import shape stable
    make_user,
    make_wallet_transaction,
    new_phone,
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


def _block(body: str, selector: str) -> str:
    match = re.search(
        rf"<(\w+)[^>]*{re.escape(selector)}[^>]*>.*?</\1>", body, re.DOTALL
    )
    assert match is not None, f"no element for {selector}"
    return match.group(0)


def _number(body: str, selector: str) -> int:
    match = re.search(rf'{selector}[^>]*>\s*([^<]*?)\s*<', body)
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


def _carrier(
    name: str = "شرکت آزمایشی",
    *,
    company_name: str | None = None,
    reg_number: str | None = None,
    declared: int = 2,
) -> User:
    carrier = make_user("carrier", name=name)
    db = SessionLocal()
    try:
        db.add(
            CarrierProfile(
                user_id=carrier.id,
                company_name=company_name or name,
                company_reg_number=reg_number or _unique("REG"),
                declared_fleet_size=declared,
            )
        )
        db.commit()
    finally:
        db.close()
    return carrier


def _vehicle_payload(**overrides) -> dict:
    data = {
        "driver_name": "رانندهٔ ناوگان",
        "driver_phone": new_phone(),
        "plate_number": new_plate_number(),
        "truck_type": "truck",
        "capacity_kg": 12000,
        "status": "available",
        "current_location": "تهران",
    }
    data.update(overrides)
    return data


def _make_vehicle(carrier: User, **overrides) -> FleetVehicle:
    from app.services.fleet_service import create_vehicle

    return create_vehicle(
        _session(), carrier_id=carrier.id, data=_vehicle_payload(**overrides)
    )


def _row_ids(body: str, kind: str) -> list[int]:
    return [int(v) for v in re.findall(rf'data-{kind}-row="(\d+)"', body)]


# --------------------------------------------------------------------------- #
# Dashboard
# --------------------------------------------------------------------------- #


def test_dashboard_is_the_carrier_panel():
    carrier = _carrier("باربری نمونه", company_name="باربری نمونهٔ شمال")
    _make_vehicle(carrier, status="available")
    _make_vehicle(carrier, status="on_trip")
    _make_vehicle(carrier, status="maintenance")

    body = client_for(carrier).get("/dashboard").text
    assert "data-carrier-header" in body
    assert "باربری نمونهٔ شمال" in body
    assert "شرکت حمل و نقل" in body
    assert "data-sidebar" in body
    assert "data-carrier-kpi=" in body

    for key in ("wallet", "fleet_ready", "active_trips", "available_cargos"):
        assert f'data-carrier-kpi="{key}"' in body, key

    assert _number(body, 'data-fleet-segment="available"') == 1
    assert _number(body, 'data-fleet-segment="on_trip"') == 1
    assert _number(body, 'data-fleet-segment="maintenance"') == 1
    assert _number(body, 'data-fleet-segment="total"') == 3

    for path in ("/carrier/fleet", "/carrier/trips", "/carrier/wallet", "/carrier/reports", "/carrier/profile", "/cargos"):
        assert f'href="{path}"' in body, path


def test_dashboard_kpis_match_the_database():
    carrier = _carrier("باربری اعداد")
    _make_vehicle(carrier, status="available")
    other = _carrier("باربری دیگر")
    _make_vehicle(other, status="available")

    cargo = make_cargo(price=6_000_000.0, status="booked")
    make_booking(carrier, cargo, status="completed")
    active_cargo = make_cargo(price=3_000_000.0, status="booked")
    make_booking(carrier, active_cargo, status="confirmed")
    make_wallet_transaction(carrier, tx_type="credit", amount=4_000_000)

    body = client_for(carrier).get("/company/dashboard").text
    db = SessionLocal()
    try:
        fleet_ready = (
            db.query(func.count(FleetVehicle.id))
            .filter(FleetVehicle.carrier_id == carrier.id, FleetVehicle.status == "available")
            .scalar()
        )
        active = (
            db.query(func.count(Booking.id))
            .filter(Booking.driver_id == carrier.id, Booking.status == "confirmed")
            .scalar()
        )
        available_cargos = (
            db.query(func.count(Cargo.id))
            .filter(
                Cargo.status == "available",
                or_(Cargo.expires_at.is_(None), Cargo.expires_at > datetime.utcnow()),
            )
            .scalar()
        )
        wallet = db.get(User, carrier.id).wallet_balance
    finally:
        db.close()

    assert _number(body, 'data-carrier-kpi="fleet_ready"') == fleet_ready
    assert _number(body, 'data-carrier-kpi="active_trips"') == active
    assert _number(body, 'data-carrier-kpi="available_cargos"') == available_cargos
    assert _number(body, 'data-carrier-kpi="wallet"') == int(wallet)


def test_carrier_sidebar_links_are_real():
    carrier = _carrier("باربری منو")
    body = client_for(carrier).get("/dashboard").text
    sidebar = _block(body, "data-sidebar")
    assert sidebar.count("data-nav-key=") == 6
    assert 'href="#"' not in sidebar
    assert "data-future-route" not in sidebar
    assert 'action="/auth/logout"' in sidebar


def test_other_roles_cannot_open_carrier_pages():
    driver = make_user("driver")
    shipper = make_user("shipper")
    for path in (
        "/carrier/fleet",
        "/carrier/trips",
        "/carrier/wallet",
        "/carrier/reports",
        "/carrier/profile",
    ):
        assert client_for(driver).get(path, follow_redirects=False).status_code == 403, path
        assert client_for(shipper).get(path, follow_redirects=False).status_code == 403, path
        assert client_for().get(path, follow_redirects=False).status_code == 303, path


# --------------------------------------------------------------------------- #
# Fleet
# --------------------------------------------------------------------------- #


def test_fleet_page_lists_only_own_vehicles():
    carrier = _carrier("باربری ناوگان")
    mine = _make_vehicle(carrier)
    other = _make_vehicle(_carrier("باربری دیگر"))

    body = client_for(carrier).get("/carrier/fleet").text
    assert "data-carrier-fleet" in body
    assert mine.id in _row_ids(body, "vehicle")
    assert other.id not in _row_ids(body, "vehicle")
    assert mine.plate_number in body

    assert _number(body, 'data-fleet-stat="total"') == 1
    assert _number(body, 'data-fleet-stat="capacity"') == mine.capacity_kg


def test_fleet_empty_state():
    body = client_for(_carrier("باربری خالی")).get("/carrier/fleet").text
    assert 'data-fleet-empty="1"' in body
    assert "هنوز خودرویی در ناوگان شرکت ثبت نشده است." in body


def test_add_vehicle_from_the_panel():
    carrier = _carrier("باربری افزودن")
    payload = _vehicle_payload()

    response = client_for(carrier).post(
        "/carrier/fleet", data=payload, follow_redirects=False
    )
    assert response.status_code == 303

    db = SessionLocal()
    try:
        vehicle = (
            db.query(FleetVehicle)
            .filter(FleetVehicle.carrier_id == carrier.id)
            .one()
        )
        assert vehicle.plate_number == payload["plate_number"]
        logs = db.query(SystemLog).filter(SystemLog.action == "fleet.vehicle_created").all()
    finally:
        db.close()
    assert any(log.entity_id == vehicle.id for log in logs)

    flash = client_for(carrier).get("/carrier/fleet?ok=vehicle_added").text
    assert "خودرو به ناوگان اضافه شد" in flash


def test_add_vehicle_validation_and_duplicate_plate():
    carrier = _carrier("باربری خطا")
    payload = _vehicle_payload()
    client_for(carrier).post("/carrier/fleet", data=payload, follow_redirects=False)

    duplicate = client_for(carrier).post(
        "/carrier/fleet", data=payload, follow_redirects=False
    )
    assert duplicate.status_code == 409

    bad_capacity = client_for(carrier).post(
        "/carrier/fleet",
        data=_vehicle_payload(capacity_kg=0),
        follow_redirects=False,
    )
    assert bad_capacity.status_code == 422

    bad_phone = client_for(carrier).post(
        "/carrier/fleet",
        data=_vehicle_payload(driver_phone="123"),
        follow_redirects=False,
    )
    assert bad_phone.status_code == 422


def test_status_change_and_on_trip_rule():
    carrier = _carrier("باربری وضعیت")
    vehicle = _make_vehicle(carrier, status="available")

    ok = client_for(carrier).post(
        f"/carrier/fleet/{vehicle.id}/status",
        data={"status": "maintenance"},
        follow_redirects=False,
    )
    assert ok.status_code == 303

    db = SessionLocal()
    try:
        assert db.get(FleetVehicle, vehicle.id).status == "maintenance"
        db.get(FleetVehicle, vehicle.id).status = "on_trip"
        db.commit()
    finally:
        db.close()

    blocked = client_for(carrier).post(
        f"/carrier/fleet/{vehicle.id}/status",
        data={"status": "maintenance"},
        follow_redirects=False,
    )
    assert blocked.status_code == 409


def test_edit_and_delete_vehicle():
    carrier = _carrier("باربری ویرایش")
    vehicle = _make_vehicle(carrier)

    edited = client_for(carrier).post(
        f"/carrier/fleet/{vehicle.id}/edit",
        data={
            "driver_name": "رانندهٔ تازه",
            "driver_phone": new_phone(),
            "plate_number": vehicle.plate_number,
            "truck_type": "trailer",
            "capacity_kg": 20000,
            "current_location": "کرج",
        },
        follow_redirects=False,
    )
    assert edited.status_code == 303

    db = SessionLocal()
    try:
        row = db.get(FleetVehicle, vehicle.id)
        assert row.truck_type == "trailer"
        assert row.capacity_kg == 20000
    finally:
        db.close()

    deleted = client_for(carrier).post(
        f"/carrier/fleet/{vehicle.id}/delete", follow_redirects=False
    )
    assert deleted.status_code == 303

    db = SessionLocal()
    try:
        assert db.get(FleetVehicle, vehicle.id) is None
    finally:
        db.close()


def test_cannot_touch_another_carriers_vehicle():
    carrier = _carrier("باربری مالک")
    intruder = _carrier("باربری غریبه")
    vehicle = _make_vehicle(carrier)

    response = client_for(intruder).post(
        f"/carrier/fleet/{vehicle.id}/status",
        data={"status": "maintenance"},
        follow_redirects=False,
    )
    assert response.status_code == 403


def test_fleet_search_filters_rows():
    carrier = _carrier("باربری جست‌وجو")
    first = _make_vehicle(carrier, current_location="شیراز")
    second = _make_vehicle(carrier, current_location="تبریز")

    body = client_for(carrier).get("/carrier/fleet", params={"q": "شیراز"}).text
    assert first.id in _row_ids(body, "vehicle")
    assert second.id not in _row_ids(body, "vehicle")


# --------------------------------------------------------------------------- #
# Trips, wallet and reports
# --------------------------------------------------------------------------- #


def test_trips_page_shows_only_own_bookings():
    carrier = _carrier("باربری سفرها")
    cargo = make_cargo(price=7_000_000.0, status="booked")
    booking = make_booking(carrier, cargo, status="confirmed")
    other_cargo = make_cargo(price=1_000_000.0, status="booked")
    make_booking(make_user("driver"), other_cargo, status="confirmed")

    body = client_for(carrier).get("/carrier/trips").text
    assert "data-carrier-trips" in body
    assert booking.id in _row_ids(body, "trip")
    assert cargo.title in body
    assert other_cargo.title not in body

    body = client_for(carrier).get("/carrier/trips", params={"status": "completed"}).text
    assert booking.id not in _row_ids(body, "trip")


def test_trips_empty_state():
    body = client_for(_carrier("باربری بدون سفر")).get("/carrier/trips").text
    assert 'data-trips-empty="1"' in body


def test_wallet_page_shows_balance_and_ledger():
    carrier = _carrier("باربری کیف پول")
    db = SessionLocal()
    try:
        row = db.get(User, carrier.id)
        row.wallet_balance = 2_500_000
        db.commit()
    finally:
        db.close()
    entry = make_wallet_transaction(carrier, tx_type="credit", amount=2_500_000)

    body = client_for(carrier).get("/carrier/wallet").text
    assert "data-carrier-wallet" in body
    assert _number(body, "data-wallet-balance") == 2_500_000
    assert entry.id in _row_ids(body, "wallet")
    assert "واریز کرایه" in body


def test_wallet_empty_state():
    body = client_for(_carrier("باربری کیف خالی")).get("/carrier/wallet").text
    assert 'data-wallet-empty="1"' in body


def test_reports_page_revenue_and_months():
    carrier = _carrier("باربری گزارش")
    cargo = make_cargo(price=5_500_000.0, status="booked")
    make_booking(carrier, cargo, status="completed")
    other_cargo = make_cargo(price=9_000_000.0, status="booked")
    make_booking(_carrier("باربری دیگر گزارش"), other_cargo, status="completed")

    body = client_for(carrier).get("/carrier/reports").text
    assert "data-carrier-reports" in body
    assert _number(body, "data-revenue-total") == 5_500_000
    assert body.count("data-revenue-month=") == 6
    assert cargo.title in body
    assert other_cargo.title not in body


def test_reports_empty_state():
    body = client_for(_carrier("باربری گزارش خالی")).get("/carrier/reports").text
    assert 'data-revenue-empty="1"' in body
    assert "هنوز سفر تکمیل‌شده‌ای" in body


# --------------------------------------------------------------------------- #
# Company profile
# --------------------------------------------------------------------------- #


def test_profile_page_shows_company_data():
    reg = _unique("REG-PROFILE")
    carrier = _carrier(
        "نمایندهٔ شرکت", company_name="باربری پروفایل", reg_number=reg, declared=5
    )
    body = client_for(carrier).get("/carrier/profile").text
    assert "data-carrier-profile" in body
    assert "باربری پروفایل" in body
    assert reg in body
    assert "نمایندهٔ شرکت" in body


def test_profile_update_saves_and_writes_audit():
    carrier = _carrier("نانم قدیمی", company_name="نام قدیمی")
    response = client_for(carrier).post(
        "/carrier/profile",
        data={
            "company_name": "نام تازهٔ شرکت",
            "representative": "نمایندهٔ تازه",
            "declared_fleet_size": "7",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303

    db = SessionLocal()
    try:
        profile = db.get(CarrierProfile, carrier.id)
        assert profile.company_name == "نام تازهٔ شرکت"
        assert profile.declared_fleet_size == 7
        assert db.get(User, carrier.id).name == "نمایندهٔ تازه"
        logs = db.query(SystemLog).filter(SystemLog.action == "company.profile_updated").all()
    finally:
        db.close()
    assert any(log.entity_id == carrier.id for log in logs)

    flash = client_for(carrier).get("/carrier/profile?ok=profile_saved").text
    assert "اطلاعات شرکت به‌روزرسانی شد." in flash


def test_profile_validation():
    carrier = _carrier("شرکت اعتبارسنجی")
    for payload in (
        {"company_name": "", "representative": "نماینده", "declared_fleet_size": "3"},
        {"company_name": "شرکت", "representative": "", "declared_fleet_size": "3"},
        {"company_name": "شرکت", "representative": "نماینده", "declared_fleet_size": "0"},
        {"company_name": "شرکت", "representative": "نماینده", "declared_fleet_size": "abc"},
    ):
        response = client_for(carrier).post(
            "/carrier/profile", data=payload, follow_redirects=False
        )
        assert response.status_code == 422, payload
