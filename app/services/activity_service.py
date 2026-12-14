"""Read-only activity log for ``/admin/activity`` (SPEC A.9).

Append-only by design: this module reads ``system_logs`` and never writes to it.
Action and entity codes are mapped to Persian labels; unknown codes are shown
escaped as they are.
"""

from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import SystemLog, User
from app.services.finance_service import date_bounds

PAGE_SIZE_MAX = 100
PAGE_SIZE_DEFAULT = 20

ACTION_LABELS = {
    "document.approved": "تأیید مدرک",
    "document.rejected": "رد مدرک",
    "document.uploaded": "بارگذاری مدرک",
    "user.registered": "ثبت‌نام کاربر",
    "user.status_changed": "تغییر وضعیت کاربر",
    "user.role_assigned": "اختصاص نقش",
    "user.role_revoked": "حذف نقش",
    "cargo.created": "ثبت بار",
    "cargo.updated": "ویرایش بار",
    "cargo.cancelled": "لغو بار",
    "booking.created": "رزرو بار",
    "booking.completed": "تکمیل سفر",
    "complaint.created": "ثبت شکایت",
    "complaint.replied": "پاسخ به شکایت",
    "finance.payout_settled": "تسویهٔ مالی",
    "wallet.withdrawn": "درخواست تسویه",
    "fleet.vehicle_created": "افزودن خودرو",
    "fleet.vehicle_updated": "ویرایش خودرو",
    "fleet.vehicle_deleted": "حذف خودرو",
    "company.status_changed": "تغییر وضعیت شرکت",
    "company.reg_number_changed": "ویرایش شماره پروانه",
    "carrier.profile_updated": "ویرایش پروفایل شرکت",
    "driver.profile_updated": "ویرایش پروفایل راننده",
    "shipper.profile_updated": "ویرایش پروفایل صاحب بار",
    "settings.updated": "تغییر تنظیمات",
}

ENTITY_LABELS = {
    "user": "کاربر",
    "driver": "راننده",
    "cargo": "بار",
    "booking": "سفر",
    "complaint": "شکایت",
    "document": "مدرک",
    "wallet_transaction": "تراکنش مالی",
    "fleet_vehicle": "خودرو ناوگان",
    "company": "شرکت باربری",
    "system_settings": "تنظیمات سیستم",
}

SYSTEM_ACTOR = "سامانه"


def action_label(action: str | None) -> str:
    if not action:
        return "—"
    return ACTION_LABELS.get(action, action)


def entity_label(entity_type: str | None) -> str:
    if not entity_type:
        return "—"
    return ENTITY_LABELS.get(entity_type, entity_type)


def list_logs(
    db: Session,
    *,
    action: str | None = None,
    entity_type: str | None = None,
    actor_id: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    page: int = 1,
    limit: int = PAGE_SIZE_DEFAULT,
) -> tuple[list[tuple[SystemLog, str | None]], int]:
    lower, upper = date_bounds(date_from, date_to)
    page = max(page, 1)
    limit = min(max(limit, 1), PAGE_SIZE_MAX)

    query = db.query(SystemLog, User.name).outerjoin(
        User, User.id == SystemLog.actor_id
    )
    if action:
        query = query.filter(SystemLog.action == action)
    if entity_type:
        query = query.filter(SystemLog.entity_type == entity_type)
    if actor_id is not None:
        query = query.filter(SystemLog.actor_id == actor_id)
    if lower is not None:
        query = query.filter(SystemLog.created_at >= lower)
    if upper is not None:
        query = query.filter(SystemLog.created_at < upper)

    total = query.count()
    rows = (
        query.order_by(SystemLog.created_at.desc(), SystemLog.id.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return rows, total


def activity_stats(db: Session, *, now=None) -> dict:
    """Total rows and the 24-hour count, both direct aggregates."""

    from datetime import datetime, timedelta

    now = now or datetime.utcnow()
    total = db.query(func.count(SystemLog.id)).scalar() or 0
    recent = (
        db.query(func.count(SystemLog.id))
        .filter(SystemLog.created_at >= now - timedelta(hours=24))
        .scalar()
        or 0
    )
    return {"total": total, "last_24h": recent}


def known_actions(db: Session) -> list[str]:
    return [
        code
        for (code,) in db.query(SystemLog.action)
        .filter(SystemLog.action.isnot(None))
        .distinct()
        .order_by(SystemLog.action.asc())
        .all()
    ]


def known_entities(db: Session) -> list[str]:
    return [
        code
        for (code,) in db.query(SystemLog.entity_type)
        .filter(SystemLog.entity_type.isnot(None))
        .distinct()
        .order_by(SystemLog.entity_type.asc())
        .all()
    ]
