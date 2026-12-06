"""Admin dashboard v2: formatting helpers and the template context (SPEC §10.3).

The page is read-only. Every number comes from one ``admin_dashboard()`` call; this
module only formats it. Formatters are reused from the driver/shipper dashboards so
the three screens print money, digits, dates and chips identically.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import Request
from sqlalchemy.orm import Session

from app.config import settings
from app.models import User
from app.pages import render
from app.pages.dashboard import (
    format_jalali,
    format_number,
    format_toman,
    initials,
    to_persian,
)
from app.services.dashboard_service import (
    GROWTH_WINDOW_DAYS,
    TEHRAN_OFFSET,
    TEHRAN_TZ,
    admin_dashboard,
)

# SPEC D8: machine action codes -> Persian labels; unknown codes render escaped as-is.
ACTION_LABELS = {
    "document.approved": "تأیید مدرک",
    "document.rejected": "رد مدرک",
    "user.registered": "ثبت‌نام کاربر",
    "cargo.created": "ثبت بار",
    "booking.completed": "تکمیل سفر",
    "complaint.created": "ثبت شکایت",
}

ENTITY_LABELS = {
    "driver": "راننده",
    "user": "کاربر",
    "cargo": "بار",
    "booking": "سرویس",
    "complaint": "شکایت",
    "document": "مدرک",
}

SYSTEM_ACTOR = "سامانه"

GROWTH_CHIP_CLASSES = {
    "up": "border-emerald-200 bg-emerald-50 text-emerald-700",
    "down": "border-red-200 bg-red-50 text-red-700",
    "flat": "border-slate-200 bg-slate-50 text-slate-500",
    "unavailable": "border-slate-200 bg-slate-50 text-slate-500",
}

DONUT_ORDER = ("active", "inactive", "pending")
DONUT_LABELS = {"active": "فعال", "inactive": "غیرفعال", "pending": "در انتظار"}
DONUT_COLORS = {"active": "#10b981", "inactive": "#94a3b8", "pending": "#f59e0b"}
DONUT_RADIUS = 42
DONUT_CIRCUMFERENCE = 2 * math.pi * DONUT_RADIUS

CARD_LABELS = {
    "income": ("درآمد کل سیستم", "ارزش ناخالص بارهای تحویل‌شده"),
    "total_cargos": ("کل بارها", "همه وضعیت‌ها"),
    "active_drivers": ("رانندگان فعال", "تأییدشده"),
    "shippers": ("صاحبان بار", "ثبت‌نام‌شده"),
}

BADGE_CAP = 9


def _now_tehran() -> datetime:
    """The page clock; tests pin it to render a specific window."""

    return datetime.now(TEHRAN_TZ)


def _local(now: datetime) -> datetime:
    """Naive Tehran wall clock of ``now`` (aware or naive)."""

    if now.tzinfo is not None:
        return now.astimezone(TEHRAN_TZ).replace(tzinfo=None)
    return now


def _bar_percent(value, maximum) -> int:
    """Integer bar height; a non-zero bar is always visible (SPEC D5)."""

    if value <= 0 or maximum <= 0:
        return 0
    return max(4, round(value / maximum * 100))


def _round_half_up(value) -> int:
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def badge_text(count: int) -> str:
    """Badge label; empty at zero, capped at «۹+» above nine (SPEC §8)."""

    if count <= 0:
        return ""
    if count > BADGE_CAP:
        return f"{to_persian(BADGE_CAP)}+"
    return to_persian(count)


def growth_chip(growth) -> dict:
    """Render data for one card's growth chip (SPEC D4)."""

    classes = GROWTH_CHIP_CLASSES[growth.direction]
    window = to_persian(GROWTH_WINDOW_DAYS)

    if growth.direction == "unavailable":
        return {
            "direction": "unavailable",
            "text": "بدون مقایسه",
            "arrow": "",
            "sr": "داده تاریخی برای مقایسه ثبت نشده است",
            "current": None,
            "previous": None,
            "classes": classes,
        }

    if growth.percent is None:
        # 0 -> 0: a real, unchanged window.
        return {
            "direction": "flat",
            "text": "بدون تغییر",
            "arrow": "",
            "sr": f"نسبت به {window} روز قبل: بدون تغییر",
            "current": growth.current,
            "previous": growth.previous,
            "classes": classes,
        }

    percent = abs(growth.percent)
    up = growth.direction == "up"
    return {
        "direction": growth.direction,
        "text": f"{to_persian(percent)}٪{'+' if up else '−'}",
        "arrow": "↗" if up else "↘",
        "sr": (
            f"نسبت به {window} روز قبل: {to_persian(percent)}٪ "
            f"{'افزایش' if up else 'کاهش'}"
        ),
        "current": growth.current,
        "previous": growth.previous,
        "classes": classes,
    }


def sparkline_bars(values) -> list[int]:
    """Integer bar heights for a six-bucket sparkline (SPEC D5)."""

    values = list(values or ())
    maximum = max(values) if values else 0
    if maximum <= 0:
        return [0 for _ in values]
    return [
        _bar_percent(value, maximum) if value > 0 else 0 for value in values
    ]


