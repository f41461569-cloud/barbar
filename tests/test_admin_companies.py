"""Admin company management and fleet CRUD (SPEC A.5; PLAN phase 3).

Written before the implementation (TDD).
"""

from __future__ import annotations

import re
import uuid

import pytest

from app.database import SessionLocal
from app.models import CarrierProfile, FleetVehicle, SystemLog, User
from app.services.errors import DomainError
from app.services.fleet_service import (
    create_vehicle,
    delete_vehicle,
    list_vehicles,
    update_vehicle,
)
from tests.support import client_for, make_user, new_plate_number

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")

_OPEN_SESSIONS: list = []


@pytest.fixture(autouse=True)
def _close_open_sessions():
    """Service calls take a session; close every one so the pool never runs dry."""

    yield
    for session in _OPEN_SESSIONS:
        session.close()
    _OPEN_SESSIONS.clear()


def _unique(prefix: str) -> str:
    """The SQLite dev database keeps rows between runs: every label must be unique."""

    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _session():
    session = SessionLocal()
    _OPEN_SESSIONS.append(session)
    return session


def _block(body: str, selector: str) -> str:
    match = re.search(
        rf"<(\w+)[^>]*{re.escape(selector)}[^>]*>.*?</\1>", body, re.DOTALL
    )
    assert match is not None, f"no element for {selector}"
    return match.group(0)


def _stat(body: str, key: str) -> int:
    match = re.search(rf'data-company-stat="{key}"[^>]*>\s*([^<]*?)\s*<', body)
    assert match is not None, key
    return int(match.group(1).translate(PERSIAN_DIGITS))


def _row_ids(body: str) -> list[int]:
    return [int(value) for value in re.findall(r'data-company-row="(\d+)"', body)]


def _make_carrier(name: str = "شرکت آزمایشی", **overrides) -> User:
    carrier = make_user("carrier", name=name)
    db = SessionLocal()
    try:
        db.add(
            CarrierProfile(
                user_id=carrier.id,
                company_name=overrides.get("company_name", name),
                national_id=overrides.get("national_id"),
                company_reg_number=overrides.get("company_reg_number"),
                declared_fleet_size=overrides.get("declared_fleet_size", 1),
            )
        )
        db.commit()
    finally:
        db.close()
    return carrier


def _vehicle_payload(**overrides) -> dict:
    data = {
        "driver_name": "رانندهٔ ناوگان",
        "driver_phone": "+989120000000",
        "plate_number": new_plate_number(),
        "truck_type": "truck",
        "capacity_kg": 12000,
        "status": "available",
        "current_location": "تهران",
    }
    data.update(overrides)
    return data


# --------------------------------------------------------------------------- #
# Companies page
# --------------------------------------------------------------------------- #


def test_companies_page_renders_real_data():
    admin = make_user("admin")
    carrier = _make_carrier("شرکت باربری نمونه")
    create_vehicle(_session(), carrier_id=carrier.id, data=_vehicle_payload())

    response = client_for(admin).get("/admin/companies")
    assert response.status_code == 200
    body = response.text

    assert "data-admin-companies" in body
    assert "مدیریت شرکت‌های باربری" in body

    db = SessionLocal()
    try:
        total = db.query(User).filter(User.role == "CARRIER").count()
        vehicles = db.query(FleetVehicle).count()
        on_trip = db.query(FleetVehicle).filter(FleetVehicle.status == "on_trip").count()
    finally:
        db.close()

    assert _stat(body, "total") == total
    assert _stat(body, "vehicles") == vehicles
    assert _stat(body, "on_trip") == on_trip
    assert carrier.id in _row_ids(body) or len(_row_ids(body)) == 20


def test_companies_page_requires_permission():
    driver = make_user("driver")
    assert (
        client_for(driver).get("/admin/companies", follow_redirects=False).status_code
        == 403
    )
    assert client_for().get("/admin/companies", follow_redirects=False).status_code == 303


def test_sidebar_companies_link_is_real():
    body = client_for(make_user("admin")).get("/dashboard").text
    item = re.search(r'<a[^>]*data-nav-key="companies".*?</a>', body, re.DOTALL).group(0)
    assert 'href="/admin/companies"' in item
    assert "data-future-route" not in item


