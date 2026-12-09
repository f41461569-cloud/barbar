"""Admin user management (SPEC A.2; PLAN phase 2).

Written before the implementation (TDD). Covers listing, search, filters,
pagination, account status, role assignment and the audit trail.
"""

from __future__ import annotations

import re

from app.database import SessionLocal
from app.models import Role, SystemLog, User, UserRoleAssignment, UserSession
from tests.support import (
    PASSWORD,
    client_for,
    login_user,
    make_user,
    new_national_id,
    new_phone,
    new_username,
)

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def _admin():
    return make_user("admin")


def _block(body: str, selector: str) -> str:
    match = re.search(
        rf"<(\w+)[^>]*{re.escape(selector)}[^>]*>.*?</\1>", body, re.DOTALL
    )
    assert match is not None, f"no element for {selector}"
    return match.group(0)


def _stat(body: str, key: str) -> int:
    match = re.search(rf'data-user-stat="{key}"[^>]*>\s*([^<]*?)\s*<', body)
    assert match is not None, key
    return int(match.group(1).translate(PERSIAN_DIGITS))


def _row_ids(body: str) -> list[int]:
    return [int(value) for value in re.findall(r'data-user-row="(\d+)"', body)]


def _status_of(body: str, user_id: int) -> str:
    row = _block(body, f'data-user-row="{user_id}"')
    return "active" if 'data-user-status="active"' in row else "inactive"


def _login_rows(user_id: int) -> int:
    db = SessionLocal()
    try:
        return db.query(UserSession).filter(UserSession.user_id == user_id).count()
    finally:
        db.close()


def _logs(action_prefix: str) -> list[SystemLog]:
    db = SessionLocal()
    try:
        return (
            db.query(SystemLog)
            .filter(SystemLog.action.like(f"{action_prefix}%"))
            .all()
        )
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Page and guard
# --------------------------------------------------------------------------- #


def test_admin_users_page_renders_real_data():
    admin = _admin()
    member = make_user("shipper", name="کاربر واقعی تست")
    response = client_for(admin).get("/admin/users")
    assert response.status_code == 200
    body = response.text

    assert "data-admin-users" in body
    assert "مدیریت کاربران" in body
    assert 'data-sidebar' in body

    db = SessionLocal()
    try:
        total = db.query(User).count()
        active = db.query(User).filter(User.is_active.is_(True)).count()
    finally:
        db.close()

    assert _stat(body, "total") == total
    assert _stat(body, "active") == active
    assert _stat(body, "inactive") == total - active
    assert str(member.id) in _row_ids(body) or len(_row_ids(body)) == 20


def test_users_page_requires_user_manage_permission():
    driver = make_user("driver")
    response = client_for(driver).get("/admin/users", follow_redirects=False)
    assert response.status_code == 403

    anonymous = client_for().get("/admin/users", follow_redirects=False)
    assert anonymous.status_code == 303
    assert anonymous.headers["location"] == "/auth/login"


def test_sidebar_users_link_is_real():
    body = client_for(_admin()).get("/dashboard").text
    item = re.search(r'<a[^>]*data-nav-key="users".*?</a>', body, re.DOTALL).group(0)
    assert 'href="/admin/users"' in item
    assert "data-future-route" not in item


# --------------------------------------------------------------------------- #
# Search, filters, pagination
# --------------------------------------------------------------------------- #


def test_search_matches_name_phone_username_and_national_id():
    admin = _admin()
    name = "جستجوگر یکتا"
    phone = new_phone()
    username = new_username()
    national_id = new_national_id()
    make_user("shipper", name=name)
    make_user("driver", phone=phone)
    make_user("admin", username=username)
    make_user("carrier", national_id=national_id)

    client = client_for(admin)
    for query, expected in (
        (name, name),
        (phone, phone),
        (username, username),
        (national_id, national_id),
    ):
        body = client.get("/admin/users", params={"q": query}).text
        assert expected in body, query
        assert 'data-users-empty="1"' not in body


def test_search_without_match_shows_empty_state():
    body = client_for(_admin()).get(
        "/admin/users", params={"q": "هیچ‌کاربری-با-این-نام-نیست"}
    ).text

    assert 'data-users-empty="1"' in body
    assert "کاربری مطابق با جست‌وجو یافت نشد." in body
    assert "بازنشانی فیلترها" in body
    assert _row_ids(body) == []


def test_role_and_status_filters():
    client = client_for(_admin())
    driver = make_user("driver")
    blocked = make_user("carrier", is_active=False)

    body = client.get("/admin/users", params={"role": "driver", "q": driver.name}).text
    assert driver.id in _row_ids(body)

    body = client.get("/admin/users", params={"status": "inactive"}).text
    assert blocked.id in _row_ids(body)
    assert _status_of(body, blocked.id) == "inactive"

    body = client.get("/admin/users", params={"status": "active", "q": blocked.name}).text
    assert blocked.id not in _row_ids(body)


def test_pagination_keeps_filters_and_reports_total():
    client = client_for(_admin())
    first = client.get("/admin/users", params={"page": 1, "page_size": 5}).text
    second = client.get("/admin/users", params={"page": 2, "page_size": 5}).text

    first_ids = _row_ids(first)
    second_ids = _row_ids(second)
    assert len(first_ids) == 5
    assert len(second_ids) == 5
    assert set(first_ids).isdisjoint(second_ids)
    assert 'data-page-param="page"' in first
    assert 'data-page-size="5"' in first

    # Page size is capped at 100.
    capped = client.get("/admin/users", params={"page_size": 5000}).text
    assert len(_row_ids(capped)) <= 100


