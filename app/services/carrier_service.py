"""Carrier company panel read models and profile update (SPEC D, PLAN phase 6).

Every query is scoped to ``carrier.id``: a carrier can never see or change
another company's fleet, trips or money.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models import (
    Booking,
    Cargo,
    CarrierProfile,
    FleetVehicle,
    SystemLog,
    User,
    WalletTransaction,
)
from app.pages.dashboard import _gregorian_to_jalali
from app.services.dashboard_service import JALALI_MONTH_NAMES
from app.services.errors import InvalidCompanyProfile

TRIP_STATUS_LABELS = {
    "confirmed": "در حال انجام",
    "completed": "تحویل‌شده",
    "cancelled": "لغو‌شده",
}

PROFILE_MIN, PROFILE_MAX = 2, 200
REP_MIN, REP_MAX = 2, 100
FLEET_SIZE_MIN, FLEET_SIZE_MAX = 1, 1000


def company_profile(db: Session, carrier: User) -> CarrierProfile | None:
    return (
        db.query(CarrierProfile)
        .filter(CarrierProfile.user_id == carrier.id)
        .one_or_none()
    )


def company_name(db: Session, carrier: User) -> str:
    profile = company_profile(db, carrier)
    return profile.company_name if profile else carrier.name


def _fleet_counts(db: Session, carrier_id: int) -> dict:
    rows = (
        db.query(FleetVehicle.status, func.count(FleetVehicle.id))
        .filter(FleetVehicle.carrier_id == carrier_id)
        .group_by(FleetVehicle.status)
        .all()
    )
    counts = {"available": 0, "on_trip": 0, "maintenance": 0}
    for status, count in rows:
        counts[status] = count
    counts["total"] = sum(counts.values())
    capacity = (
        db.query(func.coalesce(func.sum(FleetVehicle.capacity_kg), 0))
        .filter(FleetVehicle.carrier_id == carrier_id)
        .scalar()
        or 0
    )
    counts["capacity"] = int(capacity)
    return counts


def _revenue(db: Session, carrier_id: int) -> int:
    value = (
        db.query(func.coalesce(func.sum(Cargo.price), 0))
        .join(Booking, Booking.cargo_id == Cargo.id)
        .filter(Booking.driver_id == carrier_id, Booking.status == "completed")
        .scalar()
        or 0
    )
    return int(value)


def dashboard_stats(db: Session, carrier: User) -> dict:
    fleet = _fleet_counts(db, carrier.id)
    active_trips = (
        db.query(func.count(Booking.id))
        .filter(Booking.driver_id == carrier.id, Booking.status == "confirmed")
        .scalar()
        or 0
    )
    completed_trips = (
        db.query(func.count(Booking.id))
        .filter(Booking.driver_id == carrier.id, Booking.status == "completed")
        .scalar()
        or 0
    )
    now = datetime.utcnow()
    available_cargos = (
        db.query(func.count(Cargo.id))
        .filter(
            Cargo.status == "available",
            or_(Cargo.expires_at.is_(None), Cargo.expires_at > now),
        )
        .scalar()
        or 0
    )
    return {
        "fleet": fleet,
        "wallet": int(carrier.wallet_balance or 0),
        "revenue": _revenue(db, carrier.id),
        "active_trips": active_trips,
        "completed_trips": completed_trips,
        "available_cargos": available_cargos,
    }


def list_trips(
    db: Session, carrier: User, *, status: str | None = None
) -> list[tuple[Booking, Cargo]]:
    query = (
        db.query(Booking, Cargo)
        .join(Cargo, Cargo.id == Booking.cargo_id)
        .filter(Booking.driver_id == carrier.id)
    )
    if status in TRIP_STATUS_LABELS:
        query = query.filter(Booking.status == status)
    return (
        query.order_by(Booking.created_at.desc(), Booking.id.desc())
        .limit(100)
        .all()
    )


def wallet_rows(db: Session, carrier: User) -> list[WalletTransaction]:
    return (
        db.query(WalletTransaction)
        .filter(WalletTransaction.user_id == carrier.id)
        .order_by(WalletTransaction.created_at.desc(), WalletTransaction.id.desc())
        .limit(100)
        .all()
    )


def _jalali_month(moment: datetime) -> tuple[int, int]:
    year, month, _ = _gregorian_to_jalali(moment.year, moment.month, moment.day)
    return year, month


def revenue_report(db: Session, carrier: User, *, months: int = 6) -> dict:
    completed = (
        db.query(Booking, Cargo)
        .join(Cargo, Cargo.id == Booking.cargo_id)
        .filter(Booking.driver_id == carrier.id, Booking.status == "completed")
        .order_by(Booking.created_at.desc(), Booking.id.desc())
        .limit(50)
        .all()
    )
    total = _revenue(db, carrier.id)

    now = datetime.utcnow()
    year, month = _jalali_month(now)
    keys: list[tuple[int, int]] = []
    for _ in range(months):
        keys.append((year, month))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    keys.reverse()

    buckets = {
        key: {"label": JALALI_MONTH_NAMES[key[1] - 1], "amount": 0} for key in keys
    }
    window_start = now - timedelta(days=31 * months + 40)
    rows = (
        db.query(Booking.created_at, Cargo.price)
        .join(Cargo, Cargo.id == Booking.cargo_id)
        .filter(
            Booking.driver_id == carrier.id,
            Booking.status == "completed",
            Booking.created_at >= window_start,
        )
        .all()
    )
    for created_at, price in rows:
        bucket = buckets.get(_jalali_month(created_at))
        if bucket is not None:
            bucket["amount"] += int(price or 0)

    peak = max((bucket["amount"] for bucket in buckets.values()), default=0)
    series = [
        {
            "label": buckets[key]["label"],
            "amount": buckets[key]["amount"],
            "percent": round(buckets[key]["amount"] * 100 / peak) if peak else 0,
        }
        for key in keys
    ]

    return {
        "total": total,
        "average": int(total / len(completed)) if completed else 0,
        "trips": completed,
        "months": series,
    }


def update_profile(
    db: Session, carrier: User, *, company_name: str, representative: str, declared_fleet_size: str
) -> CarrierProfile:
    clean_name = (company_name or "").strip()
    clean_rep = (representative or "").strip()
    if not PROFILE_MIN <= len(clean_name) <= PROFILE_MAX:
        raise InvalidCompanyProfile("نام شرکت باید بین ۲ تا ۲۰۰ کاراکتر باشد.")
    if not REP_MIN <= len(clean_rep) <= REP_MAX:
        raise InvalidCompanyProfile("نام نماینده باید بین ۲ تا ۱۰۰ کاراکتر باشد.")
    try:
        size = int(str(declared_fleet_size or "").strip())
    except (TypeError, ValueError):
        raise InvalidCompanyProfile("تعداد ناوگان اعلام‌شده باید عدد باشد.")
    if not FLEET_SIZE_MIN <= size <= FLEET_SIZE_MAX:
        raise InvalidCompanyProfile("تعداد ناوگان اعلام‌شده باید بین ۱ تا ۱۰۰۰ باشد.")

    profile = company_profile(db, carrier)
    if profile is None:
        profile = CarrierProfile(user_id=carrier.id, company_name=clean_name)
        db.add(profile)

    profile.company_name = clean_name
    profile.declared_fleet_size = size
    profile.updated_at = datetime.utcnow()
    carrier.name = clean_rep

    db.add(
        SystemLog(
            actor_id=carrier.id,
            action="company.profile_updated",
            entity_type="company",
            entity_id=carrier.id,
            message=f"اطلاعات شرکت {clean_name} به‌روزرسانی شد"[:300],
        )
    )
    db.commit()
    db.refresh(profile)
    return profile
