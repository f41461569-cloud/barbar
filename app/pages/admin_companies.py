"""Admin carrier companies and their fleet (SPEC A.5)."""

from __future__ import annotations

import math
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.normalization import TRUCK_TYPES
from app.auth.permissions import require_permission
from app.database import get_db
from app.models import User
from app.pages import flash_for, render
from app.pages.dashboard import format_jalali, to_persian
from app.services.company_admin_service import (
    get_company,
    list_companies,
    set_company_status,
    stats,
    update_reg_number,
)
from app.services.errors import DomainError
from app.services.fleet_service import (
    STATUS_LABELS,
    VEHICLE_STATUSES,
    create_vehicle,
    delete_vehicle,
    list_vehicles,
    update_vehicle,
)

router = APIRouter(tags=["pages"])

TRUCK_LABELS = {
    "pickup": "وانت",
    "khavar": "خاور",
    "truck": "کامیون",
    "trailer": "تریلی",
    "refrigerated": "یخچال‌دار",
    "tanker": "تانکر",
}
STATUS_OPTIONS = (("", "همه وضعیت‌ها"), ("active", "فعال"), ("inactive", "مسدود"))


def _money(value) -> str:
    return to_persian(f"{int(value or 0):,}").replace(",", "٬")


def _render_list(
    request: Request,
    user: User,
    db: Session,
    *,
    q: str = "",
    status: str = "",
    page: int = 1,
    page_size: int = 20,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
):
    page_size = min(max(page_size, 1), 100)
    rows, total = list_companies(db, q=q, status=status, page=page, page_size=page_size)
    pages = max(math.ceil(total / page_size), 1)
    page = min(max(page, 1), pages)
    counts = stats(db)

    return render(
        request,
        "admin/companies.html",
        user,
        status_code=status_code,
        error=error,
        flash=flash,
        active_key="companies",
        rows=[
            {
                "id": row["user"].id,
                "name": (row["profile"].company_name if row["profile"] else row["user"].name),
                "representative": row["user"].name,
                "national_id": row["user"].national_id or "—",
                "reg_number": (row["profile"].company_reg_number if row["profile"] else None),
                "fleet": row["fleet"],
                "completed_trips": row["completed_trips"],
                "wallet": _money(row["user"].wallet_balance),
                "is_active": bool(row["user"].is_active),
            }
            for row in rows
        ],
        stats=counts,
        stats_fa={
            "total": to_persian(counts["total"]),
            "vehicles": to_persian(counts["vehicles"]),
            "on_trip": to_persian(counts["on_trip"]),
            "income": _money(counts["income"]),
        },
        filters={"q": q or "", "status": status or ""},
        status_options=STATUS_OPTIONS,
        page=page,
        page_size=page_size,
        pages=pages,
        total=total,
    )