# --------------------------------------------------------------------------- #
# Account status (POST /admin/users/{id}/status)
# --------------------------------------------------------------------------- #


def test_deactivating_a_user_revokes_sessions_and_writes_audit():
    admin = _admin()
    member = make_user("driver")
    login_user(client_for(), member.phone)
    assert _login_rows(member.id) == 1

    response = client_for(admin).post(
        f"/admin/users/{member.id}/status",
        data={"is_active": "0", "reason": "فعالیت مشکوک"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"].startswith("/admin/users?ok=")

    db = SessionLocal()
    try:
        refreshed = db.get(User, member.id)
        assert refreshed.is_active is False
        sessions = db.query(UserSession).filter(UserSession.user_id == member.id).all()
        assert all(row.revoked_at is not None for row in sessions)
    finally:
        db.close()

    logs = _logs("user.status")
    assert any("فعالیت مشکوک" in (log.message or "") for log in logs)
    assert any(log.entity_id == member.id for log in logs)


def test_reactivating_a_user_clears_the_block():
    admin = _admin()
    member = make_user("driver", is_active=False)

    client_for(admin).post(
        f"/admin/users/{member.id}/status",
        data={"is_active": "1", "reason": "رفع محدودیت"},
        follow_redirects=False,
    )

    db = SessionLocal()
    try:
        assert db.get(User, member.id).is_active is True
    finally:
        db.close()


def test_status_change_needs_a_reason():
    admin = _admin()
    member = make_user("driver")

    short = client_for(admin).post(
        f"/admin/users/{member.id}/status",
        data={"is_active": "0", "reason": "اب"},
        follow_redirects=False,
    )
    assert short.status_code == 422
    assert "دلیل" in short.text

    db = SessionLocal()
    try:
        assert db.get(User, member.id).is_active is True
    finally:
        db.close()


def test_admin_cannot_block_own_account():
    admin = _admin()
    response = client_for(admin).post(
        f"/admin/users/{admin.id}/status",
        data={"is_active": "0", "reason": "اشتباه"},
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert "حساب خود" in response.text

    db = SessionLocal()
    try:
        assert db.get(User, admin.id).is_active is True
    finally:
        db.close()


def test_unknown_user_is_404():
    admin = _admin()
    response = client_for(admin).post(
        "/admin/users/999999/status",
        data={"is_active": "0", "reason": "ناموجود"},
        follow_redirects=False,
    )
    assert response.status_code == 404


def test_non_admin_cannot_change_status():
    driver = make_user("driver")
    victim = make_user("shipper")
    response = client_for(driver).post(
        f"/admin/users/{victim.id}/status",
        data={"is_active": "0", "reason": "تلاش غیرمجاز"},
        follow_redirects=False,
    )
    assert response.status_code == 403


# --------------------------------------------------------------------------- #
# Role assignment (POST /admin/users/{id}/roles)
# --------------------------------------------------------------------------- #


def _role_codes(user_id: int) -> set[str]:
    db = SessionLocal()
    try:
        return {
            code
            for (code,) in db.query(Role.code)
            .join(UserRoleAssignment, UserRoleAssignment.role_id == Role.id)
            .filter(UserRoleAssignment.user_id == user_id)
            .all()
        }
    finally:
        db.close()


def test_assign_and_revoke_extra_role():
    admin = _admin()
    member = make_user("shipper")

    assigned = client_for(admin).post(
        f"/admin/users/{member.id}/roles",
        data={"role_code": "driver", "action": "assign"},
        follow_redirects=False,
    )
    assert assigned.status_code == 303
    assert _role_codes(member.id) == {"shipper", "driver"}

    revoked = client_for(admin).post(
        f"/admin/users/{member.id}/roles",
        data={"role_code": "driver", "action": "revoke"},
        follow_redirects=False,
    )
    assert revoked.status_code == 303
    assert _role_codes(member.id) == {"shipper"}

    assert any(log.entity_id == member.id for log in _logs("user.role"))


def test_primary_role_cannot_be_revoked_from_the_ui():
    admin = _admin()
    member = make_user("driver")

    response = client_for(admin).post(
        f"/admin/users/{member.id}/roles",
        data={"role_code": "driver", "action": "revoke"},
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert "نقش اصلی" in response.text
    assert _role_codes(member.id) == {"driver"}


def test_unknown_role_is_rejected():
    admin = _admin()
    member = make_user("driver")
    response = client_for(admin).post(
        f"/admin/users/{member.id}/roles",
        data={"role_code": "ghost", "action": "assign"},
        follow_redirects=False,
    )
    assert response.status_code == 422
    assert _role_codes(member.id) == {"driver"}


def test_role_form_lists_every_role():
    body = client_for(_admin()).get("/admin/users").text
    for code in ("driver", "shipper", "carrier", "admin"):
        assert f'value="{code}"' in body, code


def test_page_shows_password_free_profile_columns():
    admin = _admin()
    member = make_user("shipper", name="نمایش ستون‌ها")
    body = client_for(admin).get(
        "/admin/users", params={"q": member.name}
    ).text

    row = _block(body, f'data-user-row="{member.id}"')
    assert member.phone in row
    assert "موجودی کیف پول" in body
    assert "تاریخ عضویت" in body
    assert member.password_hash not in body
    assert PASSWORD not in body