def donut_segments(status_split) -> list[dict]:
    """Three stroked arcs that always sum to the circumference (SPEC D7)."""

    total = status_split.total
    counts = {
        "active": status_split.active,
        "inactive": status_split.inactive,
        "pending": status_split.pending,
    }
    segments = []
    offset = 0.0
    for key in DONUT_ORDER:
        count = counts[key]
        share = (count / total) if total else 0.0
        length = DONUT_CIRCUMFERENCE * share
        segments.append(
            {
                "key": key,
                "label": DONUT_LABELS[key],
                "color": DONUT_COLORS[key],
                "count": format_number(count),
                "percent": to_persian(_round_half_up(share * 100)),
                "dash": f"{round(length, 2)} {round(DONUT_CIRCUMFERENCE - length, 2)}",
                "offset": round(offset, 2),
            }
        )
        offset += length
    return segments


def relative_time(value: datetime, now: datetime) -> str:
    """Persian relative time of a naive-UTC ``value`` against ``now`` (SPEC D8)."""

    moment = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    current = now if now.tzinfo is not None else now.replace(tzinfo=TEHRAN_TZ)
    delta = (current - moment).total_seconds()

    if delta < 60:
        return "همین حالا"
    if delta < 3600:
        return f"{to_persian(int(delta // 60))} دقیقه پیش"
    if delta < 86_400:
        return f"{to_persian(int(delta // 3600))} ساعت پیش"
    if delta < 30 * 86_400:
        return f"{to_persian(int(delta // 86_400))} روز پیش"

    local = (
        value + TEHRAN_OFFSET
        if value.tzinfo is None
        else value.astimezone(TEHRAN_TZ)
    )
    return format_jalali(local.replace(tzinfo=None))


def action_label(action: str) -> str:
    return ACTION_LABELS.get(action, action)


def entity_label(entity_type: str | None) -> str:
    if not entity_type:
        return ""
    return ENTITY_LABELS.get(entity_type, entity_type)


def admin_dashboard_context(
    user: User, db: Session, *, now: datetime | None = None
) -> dict:
    current = now or _now_tehran()
    summary = admin_dashboard(db, now=current)

    values = {
        "income": format_toman(summary.stats.income),
        "total_cargos": format_number(summary.stats.total_cargos),
        "active_drivers": format_number(summary.stats.active_drivers),
        "shippers": format_number(summary.stats.shippers),
    }
    cards = []
    for card in summary.cards:
        label, caption = CARD_LABELS[card.key]
        cards.append(
            {
                "key": card.key,
                "value": values[card.key],
                "label": label,
                "caption": caption,
                "growth": growth_chip(card.growth),
                "sparkline": (
                    None
                    if card.sparkline is None
                    else sparkline_bars(card.sparkline)
                ),
            }
        )

    max_month = max(
        [point.bookings for point in summary.months]
        + [point.users for point in summary.months],
        default=0,
    )
    month_rows = [
        {
            "label": point.label,
            "year": to_persian(point.year),
            "bookings": format_number(point.bookings),
            "users": format_number(point.users),
            "bookings_pct": _bar_percent(point.bookings, max_month),
            "users_pct": _bar_percent(point.users, max_month),
        }
        for point in summary.months
    ]
    total_bookings = sum(point.bookings for point in summary.months)
    total_users = sum(point.users for point in summary.months)

    split = summary.status_split
    segments = donut_segments(split)
    activities = [
        {
            "id": row.id,
            "action": action_label(row.action),
            "entity": entity_label(row.entity_type),
            "actor": row.actor or SYSTEM_ACTOR,
            "message": row.message,
            "relative": relative_time(row.created_at, current),
            "iso": row.created_at.isoformat(),
        }
        for row in summary.activities
    ]

    pending = summary.pending_documents
    open_complaints = summary.open_complaints
    local_now = _local(current)

    return {
        "initials": initials(user.name),
        "header": {
            "messages_count": open_complaints,
            "messages_badge": badge_text(open_complaints),
            "messages_hidden": open_complaints == 0,
            "messages_label": (
                "پیام‌های کاربران"
                if open_complaints == 0
                else f"پیام‌های کاربران: {to_persian(open_complaints)} شکایت باز"
            ),
            "pending_count": pending,
            "pending_badge": badge_text(pending),
            "bell_hidden": pending == 0,
            "bell_label": (
                "اعلان‌ها"
                if pending == 0
                else f"اعلان‌ها: {to_persian(pending)} مدرک در انتظار بررسی"
            ),
        },
        "stats": values,
        "cards": cards,
        "months": {
            "rows": month_rows,
            "empty": total_bookings == 0 and total_users == 0,
            "total_bookings": format_number(total_bookings),
            "total_users": format_number(total_users),
        },
        "donut": {
            "segments": segments,
            "total": format_number(split.total),
            "empty": split.total == 0,
            "radius": DONUT_RADIUS,
            "circumference": round(DONUT_CIRCUMFERENCE, 2),
            "sr_items": [
                f"{segment['label']}: {segment['count']} کاربر، "
                f"{segment['percent']}٪"
                for segment in segments
            ],
        },
        "activities": {"rows": activities, "empty": not activities},
        "quick": {
            "pending_count": pending,
            "pending_count_fa": to_persian(pending),
            "badge_hidden": pending == 0,
        },
        "footer": {
            "version": to_persian(settings.APP_VERSION),
            "date": format_jalali(local_now),
            "time": to_persian(local_now.strftime("%H:%M")),
        },
    }


def render_admin_dashboard(
    request: Request, user: User, db: Session, *, now: datetime | None = None
):
    return render(
        request,
        "admin/dashboard.html",
        user,
        **admin_dashboard_context(user, db, now=now),
    )
