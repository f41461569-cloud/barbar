"""Admin system settings and activity log (SPEC A.8, A.9; PLAN phase 9).

Written before the implementation (TDD). The page contract is
``docs/SPEC-admin-settings-activity.md``.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func

from app.database import SessionLocal
from app.models import SystemLog, SystemSetting, User
from tests.support import client_for, make_system_log, make_user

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


def _block(body: str, selector: str) -> str:
    match = re.search(
        rf"<(\w+)[^>]*{re.escape(selector)}[^>]*>.*?</\1>", body, re.DOTALL
    )
    assert match is not None, f"no element for {selector}"
    return match.group(0)


def _settings(admin: User, **params) -> str:
    response = client_for(admin).get("/admin/settings", params=params)
    assert response.status_code == 200, response.status_code
    return response.text


def _activity(admin: User, **params) -> str:
    response = client_for(admin).get("/admin/activity", params=params)
    assert response.status_code == 200, response.status_code
    return response.text


def _row_ids(body: str, kind: str) -> list[int]:
    return [int(v) for v in re.findall(rf'data-{kind}-row="(\d+)"', body)]


def _stat(body: str, key: str) -> int:
    match = re.search(
        rf'data-activity-stat="{key}"[^>]*>\s*([^<]*?)\s*<', body
    )
    assert match is not None, key
    return int(match.group(1).replace("٬", "").strip().translate(PERSIAN_DIGITS))


def _setting_value(key: str) -> str | None:
    db = _session()
    row = db.get(SystemSetting, key)
    return None if row is None else row.value


# --------------------------------------------------------------------------- #
# Access
# --------------------------------------------------------------------------- #


def test_settings_and_activity_need_an_admin():
    driver = make_user("driver")
    for path in ("/admin/settings", "/admin/activity"):
        assert (
            client_for(driver).get(path, follow_redirects=False).status_code == 403
        ), path
        assert (
            client_for().get(path, follow_redirects=False).status_code == 303
        ), path


def test_settings_post_needs_an_admin():
    shipper = make_user("shipper")
    response = client_for(shipper).post(
        "/admin/settings",
        data={"min_withdraw_toman": "200000"},
        follow_redirects=False,
    )
    assert response.status_code == 403


# --------------------------------------------------------------------------- #
# Settings page
# --------------------------------------------------------------------------- #


def test_settings_page_lists_the_four_allowed_keys():
    admin = make_user("admin")
    body = _settings(admin)

    assert "data-admin-settings" in body
    for key in (
        "min_withdraw_toman",
        "max_doc_bytes",
        "max_cargo_weight_kg",
        "admin_registration_enabled",
    ):
        assert f'data-setting-key="{key}"' in body, key
        assert f'name="{key}"' in body, key

    db = _session()
    try:
        keys = {row.key for row in db.query(SystemSetting).all()}
    finally:
        db.close()
    assert {
        "min_withdraw_toman",
        "max_doc_bytes",
        "max_cargo_weight_kg",
        "admin_registration_enabled",
    } <= keys


def test_settings_defaults_match_the_spec():
    admin = make_user("admin")
    _settings(admin)

    assert _setting_value("min_withdraw_toman") == "100000"
    assert _setting_value("max_doc_bytes") == "5242880"
    assert _setting_value("max_cargo_weight_kg") == "40000"
    assert _setting_value("admin_registration_enabled") in ("1", "0")


def test_environment_secrets_are_never_rendered():
    admin = make_user("admin")
    body = _settings(admin)
    assert "SECRET_KEY" not in body
    assert "ADMIN_CODE" not in body
    assert "dev-secret-key-change-me" not in body


def test_settings_post_updates_value_and_writes_audit():
    admin = make_user("admin")
    previous = _setting_value("min_withdraw_toman")
    try:
        response = client_for(admin).post(
            "/admin/settings",
            data={"min_withdraw_toman": "250000"},
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert "ok=settings_saved" in response.headers["location"]
        assert _setting_value("min_withdraw_toman") == "250000"

        db = _session()
        try:
            log = (
                db.query(SystemLog)
                .filter(SystemLog.action == "settings.updated")
                .order_by(SystemLog.id.desc())
                .first()
            )
            row = db.get(SystemSetting, "min_withdraw_toman")
        finally:
            db.close()
        assert log is not None
        assert log.actor_id == admin.id
        assert log.entity_type == "system_settings"
        # system_settings has a text primary key, so there is no numeric entity id;
        # the log message names the changed keys instead.
        assert log.entity_id is None
        assert "min_withdraw_toman" not in log.message
        assert "حداقل مبلغ تسویه" in log.message
        assert row.updated_by_id == admin.id
    finally:
        db = _session()
        try:
            entry = db.get(SystemSetting, "min_withdraw_toman")
            entry.value = previous
            db.commit()
        finally:
            db.close()


def test_settings_flash_after_save():
    admin = make_user("admin")
    body = _settings(admin, ok="settings_saved")
    assert "data-flash" in body
    assert "تنظیمات" in body


def test_invalid_number_is_422_and_keeps_the_old_value():
    admin = make_user("admin")
    previous = _setting_value("max_cargo_weight_kg")
    try:
        for bad in ("abc", "-5", "0", ""):
            response = client_for(admin).post(
                "/admin/settings",
                data={"max_cargo_weight_kg": bad},
                follow_redirects=False,
            )
            assert response.status_code == 422, bad
            assert "data-error" in response.text
            assert _setting_value("max_cargo_weight_kg") == previous
    finally:
        pass


def test_unknown_keys_are_ignored():
    admin = make_user("admin")
    client_for(admin).post(
        "/admin/settings",
        data={"secret_key": "hacked", "min_withdraw_toman": "100000"},
        follow_redirects=False,
    )
    db = _session()
    try:
        assert db.get(SystemSetting, "secret_key") is None
    finally:
        db.close()


def test_boolean_setting_accepts_common_values():
    admin = make_user("admin")
    previous = _setting_value("admin_registration_enabled")
    try:
        response = client_for(admin).post(
            "/admin/settings",
            data={"admin_registration_enabled": "0"},
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert _setting_value("admin_registration_enabled") == "0"

        response = client_for(admin).post(
            "/admin/settings",
            data={"admin_registration_enabled": "on"},
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert _setting_value("admin_registration_enabled") == "1"

        bad = client_for(admin).post(
            "/admin/settings",
            data={"admin_registration_enabled": "maybe"},
            follow_redirects=False,
        )
        assert bad.status_code == 422
    finally:
        db = _session()
        try:
            entry = db.get(SystemSetting, "admin_registration_enabled")
            entry.value = previous or "1"
            db.commit()
        finally:
            db.close()


def test_unchanged_value_writes_no_audit_row():
    admin = make_user("admin")
    current = _setting_value("min_withdraw_toman")
    db = _session()
    try:
        before = (
            db.query(func.count(SystemLog.id))
            .filter(SystemLog.action == "settings.updated")
            .scalar()
        )
    finally:
        db.close()

    response = client_for(admin).post(
        "/admin/settings",
        data={"min_withdraw_toman": current},
        follow_redirects=False,
    )
    assert response.status_code == 303

    db = _session()
    try:
        after = (
            db.query(func.count(SystemLog.id))
            .filter(SystemLog.action == "settings.updated")
            .scalar()
        )
    finally:
        db.close()
    assert after == before


# --------------------------------------------------------------------------- #
# Activity log page
# --------------------------------------------------------------------------- #


def test_activity_page_lists_a_real_row():
    admin = make_user("admin")
    actor = make_user("admin", name="مدیر آزمایشی فعالیت")
    marker = "یادداشت-تست-فعالیت-9321"
    log = make_system_log(
        action="test.activity.row",
        entity_type="user",
        entity_id=actor.id,
        message=marker,
        actor=actor,
    )

    body = _activity(admin)
    assert "data-admin-activity" in body
    assert log.id in _row_ids(body, "activity")
    assert marker in body
    assert "مدیر آزمایشی فعالیت" in body


def test_activity_filter_by_action_entity_and_actor():
    admin = make_user("admin")
    actor = make_user("shipper", name="فیلترساز")
    target = make_system_log(
        action="test.activity.filter",
        entity_type="cargo",
        entity_id=42,
        message="ردیف فیلتر",
        actor=actor,
    )
    other = make_system_log(action="test.activity.other", entity_type="user")
    other_actor = make_system_log(
        action="test.activity.filter", entity_type="cargo", actor=make_user("driver")
    )

    body = _activity(admin, action="test.activity.filter")
    ids = _row_ids(body, "activity")
    assert target.id in ids
    assert other.id not in ids

    body = _activity(admin, entity_type="cargo", action="test.activity.filter")
    assert target.id in _row_ids(body, "activity")

    body = _activity(admin, actor_id=actor.id, action="test.activity.filter")
    ids = _row_ids(body, "activity")
    assert target.id in ids
    assert other_actor.id not in ids


def test_activity_date_range_filter_and_reversed_range():
    admin = make_user("admin")
    old = make_system_log(
        action="test.activity.old",
        created_at=datetime(2020, 1, 2, 3, 4, 5),
    )

    body = _activity(admin, date_from="2019-12-31", date_to="2020-01-03")
    assert old.id in _row_ids(body, "activity")

    body = _activity(admin, date_from="2021-01-01", date_to="2021-01-02")
    assert old.id not in _row_ids(body, "activity")

    response = client_for(admin).get(
        "/admin/activity",
        params={"date_from": "2026-05-01", "date_to": "2026-04-01"},
    )
    assert response.status_code == 422
    assert "بازهٔ تاریخ" in response.text


def test_activity_empty_state():
    admin = make_user("admin")
    response = client_for(admin).get(
        "/admin/activity",
        params={"date_from": "1990-01-01", "date_to": "1990-01-02"},
    )
    assert response.status_code == 200
    assert 'data-activity-empty="1"' in response.text
    assert "فعالیتی ثبت نشده است" in response.text
    assert 'data-activity-row="' not in response.text


def test_activity_limit_is_capped_at_100():
    admin = make_user("admin")
    response = client_for(admin).get("/admin/activity", params={"limit": 101})
    assert response.status_code == 422

    body = _activity(admin, limit=5)
    assert len(_row_ids(body, "activity")) <= 5


def test_activity_pagination_moves_between_pages():
    admin = make_user("admin")
    for _ in range(3):
        make_system_log(action="test.activity.paging")

    first = _activity(admin, action="test.activity.paging", limit=2, page=1)
    second = _activity(admin, action="test.activity.paging", limit=2, page=2)
    first_ids = _row_ids(first, "activity")
    second_ids = _row_ids(second, "activity")
    assert len(first_ids) == 2
    assert second_ids
    assert not set(first_ids) & set(second_ids)
    assert "page=2" in first


def test_activity_stats_come_from_the_database():
    admin = make_user("admin")
    make_system_log(action="test.activity.stats", created_at=datetime.utcnow())

    body = _activity(admin)

    db = _session()
    try:
        total = db.query(func.count(SystemLog.id)).scalar() or 0
        since = datetime.utcnow() - timedelta(hours=24)
        recent = (
            db.query(func.count(SystemLog.id))
            .filter(SystemLog.created_at >= since)
            .scalar()
            or 0
        )
    finally:
        db.close()

    assert _stat(body, "total") == total
    assert _stat(body, "last_24h") == recent


def test_activity_shows_system_actor_for_null_actor():
    admin = make_user("admin")
    marker = "رویداد-سیستمی-7712"
    make_system_log(action="test.activity.system", message=marker)

    body = _activity(admin, action="test.activity.system")
    assert marker in body
    assert "سامانه" in body


def test_activity_masks_html_in_messages():
    admin = make_user("admin")
    make_system_log(
        action="test.activity.xss",
        message='<script>alert("x")</script>',
    )
    body = _activity(admin, action="test.activity.xss")
    assert "<script>alert" not in body
    assert "&lt;script&gt;" in body


# --------------------------------------------------------------------------- #
# Navigation
# --------------------------------------------------------------------------- #


def test_sidebar_settings_and_activity_links_are_real():
    body = client_for(make_user("admin")).get("/dashboard").text
    for key, route in (
        ("settings", "/admin/settings"),
        ("activity_log", "/admin/activity"),
    ):
        item = re.search(
            rf'<a[^>]*data-nav-key="{key}".*?</a>', body, re.DOTALL
        ).group(0)
        assert f'href="{route}"' in item, key
        assert "data-future-route" not in item, key


def test_dashboard_activity_card_links_to_the_page():
    body = client_for(make_user("admin")).get("/dashboard").text
    section = _block(body, "data-recent-activities")
    link = re.search(r'<a[^>]*href="/admin/activity"[^>]*>', section)
    assert link is not None
    assert "data-future-route" not in link.group(0)
