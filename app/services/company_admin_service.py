"""Admin carrier-company list, status and registration number (SPEC A.5)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    Booking,
    Cargo,
    CarrierProfile,
    FleetVehicle,
    SystemLog,
    User,
    UserRole,
    UserSession,
)
from app.services.errors import (
    CompanyNotFound,
    DuplicateRegNumber,
    InvalidRegNumber,
    InvalidStatusReason,
)

PAGE_SIZE_MAX = 100
REG_MIN, REG_MAX = 3, 50
REASON_MIN, REASON_MAX = 3, 500


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def stats(db: Session) -> dict:
    total = (
        db.query(func.count(User.id))
        .filter(User.role == UserRole.CARRIER)
        .scalar()
        or 0
    )
    vehicles = db.query(func.count(FleetVehicle.id)).scalar() or 0
    on_trip = (
        db.query(func.count(FleetVehicle.id))
        .filter(FleetVehicle.status == "on_trip")
        .scalar()
        or 0
    )
    income = (
        db.query(func.coalesce(func.sum(Cargo.price), 0))
        .join(Booking, Booking.cargo_id == Cargo.id)
        .join(User, User.id == Booking.driver_id)
        .filter(Booking.status == "completed", User.role == UserRole.CARRIER)
        .scalar()
        or 0
    )
    return {
        "total": total,
        "vehicles": vehicles,
        "on_trip": on_trip,
        "income": int(income),
    }


def list_companies(
    db: Session,
    *,
    q: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    page = max(page, 1)
    page_size = min(max(page_size, 1), PAGE_SIZE_MAX)

    query = (
        db.query(User)
        .outerjoin(CarrierProfile, CarrierProfile.user_id == User.id)
        .filter(User.role == UserRole.CARRIER)
    )

    text = (q or "").strip()
    if text:
        like = f"%{text}%"
        query = query.filter(
            CarrierProfile.company_name.ilike(like)
            | CarrierProfile.company_reg_number.ilike(like)
            | User.name.ilike(like)
        )
    if status == "active":
        query = query.filter(User.is_active.is_(True))
    elif status == "inactive":
        query = query.filter(User.is_active.is_(False))

    total = query.count()
    users = (
        query.order_by(User.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    ids = [user.id for user in users]
    fleet: dict[int, dict[str, int]] = {}
    completed: dict[int, int] = {}
    if ids:
        for carrier_id, vehicle_status, count in (
            db.query(FleetVehicle.carrier_id, FleetVehicle.status, func.count(FleetVehicle.id))
            .filter(FleetVehicle.carrier_id.in_(ids))
            .group_by(FleetVehicle.carrier_id, FleetVehicle.status)
            .all()
        ):
            bucket = fleet.setdefault(
                carrier_id, {"total": 0, "available": 0, "on_trip": 0, "maintenance": 0}
            )
            bucket["total"] += count
            bucket[vehicle_status] = count
        for carrier_id, count in (
            db.query(Booking.driver_id, func.count(Booking.id))
            .filter(Booking.driver_id.in_(ids), Booking.status == "completed")
            .group_by(Booking.driver_id)
            .all()
        ):
            completed[carrier_id] = count

    profiles = {
        profile.user_id: profile
        for profile in db.query(CarrierProfile)
        .filter(CarrierProfile.user_id.in_(ids or [-1]))
        .all()
    }

    rows = [
        {
            "user": user,
            "profile": profiles.get(user.id),
            "fleet": fleet.get(
                user.id, {"total": 0, "available": 0, "on_trip": 0, "maintenance": 0}
            ),
            "completed_trips": completed.get(user.id, 0),
        }
        for user in users
    ]
    return rows, total


def get_company(db: Session, company_id: int) -> tuple[User, CarrierProfile | None]:
    user = db.get(User, company_id)
    if user is None or user.role != UserRole.CARRIER:
        raise CompanyNotFound()
    profile = (
        db.query(CarrierProfile)
        .filter(CarrierProfile.user_id == company_id)
        .one_or_none()
    )
    return user, profile


def _log(db: Session, *, actor: User, action: str, company: User, message: str) -> None:
    db.add(
        SystemLog(
            actor_id=actor.id,
            action=action,
            entity_type="company",
            entity_id=company.id,
            message=message[:300],
        )
    )


def update_reg_number(
    db: Session, *, company_id: int, value: str, actor: User
) -> CarrierProfile:
    company, profile = get_company(db, company_id)
    clean = (value or "").strip()
    if not REG_MIN <= len(clean) <= REG_MAX:
        raise InvalidRegNumber()

    clash = (
        db.query(CarrierProfile)
        .filter(
            CarrierProfile.company_reg_number == clean,
            CarrierProfile.user_id != company.id,
        )
        .one_or_none()
    )
    if clash is not None:
        raise DuplicateRegNumber()

    if profile is None:
        profile = CarrierProfile(user_id=company.id, company_name=company.name)
        db.add(profile)

    profile.company_reg_number = clean
    profile.updated_at = _now()
    _log(
        db,
        actor=actor,
        action="company.reg_number_updated",
        company=company,
        message=f"شماره پروانه به {clean} تغییر کرد",
    )
    db.commit()
    db.refresh(profile)
    return profile


def set_company_status(
    db: Session, *, company_id: int, is_active: bool, reason: str, actor: User
) -> User:
    company, _ = get_company(db, company_id)
    clean_reason = (reason or "").strip()
    if not REASON_MIN <= len(clean_reason) <= REASON_MAX:
        raise InvalidStatusReason()

    company.is_active = is_active
    if not is_active:
        db.query(UserSession).filter(
            UserSession.user_id == company.id, UserSession.revoked_at.is_(None)
        ).update({UserSession.revoked_at: _now()}, synchronize_session=False)

    _log(
        db,
        actor=actor,
        action="company.status_changed",
        company=company,
        message=f"{'فعال' if is_active else 'مسدود'}: {clean_reason}",
    )
    db.commit()
    db.refresh(company)
    return company
