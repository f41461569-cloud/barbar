"""Admin finance ledger, invoices and report rows (SPEC A.6, ADR 016).

Read model + the single allowed write: settling a pending withdrawal. Ledger
rows are never edited or deleted, so no delete/update helper exists here.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.permissions import ROLE_TITLES
from app.models import (
    Booking,
    Cargo,
    Invoice,
    SystemLog,
    User,
    WalletTransaction,
)
from app.pages.dashboard import _gregorian_to_jalali
from app.services.dashboard_service import JALALI_MONTH_NAMES
from app.services.errors import (
    InvalidDateRange,
    InvalidPayoutReference,
    PayoutAlreadySettled,
    PayoutNotFound,
)

PAGE_SIZE_MAX = 100
REF_MIN, REF_MAX = 8, 50
TX_TYPES = ("credit", "withdraw")
TX_STATUSES = ("pending", "completed", "failed")
INVOICE_STATUSES = ("unpaid", "paid", "cancelled")

TX_TYPE_LABELS = {"credit": "واریز کرایه", "withdraw": "برداشت تسویه"}
TX_STATUS_LABELS = {
    "pending": "در انتظار",
    "completed": "تکمیل‌شده",
    "failed": "ناموفق",
}
INVOICE_STATUS_LABELS = {
    "unpaid": "در انتظار پرداخت",
    "paid": "پرداخت‌شده",
    "cancelled": "لغو‌شده",
}


def _sum(db: Session, column, *conditions) -> int:
    value = db.query(func.coalesce(func.sum(column), 0)).filter(*conditions).scalar()
    return int(value or 0)


def stats(db: Session) -> dict:
    """Four KPI values, every one a direct aggregate of the database."""

    freight = (
        db.query(func.coalesce(func.sum(Cargo.price), 0))
        .join(Booking, Booking.cargo_id == Cargo.id)
        .filter(Booking.status == "completed")
        .scalar()
        or 0
    )
    balance = db.query(func.coalesce(func.sum(User.wallet_balance), 0)).scalar() or 0
    settled = _sum(
        db,
        WalletTransaction.amount,
        WalletTransaction.tx_type == "withdraw",
        WalletTransaction.status == "completed",
    )
    pending = _sum(
        db,
        WalletTransaction.amount,
        WalletTransaction.tx_type == "withdraw",
        WalletTransaction.status == "pending",
    )
    return {
        "freight": int(freight),
        "balance": int(balance),
        "settled": settled,
        "pending": pending,
    }


def _parse_day(value: str | None) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise InvalidDateRange() from exc


def date_bounds(
    date_from: str | None, date_to: str | None
) -> tuple[datetime | None, datetime | None]:
    """Inclusive day range → half-open UTC datetimes. Reversed range is 422."""

    start = _parse_day(date_from)
    end = _parse_day(date_to)
    if start is not None and end is not None and start > end:
        raise InvalidDateRange()
    lower = datetime(start.year, start.month, start.day) if start else None
    upper = (
        datetime(end.year, end.month, end.day) + timedelta(days=1) if end else None
    )
    return lower, upper


def _page(page: int, page_size: int) -> tuple[int, int]:
    return max(page, 1), min(max(page_size, 1), PAGE_SIZE_MAX)


def list_transactions(
    db: Session,
    *,
    q: str | None = None,
    tx_type: str | None = None,
    status: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[WalletTransaction, User]], int]:
    lower, upper = date_bounds(date_from, date_to)
    page, page_size = _page(page, page_size)

    query = db.query(WalletTransaction, User).join(
        User, User.id == WalletTransaction.user_id
    )
    text = (q or "").strip()
    if text:
        like = f"%{text}%"
        query = query.filter(
            User.name.ilike(like)
            | User.phone.ilike(like)
            | WalletTransaction.reference.ilike(like)
            | WalletTransaction.description.ilike(like)
        )
    if tx_type in TX_TYPES:
        query = query.filter(WalletTransaction.tx_type == tx_type)
    if status in TX_STATUSES:
        query = query.filter(WalletTransaction.status == status)
    if lower is not None:
        query = query.filter(WalletTransaction.created_at >= lower)
    if upper is not None:
        query = query.filter(WalletTransaction.created_at < upper)

    total = query.count()
    rows = (
        query.order_by(
            WalletTransaction.created_at.desc(), WalletTransaction.id.desc()
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def list_invoices(
    db: Session,
    *,
    q: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[Invoice, User, Cargo]], int]:
    page, page_size = _page(page, page_size)

    query = (
        db.query(Invoice, User, Cargo)
        .join(User, User.id == Invoice.shipper_id)
        .join(Cargo, Cargo.id == Invoice.cargo_id)
    )
    text = (q or "").strip()
    if text:
        like = f"%{text}%"
        query = query.filter(
            Invoice.invoice_number.ilike(like)
            | Cargo.title.ilike(like)
            | User.name.ilike(like)
        )
    if status in INVOICE_STATUSES:
        query = query.filter(Invoice.status == status)

    total = query.count()
    rows = (
        query.order_by(Invoice.issued_at.desc(), Invoice.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def _jalali_month(moment: datetime) -> tuple[int, int]:
    year, month, _ = _gregorian_to_jalali(moment.year, moment.month, moment.day)
    return year, month


def monthly_series(
    db: Session, *, months: int = 6, now: datetime | None = None
) -> list[dict]:
    """Credit vs withdrawal totals for the last ``months`` Jalali months."""

    now = now or datetime.utcnow()
    year, month = _jalali_month(now)
    keys: list[tuple[int, int]] = []
    for _ in range(months):
        keys.append((year, month))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    keys.reverse()

    buckets = {
        key: {"credit": 0, "withdraw": 0, "label": JALALI_MONTH_NAMES[key[1] - 1]}
        for key in keys
    }
    window_start = now - timedelta(days=31 * months + 40)
    rows = (
        db.query(WalletTransaction.created_at, WalletTransaction.tx_type, WalletTransaction.amount)
        .filter(WalletTransaction.created_at >= window_start)
        .all()
    )
    for created_at, tx_type, amount in rows:
        bucket = buckets.get(_jalali_month(created_at))
        if bucket is None:
            continue
        bucket[tx_type] = bucket.get(tx_type, 0) + int(amount or 0)

    peak = max((max(b["credit"], b["withdraw"]) for b in buckets.values()), default=0)
    series = []
    for key in keys:
        bucket = buckets[key]
        series.append(
            {
                "label": bucket["label"],
                "credit": bucket["credit"],
                "withdraw": bucket["withdraw"],
                "credit_percent": round(bucket["credit"] * 100 / peak) if peak else 0,
                "withdraw_percent": round(bucket["withdraw"] * 100 / peak) if peak else 0,
            }
        )
    return series


def settle_payout(
    db: Session, *, transaction_id: int, reference: str, actor: User
) -> WalletTransaction:
    row = db.get(WalletTransaction, transaction_id)
    if row is None:
        raise PayoutNotFound()
    if row.tx_type != "withdraw" or row.status != "pending":
        raise PayoutAlreadySettled()

    clean = (reference or "").strip()
    if not REF_MIN <= len(clean) <= REF_MAX:
        raise InvalidPayoutReference()

    row.status = "completed"
    row.reference = clean
    db.add(
        SystemLog(
            actor_id=actor.id,
            action="finance.payout_settled",
            entity_type="wallet_transaction",
            entity_id=row.id,
            message=f"تسویهٔ {int(row.amount):,} تومان با مرجع {clean}"[:300],
        )
    )
    db.commit()
    db.refresh(row)
    return row


# --------------------------------------------------------------------------- #
# CSV rows (list of string cells; the page adds the BOM and the writer)
# --------------------------------------------------------------------------- #


def transaction_csv_rows(db: Session) -> list[list[str]]:
    rows = (
        db.query(WalletTransaction, User)
        .join(User, User.id == WalletTransaction.user_id)
        .order_by(WalletTransaction.created_at.desc(), WalletTransaction.id.desc())
        .all()
    )
    return [
        [
            str(tx.id),
            user.name,
            ROLE_TITLES.get(user.role.value, user.role.value),
            TX_TYPE_LABELS.get(tx.tx_type, tx.tx_type),
            str(int(tx.amount)),
            tx.reference or "",
            TX_STATUS_LABELS.get(tx.status, tx.status),
            tx.created_at.strftime("%Y-%m-%d %H:%M") if tx.created_at else "",
        ]
        for tx, user in rows
    ]


def cargo_csv_rows(db: Session) -> list[list[str]]:
    rows = (
        db.query(Cargo, User)
        .join(User, User.id == Cargo.shipper_id)
        .order_by(Cargo.id.desc())
        .all()
    )
    return [
        [
            str(cargo.id),
            cargo.title,
            cargo.origin,
            cargo.destination,
            str(int(cargo.weight_kg or 0)),
            str(int(cargo.price or 0)),
            cargo.status,
            user.name,
            cargo.created_at.strftime("%Y-%m-%d %H:%M") if cargo.created_at else "",
        ]
        for cargo, user in rows
    ]


def activity_csv_rows(db: Session) -> list[list[str]]:
    rows = (
        db.query(SystemLog)
        .order_by(SystemLog.created_at.desc(), SystemLog.id.desc())
        .all()
    )
    return [
        [
            str(log.id),
            log.created_at.strftime("%Y-%m-%d %H:%M") if log.created_at else "",
            str(log.actor_id) if log.actor_id else "",
            log.action,
            log.entity_type or "",
            str(log.entity_id) if log.entity_id else "",
            log.message or "",
        ]
        for log in rows
    ]
