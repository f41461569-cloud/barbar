"""Driver dashboard v2 reads (SPEC-dashboard-v2 §10, ADR 008).

One request, one session: the wallet balance, three counts, the attention count and
the latest confirmed trip. Read-only; nothing here mutates the wallet or a booking.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.models import (
    Booking,
    Cargo,
    Complaint,
    DriverDocument,
    SystemLog,
    User,
    UserRole,
)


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


# --------------------------------------------------------------------------- #
# Admin dashboard v2 (SPEC-admin-dashboard-v2 D4–D8, ADR 011)
# --------------------------------------------------------------------------- #

# Iran has had no DST since 2022; a fixed offset avoids the missing tzdata here.
TEHRAN_OFFSET = timedelta(hours=3, minutes=30)
TEHRAN_TZ = timezone(TEHRAN_OFFSET)

JALALI_MONTH_NAMES = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)

GROWTH_WINDOW_DAYS = 30
MONTH_WINDOW = 6
# Lower bound for the two six-month range queries. Bucketing happens in Python by
# Jalali month (SQLite and PostgreSQL have different date functions), so this bound
# only has to be wide enough to contain every one of the six buckets.
MONTH_LOOKBACK_DAYS = 210


@dataclass(frozen=True)
class Growth:
    """Trailing-30-day change of a statistic (SPEC D4).

    ``percent`` is ``None`` when the metric has no history source or the previous
    window is zero; ``direction`` then says ``unavailable`` (or ``flat`` for 0 -> 0).
    """

    current: int
    previous: int
    percent: int | None
    direction: str


@dataclass(frozen=True)
class StatCard:
    key: str
    growth: Growth
    sparkline: tuple[int, ...] | None


@dataclass(frozen=True)
class MonthPoint:
    label: str
    year: int
    month: int
    bookings: int
    users: int


@dataclass(frozen=True)
class StatusSplit:
    active: int
    inactive: int
    pending: int
    total: int


@dataclass(frozen=True)
class ActivityRow:
    id: int
    action: str
    entity_type: str | None
    actor: str | None
    message: str | None
    created_at: datetime


@dataclass(frozen=True)
class AdminStats:
    income: Decimal
    total_cargos: int
    active_drivers: int
    shippers: int
    users_by_role: dict[str, int]


@dataclass(frozen=True)
class ComplaintRow:
    id: int
    subject: str
    severity: str
    created_at: datetime
    complainant: str | None


@dataclass(frozen=True)
class AdminRecentCargo:
    id: int
    title: str
    origin: str
    destination: str
    weight_kg: float
    price: float
    shipper_name: str
    bucket: str


@dataclass(frozen=True)
class AdminDashboardSummary:
    stats: AdminStats
    pending_documents: int
    cards: list[StatCard]
    months: list[MonthPoint]
    status_split: StatusSplit
    activities: list[ActivityRow]
    open_complaints: int
    complaints: list[ComplaintRow]
    recent_cargos: list[AdminRecentCargo]


def _naive_utc(value: datetime) -> datetime:
    """Naive-UTC instant of a timestamp (naive values are assumed Tehran wall time)."""

    local = value if value.tzinfo is not None else value.replace(tzinfo=TEHRAN_TZ)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def _jalali_month(value: datetime) -> tuple[int, int]:
    """Jalali (year, month) of a naive-UTC instant, in Tehran.

    The converter is imported lazily: ``app.pages.dashboard`` imports this module.
    """

    from app.pages.dashboard import _gregorian_to_jalali

    local = value + TEHRAN_OFFSET
    year, month, _ = _gregorian_to_jalali(local.year, local.month, local.day)
    return year, month


def _month_keys(now_utc: datetime) -> list[tuple[int, int]]:
    """The current Jalali month and the five before it, oldest first."""

    year, month = _jalali_month(now_utc)
    keys: list[tuple[int, int]] = []
    for _ in range(MONTH_WINDOW):
        keys.append((year, month))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    keys.reverse()
    return keys


def _percent_change(current: int, previous: int) -> int:
    change = Decimal(current - previous) * 100 / Decimal(previous)
    return int(change.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _growth(current: int, previous: int) -> Growth:
    """Growth of a real, dated metric; never divides by zero (SPEC D4)."""

    if previous == 0:
        if current == 0:
            return Growth(current=0, previous=0, percent=None, direction="flat")
        return Growth(
            current=current, previous=0, percent=None, direction="unavailable"
        )

    percent = _percent_change(current, previous)
    if percent > 0:
        direction = "up"
    elif percent < 0:
        direction = "down"
    else:
        direction = "flat"
    return Growth(
        current=current, previous=previous, percent=percent, direction=direction
    )


def _unavailable_growth() -> Growth:
    """A metric without period history (income, total cargos)."""

    return Growth(current=0, previous=0, percent=None, direction="unavailable")


def admin_dashboard(
    db: Session, *, now: datetime | None = None
) -> AdminDashboardSummary:
    """Global aggregates, growth, six Jalali months, user status and the feed.

    Read-only and bounded: one query per series/segment, bucketing in Python, no
    per-row lookup and no ``SELECT *``. ``now`` is injectable so tests can pin the
    30-day windows, the six-month window and the relative times.
    """

    local_now = now if now is not None else datetime.now(TEHRAN_TZ)
    now_utc = _naive_utc(local_now)
    current_start = now_utc - timedelta(days=GROWTH_WINDOW_DAYS)
    previous_start = current_start - timedelta(days=GROWTH_WINDOW_DAYS)
    month_keys = _month_keys(now_utc)
    month_index = {key: index for index, key in enumerate(month_keys)}
    months_start = now_utc - timedelta(days=MONTH_LOOKBACK_DAYS)

    role_rows = db.execute(
        select(User.role, func.count()).group_by(User.role)
    ).all()
    users_by_role: dict[str, int] = {}
    for role, count in role_rows:
        key = role.value if hasattr(role, "value") else str(role)
        users_by_role[key] = int(count)

    total_cargos = db.scalar(select(func.count()).select_from(Cargo)) or 0

    delivered = _delivered_booking()
    income = db.scalar(
        select(func.coalesce(func.sum(Cargo.price), 0)).where(delivered)
    )

    # Verified drivers and their verification instant (ADR 006: reviewed_at).
    verified_rows = db.execute(
        select(
            DriverDocument.driver_id,
            func.max(DriverDocument.reviewed_at),
        )
        .where(DriverDocument.status == "approved")
        .group_by(DriverDocument.driver_id)
        .having(func.count(func.distinct(DriverDocument.doc_type)) == 2)
    ).all()
    active_drivers = len(verified_rows)
    verification_instants = [
        row[1] for row in verified_rows if row[1] is not None
    ]

    pending_documents = (
        db.scalar(
            select(func.count())
            .select_from(DriverDocument)
            .where(DriverDocument.status == "pending")
        )
        or 0
    )

    open_complaints = (
        db.scalar(
            select(func.count())
            .select_from(Complaint)
            .where(Complaint.status == "open")
        )
        or 0
    )

    # D7 precedence: inactive -> pending (pending document) -> active. The three
    # segments always partition the user table.
    pending_document = (
        select(DriverDocument.id)
        .where(
            DriverDocument.driver_id == User.id,
            DriverDocument.status == "pending",
        )
        .exists()
    )
    status_row = db.execute(
        select(
            func.count(),
            func.count(case((User.is_active.is_(False), 1))),
            func.count(case((and_(User.is_active.is_(True), pending_document), 1))),
        )
    ).one()
    total_users = int(status_row[0])
    inactive_users = int(status_row[1])
    pending_users = int(status_row[2])
    status_split = StatusSplit(
        active=total_users - inactive_users - pending_users,
        inactive=inactive_users,
        pending=pending_users,
        total=total_users,
    )

    # Six-month series: one bounded range query per source, bucketed in Python.
    bookings_per_month = [0] * MONTH_WINDOW
    users_per_month = [0] * MONTH_WINDOW
    shippers_per_month = [0] * MONTH_WINDOW
    drivers_per_month = [0] * MONTH_WINDOW

    booking_dates = db.scalars(
        select(Booking.created_at).where(Booking.created_at >= months_start)
    ).all()
    for created_at in booking_dates:
        index = month_index.get(_jalali_month(created_at))
        if index is not None:
            bookings_per_month[index] += 1

    user_rows = db.execute(
        select(User.created_at, User.role).where(User.created_at >= months_start)
    ).all()
    for created_at, role in user_rows:
        index = month_index.get(_jalali_month(created_at))
        if index is None:
            continue
        users_per_month[index] += 1
        if role == UserRole.SHIPPER:
            shippers_per_month[index] += 1

    for instant in verification_instants:
        index = month_index.get(_jalali_month(instant))
        if index is not None:
            drivers_per_month[index] += 1

    months = [
        MonthPoint(
            label=JALALI_MONTH_NAMES[month - 1],
            year=year,
            month=month,
            bookings=bookings_per_month[index],
            users=users_per_month[index],
        )
        for index, (year, month) in enumerate(month_keys)
    ]

    # Growth: only the two metrics with a real date source (SPEC D4).
    shipper_current = (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(
                User.role == UserRole.SHIPPER,
                User.created_at >= current_start,
                User.created_at < now_utc,
            )
        )
        or 0
    )
    shipper_previous = (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(
                User.role == UserRole.SHIPPER,
                User.created_at >= previous_start,
                User.created_at < current_start,
            )
        )
        or 0
    )

    driver_current = sum(
        1 for instant in verification_instants if current_start <= instant < now_utc
    )
    driver_previous = sum(
        1
        for instant in verification_instants
        if previous_start <= instant < current_start
    )

    cards = [
        StatCard(key="income", growth=_unavailable_growth(), sparkline=None),
        StatCard(key="total_cargos", growth=_unavailable_growth(), sparkline=None),
        StatCard(
            key="active_drivers",
            growth=_growth(driver_current, driver_previous),
            sparkline=tuple(drivers_per_month),
        ),
        StatCard(
            key="shippers",
            growth=_growth(shipper_current, shipper_previous),
            sparkline=tuple(shippers_per_month),
        ),
    ]

    activity_rows = db.execute(
        select(
            SystemLog.id,
            SystemLog.action,
            SystemLog.entity_type,
            SystemLog.message,
            SystemLog.created_at,
            User.name,
        )
        .outerjoin(User, User.id == SystemLog.actor_id)
        .order_by(SystemLog.created_at.desc(), SystemLog.id.desc())
        .limit(5)
    ).all()

    complaint_rows = db.execute(
        select(
            Complaint.id,
            Complaint.subject,
            Complaint.severity,
            Complaint.created_at,
            User.name,
        )
        .outerjoin(User, User.id == Complaint.user_id)
        .order_by(Complaint.created_at.desc(), Complaint.id.desc())
        .limit(5)
    ).all()

    in_transit = and_(Cargo.status == "booked", ~delivered)
    delivered_row = and_(Cargo.status == "booked", delivered)
    bucket = case(
        (Cargo.status == "available", "waiting"),
        (delivered_row, "delivered"),
        (in_transit, "in_transit"),
        else_="cancelled",
    )
    cargo_rows = db.execute(
        select(
            Cargo.id,
            Cargo.title,
            Cargo.origin,
            Cargo.destination,
            Cargo.weight_kg,
            Cargo.price,
            User.name,
            bucket.label("bucket"),
        )
        .join(User, User.id == Cargo.shipper_id)
        .order_by(Cargo.id.desc())
        .limit(5)
    ).all()

    return AdminDashboardSummary(
        stats=AdminStats(
            income=Decimal(str(income or 0)),
            total_cargos=int(total_cargos),
            active_drivers=int(active_drivers),
            shippers=int(users_by_role.get("shipper", 0)),
            users_by_role=users_by_role,
        ),
        pending_documents=int(pending_documents),
        cards=cards,
        months=months,
        status_split=status_split,
        activities=[
            ActivityRow(
                id=row[0],
                action=row[1],
                entity_type=row[2],
                message=row[3],
                created_at=row[4],
                actor=row[5],
            )
            for row in activity_rows
        ],
        open_complaints=int(open_complaints),
        complaints=[
            ComplaintRow(
                id=row[0],
                subject=row[1],
                severity=row[2],
                created_at=row[3],
                complainant=row[4],
            )
            for row in complaint_rows
        ],
        recent_cargos=[
            AdminRecentCargo(
                id=row[0],
                title=row[1],
                origin=row[2],
                destination=row[3],
                weight_kg=float(row[4]),
                price=float(row[5]),
                shipper_name=row[6],
                bucket=row[7],
            )
            for row in cargo_rows
        ],
    )
