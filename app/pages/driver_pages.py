"""Driver trips, wallet, profile and reports pages (SPEC B.4–B.6)."""

from __future__ import annotations

import math
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.normalization import TRUCK_TYPES
from app.auth.permissions import require_role
from app.database import get_db
from app.models import User
from app.pages import flash_for, render
from app.pages.dashboard import format_jalali, format_number, format_toman, initials, to_persian
from app.services import driver_pages_service
from app.services.errors import DomainError

router = APIRouter(tags=["pages"])

TRIP_STATUS_LABELS = driver_pages_service.TRIP_STATUS_LABELS
TRUCK_LABELS = {
    "pickup": "وانت",
    "khavar": "خاور",
    "truck": "کامیون",
    "trailer": "تریلی",
    "refrigerated": "یخچال‌دار",
    "tanker": "تانکر",
}


def _header(driver: User) -> dict:
    return {
        "initials": initials(driver.name),
        "status_state": "verified",
        "status_label": "راننده فعال" if driver.is_active else "حساب غیرفعال",
        "attention_count": 0,
        "attention_count_fa": "۰",
        "bell_label": "پیگیری مدارک و اطلاع‌رسانی‌ها",
    }


@router.get("/driver/trips")
def driver_trips_page(
    request: Request,
    tab: Annotated[str, Query(max_length=20)] = "active",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ok: str | None = None,
    driver: User = Depends(require_role("driver")),
    db: Session = Depends(get_db),
):
    tab = tab if tab in driver_pages_service.TRIP_TABS else "active"
    page_size = min(max(page_size, 1), driver_pages_service.PAGE_SIZE_MAX)
    rows, total, counts = driver_pages_service.list_trips(
        db, driver, tab=tab, page=page, page_size=page_size
    )
    pages = max(math.ceil(total / page_size), 1)
    page = min(max(page, 1), pages)

    return render(
        request,
        "driver/trips.html",
        driver,
        flash=flash_for(ok),
        active_nav="trips",
        **_header(driver),
        tab=tab,
        rows=[
            {
                "id": booking.id,
                "title": cargo.title,
                "origin": cargo.origin,
                "destination": cargo.destination,
                "weight": format_number(cargo.weight_kg or 0),
                "price": format_toman(cargo.price),
                "status": booking.status,
                "status_label": TRIP_STATUS_LABELS.get(booking.status, booking.status),
                "date": format_jalali(booking.created_at) if booking.created_at else "—",
                "completeable": booking.status == "confirmed",
            }
            for booking, cargo in rows
        ],
        counts={
            "active": to_persian(counts["active"]),
            "completed": to_persian(counts["completed"]),
        },
        page=page,
        page_fa=to_persian(page),
        pages=pages,
        pages_fa=to_persian(pages),
        page_size=page_size,
        total_fa=to_persian(total),
        total=total,
    )


@router.post("/driver/trips/{booking_id}/complete")
def driver_trip_complete(
    request: Request,
    booking_id: int,
    driver: User = Depends(require_role("driver")),
    db: Session = Depends(get_db),
):
    try:
        driver_pages_service.complete_trip(db, driver, booking_id)
    except DomainError as exc:
        return render(
            request,
            "errors/403.html",
            driver,
            status_code=exc.status_code,
            message=exc.message,
        )
    return RedirectResponse(url="/driver/trips?ok=trip_completed", status_code=303)


@router.get("/driver/wallet")
def driver_wallet_page(
    request: Request,
    ok: str | None = None,
    driver: User = Depends(require_role("driver")),
    db: Session = Depends(get_db),
):
    return _render_wallet(request, driver, db, flash=flash_for(ok))


def _render_wallet(
    request: Request,
    driver: User,
    db: Session,
    *,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
    values: dict | None = None,
):
    summary = driver_pages_service.wallet_summary(db, driver)
    entries = driver_pages_service.wallet_entries(db, driver)
    return render(
        request,
        "driver/wallet.html",
        driver,
        status_code=status_code,
        error=error,
        flash=flash,
        active_nav="",
        **_header(driver),
        summary={
            "balance": format_toman(summary["balance"]),
            "earned": format_toman(summary["earned"]),
            "withdrawn": format_toman(summary["withdrawn"]),
            "pending": format_toman(summary["pending"]),
        },
        rows=[
            {
                "id": entry.id,
                "type": entry.tx_type,
                "type_label": "واریز کرایه" if entry.tx_type == "credit" else "برداشت تسویه",
                "amount": format_toman(entry.amount),
                "signed": ("+" if entry.tx_type == "credit" else "−") + format_toman(entry.amount),
                "reference": entry.reference or "—",
                "description": entry.description,
                "status_label": {
                    "pending": "در انتظار",
                    "completed": "تکمیل‌شده",
                    "failed": "ناموفق",
                }.get(entry.status, entry.status),
                "date": format_jalali(entry.created_at) if entry.created_at else "—",
            }
            for entry in entries
        ],
        values=values or {"amount": "", "destination": ""},
    )


