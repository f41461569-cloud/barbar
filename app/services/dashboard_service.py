"""Driver dashboard v2 reads (SPEC-dashboard-v2 §10, ADR 008).

One request, one session: the wallet balance, three counts, the attention count and
the latest confirmed trip. Read-only; nothing here mutates the wallet or a booking.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.models import Booking, Cargo, DriverDocument, User


@dataclass(frozen=True)
class CurrentTrip:
    booking_id: int
    cargo_id: int
    title: str
    origin: str
    destination: str
    weight_kg: float
    price: float
    created_at: datetime


@dataclass(frozen=True)
class DriverDashboardSummary:
    wallet_balance: Decimal
    available_cargos: int
    active_trips: int
    completed_cargos: int
    attention_count: int
    current_trip: CurrentTrip | None


def driver_dashboard(db: Session, *, driver_id: int) -> DriverDashboardSummary:
    balance = db.scalar(
        select(User.wallet_balance).where(User.id == driver_id)
    )
    if balance is None:
        balance = Decimal(0)

    active_trips, completed_cargos = db.execute(
        select(
            func.count(case((Booking.status == "confirmed", 1))),
            func.count(case((Booking.status == "completed", 1))),
        ).where(Booking.driver_id == driver_id)
    ).one()

    available_cargos = (
        db.scalar(
            select(func.count())
            .select_from(Cargo)
            .where(Cargo.status == "available")
        )
        or 0
    )

    attention_count = (
        db.scalar(
            select(func.count())
            .select_from(DriverDocument)
            .where(
                DriverDocument.driver_id == driver_id,
                DriverDocument.status.in_(("pending", "rejected")),
            )
        )
        or 0
    )

    row = db.execute(
        select(
            Booking.id,
            Booking.created_at,
            Cargo.id,
            Cargo.title,
            Cargo.origin,
            Cargo.destination,
            Cargo.weight_kg,
            Cargo.price,
        )
        .join(Cargo, Cargo.id == Booking.cargo_id)
        .where(
            Booking.driver_id == driver_id,
            Booking.status == "confirmed",
        )
        .order_by(Booking.created_at.desc(), Booking.id.desc())
        .limit(1)
    ).first()

    current_trip = None
    if row is not None:
        current_trip = CurrentTrip(
            booking_id=row[0],
            created_at=row[1],
            cargo_id=row[2],
            title=row[3],
            origin=row[4],
            destination=row[5],
            weight_kg=float(row[6]),
            price=float(row[7]),
        )

    return DriverDashboardSummary(
        wallet_balance=balance,
        available_cargos=int(available_cargos),
        active_trips=int(active_trips),
        completed_cargos=int(completed_cargos),
        attention_count=int(attention_count),
        current_trip=current_trip,
    )


# --------------------------------------------------------------------------- #
# Shipper dashboard v2 (SPEC-shipper-dashboard D3–D5, ADR 009)
# --------------------------------------------------------------------------- #

SHIPPER_BUCKETS = ("waiting", "in_transit", "delivered", "cancelled")


def _delivered_booking():
    """EXISTS: this cargo has a booking with status 'completed'.

    A correlated EXISTS (not a join) keeps a duplicated completed row from inflating
    the counts; the partial unique index only constrains 'confirmed' bookings.
    """

    return (
        select(Booking.id)
        .where(
            Booking.cargo_id == Cargo.id,
            Booking.status == "completed",
        )
        .exists()
    )


@dataclass(frozen=True)
class RecentCargo:
    id: int
    title: str
    origin: str
    destination: str
    weight_kg: float
    price: float
    bucket: str


@dataclass(frozen=True)
class ShipperDashboardSummary:
    wallet_balance: Decimal
    total: int
    waiting: int
    in_transit: int
    delivered: int
    cancelled: int
    delivered_income: Decimal
    recent_cargos: list[RecentCargo]


def shipper_dashboard(
    db: Session, *, shipper_id: int
) -> ShipperDashboardSummary:
    """Wallet, the four cargo buckets and the five newest cargos of one shipper."""

    balance = db.scalar(select(User.wallet_balance).where(User.id == shipper_id))
    if balance is None:
        balance = Decimal(0)

    delivered = _delivered_booking()
    in_transit = and_(Cargo.status == "booked", ~delivered)
    delivered_row = and_(Cargo.status == "booked", delivered)

    row = db.execute(
        select(
            func.count(),
            func.count(case((Cargo.status == "available", 1))),
            func.count(case((in_transit, 1))),
            func.count(case((delivered_row, 1))),
            func.count(
                case((Cargo.status.not_in(("available", "booked")), 1))
            ),
            func.coalesce(
                func.sum(case((delivered_row, Cargo.price), else_=0)), 0
            ),
        ).where(Cargo.shipper_id == shipper_id)
    ).one()

    total, waiting, active, completed, cancelled, income = row

    bucket = case(
        (Cargo.status == "available", "waiting"),
        (delivered_row, "delivered"),
        (Cargo.status == "booked", "in_transit"),
        else_="cancelled",
    )
    recent_rows = db.execute(
        select(
            Cargo.id,
            Cargo.title,
            Cargo.origin,
            Cargo.destination,
            Cargo.weight_kg,
            Cargo.price,
            bucket.label("bucket"),
        )
        .where(Cargo.shipper_id == shipper_id)
        .order_by(Cargo.id.desc())
        .limit(5)
    ).all()

    return ShipperDashboardSummary(
        wallet_balance=balance,
        total=int(total),
        waiting=int(waiting),
        in_transit=int(active),
        delivered=int(completed),
        cancelled=int(cancelled),
        delivered_income=Decimal(str(income or 0)),
        recent_cargos=[
            RecentCargo(
                id=item[0],
                title=item[1],
                origin=item[2],
                destination=item[3],
                weight_kg=float(item[4]),
                price=float(item[5]),
                bucket=item[6],
            )
            for item in recent_rows
        ],
    )
