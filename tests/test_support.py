"""Complaints and support (SPEC A.7; PLAN-professor phase 4).

Written before the implementation (TDD).
"""

from __future__ import annotations

import re
import uuid

import pytest

from app.database import SessionLocal
from app.models import Complaint, ComplaintComment, SystemLog
from tests.support import client_for, make_complaint, make_user

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def _block(body: str, selector: str) -> str:
    match = re.search(
        rf"<(\w+)[^>]*{re.escape(selector)}[^>]*>.*?</\1>", body, re.DOTALL
    )
    assert match is not None, f"no element for {selector}"
    return match.group(0)


def _stat(body: str, key: str) -> int:
    match = re.search(rf'data-complaint-stat="{key}"[^>]*>\s*([^<]*?)\s*<', body)
    assert match is not None, key
    return int(match.group(1).translate(PERSIAN_DIGITS))


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _ticket(subject: str, **overrides) -> dict:
    data = {
        "subject": subject,
        "description": "شرح کامل مشکل برای پیگیری توسط پشتیبانی.",
        "severity": "medium",
    }
    data.update(overrides)
    return data


# --------------------------------------------------------------------------- #
# /support (all roles)
# --------------------------------------------------------------------------- #


def test_support_requires_authentication():
    response = client_for(None, follow_redirects=False).get("/support")
    assert response.status_code == 303
    assert response.headers["location"] == "/auth/login"


@pytest.mark.parametrize("role", ["driver", "shipper", "carrier", "admin"])
def test_support_page_renders_for_every_role(role):
    body = client_for(make_user(role)).get("/support").text
    assert "data-support-page" in body
    assert 'name="subject"' in body
    assert 'name="description"' in body
    assert 'name="severity"' in body
    assert "ارسال درخواست پشتیبانی" in body


def test_support_page_lists_only_my_tickets():
    user = make_user("driver")
    mine = make_complaint(subject=_unique("تیکت من"), user=user)
    make_complaint(subject=_unique("تیکت دیگری"), user=make_user("shipper"))

    body = client_for(user).get("/support").text
    assert f'data-ticket-row="{mine.id}"' in body
    assert "تیکت من" in body
    assert "تیکت دیگری" not in body