@router.get("/admin/companies")
def admin_companies_page(
    request: Request,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[str | None, Query(max_length=20)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ok: str | None = None,
    user: User = Depends(require_permission("company:manage")),
    db: Session = Depends(get_db),
):
    return _render_list(
        request,
        user,
        db,
        q=q or "",
        status=status or "",
        page=page,
        page_size=page_size,
        flash=flash_for(ok),
    )


def _render_detail(
    request: Request,
    user: User,
    db: Session,
    company_id: int,
    *,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
):
    company, profile = get_company(db, company_id)
    vehicles = list_vehicles(db, carrier_id=company.id)
    fleet = {
        "total": len(vehicles),
        "available": sum(1 for v in vehicles if v.status == "available"),
        "on_trip": sum(1 for v in vehicles if v.status == "on_trip"),
        "maintenance": sum(1 for v in vehicles if v.status == "maintenance"),
    }

    return render(
        request,
        "admin/company_detail.html",
        user,
        status_code=status_code,
        error=error,
        flash=flash,
        active_key="companies",
        company={
            "id": company.id,
            "name": profile.company_name if profile else company.name,
            "representative": company.name,
            "phone": company.phone or "—",
            "national_id": company.national_id or "—",
            "reg_number": profile.company_reg_number if profile else None,
            "declared_fleet_size": profile.declared_fleet_size if profile else 1,
            "wallet": _money(company.wallet_balance),
            "is_active": bool(company.is_active),
            "created": format_jalali(company.created_at) if company.created_at else "—",
        },
        fleet=fleet,
        vehicles=[
            {
                "id": vehicle.id,
                "driver_name": vehicle.driver_name,
                "driver_phone": vehicle.driver_phone,
                "plate_number": vehicle.plate_number,
                "truck": TRUCK_LABELS.get(vehicle.truck_type, vehicle.truck_type),
                "capacity_kg": to_persian(vehicle.capacity_kg),
                "status": vehicle.status,
                "status_label": STATUS_LABELS.get(vehicle.status, vehicle.status),
                "current_location": vehicle.current_location,
            }
            for vehicle in vehicles
        ],
        truck_options=[(code, TRUCK_LABELS[code]) for code in sorted(TRUCK_TYPES)],
        vehicle_status_options=[(code, STATUS_LABELS[code]) for code in VEHICLE_STATUSES],
    )


@router.get("/admin/companies/{company_id}")
def admin_company_detail(
    request: Request,
    company_id: int,
    ok: str | None = None,
    user: User = Depends(require_permission("company:manage")),
    db: Session = Depends(get_db),
):
    return _render_detail(
        request, user, db, company_id, flash=flash_for(ok)
    )


@router.post("/admin/companies/{company_id}/status")
def company_status_page(
    request: Request,
    company_id: int,
    is_active: Annotated[str, Form()] = "1",
    reason: Annotated[str, Form()] = "",
    user: User = Depends(require_permission("company:manage")),
    db: Session = Depends(get_db),
):
    want_active = str(is_active).strip() in ("1", "true", "active", "on")
    try:
        set_company_status(
            db, company_id=company_id, is_active=want_active, reason=reason, actor=user
        )
    except DomainError as exc:
        return _render_list(
            request, user, db, status_code=exc.status_code, error=exc.message
        )
    return RedirectResponse(url="/admin/companies?ok=company_status", status_code=303)


@router.post("/admin/companies/{company_id}/reg-number")
def company_reg_number_page(
    request: Request,
    company_id: int,
    company_reg_number: Annotated[str, Form()] = "",
    user: User = Depends(require_permission("company:manage")),
    db: Session = Depends(get_db),
):
    try:
        update_reg_number(
            db, company_id=company_id, value=company_reg_number, actor=user
        )
    except DomainError as exc:
        return _render_list(
            request, user, db, status_code=exc.status_code, error=exc.message
        )
    return RedirectResponse(url="/admin/companies?ok=company_reg", status_code=303)


@router.post("/admin/companies/{company_id}/fleet")
def fleet_create_page(
    request: Request,
    company_id: int,
    driver_name: Annotated[str, Form()] = "",
    driver_phone: Annotated[str, Form()] = "",
    plate_number: Annotated[str, Form()] = "",
    truck_type: Annotated[str, Form()] = "",
    capacity_kg: Annotated[str, Form()] = "0",
    status: Annotated[str, Form()] = "available",
    current_location: Annotated[str, Form()] = "",
    user: User = Depends(require_permission("company:manage")),
    db: Session = Depends(get_db),
):
    try:
        create_vehicle(
            db,
            carrier_id=company_id,
            actor=user,
            data={
                "driver_name": driver_name,
                "driver_phone": driver_phone,
                "plate_number": plate_number,
                "truck_type": truck_type,
                "capacity_kg": capacity_kg,
                "status": status,
                "current_location": current_location,
            },
        )
    except DomainError as exc:
        return _render_detail(
            request, user, db, company_id, status_code=exc.status_code, error=exc.message
        )
    return RedirectResponse(
        url=f"/admin/companies/{company_id}?ok=vehicle_created", status_code=303
    )


@router.post("/admin/companies/{company_id}/fleet/{vehicle_id}/edit")
def fleet_edit_page(
    request: Request,
    company_id: int,
    vehicle_id: int,
    status: Annotated[str, Form()] = "available",
    current_location: Annotated[str, Form()] = "",
    user: User = Depends(require_permission("company:manage")),
    db: Session = Depends(get_db),
):
    try:
        update_vehicle(
            db,
            carrier_id=company_id,
            vehicle_id=vehicle_id,
            actor=user,
            data={"status": status, "current_location": current_location},
        )
    except DomainError as exc:
        return _render_detail(
            request, user, db, company_id, status_code=exc.status_code, error=exc.message
        )
    return RedirectResponse(
        url=f"/admin/companies/{company_id}?ok=vehicle_updated", status_code=303
    )


@router.post("/admin/companies/{company_id}/fleet/{vehicle_id}/delete")
def fleet_delete_page(
    request: Request,
    company_id: int,
    vehicle_id: int,
    user: User = Depends(require_permission("company:manage")),
    db: Session = Depends(get_db),
):
    try:
        delete_vehicle(db, carrier_id=company_id, vehicle_id=vehicle_id, actor=user)
    except DomainError as exc:
        return _render_detail(
            request, user, db, company_id, status_code=exc.status_code, error=exc.message
        )
    return RedirectResponse(
        url=f"/admin/companies/{company_id}?ok=vehicle_deleted", status_code=303
    )
