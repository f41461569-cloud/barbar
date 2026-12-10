"""Admin driver management (SPEC A.4; PLAN phase 3).

Written before the implementation (TDD).
"""

from __future__ import annotations

import re

from app.database import SessionLocal
from app.models import Booking, DriverDocument, User
from tests.support import (
    client_for,
    make_booking,
    make_cargo,
    make_document,
    make_user,
    make_verified_driver,
    new_license_number,
    new_plate_number,
)

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def _block(body: str, selector: str) -> str:
    match = re.search(
        rf"<(\w+)[^>]*{re.escape(selector)}[^>]*>.*?</\1>", body, re.DOTALL
    )
    assert match is not None, f"no element for {selector}"
    return match.group(0)


def _stat(body: str, key: str) -> int:
    match = re.search(rf'data-driver-stat="{key}"[^>]*>\s*([^<]*?)\s*<', body)
    assert match is not None, key
    return int(match.group(1).translate(PERSIAN_DIGITS))


def _row_ids(body: str) -> list[int]:
    return [int(value) for value in re.findall(r'data-driver-row="(\d+)"', body)]


def _db_counts() -> dict[str, int]:
    db = SessionLocal()
    try:
        return {
            "total": db.query(User).filter(User.role == "DRIVER").count(),
            "pending": db.query(DriverDocument)
            .filter(DriverDocument.status == "pending")
            .count(),
            "rejected": db.query(DriverDocument)
            .filter(DriverDocument.status == "rejected")
            .count(),
            "completed": db.query(Booking)
            .filter(Booking.status == "completed")
            .count(),
        }
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Page and guard
# --------------------------------------------------------------------------- #


def test_drivers_page_renders_real_data():
    admin = make_user("admin")
    response = client_for(admin).get("/admin/drivers")
    assert response.status_code == 200
    body = response.text

    assert "data-admin-drivers" in body
    assert "مدیریت رانندگان" in body
    assert "data-sidebar" in body

    counts = _db_counts()
    assert _stat(body, "total") == counts["total"]
    assert _stat(body, "pending_documents") == counts["pending"]
    assert _stat(body, "rejected_documents") == counts["rejected"]
    assert _stat(body, "completed_trips") == counts["completed"]


def test_drivers_page_requires_driver_manage_permission():
    shipper = make_user("shipper")
    assert (
        client_for(shipper).get("/admin/drivers", follow_redirects=False).status_code
        == 403
    )

    anonymous = client_for().get("/admin/drivers", follow_redirects=False)
    assert anonymous.status_code == 303
    assert anonymous.headers["location"] == "/auth/login"


def test_sidebar_drivers_link_is_real():
    body = client_for(make_user("admin")).get("/dashboard").text
    item = re.search(r'<a[^>]*data-nav-key="drivers".*?</a>', body, re.DOTALL).group(0)
    assert 'href="/admin/drivers"' in item
    assert "data-future-route" not in item


# --------------------------------------------------------------------------- #
# Search and filters
# --------------------------------------------------------------------------- #


def test_search_matches_name_plate_and_license():
    admin = make_user("admin")
    name = "رانندهٔ جستجو یکتا"
    plate = new_plate_number()
    license_number = new_license_number()
    make_user("driver", name=name)
    make_user("driver", plate_number=plate)
    make_user("driver", license_number=license_number)

    client = client_for(admin)
    for query, expected in ((name, name), (plate, plate), (license_number, license_number)):
        body = client.get("/admin/drivers", params={"q": query}).text
        assert expected in body, query
        assert 'data-drivers-empty="1"' not in body


def test_search_without_match_shows_empty_state():
    body = client_for(make_user("admin")).get(
        "/admin/drivers", params={"q": "راننده‌ای-با-این-نام-نیست"}
    ).text

    assert 'data-drivers-empty="1"' in body
    assert "راننده‌ای مطابق با جست‌وجو یافت نشد." in body
    assert _row_ids(body) == []


def test_truck_type_filter():
    admin = make_user("admin")
    tanker = make_user("driver", truck_type="tanker", name="تانکر یکتا")
    pickup = make_user("driver", truck_type="pickup", name="وانت یکتا")

    body = client_for(admin).get(
        "/admin/drivers", params={"truck_type": "tanker", "q": "یکتا"}
    ).text
    assert tanker.id in _row_ids(body)
    assert pickup.id not in _row_ids(body)


def test_verification_filter():
    admin = make_user("admin")
    verified = make_verified_driver()
    pending = make_user("driver")
    make_document(pending, "license", "pending")
    rejected = make_user("driver")
    make_document(rejected, "national_id", "rejected")

    client = client_for(admin)
    body = client.get("/admin/drivers", params={"verification": "verified"}).text
    assert verified.id in _row_ids(body)
    assert pending.id not in _row_ids(body)

    body = client.get("/admin/drivers", params={"verification": "pending"}).text
    assert pending.id in _row_ids(body)
    assert verified.id not in _row_ids(body)

    body = client.get("/admin/drivers", params={"verification": "rejected"}).text
    assert rejected.id in _row_ids(body)


def test_row_shows_vehicle_verification_and_trip_counts():
    admin = make_user("admin")
    plate = new_plate_number()
    license_number = new_license_number()
    driver = make_user(
        "driver", plate_number=plate, license_number=license_number, truck_type="truck"
    )
    for doc_type in ("license", "national_id"):
        make_document(driver, doc_type, "approved")
    make_booking(driver, make_cargo(), status="confirmed")

    body = client_for(admin).get(
        "/admin/drivers", params={"q": driver.name}
    ).text
    row = _block(body, f'data-driver-row="{driver.id}"')

    assert 'data-verification="verified"' in row
    assert "تأییدشده" in row
    assert plate in row
    assert license_number in row
    assert "سفر فعال" in body


def test_pagination_and_page_size_cap():
    client = client_for(make_user("admin"))
    first = client.get("/admin/drivers", params={"page": 1, "page_size": 5}).text
    second = client.get("/admin/drivers", params={"page": 2, "page_size": 5}).text

    assert len(_row_ids(first)) == 5
    assert set(_row_ids(first)).isdisjoint(_row_ids(second))
    assert len(_row_ids(client.get("/admin/drivers", params={"page_size": 5000}).text)) <= 100


def test_driver_phone_is_not_leaked_in_the_queue_but_shown_here():
    """SPEC A.4: the document queue hides the phone; the driver list may show it."""

    admin = make_user("admin")
    driver = make_user("driver", name="رانندهٔ نمایش تلفن")
    body = client_for(admin).get("/admin/drivers", params={"q": driver.name}).text
    assert driver.phone in body
    assert driver.password_hash not in body