def test_company_search_and_status_filter():
    admin = make_user("admin")
    active_name = _unique("شرکت فعال")
    blocked_name = _unique("شرکت مسدود")
    blocked_reg = _unique("REG-BLOCKED")
    active = _make_carrier(active_name, company_reg_number=_unique("REG-ACTIVE"))
    blocked = _make_carrier(blocked_name, company_reg_number=blocked_reg)
    db = SessionLocal()
    try:
        db.get(User, blocked.id).is_active = False
        db.commit()
    finally:
        db.close()

    client = client_for(admin)
    body = client.get("/admin/companies", params={"q": active_name}).text
    assert active.id in _row_ids(body)
    assert blocked.id not in _row_ids(body)

    body = client.get("/admin/companies", params={"q": blocked_reg}).text
    assert blocked.id in _row_ids(body)

    body = client.get("/admin/companies", params={"status": "inactive"}).text
    assert blocked.id in _row_ids(body)
    assert active.id not in _row_ids(body)


def test_companies_empty_state():
    body = client_for(make_user("admin")).get(
        "/admin/companies", params={"q": "شرکتی-با-این-نام-نیست"}
    ).text
    assert 'data-companies-empty="1"' in body
    assert "شرکت باربری ثبت‌شده‌ای یافت نشد." in body


# --------------------------------------------------------------------------- #
# Company status and registration number
# --------------------------------------------------------------------------- #


def test_company_status_toggle_writes_audit():
    admin = make_user("admin")
    carrier = _make_carrier("شرکت تعلیق یکتا")

    response = client_for(admin).post(
        f"/admin/companies/{carrier.id}/status",
        data={"is_active": "0", "reason": "پروانهٔ منقضی"},
        follow_redirects=False,
    )
    assert response.status_code == 303

    db = SessionLocal()
    try:
        assert db.get(User, carrier.id).is_active is False
        logs = (
            db.query(SystemLog)
            .filter(SystemLog.action == "company.status_changed")
            .all()
        )
    finally:
        db.close()
    assert any(log.entity_id == carrier.id for log in logs)


def test_company_status_needs_reason_and_valid_target():
    admin = make_user("admin")
    carrier = _make_carrier("شرکت دلیل یکتا")

    short = client_for(admin).post(
        f"/admin/companies/{carrier.id}/status",
        data={"is_active": "0", "reason": "کم"},
        follow_redirects=False,
    )
    assert short.status_code == 422

    missing = client_for(admin).post(
        "/admin/companies/999999/status",
        data={"is_active": "0", "reason": "ناموجود"},
        follow_redirects=False,
    )
    assert missing.status_code == 404


def test_registration_number_update_and_duplicate():
    admin = make_user("admin")
    second_reg = _unique("REG-SECOND")
    new_reg = _unique("REG-NEW")
    first = _make_carrier(_unique("شرکت اول"), company_reg_number=_unique("REG-FIRST"))
    second = _make_carrier(_unique("شرکت دوم"), company_reg_number=second_reg)

    ok = client_for(admin).post(
        f"/admin/companies/{first.id}/reg-number",
        data={"company_reg_number": new_reg},
        follow_redirects=False,
    )
    assert ok.status_code == 303

    db = SessionLocal()
    try:
        assert db.get(CarrierProfile, first.id).company_reg_number == new_reg
    finally:
        db.close()

    duplicate = client_for(admin).post(
        f"/admin/companies/{first.id}/reg-number",
        data={"company_reg_number": second_reg},
        follow_redirects=False,
    )
    assert duplicate.status_code == 409

    empty = client_for(admin).post(
        f"/admin/companies/{first.id}/reg-number",
        data={"company_reg_number": "  "},
        follow_redirects=False,
    )
    assert empty.status_code == 422


# --------------------------------------------------------------------------- #
# Fleet CRUD (service level, reused by the carrier panel in phase 6)
# --------------------------------------------------------------------------- #


def test_create_vehicle_writes_row_and_audit():
    carrier = _make_carrier("شرکت ناوگان یکتا")
    payload = _vehicle_payload()

    vehicle = create_vehicle(_session(), carrier_id=carrier.id, data=payload)
    assert vehicle.id
    assert vehicle.plate_number == payload["plate_number"]

    db = SessionLocal()
    try:
        assert db.get(FleetVehicle, vehicle.id) is not None
        logs = db.query(SystemLog).filter(SystemLog.action == "fleet.vehicle_created").all()
    finally:
        db.close()
    assert any(log.entity_id == vehicle.id for log in logs)


def test_duplicate_plate_in_same_carrier_is_rejected():
    carrier = _make_carrier("شرکت پلاک تکراری")
    payload = _vehicle_payload()
    create_vehicle(_session(), carrier_id=carrier.id, data=payload)

    try:
        create_vehicle(_session(), carrier_id=carrier.id, data=payload)
    except DomainError as exc:
        assert exc.status_code == 409
    else:  # pragma: no cover
        raise AssertionError("duplicate plate was accepted")


def test_same_plate_in_another_carrier_is_allowed():
    first = _make_carrier("شرکت الف پلاک")
    second = _make_carrier("شرکت ب پلاک")
    payload = _vehicle_payload()

    create_vehicle(_session(), carrier_id=first.id, data=payload)
    vehicle = create_vehicle(_session(), carrier_id=second.id, data=payload)
    assert vehicle.carrier_id == second.id