@router.post("/driver/wallet/withdraw")
def driver_withdraw(
    request: Request,
    amount: Annotated[str, Form()] = "",
    destination: Annotated[str, Form()] = "",
    driver: User = Depends(require_role("driver")),
    db: Session = Depends(get_db),
):
    try:
        driver_pages_service.withdraw(db, driver, amount=amount, destination=destination)
    except DomainError as exc:
        return _render_wallet(
            request,
            driver,
            db,
            status_code=exc.status_code,
            error=exc.message,
            values={"amount": amount, "destination": destination},
        )
    return RedirectResponse(url="/driver/wallet?ok=withdrawn", status_code=303)


@router.get("/driver/profile")
def driver_profile_page(
    request: Request,
    ok: str | None = None,
    driver: User = Depends(require_role("driver")),
    db: Session = Depends(get_db),
):
    return _render_profile(request, driver, db, flash=flash_for(ok))


def _render_profile(
    request: Request,
    driver: User,
    db: Session,
    *,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
    values: dict | None = None,
):
    data = driver_pages_service.profile_data(db, driver)
    return render(
        request,
        "driver/profile.html",
        driver,
        status_code=status_code,
        error=error,
        flash=flash,
        active_nav="",
        **_header(driver),
        profile=data,
        created=format_jalali(data["created"]) if data["created"] else "—",
        truck_label=TRUCK_LABELS.get(data["truck_type"], "ثبت نشده"),
        truck_options=[(code, TRUCK_LABELS[code]) for code in sorted(TRUCK_TYPES)],
        values=values
        or {
            "full_name": data["full_name"],
            "truck_type": data["truck_type"],
            "plate_number": data["plate_number"],
            "license_number": data["license_number"],
        },
    )


@router.post("/driver/profile")
def driver_profile_save(
    request: Request,
    full_name: Annotated[str, Form()] = "",
    truck_type: Annotated[str, Form()] = "",
    plate_number: Annotated[str, Form()] = "",
    license_number: Annotated[str, Form()] = "",
    driver: User = Depends(require_role("driver")),
    db: Session = Depends(get_db),
):
    try:
        driver_pages_service.update_profile(
            db,
            driver,
            full_name=full_name,
            truck_type=truck_type,
            plate_number=plate_number,
            license_number=license_number,
        )
    except DomainError as exc:
        return _render_profile(
            request,
            driver,
            db,
            status_code=exc.status_code,
            error=exc.message,
            values={
                "full_name": full_name,
                "truck_type": truck_type,
                "plate_number": plate_number,
                "license_number": license_number,
            },
        )
    return RedirectResponse(url="/driver/profile?ok=driver_profile_saved", status_code=303)


@router.get("/driver/reports")
def driver_reports_page(
    request: Request,
    driver: User = Depends(require_role("driver")),
    db: Session = Depends(get_db),
):
    report = driver_pages_service.report(db, driver)
    return render(
        request,
        "driver/reports.html",
        driver,
        active_nav="reports",
        **_header(driver),
        totals={
            "revenue": format_toman(report["revenue"]),
            "trips": format_number(report["trips"]),
            "tonnage": format_number(report["tonnage"]),
            "average": format_toman(report["average"]),
        },
        months=[
            {
                "label": month["label"],
                "trips": format_number(month["trips"]),
                "revenue": format_toman(month["revenue"]),
                "percent": month["percent"],
            }
            for month in report["months"]
        ],
        routes=[
            {
                "origin": row["origin"],
                "destination": row["destination"],
                "count": format_number(row["count"]),
                "revenue": format_toman(row["revenue"]),
                "percent": row["percent"],
            }
            for row in report["routes"]
        ],
        empty=report["empty"],
    )
