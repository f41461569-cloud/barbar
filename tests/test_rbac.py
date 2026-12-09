"""RBAC core (SPEC-professor-checklist D1-D3, D9; PLAN phase 1).

Written before the implementation (TDD). The permission matrix itself is seeded by
the migration; these tests pin the seed, the backfill, the union rule and the
enforcement helpers.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from starlette.requests import Request

from app.auth.permissions import (
    PERMISSIONS,
    ROLE_PERMISSIONS,
    permissions_for,
    require_permission,
)
from app.database import SessionLocal
from app.models import (
    Permission,
    Role,
    RolePermission,
    User,
    UserRoleAssignment,
    UserSession,
)
from app.pages import templates
from app.services.errors import DomainError, Forbidden
from app.services.rbac_service import assign_role, revoke_role
from tests.support import PASSWORD, auth_headers, client_for, make_user, new_phone

ROLE_CODES = {"driver", "shipper", "carrier", "admin"}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _db():
    return SessionLocal()


def _request_for(user: User) -> Request:
    token = auth_headers(user)["Authorization"].split(" ", 1)[1]
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [(b"authorization", f"Bearer {token}".encode())],
        }
    )


def _role_permission_codes(db, role_code: str) -> set[str]:
    rows = (
        db.query(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .filter(Role.code == role_code)
        .all()
    )
    return {code for (code,) in rows}


def _login(client, phone: str):
    return client.post(
        "/auth/login",
        data={"phone": phone, "password": PASSWORD},
        follow_redirects=False,
    )


# --------------------------------------------------------------------------- #
# Seed and backfill
# --------------------------------------------------------------------------- #


def test_roles_are_seeded():
    db = _db()
    try:
        roles = {role.code: role for role in db.query(Role).all()}
    finally:
        db.close()

    assert set(roles) == ROLE_CODES
    for code, role in roles.items():
        assert role.title_fa.strip(), code
    admin = roles["admin"]
    assert admin.is_public_registrable is False


def test_permissions_are_seeded():
    db = _db()
    try:
        codes = {code for (code,) in db.query(Permission.code).all()}
        modules = {module for (module,) in db.query(Permission.module).all()}
    finally:
        db.close()

    assert codes == set(PERMISSIONS)
    assert all(permission["module"] for permission in PERMISSIONS.values())
    assert len(modules) >= 5


def test_permission_codes_follow_module_action_shape():
    for code in PERMISSIONS:
        module, _, action = code.partition(":")
        assert module and action, code
        assert code.count(":") == 1, code


def test_role_permission_matrix_matches_the_seed():
    db = _db()
    try:
        for role_code, expected in ROLE_PERMISSIONS.items():
            assert _role_permission_codes(db, role_code) == set(expected), role_code
    finally:
        db.close()


def test_matrix_spot_checks():
    db = _db()
    try:
        driver = _role_permission_codes(db, "driver")
        shipper = _role_permission_codes(db, "shipper")
        carrier = _role_permission_codes(db, "carrier")
    finally:
        db.close()

    assert {"cargo:book", "doc:upload", "trip:view_own"} <= driver
    assert "user:manage" not in driver
    assert "doc:review" not in driver

    assert {"cargo:create", "cargo:edit_own", "cargo:cancel_own"} <= shipper
    assert "doc:review" not in shipper
    assert "cargo:book" not in shipper

    assert "fleet:manage" in carrier
    assert "doc:review" not in carrier


def test_every_user_has_a_primary_role_assignment():
    db = _db()
    try:
        orphan = (
            db.query(User)
            .filter(~User.id.in_(db.query(UserRoleAssignment.user_id)))
            .count()
        )
    finally:
        db.close()

    assert orphan == 0

    # New rows get the primary assignment through the ORM event (ADR 012).
    fresh = make_user("shipper")
    db = _db()
    try:
        roles = {
            code
            for (code,) in db.query(Role.code)
            .join(UserRoleAssignment, UserRoleAssignment.role_id == Role.id)
            .filter(UserRoleAssignment.user_id == fresh.id)
            .all()
        }
    finally:
        db.close()
    assert roles == {"shipper"}


# --------------------------------------------------------------------------- #
# Effective permissions
# --------------------------------------------------------------------------- #


def test_user_with_two_roles_unions_permissions():
    user = make_user("driver")
    db = _db()
    try:
        assert "cargo:book" in permissions_for(db, user)
        assert "cargo:create" not in permissions_for(db, user)
    finally:
        db.close()

    assign_role(db, user=user, role_code="shipper")
    db = _db()
    try:
        codes = permissions_for(db, user)
    finally:
        db.close()

    assert {"cargo:book", "cargo:create", "cargo:edit_own"} <= codes


def test_admin_role_is_superuser():
    admin = make_user("admin")
    db = _db()
    try:
        codes = permissions_for(db, admin)
    finally:
        db.close()

    assert codes == frozenset(PERMISSIONS)


def test_shipper_cannot_review_documents_but_admin_can():
    shipper = make_user("shipper")
    admin = make_user("admin")
    db = _db()
    try:
        assert "doc:review" not in permissions_for(db, shipper)
        assert "doc:review" in permissions_for(db, admin)
    finally:
        db.close()


def test_assign_and_revoke_role_changes_permissions():
    user = make_user("shipper")
    assign_role(SessionLocal(), user=user, role_code="driver")

    db = _db()
    try:
        assert "cargo:book" in permissions_for(db, user)
    finally:
        db.close()

    revoke_role(SessionLocal(), user=user, role_code="driver")

    db = _db()
    try:
        assert "cargo:book" not in permissions_for(db, user)
    finally:
        db.close()


def test_assign_unknown_role_and_duplicate_assignment():
    user = make_user("driver")
    with pytest.raises(DomainError):
        assign_role(SessionLocal(), user=user, role_code="ghost")

    # The primary role is already assigned: assigning again is idempotent noise.
    assign_role(SessionLocal(), user=user, role_code="driver")
    db = _db()
    try:
        count = (
            db.query(UserRoleAssignment)
            .join(Role, Role.id == UserRoleAssignment.role_id)
            .filter(
                UserRoleAssignment.user_id == user.id,
                Role.code == "driver",
            )
            .count()
        )
    finally:
        db.close()
    assert count == 1


def test_revoking_the_last_role_is_rejected():
    user = make_user("carrier")
    with pytest.raises(DomainError):
        revoke_role(SessionLocal(), user=user, role_code="carrier")


# --------------------------------------------------------------------------- #
# Enforcement
# --------------------------------------------------------------------------- #


def test_require_permission_allows_a_holder_and_denies_the_rest():
    admin = make_user("admin")
    shipper = make_user("shipper")
    db = _db()
    try:
        dependency = require_permission("doc:review")
        assert dependency(request=_request_for(admin), db=db).id == admin.id

        with pytest.raises(Forbidden):
            dependency(request=_request_for(shipper), db=db)
    finally:
        db.close()


def test_require_permission_rejects_anonymous_with_401():
    from app.services.errors import Unauthorized

    db = _db()
    try:
        dependency = require_permission("doc:review")
        request = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
        with pytest.raises(Unauthorized):
            dependency(request=request, db=db)
    finally:
        db.close()


def test_admin_pages_deny_a_non_admin_role():
    driver = make_user("driver")
    response = client_for(driver).get("/admin/documents", follow_redirects=False)
    assert response.status_code == 403

    admin = make_user("admin")
    assert client_for(admin).get("/admin/documents").status_code == 200


def test_templates_expose_has_permission():
    assert "has_permission" in templates.env.globals

    helper = templates.env.globals["has_permission"]
    user = make_user("shipper")
    db = _db()
    try:
        assert helper(user, db, "cargo:create") is True
        assert helper(user, db, "doc:review") is False
        assert helper(None, db, "cargo:create") is False
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Sessions (D9)
# --------------------------------------------------------------------------- #


def test_login_records_a_session_row():
    user = make_user("driver")
    client = client_for()
    assert _login(client, user.phone).status_code == 303

    db = _db()
    try:
        rows = db.query(UserSession).filter(UserSession.user_id == user.id).all()
    finally:
        db.close()

    assert len(rows) == 1
    assert rows[0].token_jti
    assert rows[0].revoked_at is None
    assert rows[0].expires_at > datetime.utcnow()


def test_revoked_session_loses_access():
    user = make_user("driver")
    client = client_for()
    _login(client, user.phone)

    # The cookie token works before the revoke.
    assert client.get("/driver/documents").status_code == 200

    db = _db()
    try:
        row = db.query(UserSession).filter(UserSession.user_id == user.id).one()
        row.revoked_at = datetime.utcnow()
        db.commit()
    finally:
        db.close()

    blocked = client.get(
        "/api/drivers/me/documents", follow_redirects=False
    )
    assert blocked.status_code == 401, blocked.text

    page = client.get("/dashboard")
    assert page.status_code == 200
    assert "به باربر هوشمند خوش آمدید." in page.text


def test_expired_session_loses_access():
    user = make_user("driver")
    client = client_for()
    _login(client, user.phone)

    db = _db()
    try:
        row = db.query(UserSession).filter(UserSession.user_id == user.id).one()
        row.expires_at = datetime.utcnow() - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()

    assert (
        client.get("/api/drivers/me/documents", follow_redirects=False).status_code
        == 401
    )
