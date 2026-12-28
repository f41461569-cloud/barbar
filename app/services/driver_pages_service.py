"""Driver trips, wallet, profile and reports (SPEC B.4–B.6, PLAN phase 7).

Every query is scoped to ``driver.id``. Two writes exist: completing a trip
(one credit row, guarded by a conditional status update) and requesting a
withdrawal (balance is decremented only if the balance covers the amount).
"""

from __future__ import annotations
from app.services.settings_service import get_setting

import math
import re
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.auth.normalization import TRUCK_TYPES
from app.models import (
    Booking,
    Cargo,
    DriverProfile,
    SystemLog,
    User,
    WalletTransaction,
)
from app.pages.dashboard import _gregorian_to_jalali
from app.services.dashboard_service import JALALI_MONTH_NAMES
from app.services.errors import (
    DuplicateLicense,
    Forbidden,
    InvalidDriverProfile,
    InvalidWithdrawal,
    TripAlreadyCompleted,
    TripNotFound,
)

PAGE_SIZE_MAX = 100
TRIP_TABS = ("active", "completed")
WITHDRAW_MIN = 100_000
NAME_MIN, NAME_MAX = 2, 100
PLATE_MIN, PLATE_MAX = 5, 20
LICENSE_MIN, LICENSE_MAX = 5, 30

TRIP_STATUS_LABELS = {
    "confirmed": "در حال حمل",
    "completed": "تحویل‌شده",
    "cancelled": "لغو‌شده",
}

_SHEBA = re.compile(r"^IR\d{24}$")
_CARD = re.compile(r"^\d{16}$")


