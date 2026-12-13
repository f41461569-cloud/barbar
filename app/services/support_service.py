"""Support tickets and replies (ADR 015, SPEC A.7).

One service for both write paths (user creates a ticket, admin replies) so the
validation rules cannot drift. The public JSON API is not touched.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Complaint, ComplaintComment, SystemLog, User
from app.services.errors import ComplaintNotFound, InvalidComplaintText

SEVERITIES = ("low", "medium", "high")
STATUSES = ("open", "in_progress", "resolved")
REPLY_STATUSES = ("in_progress", "resolved")

SEVERITY_LABELS = {"low": "عادی", "medium": "مهم", "high": "فوری"}
STATUS_LABELS = {
    "open": "باز",
    "in_progress": "در حال پیگیری",
    "resolved": "بسته‌شده",
}
SEVERITY_OPTIONS = tuple((value, SEVERITY_LABELS[value]) for value in SEVERITIES)
STATUS_OPTIONS = tuple((value, STATUS_LABELS[value]) for value in STATUSES)

SUBJECT_MIN, SUBJECT_MAX = 4, 120
DESCRIPTION_MAX = 1000
BODY_MIN, BODY_MAX = 2, 1000
PAGE_SIZE_MAX = 100


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _text(value: str | None) -> str:
    return (value or "").strip()


def create_complaint(
    db: Session,
    *,
    user: User,
    subject: str,
    description: str | None = None,
    severity: str = "medium",
) -> Complaint:
    clean_subject = _text(subject)
    clean_description = _text(description)
    clean_severity = _text(severity).lower() or "medium"

    if not SUBJECT_MIN <= len(clean_subject) <= SUBJECT_MAX:
        raise InvalidComplaintText(
            f"موضوع تیکت باید بین {SUBJECT_MIN} تا {SUBJECT_MAX} کاراکتر باشد."
        )
    if len(clean_description) > DESCRIPTION_MAX:
        raise InvalidComplaintText(
            f"شرح تیکت نباید بیشتر از {DESCRIPTION_MAX} کاراکتر باشد."
        )
    if clean_severity not in SEVERITIES:
        raise InvalidComplaintText("سطح اولویت تیکت معتبر نیست.")

    complaint = Complaint(
        user_id=user.id,
        subject=clean_subject,
        description=clean_description or None,
        severity=clean_severity,
        status="open",
    )
    db.add(complaint)
    db.flush()
    db.add(
        SystemLog(
            actor_id=user.id,
            action="complaint.created",
            entity_type="complaint",
            entity_id=complaint.id,
            message=clean_subject[:300],
        )
    )
    db.commit()
    db.refresh(complaint)
    return complaint


def my_complaints(db: Session, *, user: User) -> list[dict]:
    """This user's tickets, newest first, each with its thread."""

    rows = (
        db.query(Complaint)
        .filter(Complaint.user_id == user.id)
        .order_by(Complaint.created_at.desc(), Complaint.id.desc())
        .all()
    )
    if not rows:
        return []

    ids = [row.id for row in rows]
    threads: dict[int, list[ComplaintComment]] = {}
    for comment in (
        db.query(ComplaintComment)
        .filter(ComplaintComment.complaint_id.in_(ids))
        .order_by(ComplaintComment.id.asc())
        .all()
    ):
        threads.setdefault(comment.complaint_id, []).append(comment)

    return [
        {
            "complaint": row,
            "severity_label": SEVERITY_LABELS.get(row.severity, row.severity),
            "status_label": STATUS_LABELS.get(row.status, row.status),
            "comments": threads.get(row.id, []),
        }
        for row in rows
    ]


def get_complaint(db: Session, complaint_id: int) -> Complaint:
    row = db.get(Complaint, complaint_id)
    if row is None:
        raise ComplaintNotFound()
    return row


def complaint_thread(db: Session, complaint_id: int) -> list[dict]:
    rows = (
        db.query(ComplaintComment, User.name)
        .outerjoin(User, User.id == ComplaintComment.author_id)
        .filter(ComplaintComment.complaint_id == complaint_id)
        .order_by(ComplaintComment.id.asc())
        .all()
    )
    return [{"comment": comment, "author": name} for comment, name in rows]


def stats(db: Session) -> dict:
    counts = dict(
        db.query(Complaint.status, func.count(Complaint.id))
        .group_by(Complaint.status)
        .all()
    )
    high = (
        db.query(func.count(Complaint.id))
        .filter(Complaint.severity == "high", Complaint.status != "resolved")
        .scalar()
        or 0
    )
    return {
        "total": sum(counts.values()),
        "open": counts.get("open", 0),
        "in_progress": counts.get("in_progress", 0),
        "resolved": counts.get("resolved", 0),
        "high": high,
    }


def list_complaints(
    db: Session,
    *,
    q: str | None = None,
    status: str | None = None,
    severity: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    page = max(page, 1)
    page_size = min(max(page_size, 1), PAGE_SIZE_MAX)

    query = db.query(Complaint)
    text = _text(q)
    if text:
        like = f"%{text}%"
        query = query.filter(
            Complaint.subject.ilike(like) | Complaint.description.ilike(like)
        )
    if status in STATUSES:
        query = query.filter(Complaint.status == status)
    if severity in SEVERITIES:
        query = query.filter(Complaint.severity == severity)

    total = query.count()
    rows = (
        query.order_by(Complaint.created_at.desc(), Complaint.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    names = {
        user_id: name
        for user_id, name in db.query(User.id, User.name)
        .filter(User.id.in_([row.user_id for row in rows if row.user_id]))
        .all()
    }
    return (
        [
            {
                "complaint": row,
                "user_name": names.get(row.user_id, "—"),
                "severity_label": SEVERITY_LABELS.get(row.severity, row.severity),
                "status_label": STATUS_LABELS.get(row.status, row.status),
            }
            for row in rows
        ],
        total,
    )


def reply(
    db: Session,
    *,
    complaint_id: int,
    body: str,
    status: str,
    author: User,
) -> Complaint:
    complaint = get_complaint(db, complaint_id)
    clean_body = _text(body)
    clean_status = _text(status)

    if not BODY_MIN <= len(clean_body) <= BODY_MAX:
        raise InvalidComplaintText(
            f"متن پاسخ باید بین {BODY_MIN} تا {BODY_MAX} کاراکتر باشد."
        )
    if clean_status not in REPLY_STATUSES:
        raise InvalidComplaintText("وضعیت تیکت معتبر نیست.")

    db.add(
        ComplaintComment(
            complaint_id=complaint.id, author_id=author.id, body=clean_body
        )
    )
    complaint.status = clean_status
    complaint.resolved_at = _now() if clean_status == "resolved" else None
    db.add(
        SystemLog(
            actor_id=author.id,
            action="complaint.replied",
            entity_type="complaint",
            entity_id=complaint.id,
            message=f"{STATUS_LABELS[clean_status]}: {clean_body[:250]}",
        )
    )
    db.commit()
    db.refresh(complaint)
    return complaint
