"""Role dashboard paths, redirects and the missing registration pieces.

Written before the implementation (TDD). See docs/SPEC-auth-role-dashboards.md.
"""

from __future__ import annotations

import re
import uuid

import pytest

from app.database import SessionLocal
from app.models import CarrierProfile, User
from tests.support import (
    client_for,
    make_user,
    new_license_number,
    new_national_id,
    new_phone,
    new_plate_number,
)


def _unique_phone() -> str:
    return new_phone()


def _password() -> str:
    return "secret123"


def _register_body(**overrides) -> dict:
    body = {
        "full_name": "کاربر آزمایشی",
        "phone": _unique_phone(),
        "password": _password(),
        "confirm_password": _password(),
    }
    body.update(overrides)
    return body


DASHBOARD_PATHS = {
    "driver": "/driver/dashboard",
    "shipper": "/cargo-owner/dashboard",
    "carrier": "/company/dashboard",
    "admin": "/admin/dashboard",
}

DASHBOARD_MARKERS = {
    "driver": "data-wallet-card",
    "shipper": "data-shipper-header",
    "carrier": "شرکت حمل و نقل",
    "admin": "data-admin-header",
}


# --------------------------------------------------------------------------- #
# Phase 1 — role paths and guards
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("role", list(DASHBOARD_PATHS))
def test_each_role_dashboard_path_renders_that_role(role):
    body = client_for(make_user(role)).get(DASHBOARD_PATHS[role]).text
    assert DASHBOARD_MARKERS[role] in body


@pytest.mark.parametrize("role", list(DASHBOARD_PATHS))
def test_other_roles_are_rejected(role):
    for other in DASHBOARD_PATHS:
        if other == role:
            continue
        response = client_for(make_user(other)).get(
            DASHBOARD_PATHS[role], follow_redirects=False
        )
        assert response.status_code == 403, (other, role)


@pytest.mark.parametrize("role", list(DASHBOARD_PATHS))
def test_anonymous_is_redirected_to_login(role):
    response = client_for(None).get(DASHBOARD_PATHS[role], follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/auth/login"


def test_legacy_dashboard_path_still_works():
    assert "data-shipper-header" in client_for(make_user("shipper")).get("/dashboard").text


# --------------------------------------------------------------------------- #
# Phase 2 — redirects
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("role", ["driver", "shipper", "carrier"])
def test_login_redirects_to_the_role_dashboard(role):
    user = make_user(role)
    response = client_for(None).post(
        "/auth/login",
        data={"phone": user.phone, "password": _password()},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == DASHBOARD_PATHS[role]


def test_admin_login_redirects_to_the_admin_dashboard():
    from app.config import settings

    user = make_user("admin")
    response = client_for(None).post(
        "/auth/admin/login",
        data={
            "username": user.username,
            "password": _password(),
            "admin_code": settings.ADMIN_CODE,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/admin/dashboard"


def test_driver_registration_logs_in_and_lands_on_the_dashboard():
    body = _register_body(
        national_id=new_national_id(),
        license_number=new_license_number(),
        truck_type="truck",
        plate_number=new_plate_number(),
    )
    response = client_for(None).post(
        "/auth/register/driver", data=body, follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/driver/dashboard"
    assert "access_token" in response.cookies


# --------------------------------------------------------------------------- #
# Phase 3 — confirm password
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "path",
    ["/auth/register/driver", "/auth/register/shipper", "/auth/register/admin", "/auth/register/carrier"],
)
def test_every_registration_form_has_confirm_password(path):
    body = client_for(None).get(path).text
    assert 'name="confirm_password"' in body, path
    assert "data-password-toggle" in body, path


def test_confirm_password_mismatch_is_rejected():
    response = client_for(None).post(
        "/auth/register/driver",
        data=_register_body(
            confirm_password="different1",
            national_id=new_national_id(),
            license_number=new_license_number(),
            truck_type="truck",
            plate_number=new_plate_number(),
        ),
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert "تکرار رمز عبور" in response.text


def test_shipper_registration_requires_matching_confirm():
    response = client_for(None).post(
        "/auth/register/shipper",
        data=_register_body(
            confirm_password="different1",
            national_id=new_national_id(),
            cargo_type_preference="general",
        ),
        follow_redirects=False,
    )
    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# Phase 4 — carrier registration
# --------------------------------------------------------------------------- #


def test_carrier_registration_creates_user_and_profile():
    phone = _unique_phone()
    reg_number = f"REG-{uuid.uuid4().hex[:8]}"
    response = client_for(None).post(
        "/auth/register/carrier",
        data=_register_body(
            phone=phone,
            company_name="باربری آزمایشی",
            company_reg_number=reg_number,
        ),
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/company/dashboard"

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.phone == phone).one()
        assert user.role.name == "CARRIER"
        profile = db.query(CarrierProfile).filter(CarrierProfile.user_id == user.id).one()
        assert profile.company_name == "باربری آزمایشی"
        assert profile.company_reg_number == reg_number
    finally:
        db.close()


def test_duplicate_phone_is_rejected():
    user = make_user("driver")
    response = client_for(None).post(
        "/auth/register/carrier",
        data=_register_body(
            phone=user.phone,
            company_name="باربری تکراری",
        ),
        follow_redirects=False,
    )
    assert response.status_code == 409
    assert "قبلاً ثبت شده" in response.text


def test_landing_offers_the_carrier_role():
    body = client_for(None).get("/auth/register").text
    assert 'data-role-card="carrier"' in body
    assert 'href="/auth/register/carrier"' in body


def test_carrier_success_page_exists():
    body = client_for(None).get("/auth/register/success?role=carrier").text
    assert "حساب شرکت باربری ساخته شد" in body


# --------------------------------------------------------------------------- #
# Phase 5 — password toggle
# --------------------------------------------------------------------------- #


def test_login_has_password_toggle():
    body = client_for(None).get("/auth/login").text
    assert "data-password-toggle" in body
    assert 'aria-label="نمایش رمز عبور"' in body


def test_toggle_button_is_wired_in_the_base_layout():
    body = client_for(None).get("/auth/login").text
    assert "data-password-toggle" in body
    assert re.search(r"input\.type\s*=\s*", body) is not None
