"""Admin driver list page (SPEC A.4)."""

from __future__ import annotations

import math
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.auth.normalization import TRUCK_TYPES
from app.auth.permissions import require_permission
from app.database import get_db
from app.models import User
from app.pages import flash_for, render
from app.pages.dashboard import format_jalali, to_persian
from app.services.driver_admin_service import list_drivers, stats

router = APIRouter(tags=["pages"])

TRUCK_LABELS = {
    "pickup": "وانت",
    "khavar": "خاور",
    "truck": "کامیون",
    "trailer": "تریلی",
    "refrigerated": "یخچال‌دار",
    "tanker": "تانکر",
}
VERIFICATION_LABELS = {
    "verified": "تأییدشده",
    "pending": "در انتظار بررسی",
    "rejected": "ردشده",
    "unverified": "بدون مدرک",
}
VERIFICATION_OPTIONS = (
    ("", "همه وضعیت‌ها"),
    ("verified", "تأییدشده"),
    ("pending", "در انتظار بررسی"),
    ("rejected", "ردشده"),
    ("unverified", "بدون مدرک"),
)


def _money(value) -> str:
    return to_persian(f"{int(value or 0):,}").replace(",", "٬")


def _render(
    request: Request,
    user: User,
    db: Session,
    *,
    q: str = "",
    truck_type: str = "",
    verification: str = "",
    page: int = 1,
    page_size: int = 20,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
):
    page_size = min(max(page_size, 1), 100)
    rows, total = list_drivers(
        db,
        q=q,
        truck_type=truck_type,
        verification=verification,
        page=page,
        page_size=page_size,
    )
    pages = max(math.ceil(total / page_size), 1)
    page = min(max(page, 1), pages)
    counts = stats(db)

    return render(
        request,
        "admin/drivers.html",
        user,
        status_code=status_code,
        error=error,
        flash=flash,
        active_key="drivers",
        rows=[
            {
                "id": row["user"].id,
                "name": row["user"].name,
                "phone": row["user"].phone or "—",
                "national_id": row["user"].national_id or "—",
                "license_number": row["user"].license_number or "—",
                "plate_number": row["user"].plate_number or "—",
                "truck": TRUCK_LABELS.get(row["user"].truck_type, "—"),
                "verification": row["verification"],
                "verification_label": VERIFICATION_LABELS.get(
                    row["verification"], row["verification"]
                ),
                "active_trips": row["active_trips"],
                "completed_trips": row["completed_trips"],
                "wallet": _money(row["user"].wallet_balance),
                "created": format_jalali(row["user"].created_at)
                if row["user"].created_at
                else "—",
                "is_active": bool(row["user"].is_active),
            }
            for row in rows
        ],
        stats=counts,
        stats_fa={
            key: to_persian(counts[key])
            for key in (
                "total",
                "verified",
                "pending_documents",
                "rejected_documents",
                "completed_trips",
            )
        },
        filters={"q": q or "", "truck_type": truck_type or "", "verification": verification or ""},
        truck_options=[("", "همه ناوگان")]
        + [(code, TRUCK_LABELS[code]) for code in sorted(TRUCK_TYPES)],
        verification_options=VERIFICATION_OPTIONS,
        page=page,
        page_size=page_size,
        pages=pages,
        total=total,
    )


@router.get("/admin/drivers")
def admin_drivers_page(
    request: Request,
    q: Annotated[str | None, Query(max_length=100)] = None,
    truck_type: Annotated[str | None, Query(max_length=20)] = None,
    verification: Annotated[str | None, Query(max_length=20)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ok: str | None = None,
    user: User = Depends(require_permission("driver:manage")),
    db: Session = Depends(get_db),
):
    return _render(
        request,
        user,
        db,
        q=q or "",
        truck_type=truck_type or "",
        verification=verification or "",
        page=page,
        page_size=page_size,
        flash=flash_for(ok),
    )