def test_vehicle_validation():
    carrier = _make_carrier("شرکت اعتبارسنجی")

    for bad in (
        {"capacity_kg": 0},
        {"capacity_kg": 60001},
        {"truck_type": "spaceship"},
        {"status": "flying"},
        {"plate_number": ""},
        {"driver_name": ""},
    ):
        try:
            create_vehicle(
                _session(), carrier_id=carrier.id, data=_vehicle_payload(**bad)
            )
        except DomainError as exc:
            assert exc.status_code == 422, bad
        else:  # pragma: no cover
            raise AssertionError(f"invalid payload accepted: {bad}")


def test_update_and_delete_vehicle():
    carrier = _make_carrier("شرکت ویرایش ناوگان")
    vehicle = create_vehicle(_session(), carrier_id=carrier.id, data=_vehicle_payload())

    updated = update_vehicle(
        _session(),
        carrier_id=carrier.id,
        vehicle_id=vehicle.id,
        data={"status": "maintenance", "current_location": "کرج"},
    )
    assert updated.status == "maintenance"
    assert updated.current_location == "کرج"

    delete_vehicle(_session(), carrier_id=carrier.id, vehicle_id=vehicle.id)
    db = SessionLocal()
    try:
        assert db.get(FleetVehicle, vehicle.id) is None
    finally:
        db.close()


def test_carrier_cannot_touch_another_carriers_vehicle():
    owner = _make_carrier("شرکت مالک")
    other = _make_carrier("شرکت غریبه")
    vehicle = create_vehicle(_session(), carrier_id=owner.id, data=_vehicle_payload())

    try:
        update_vehicle(
            _session(),
            carrier_id=other.id,
            vehicle_id=vehicle.id,
            data={"status": "on_trip"},
        )
    except DomainError as exc:
        assert exc.status_code == 403
    else:  # pragma: no cover
        raise AssertionError("cross-carrier update was allowed")


def test_list_vehicles_filters_by_status():
    carrier = _make_carrier("شرکت فهرست ناوگان")
    create_vehicle(_session(), carrier_id=carrier.id, data=_vehicle_payload())
    on_trip = create_vehicle(
        _session(), carrier_id=carrier.id, data=_vehicle_payload(status="on_trip")
    )

    rows = list_vehicles(_session(), carrier_id=carrier.id, status="on_trip")
    assert [row.id for row in rows] == [on_trip.id]


# --------------------------------------------------------------------------- #
# Company detail page with fleet CRUD forms
# --------------------------------------------------------------------------- #


def test_company_detail_lists_fleet_and_creates_vehicle():
    admin = make_user("admin")
    carrier = _make_carrier("شرکت جزئیات ناوگان")
    vehicle = create_vehicle(_session(), carrier_id=carrier.id, data=_vehicle_payload())

    body = client_for(admin).get(f"/admin/companies/{carrier.id}").text
    assert "data-company-detail" in body
    assert f'data-vehicle-row="{vehicle.id}"' in body
    assert vehicle.plate_number in body

    created = client_for(admin).post(
        f"/admin/companies/{carrier.id}/fleet",
        data=_vehicle_payload(),
        follow_redirects=False,
    )
    assert created.status_code == 303

    db = SessionLocal()
    try:
        assert (
            db.query(FleetVehicle).filter(FleetVehicle.carrier_id == carrier.id).count()
            == 2
        )
    finally:
        db.close()


def test_company_detail_edits_and_deletes_vehicle():
    admin = make_user("admin")
    carrier = _make_carrier("شرکت ویرایش صفحه")
    vehicle = create_vehicle(_session(), carrier_id=carrier.id, data=_vehicle_payload())

    edited = client_for(admin).post(
        f"/admin/companies/{carrier.id}/fleet/{vehicle.id}/edit",
        data={"status": "maintenance", "current_location": "شیراز"},
        follow_redirects=False,
    )
    assert edited.status_code == 303

    db = SessionLocal()
    try:
        assert db.get(FleetVehicle, vehicle.id).status == "maintenance"
    finally:
        db.close()

    deleted = client_for(admin).post(
        f"/admin/companies/{carrier.id}/fleet/{vehicle.id}/delete",
        follow_redirects=False,
    )
    assert deleted.status_code == 303

    db = SessionLocal()
    try:
        assert db.get(FleetVehicle, vehicle.id) is None
    finally:
        db.close()


def test_company_detail_unknown_company_is_404():
    admin = make_user("admin")
    assert client_for(admin).get("/admin/companies/999999").status_code == 404
