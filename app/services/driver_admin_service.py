"""Admin driver list and verification statistics (SPEC A.4)."""

from __future__ import annotations

from sqlalchemy import distinct, func
from sqlalchemy.orm import Session

from app.auth.normalization import TRUCK_TYPES
from app.models import Booking, DriverDocument, User, UserRole
from app.services.document_service import verification_status

PAGE_SIZE_MAX = 100
VERIFICATION_FILTERS = ("verified", "pending", "rejected", "unverified")


def _approved_ids(db: Session):
    return (
        db.query(DriverDocument.driver_id)
        .filter(DriverDocument.status == "approved")
        .group_by(DriverDocument.driver_id)
        .having(func.count(distinct(DriverDocument.doc_type)) >= 2)
    )


def _ids_with_status(db: Session, status: str):
    return db.query(DriverDocument.driver_id).filter(
        DriverDocument.status == status
    )


def _any_document_ids(db: Session):
    return db.query(DriverDocument.driver_id)


def stats(db: Session) -> dict:
    total = (
        db.query(func.count(User.id)).filter(User.role == UserRole.DRIVER).scalar() or 0
    )
    verified = (
        db.query(func.count())
        .select_from(_approved_ids(db).subquery())
        .scalar()
        or 0
    )
    pending_documents = (
        db.query(func.count(DriverDocument.id))
        .filter(DriverDocument.status == "pending")
        .scalar()
        or 0
    )
    rejected_documents = (
        db.query(func.count(DriverDocument.id))
        .filter(DriverDocument.status == "rejected")
        .scalar()
        or 0
    )
    completed_trips = (
        db.query(func.count(Booking.id))
        .filter(Booking.status == "completed")
        .scalar()
        or 0
    )
    return {
        "total": total,
        "verified": verified,
        "pending_documents": pending_documents,
        "rejected_documents": rejected_documents,
        "completed_trips": completed_trips,
    }


def list_drivers(
    db: Session,
    *,
    q: str | None = None,
    truck_type: str | None = None,
    verification: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    page = max(page, 1)
    page_size = min(max(page_size, 1), PAGE_SIZE_MAX)

    query = db.query(User).filter(User.role == UserRole.DRIVER)

    text = (q or "").strip()
    if text:
        like = f"%{text}%"
        query = query.filter(
            User.name.ilike(like)
            | User.plate_number.ilike(like)
            | User.license_number.ilike(like)
        )
    if truck_type in TRUCK_TYPES:
        query = query.filter(User.truck_type == truck_type)

    if verification == "verified":
        query = query.filter(User.id.in_(_approved_ids(db)))
    elif verification == "pending":
        query = query.filter(User.id.in_(_ids_with_status(db, "pending")))
    elif verification == "rejected":
        query = query.filter(User.id.in_(_ids_with_status(db, "rejected")))
    elif verification == "unverified":
        query = query.filter(~User.id.in_(_any_document_ids(db)))

    total = query.count()
    users = (
        query.order_by(User.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    ids = [user.id for user in users]
    active_trips: dict[int, int] = {}
    completed_trips: dict[int, int] = {}
    if ids:
        for driver_id, status, count in (
            db.query(Booking.driver_id, Booking.status, func.count(Booking.id))
            .filter(Booking.driver_id.in_(ids))
            .group_by(Booking.driver_id, Booking.status)
            .all()
        ):
            if status == "confirmed":
                active_trips[driver_id] = count
            elif status == "completed":
                completed_trips[driver_id] = count

    rows = [
        {
            "user": user,
            "verification": verification_status(db, user.id),
            "active_trips": active_trips.get(user.id, 0),
            "completed_trips": completed_trips.get(user.id, 0),
        }
        for user in users
    ]
    return rows, total
