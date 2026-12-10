"""Driver dashboard v2: formatting helpers and the template context.

Money is formatted from ``Decimal`` (never ``float``) so a balance is displayed exactly
as stored; dates are converted to the Jalali calendar without a new dependency.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import User
from app.pages import render
from app.services.dashboard_service import driver_dashboard

PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
THOUSAND_SEPARATOR = "\u066c"  # Arabic thousands separator, used in Persian numerals

_GREGORIAN_DAYS_IN_MONTH = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)


def to_persian(value) -> str:
    """Render digits (and any Latin digits inside) with Persian numerals."""

    return str(value).translate(PERSIAN_DIGITS)


def format_toman(value) -> str:
    """Whole Toman with grouped Persian digits, e.g. ``۱۲٬۵۰۰٬۰۰۰ تومان``."""

    try:
        amount = int(Decimal(str(value)))
    except (InvalidOperation, ValueError, TypeError):
        amount = 0
    grouped = f"{amount:,}".replace(",", THOUSAND_SEPARATOR)
    return f"{to_persian(grouped)} تومان"


def format_number(value) -> str:
    return to_persian(int(value))


def _gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Civil Gregorian date → Jalali (jalaali algorithm, valid 1800–2256)."""

    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355_666
        + 365 * gy
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
        + gd
        + _GREGORIAN_DAYS_IN_MONTH[gm - 1]
    )

    jy = -1595 + 33 * (days // 12_053)
    days %= 12_053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365

    if days < 186:
        jm = 1 + days // 31
        jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30
        jd = 1 + (days - 186) % 30
    return jy, jm, jd


def format_jalali(value: datetime) -> str:
    jy, jm, jd = _gregorian_to_jalali(value.year, value.month, value.day)
    return to_persian(f"{jy:04d}/{jm:02d}/{jd:02d}")


def initials(name: str) -> str:
    words = [word for word in (name or "").split() if word]
    if not words:
        return "؟"
    if len(words) == 1:
        return words[0][0]
    return words[0][0] + words[1][0]


def driver_dashboard_context(user: User, db: Session) -> dict:
    summary = driver_dashboard(db, driver_id=user.id)

    trip = None
    if summary.current_trip is not None:
        current = summary.current_trip
        trip = {
            "title": current.title,
            "origin": current.origin,
            "destination": current.destination,
            "weight": f"{format_number(round(current.weight_kg))} کیلوگرم",
            "date": format_jalali(current.created_at),
            "price": format_toman(current.price),
            "status_label": "در حال حمل",
        }

    attention = summary.attention_count
    return {
        "wallet_balance": format_toman(summary.wallet_balance),
        "initials": initials(user.name),
        "attention_count": attention,
        "attention_count_fa": to_persian(attention),
        "bell_label": (
            f"اعلان‌ها؛ {to_persian(attention)} مورد در انتظار"
            if attention
            else "اعلان‌ها"
        ),
        "stats": {
            "available": format_number(summary.available_cargos),
            "active": format_number(summary.active_trips),
            "completed": format_number(summary.completed_cargos),
        },
        "current_trip": trip,
    }


def render_driver_dashboard(request: Request, user: User, db: Session):
    return render(
        request,
        "driver/dashboard.html",
        user,
        # Shared bottom nav (SPEC-cargo-list-v2 D9).
        active_nav="home",
        **driver_dashboard_context(user, db),
    )