def test_creating_a_ticket_writes_a_real_row():
    user = make_user("shipper")
    subject = _unique("مشکل در بارگیری")

    response = client_for(user).post(
        "/support",
        data=_ticket(subject, severity="high"),
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/support?ok=ticket_created"

    db = SessionLocal()
    try:
        row = db.query(Complaint).filter(Complaint.subject == subject).one_or_none()
        assert row is not None
        assert row.user_id == user.id
        assert row.severity == "high"
        assert row.status == "open"
        assert row.resolved_at is None
        logs = db.query(SystemLog).filter(SystemLog.action == "complaint.created").all()
    finally:
        db.close()
    assert any(log.entity_id == row.id for log in logs)


def test_ticket_validation():
    user = make_user("driver")
    client = client_for(user)

    assert client.post("/support", data=_ticket("کم"), follow_redirects=False).status_code == 422
    assert (
        client.post(
            "/support", data=_ticket(_unique("bad"), severity="urgent"), follow_redirects=False
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/support", data=_ticket(_unique("long"), description="x" * 1001), follow_redirects=False
        ).status_code
        == 422
    )
    assert (
        client.post("/support", data={"subject": "", "severity": "medium"}, follow_redirects=False).status_code
        == 422
    )


# --------------------------------------------------------------------------- #
# /admin/complaints
# --------------------------------------------------------------------------- #


def test_admin_complaints_requires_permission():
    assert (
        client_for(make_user("driver")).get("/admin/complaints", follow_redirects=False).status_code
        == 403
    )
    assert (
        client_for().get("/admin/complaints", follow_redirects=False).status_code == 303
    )


def test_admin_complaints_page_shows_stats_and_rows():
    admin = make_user("admin")
    subject = _unique("شکایت داشبورد")
    make_complaint(subject=subject, severity="high", status="open")

    body = client_for(admin).get("/admin/complaints", params={"q": subject}).text
    assert "data-admin-complaints" in body
    assert "مدیریت شکایات و پشتیبانی" in body
    assert _stat(body, "open") >= 1
    assert _stat(body, "high") >= 1
    assert subject in body
    assert f'data-complaint-row="' in body


def test_admin_complaints_filters_and_search():
    admin = make_admin = make_user("admin")
    open_subject = _unique("باز")
    resolved_subject = _unique("بسته")
    make_complaint(subject=open_subject, status="open", severity="low")
    make_complaint(subject=resolved_subject, status="resolved", severity="high")

    client = client_for(admin)
    body = client.get("/admin/complaints", params={"status": "resolved", "q": resolved_subject}).text
    assert resolved_subject in body
    assert open_subject not in body

    body = client.get("/admin/complaints", params={"severity": "low", "q": open_subject}).text
    assert open_subject in body
    assert resolved_subject not in body


def test_admin_complaints_empty_state():
    body = client_for(make_user("admin")).get(
        "/admin/complaints", params={"q": _unique("هیچ")}
    ).text
    assert 'data-complaints-empty="1"' in body
    assert "هیچ شکایت یا درخواست پشتیبانی بازی وجود ندارد." in body


def test_admin_sidebar_and_header_link_to_complaints():
    body = client_for(make_user("admin")).get("/dashboard").text

    item = re.search(r'<a[^>]*data-nav-key="complaints_support".*?</a>', body, re.DOTALL).group(0)
    assert 'href="/admin/complaints"' in item
    assert "data-future-route" not in item

    header = _block(body, "data-header-messages")
    assert 'href="/admin/complaints"' in header


def test_complaint_detail_shows_conversation():
    admin = make_user("admin")
    user = make_user("driver")
    complaint = make_complaint(subject=_unique("جزئیات"), user=user)

    db = SessionLocal()
    try:
        db.add(
            ComplaintComment(
                complaint_id=complaint.id,
                author_id=admin.id,
                body="در حال بررسی موضوع هستیم.",
            )
        )
        db.commit()
    finally:
        db.close()

    body = client_for(admin).get(f"/admin/complaints/{complaint.id}").text
    assert f"data-complaint-detail={complaint.id}" in body or "data-complaint-detail" in body
    assert complaint.subject in body
    assert "در حال بررسی موضوع هستیم." in body
    assert 'name="body"' in body
    assert 'name="status"' in body

    assert client_for(admin).get("/admin/complaints/999999").status_code == 404


# --------------------------------------------------------------------------- #
# Reply and resolve
# --------------------------------------------------------------------------- #


def test_reply_adds_comment_and_moves_status():
    admin = make_user("admin")
    user = make_user("shipper")
    complaint = make_complaint(subject=_unique("پاسخ"), user=user)

    response = client_for(admin).post(
        f"/admin/complaints/{complaint.id}/reply",
        data={"body": "با شما تماس گرفته شد.", "status": "in_progress"},
        follow_redirects=False,
    )
    assert response.status_code == 303

    db = SessionLocal()
    try:
        row = db.get(Complaint, complaint.id)
        assert row.status == "in_progress"
        assert row.resolved_at is None
        comments = (
            db.query(ComplaintComment)
            .filter(ComplaintComment.complaint_id == complaint.id)
            .all()
        )
        assert [c.body for c in comments] == ["با شما تماس گرفته شد."]
        assert comments[0].author_id == admin.id
        logs = db.query(SystemLog).filter(SystemLog.action == "complaint.replied").all()
    finally:
        db.close()
    assert any(log.entity_id == complaint.id for log in logs)


def test_resolving_stamps_resolved_at():
    admin = make_user("admin")
    complaint = make_complaint(subject=_unique("بستن"), user=make_user("driver"))

    client = client_for(admin)
    response = client.post(
        f"/admin/complaints/{complaint.id}/reply",
        data={"body": "موضوع حل شد.", "status": "resolved"},
        follow_redirects=False,
    )
    assert response.status_code == 303

    db = SessionLocal()
    try:
        row = db.get(Complaint, complaint.id)
        assert row.status == "resolved"
        assert row.resolved_at is not None
    finally:
        db.close()


def test_reply_validation_and_guards():
    admin = make_user("admin")
    complaint = make_complaint(subject=_unique("اعتبار"), user=make_user("driver"))
    client = client_for(admin)

    assert (
        client.post(
            f"/admin/complaints/{complaint.id}/reply",
            data={"body": "x", "status": "in_progress"},
            follow_redirects=False,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/admin/complaints/{complaint.id}/reply",
            data={"body": "متن معتبر", "status": "closed"},
            follow_redirects=False,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/admin/complaints/999999/reply",
            data={"body": "متن معتبر", "status": "in_progress"},
            follow_redirects=False,
        ).status_code
        == 404
    )
    assert (
        client_for(make_user("driver"))
        .post(
            f"/admin/complaints/{complaint.id}/reply",
            data={"body": "متن معتبر", "status": "resolved"},
            follow_redirects=False,
        )
        .status_code
        == 403
    )


def test_user_sees_admin_reply_on_support_page():
    admin = make_user("admin")
    user = make_user("driver")
    complaint = make_complaint(subject=_unique("پاسخ به کاربر"), user=user)

    client_for(admin).post(
        f"/admin/complaints/{complaint.id}/reply",
        data={"body": "پاسخ مدیر برای کاربر.", "status": "in_progress"},
        follow_redirects=False,
    )

    body = client_for(user).get("/support").text
    assert "پاسخ مدیر برای کاربر." in body
    assert "در حال پیگیری" in body
