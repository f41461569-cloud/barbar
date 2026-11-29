"""Shipper dashboard v2: formatting and the template context (SPEC-shipper-dashboard).

Money and digits reuse the driver dashboard's formatters so both screens print the same
way. The donut is computed here, from integers, so the template only prints a string and
the page needs no JavaScript.
"""

from __future__ import annotations

from decimal import Decimal

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import User
from app.pages import render
from app.pages.dashboard import (
    THOUSAND_SEPARATOR,
    format_number,
    format_toman,
    initials,
    to_persian,
)
from app.services.dashboard_service import shipper_dashboard

BUCKET_LABELS = {
    "waiting": "در انتظار راننده",
    "in_transit": "در حال حمل",
    "delivered": "تحویل شده",
    "cancelled": "لغو شده",
}

BUCKET_CHIPS = {
    "waiting": "border-slate-200 bg-slate-50 text-slate-700",
    "in_transit": "border-amber-200 bg-amber-50 text-amber-800",
    "delivered": "border-emerald-200 bg-emerald-50 text-emerald-700",
    "cancelled": "border-red-200 bg-red-50 text-red-700",
}

# Clockwise from 12 o'clock, matching SPEC-shipper-dashboard §9.6 / D7.
DONUT_SLICES = (
    ("in_transit", "#0a192f"),
    ("delivered", "#fbbf24"),
    ("waiting", "#94a3b8"),
    ("cancelled", "#e2e8f0"),
)

EMPTY_DONUT = "conic-gradient(#e2e8f0 0deg 360deg)"


def _degrees(value: float) -> str:
    """Trim a float to the shortest CSS number (72.0 → '72', 33.33 → '33.33')."""

    return f"{value:.2f}".rstrip("0").rstrip(".")


def format_weight(value) -> str:
    try:
        amount = int(round(float(value)))
    except (TypeError, ValueError):
        amount = 0
    grouped = f"{amount:,}".replace(",", THOUSAND_SEPARATOR)
    return f"{to_persian(grouped)} کیلوگرم"


def donut_style(counts: dict[str, int]) -> str:
    total = sum(counts.values())
    if total == 0:
        return EMPTY_DONUT

    stops = []
    start = 0.0
    for index, (key, color) in enumerate(DONUT_SLICES):
        if index == len(DONUT_SLICES) - 1:
            end = 360.0
        else:
            end = start + counts.get(key, 0) / total * 360
        stops.append(f"{color} {_degrees(start)}deg {_degrees(end)}deg")
        start = end
    return f"conic-gradient({', '.join(stops)})"


def donut_label(counts: dict[str, int]) -> str:
    parts = [
        f"{BUCKET_LABELS[key]} {to_persian(counts.get(key, 0))}"
        for key, _ in DONUT_SLICES
    ]
    return "توزیع سفارش‌ها: " + "، ".join(parts)


def shipper_dashboard_context(user: User, db: Session) -> dict:
    summary = shipper_dashboard(db, shipper_id=user.id)

    counts = {
        "waiting": summary.waiting,
        "in_transit": summary.in_transit,
        "delivered": summary.delivered,
        "cancelled": summary.cancelled,
    }

    recent_cargos = [
        {
            "id": cargo.id,
            "title": cargo.title,
            "origin": cargo.origin,
            "destination": cargo.destination,
            "weight": format_weight(cargo.weight_kg),
            "price": format_toman(Decimal(str(cargo.price))),
            "status_label": BUCKET_LABELS.get(cargo.bucket, cargo.bucket),
            "status_class": BUCKET_CHIPS.get(
                cargo.bucket, BUCKET_CHIPS["waiting"]
            ),
            "bucket": cargo.bucket,
        }
        for cargo in summary.recent_cargos
    ]

    legend = [
        {
            "key": key,
            "label": BUCKET_LABELS[key],
            "color": color,
            "count": format_number(counts[key]),
        }
        for key, color in DONUT_SLICES
    ]

    return {
        "wallet_balance": format_toman(summary.wallet_balance),
        "initials": initials(user.name),
        "stats": {
            "wallet": format_toman(summary.wallet_balance),
            "in_transit": format_number(summary.in_transit),
            "delivered": format_number(summary.delivered),
            "total": format_number(summary.total),
        },
        "recent_cargos": recent_cargos,
        "chart": {
            "style": donut_style(counts),
            "label": donut_label(counts),
            "total": format_number(summary.total),
            "empty": summary.total == 0,
            "legend": legend,
        },
        "income": format_toman(summary.delivered_income),
    }


def render_shipper_dashboard(request: Request, user: User, db: Session):
    return render(
        request,
        "shipper/dashboard.html",
        user,
        **shipper_dashboard_context(user, db),
    )