def list_trips(
    db: Session,
    driver: User,
    *,
    tab: str = "active",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[Booking, Cargo]], int, dict]:
    tab = tab if tab in TRIP_TABS else "active"
    page = max(page, 1)
    page_size = min(max(page_size, 1), PAGE_SIZE_MAX)

    counts = {
        "active": db.query(func.count(Booking.id))
        .filter(Booking.driver_id == driver.id, Booking.status == "confirmed")
        .scalar()
        or 0,
        "completed": db.query(func.count(Booking.id))
        .filter(Booking.driver_id == driver.id, Booking.status == "completed")
        .scalar()
        or 0,
    }

    query = (
        db.query(Booking, Cargo)
        .join(Cargo, Cargo.id == Booking.cargo_id)
        .filter(
            Booking.driver_id == driver.id,
            Booking.status == "confirmed" if tab == "active" else Booking.status == "completed",
        )
    )
    total = query.count()
    rows = (
        query.order_by(Booking.created_at.desc(), Booking.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total, counts


def complete_trip(db: Session, driver: User, booking_id: int) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise TripNotFound()
    if booking.driver_id != driver.id:
        raise Forbidden()
    if booking.status != "confirmed":
        raise TripAlreadyCompleted()

    cargo = db.get(Cargo, booking.cargo_id) if booking.cargo_id else None
    amount = int(cargo.price or 0) if cargo is not None else 0

    # The conditional update makes a double click a 409, never a double credit.
    claimed = db.execute(
        update(Booking)
        .where(Booking.id == booking_id, Booking.status == "confirmed")
        .values(status="completed")
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise TripAlreadyCompleted()

    if amount > 0:
        db.execute(
            update(User)
            .where(User.id == driver.id)
            .values(wallet_balance=User.wallet_balance + amount)
        )
        db.add(
            WalletTransaction(
                user_id=driver.id,
                booking_id=booking.id,
                tx_type="credit",
                amount=amount,
                description=f"کرایهٔ سفر {cargo.title}"[:300],
                reference=f"TRP-{booking.id}",
                status="completed",
            )
        )

    db.add(
        SystemLog(
            actor_id=driver.id,
            action="booking.completed",
            entity_type="booking",
            entity_id=booking.id,
            message=f"سفر {booking.id} تکمیل شد و {amount:,} تومان به کیف پول واریز شد"[:300],
        )
    )
    db.commit()
    db.refresh(booking)
    return booking


def wallet_summary(db: Session, driver: User) -> dict:
    earned = (
        db.query(func.coalesce(func.sum(WalletTransaction.amount), 0))
        .filter(
            WalletTransaction.user_id == driver.id,
            WalletTransaction.tx_type == "credit",
            WalletTransaction.status != "failed",
        )
        .scalar()
        or 0
    )
    withdrawn = (
        db.query(func.coalesce(func.sum(WalletTransaction.amount), 0))
        .filter(
            WalletTransaction.user_id == driver.id,
            WalletTransaction.tx_type == "withdraw",
            WalletTransaction.status == "completed",
        )
        .scalar()
        or 0
    )
    pending = (
        db.query(func.coalesce(func.sum(WalletTransaction.amount), 0))
        .filter(
            WalletTransaction.user_id == driver.id,
            WalletTransaction.tx_type == "withdraw",
            WalletTransaction.status == "pending",
        )
        .scalar()
        or 0
    )
    return {
        "balance": int(driver.wallet_balance or 0),
        "earned": int(earned),
        "withdrawn": int(withdrawn),
        "pending": int(pending),
    }


def wallet_entries(db: Session, driver: User) -> list[WalletTransaction]:
    return (
        db.query(WalletTransaction)
        .filter(WalletTransaction.user_id == driver.id)
        .order_by(WalletTransaction.created_at.desc(), WalletTransaction.id.desc())
        .limit(100)
        .all()
    )


def _valid_destination(value: str) -> bool:
    clean = (value or "").strip().upper().replace(" ", "").replace("-", "")
    return bool(_SHEBA.match(clean) or _CARD.match(clean))


def withdraw(
    db: Session, driver: User, *, amount: str, destination: str
) -> WalletTransaction:
    try:
        value = int(str(amount or "").strip().replace(",", ""))
    except (TypeError, ValueError):
        raise InvalidWithdrawal("مبلغ تسویه باید عدد صحیح باشد.")
    min_withdraw = get_setting(db, "min_withdraw_toman")
    if value < min_withdraw:
        raise InvalidWithdrawal(f"حداقل مبلغ تسویه {min_withdraw:,} تومان است.")
    if not _valid_destination(destination):
        raise InvalidWithdrawal(
            "شماره شبا باید IR و ۲۴ رقم باشد یا شماره کارت ۱۶ رقمی."
        )

    clean_destination = (
        (destination or "").strip().upper().replace(" ", "").replace("-", "")
    )
    masked = f"{clean_destination[:6]}…{clean_destination[-4:]}"

    # Decrement only when the balance covers it: never a negative wallet.
    claimed = db.execute(
        update(User)
        .where(User.id == driver.id, User.wallet_balance >= value)
        .values(wallet_balance=User.wallet_balance - value)
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise InvalidWithdrawal("مبلغ درخواستی بیشتر از موجودی کیف پول است.")

    entry = WalletTransaction(
        user_id=driver.id,
        tx_type="withdraw",
        amount=value,
        description=f"درخواست تسویه به {masked}"[:300],
        reference=f"WD-{uuid.uuid4().hex[:10].upper()}",
        status="pending",
    )
    db.add(entry)
    db.add(
        SystemLog(
            actor_id=driver.id,
            action="wallet.withdrawal_requested",
            entity_type="wallet_transaction",
            entity_id=None,
            message=f"درخواست تسویهٔ {value:,} تومان ثبت شد"[:300],
        )
    )
    db.commit()
    db.refresh(entry)
    return entry


def profile_data(db: Session, driver: User) -> dict:
    profile = db.get(DriverProfile, driver.id)
    return {
        "full_name": driver.name,
        "national_id": driver.national_id or "—",
        "license_number": driver.license_number or (profile.license_number if profile else "") or "",
        "plate_number": driver.plate_number or (profile.plate_number if profile else "") or "",
        "truck_type": driver.truck_type or (profile.truck_type if profile else "") or "",
        "created": driver.created_at,
    }


def update_profile(
    db: Session,
    driver: User,
    *,
    full_name: str,
    truck_type: str,
    plate_number: str,
    license_number: str,
) -> None:
    clean_name = (full_name or "").strip()
    if not NAME_MIN <= len(clean_name) <= NAME_MAX:
        raise InvalidDriverProfile("نام کامل باید بین ۲ تا ۱۰۰ کاراکتر باشد.")

    clean_truck = (truck_type or "").strip().lower()
    if clean_truck not in TRUCK_TYPES:
        raise InvalidDriverProfile("نوع خودرو معتبر نیست.")

    clean_plate = (plate_number or "").strip()
    if not PLATE_MIN <= len(clean_plate) <= PLATE_MAX:
        raise InvalidDriverProfile("شماره پلاک باید بین ۵ تا ۲۰ کاراکتر باشد.")

    clean_license = (license_number or "").strip()
    if not LICENSE_MIN <= len(clean_license) <= LICENSE_MAX:
        raise InvalidDriverProfile("شماره گواهینامه باید بین ۵ تا ۳۰ کاراکتر باشد.")

    clash = (
        db.query(User)
        .filter(User.license_number == clean_license, User.id != driver.id)
        .one_or_none()
    )
    if clash is not None:
        raise DuplicateLicense()

    driver.name = clean_name
    driver.truck_type = clean_truck
    driver.plate_number = clean_plate
    driver.license_number = clean_license

    profile = db.get(DriverProfile, driver.id)
    if profile is None:
        profile = DriverProfile(user_id=driver.id)
        db.add(profile)
    profile.truck_type = clean_truck
    profile.plate_number = clean_plate
    profile.license_number = clean_license
    profile.national_id = driver.national_id
    profile.updated_at = datetime.utcnow()

    db.add(
        SystemLog(
            actor_id=driver.id,
            action="driver.profile_updated",
            entity_type="driver",
            entity_id=driver.id,
            message=f"پروفایل راننده {clean_name} به‌روزرسانی شد"[:300],
        )
    )
    db.commit()


def _jalali_month(moment: datetime) -> tuple[int, int]:
    year, month, _ = _gregorian_to_jalali(moment.year, moment.month, moment.day)
    return year, month


def report(db: Session, driver: User, *, months: int = 6) -> dict:
    completed = (
        db.query(Booking, Cargo)
        .join(Cargo, Cargo.id == Booking.cargo_id)
        .filter(Booking.driver_id == driver.id, Booking.status == "completed")
        .all()
    )
    revenue = sum(int(cargo.price or 0) for _, cargo in completed)
    tonnage = sum(float(cargo.weight_kg or 0) for _, cargo in completed)
    trips = len(completed)

    routes: dict[tuple[str, str], dict] = {}
    for _, cargo in completed:
        key = (cargo.origin, cargo.destination)
        bucket = routes.setdefault(key, {"origin": cargo.origin, "destination": cargo.destination, "count": 0, "revenue": 0})
        bucket["count"] += 1
        bucket["revenue"] += int(cargo.price or 0)
    top_routes = sorted(routes.values(), key=lambda row: (row["count"], row["revenue"]), reverse=True)[:5]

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
        key: {"label": JALALI_MONTH_NAMES[key[1] - 1], "trips": 0, "revenue": 0}
        for key in keys
    }
    window_start = now - timedelta(days=31 * months + 40)
    for booking, cargo in completed:
        created_at = booking.created_at or now
        if created_at < window_start:
            continue
        bucket = buckets.get(_jalali_month(created_at))
        if bucket is None:
            continue
        bucket["trips"] += 1
        bucket["revenue"] += int(cargo.price or 0)

    peak = max((bucket["revenue"] for bucket in buckets.values()), default=0)
    series = [
        {
            "label": buckets[key]["label"],
            "trips": buckets[key]["trips"],
            "revenue": buckets[key]["revenue"],
            "percent": round(buckets[key]["revenue"] * 100 / peak) if peak else 0,
        }
        for key in keys
    ]

    max_route = max((row["count"] for row in top_routes), default=0)
    for row in top_routes:
        row["percent"] = round(row["count"] * 100 / max_route) if max_route else 0

    return {
        "revenue": revenue,
        "trips": trips,
        "tonnage": int(round(tonnage)),
        "average": int(revenue / trips) if trips else 0,
        "months": series,
        "routes": top_routes,
        "empty": trips == 0,
    }
