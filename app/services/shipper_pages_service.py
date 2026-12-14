"""Shipper pages: track, orders, payments, settings and suggested drivers.

Every read is scoped to ``shipper.id``. The only writes are the profile edit,
the cargo edit and the cargo cancellation, and the last two refuse to touch a
cargo that has a confirmed booking.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.orm import Session

from app.auth.normalization import CARGO_TYPES, TRUCK_TYPES
from app.models import (
    BillOfLading,
    Booking,
    Cargo,
    DriverDocument,
    DriverProfile,
    Invoice,
    SystemLog,
    TimeSlot,
    User,
    UserRole,
    WalletTransaction,
    Warehouse,
)
from app.services.errors import (
    CargoAlreadyCancelled,
    CargoLocked,
    CargoNotFound,
    Forbidden,
    InvalidShipperProfile,
)

PAGE_SIZE_MAX = 100
ORDER_FILTERS = ("all", "waiting", "in_transit", "delivered", "cancelled")
BUCKET_LABELS = {
    "waiting": "در انتظار راننده",
    "in_transit": "در حال حمل",
    "delivered": "تحویل شده",
    "cancelled": "لغو شده",
}
INVOICE_STATUS_LABELS = {
    "unpaid": "در انتظار پرداخت",
    "paid": "پرداخت‌شده",
    "cancelled": "لغو‌شده",
}
TRUCK_LABELS = {
    "pickup": "وانت",
    "khavar": "خاور",
    "truck": "کامیون",
    "trailer": "تریلی",
    "refrigerated": "یخچال‌دار",
    "tanker": "تانکر",
}
# The five ordered stages of the tracking timeline (SPEC S2).
STAGES = (
    ("created", "ثبت بار"),
    ("booked", "رزرو راننده"),
    ("loaded", "بارگیری در انبار"),
    ("in_transit", "در حال حمل"),
    ("delivered", "تحویل نهایی"),
)
STAGE_INDEX = {key: index for index, (key, _) in enumerate(STAGES)}


def _delivered_booking():
    """EXISTS: this cargo has a booking with status ``completed``."""

    return (
        select(Booking.id)
        .where(Booking.cargo_id == Cargo.id, Booking.status == "completed")
        .exists()
    )


def _blocking_booking():
    """EXISTS: a confirmed or completed booking freezes the cargo."""

    return (
        select(Booking.id)
        .where(
            Booking.cargo_id == Cargo.id,
            Booking.status.in_(("confirmed", "completed")),
        )
        .exists()
    )


def _bucket_condition(bucket: str):
    delivered = _delivered_booking()
    if bucket == "waiting":
        return Cargo.status == "available"
    if bucket == "in_transit":
        return and_(Cargo.status == "booked", ~delivered)
    if bucket == "delivered":
        return and_(Cargo.status == "booked", delivered)
    return Cargo.status.not_in(("available", "booked"))


def _bucket_expression():
    delivered = _delivered_booking()
    return case(
        (Cargo.status == "available", "waiting"),
        (and_(Cargo.status == "booked", delivered), "delivered"),
        (Cargo.status == "booked", "in_transit"),
        else_="cancelled",
    )


# --------------------------------------------------------------------------- #
# Orders (SPEC S3)
# --------------------------------------------------------------------------- #


def orders_list(
    db: Session,
    shipper: User,
    *,
    status: str = "all",
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[Cargo, str, bool]], int]:
    page = max(page, 1)
    page_size = min(max(page_size, 1), PAGE_SIZE_MAX)
    status = status if status in ORDER_FILTERS else "all"

    query = db.query(
        Cargo,
        _bucket_expression().label("bucket"),
        _blocking_booking().label("locked"),
    ).filter(Cargo.shipper_id == shipper.id)
    if status != "all":
        query = query.filter(_bucket_condition(status))

    text = (q or "").strip()
    if text:
        like = f"%{text}%"
        query = query.filter(
            or_(
                Cargo.title.ilike(like),
                Cargo.origin.ilike(like),
                Cargo.destination.ilike(like),
            )
        )

    total = query.count()
    rows = (
        query.order_by(Cargo.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


# --------------------------------------------------------------------------- #
# Track (SPEC S1–S2)
# --------------------------------------------------------------------------- #


def _reached_stage(booking: Booking, bol: BillOfLading | None) -> str:
    if booking.status == "completed":
        return "delivered"
    status = bol.status if bol is not None else "issued"
    if status == "loaded":
        return "loaded"
    if status == "in_transit":
        return "in_transit"
    if status == "delivered":
        return "delivered"
    if status == "cancelled":
        return "booked"
    return "booked"


def track_rows(
    db: Session, shipper: User, *, q: str | None = None
) -> list[dict]:
    query = (
        db.query(Booking, Cargo, BillOfLading, Warehouse, TimeSlot.start_time)
        .join(Cargo, Cargo.id == Booking.cargo_id)
        .outerjoin(BillOfLading, BillOfLading.booking_id == Booking.id)
        .outerjoin(TimeSlot, TimeSlot.id == Booking.time_slot_id)
        .outerjoin(Warehouse, Warehouse.id == TimeSlot.warehouse_id)
        .filter(
            Cargo.shipper_id == shipper.id,
            Booking.status.in_(("confirmed", "completed")),
        )
    )
    text = (q or "").strip()
    if text:
        like = f"%{text}%"
        query = query.filter(
            or_(
                Cargo.title.ilike(like),
                Cargo.origin.ilike(like),
                Cargo.destination.ilike(like),
                BillOfLading.bol_number.ilike(like),
            )
        )

    rows = query.order_by(
        Booking.created_at.desc(), Booking.id.desc()
    ).all()

    result: list[dict] = []
    for booking, cargo, bol, warehouse, slot_start in rows:
        reached = _reached_stage(booking, bol)
        reached_index = STAGE_INDEX[reached]
        stages = [
            {
                "key": key,
                "label": label,
                "state": "done" if index <= reached_index else "pending",
            }
            for index, (key, label) in enumerate(STAGES)
        ]
        result.append(
            {
                "booking_id": booking.id,
                "cargo_id": cargo.id,
                "title": cargo.title,
                "origin": cargo.origin,
                "destination": cargo.destination,
                "bol_number": bol.bol_number if bol is not None else None,
                "warehouse": warehouse.name if warehouse is not None else None,
                "slot_start": slot_start,
                "stage": reached,
                "stage_label": dict(STAGES)[reached],
                "stages": stages,
                "percent": round(reached_index * 100 / (len(STAGES) - 1)),
                "completed": booking.status == "completed",
            }
        )
    return result


# --------------------------------------------------------------------------- #
# Payments (SPEC S4)
# --------------------------------------------------------------------------- #


def payments_data(db: Session, shipper: User) -> dict:
    invoice_rows = (
        db.query(Invoice, Cargo)
        .join(Cargo, Cargo.id == Invoice.cargo_id)
        .filter(Invoice.shipper_id == shipper.id)
        .order_by(Invoice.issued_at.desc(), Invoice.id.desc())
        .all()
    )
    unpaid = sum(
        int(invoice.amount) for invoice, _ in invoice_rows if invoice.status == "unpaid"
    )
    paid = sum(
        int(invoice.amount) for invoice, _ in invoice_rows if invoice.status == "paid"
    )
    wallet_rows = (
        db.query(WalletTransaction)
        .filter(WalletTransaction.user_id == shipper.id)
        .order_by(
            WalletTransaction.created_at.desc(), WalletTransaction.id.desc()
        )
        .limit(100)
        .all()
    )
    return {
        "balance": int(shipper.wallet_balance or 0),
        "invoices": invoice_rows,
        "wallet": wallet_rows,
        "summary": {
            "unpaid": unpaid,
            "paid": paid,
            "count": len(invoice_rows),
        },
        "empty": not invoice_rows and not wallet_rows,
    }


# --------------------------------------------------------------------------- #
# Settings (SPEC S5)
# --------------------------------------------------------------------------- #


def settings_data(db: Session, shipper: User) -> dict:
    return {
        "name": shipper.name,
        "phone": shipper.phone or "—",
        "national_id": shipper.national_id or "—",
        "cargo_type_preference": shipper.cargo_type_preference or "",
        "created": shipper.created_at,
    }


def update_settings(
    db: Session,
    shipper: User,
    *,
    full_name: str,
    cargo_type_preference: str,
) -> None:
    name = (full_name or "").strip()
    if not 2 <= len(name) <= 100:
        raise InvalidShipperProfile("نام باید بین ۲ تا ۱۰۰ کاراکتر باشد.")

    preference = (cargo_type_preference or "").strip()
    if preference and preference not in CARGO_TYPES:
        raise InvalidShipperProfile("نوع بار ترجیحی معتبر نیست.")

    shipper.name = name
    shipper.cargo_type_preference = preference or None
    db.add(
        SystemLog(
            actor_id=shipper.id,
            action="shipper.profile_updated",
            entity_type="user",
            entity_id=shipper.id,
            message=f"پروفایل صاحب بار {name} به‌روزرسانی شد"[:300],
        )
    )
    db.commit()


# --------------------------------------------------------------------------- #
# Cargo edit and cancel (SPEC S6–S7)
# --------------------------------------------------------------------------- #


def get_own_cargo(db: Session, shipper: User, cargo_id: int) -> Cargo:
    cargo = db.get(Cargo, cargo_id)
    if cargo is None:
        raise CargoNotFound()
    if cargo.shipper_id != shipper.id:
        raise Forbidden()
    return cargo


def has_blocking_booking(db: Session, cargo_id: int) -> bool:
    """A confirmed or completed booking makes the cargo read-only."""

    return (
        db.query(Booking.id)
        .filter(
            Booking.cargo_id == cargo_id,
            Booking.status.in_(("confirmed", "completed")),
        )
        .first()
        is not None
    )


def update_cargo(
    db: Session, shipper: User, cargo_id: int, *, data
) -> Cargo:
    cargo = get_own_cargo(db, shipper, cargo_id)
    if cargo.status == "cancelled":
        raise CargoLocked("بار لغوشده قابل ویرایش نیست.")
    if has_blocking_booking(db, cargo_id):
        raise CargoLocked()

    cargo.title = data.title
    cargo.origin = data.origin
    cargo.destination = data.destination
    cargo.weight_kg = float(data.weight_kg)
    cargo.price = float(data.price)
    cargo.cargo_type = data.cargo_type
    db.add(
        SystemLog(
            actor_id=shipper.id,
            action="cargo.updated",
            entity_type="cargo",
            entity_id=cargo.id,
            message=f"بار {cargo.title} به‌روزرسانی شد"[:300],
        )
    )
    db.commit()
    db.refresh(cargo)
    return cargo


def cancel_cargo(db: Session, shipper: User, cargo_id: int) -> Cargo:
    cargo = get_own_cargo(db, shipper, cargo_id)
    if cargo.status == "cancelled":
        raise CargoAlreadyCancelled()
    if has_blocking_booking(db, cargo_id):
        raise CargoLocked()

    # Conditional update closes the race with a simultaneous booking.
    claimed = db.execute(
        update(Cargo)
        .where(
            Cargo.id == cargo_id,
            Cargo.status != "cancelled",
            ~_blocking_booking(),
        )
        .values(status="cancelled")
    )
    if claimed.rowcount != 1:
        db.rollback()
        fresh = db.get(Cargo, cargo_id)
        if fresh is None:
            raise CargoNotFound()
        if fresh.status == "cancelled":
            raise CargoAlreadyCancelled()
        raise CargoLocked()

    db.add(
        SystemLog(
            actor_id=shipper.id,
            action="cargo.cancelled",
            entity_type="cargo",
            entity_id=cargo.id,
            message=f"بار {cargo.title} لغو شد"[:300],
        )
    )
    db.commit()
    db.refresh(cargo)
    return cargo


# --------------------------------------------------------------------------- #
# Suggested drivers (SPEC S8)
# --------------------------------------------------------------------------- #


def suggested_drivers(
    db: Session, *, truck_type: str | None = None
) -> list[dict]:
    """Active drivers whose licence and national ID are both approved."""

    verified = (
        select(DriverDocument.driver_id)
        .where(
            DriverDocument.driver_id == User.id,
            DriverDocument.status == "approved",
        )
        .group_by(DriverDocument.driver_id)
        .having(func.count(func.distinct(DriverDocument.doc_type)) == 2)
        .exists()
    )
    completed_trips = (
        select(func.count(Booking.id))
        .where(Booking.driver_id == User.id, Booking.status == "completed")
        .scalar_subquery()
    )
    truck = func.coalesce(User.truck_type, DriverProfile.truck_type)

    query = (
        db.query(
            User.id,
            User.name,
            truck.label("truck"),
            completed_trips.label("trips"),
        )
        .outerjoin(DriverProfile, DriverProfile.user_id == User.id)
        .filter(
            User.role == UserRole.DRIVER,
            User.is_active.is_(True),
            verified,
        )
    )
    if truck_type in TRUCK_TYPES:
        query = query.filter(truck == truck_type)

    rows = query.order_by(completed_trips.desc(), User.name).all()
    return [
        {
            "id": row[0],
            "name": row[1],
            "truck": row[2] or "",
            "truck_label": TRUCK_LABELS.get(row[2], "ثبت نشده"),
            "trips": int(row[3] or 0),
        }
        for row in rows
    ]
