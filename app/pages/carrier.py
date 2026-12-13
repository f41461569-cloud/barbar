"""Carrier company panel pages (SPEC D, PLAN phase 6).

Server-side role guard: only the ``carrier`` role reaches these pages. Every
query is scoped to the current company through ``carrier_service``.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.normalization import TRUCK_TYPES
from app.auth.permissions import require_role
from app.database import get_db
from app.models import User
from app.pages import flash_for, render
from app.pages.dashboard import format_jalali, format_number, format_toman, initials
from app.services import carrier_service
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
FLEET_STATUS_OPTIONS = (("", "همه وضعیت‌ها"),) + tuple(
    (code, STATUS_LABELS[code]) for code in VEHICLE_STATUSES
)
TRIP_STATUS_OPTIONS = (("", "همه وضعیت‌ها"),) + tuple(
    (code, label) for code, label in carrier_service.TRIP_STATUS_LABELS.items()
)


def _company(carrier: User, db: Session) -> dict:
    profile = carrier_service.company_profile(db, carrier)
    return {
        "name": profile.company_name if profile else carrier.name,
        "reg_number": profile.company_reg_number if profile else None,
        "declared_fleet_size": profile.declared_fleet_size if profile else 1,
        "representative": carrier.name,
        "phone": carrier.phone or "—",
    }


def _sidebar_company(carrier: User, db: Session) -> dict:
    return _company(carrier, db)


def render_carrier_dashboard(request: Request, carrier: User, db: Session):
    stats = carrier_service.dashboard_stats(db, carrier)
    company = _company(carrier, db)
    fleet = stats["fleet"]
    total = fleet["total"]
    segments = [
        {
            "key": key,
            "label": STATUS_LABELS[key],
            "count": format_number(fleet[key]),
            "percent": round(fleet[key] * 100 / total) if total else 0,
        }
        for key in VEHICLE_STATUSES
    ]
    return render(
        request,
        "carrier/dashboard.html",
        carrier,
        company=company,
        sidebar_company=company,
        initials=initials(company["representative"]),
        active_key="home",
        stats={
            "wallet": format_toman(stats["wallet"]),
            "revenue": format_toman(stats["revenue"]),
            "fleet_ready": format_number(fleet["available"]),
            "active_trips": format_number(stats["active_trips"]),
            "available_cargos": format_number(stats["available_cargos"]),
            "completed_trips": format_number(stats["completed_trips"]),
        },
        segments=segments,
        fleet_total=format_number(total),
        fleet_capacity=f"{format_number(fleet['capacity'])} کیلوگرم",
    )


@router.get("/carrier/fleet")
def carrier_fleet_page(
    request: Request,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[str | None, Query(max_length=20)] = None,
    ok: str | None = None,
    carrier: User = Depends(require_role("carrier")),
    db: Session = Depends(get_db),
):
    return _render_fleet(
        request, carrier, db, q=q or "", status=status or "", flash=flash_for(ok)
    )


def _render_fleet(
    request: Request,
    carrier: User,
    db: Session,
    *,
    q: str = "",
    status: str = "",
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
):
    vehicles = list_vehicles(db, carrier_id=carrier.id, status=status or None)
    text = (q or "").strip().lower()
    if text:
        vehicles = [
            vehicle
            for vehicle in vehicles
            if text in vehicle.plate_number.lower()
            or text in vehicle.driver_name.lower()
            or text in vehicle.current_location.lower()
            or text in vehicle.driver_phone.lower()
        ]

    counts = {
        "total": len(vehicles),
        "available": sum(1 for v in vehicles if v.status == "available"),
        "on_trip": sum(1 for v in vehicles if v.status == "on_trip"),
        "maintenance": sum(1 for v in vehicles if v.status == "maintenance"),
        "capacity": sum(v.capacity_kg for v in vehicles),
    }
    company = _company(carrier, db)
    return render(
        request,
        "carrier/fleet.html",
        carrier,
        status_code=status_code,
        error=error,
        flash=flash,
        company=company,
        sidebar_company=company,
        initials=initials(company["representative"]),
        active_key="fleet",
        rows=[
            {
                "id": vehicle.id,
                "plate_number": vehicle.plate_number,
                "driver_name": vehicle.driver_name,
                "driver_phone": vehicle.driver_phone,
                "truck": TRUCK_LABELS.get(vehicle.truck_type, vehicle.truck_type),
                "truck_type": vehicle.truck_type,
                "capacity_kg": format_number(vehicle.capacity_kg),
                "capacity_raw": vehicle.capacity_kg,
                "status": vehicle.status,
                "status_label": STATUS_LABELS.get(vehicle.status, vehicle.status),
                "current_location": vehicle.current_location,
            }
            for vehicle in vehicles
        ],
        stats={
            "total": format_number(counts["total"]),
            "available": format_number(counts["available"]),
            "on_trip": format_number(counts["on_trip"]),
            "maintenance": format_number(counts["maintenance"]),
            "capacity": format_number(counts["capacity"]),
        },
        filters={"q": q, "status": status},
        status_options=FLEET_STATUS_OPTIONS,
        truck_options=[(code, TRUCK_LABELS[code]) for code in sorted(TRUCK_TYPES)],
        vehicle_status_options=[(code, STATUS_LABELS[code]) for code in VEHICLE_STATUSES],
    )


@router.post("/carrier/fleet")
def carrier_vehicle_create(
    request: Request,
    driver_name: Annotated[str, Form()] = "",
    driver_phone: Annotated[str, Form()] = "",
    plate_number: Annotated[str, Form()] = "",
    truck_type: Annotated[str, Form()] = "",
    capacity_kg: Annotated[str, Form()] = "0",
    status: Annotated[str, Form()] = "available",
    current_location: Annotated[str, Form()] = "",
    carrier: User = Depends(require_role("carrier")),
    db: Session = Depends(get_db),
):
    try:
        create_vehicle(
            db,
            carrier_id=carrier.id,
            actor=carrier,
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
        return _render_fleet(
            request, carrier, db, status_code=exc.status_code, error=exc.message
        )
    return RedirectResponse(url="/carrier/fleet?ok=vehicle_added", status_code=303)


@router.post("/carrier/fleet/{vehicle_id}/edit")
def carrier_vehicle_edit(
    request: Request,
    vehicle_id: int,
    driver_name: Annotated[str, Form()] = "",
    driver_phone: Annotated[str, Form()] = "",
    plate_number: Annotated[str, Form()] = "",
    truck_type: Annotated[str, Form()] = "",
    capacity_kg: Annotated[str, Form()] = "0",
    status: Annotated[str, Form()] = "available",
    current_location: Annotated[str, Form()] = "",
    carrier: User = Depends(require_role("carrier")),
    db: Session = Depends(get_db),
):
    try:
        update_vehicle(
            db,
            carrier_id=carrier.id,
            vehicle_id=vehicle_id,
            actor=carrier,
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
        return _render_fleet(
            request, carrier, db, status_code=exc.status_code, error=exc.message
        )
    return RedirectResponse(url="/carrier/fleet?ok=vehicle_updated", status_code=303)


@router.post("/carrier/fleet/{vehicle_id}/status")
def carrier_vehicle_status(
    request: Request,
    vehicle_id: int,
    status: Annotated[str, Form()] = "",
    carrier: User = Depends(require_role("carrier")),
    db: Session = Depends(get_db),
):
    try:
        update_vehicle(
            db,
            carrier_id=carrier.id,
            vehicle_id=vehicle_id,
            actor=carrier,
            data={"status": status},
        )
    except DomainError as exc:
        return _render_fleet(
            request, carrier, db, status_code=exc.status_code, error=exc.message
        )
    return RedirectResponse(url="/carrier/fleet?ok=vehicle_updated", status_code=303)


@router.post("/carrier/fleet/{vehicle_id}/delete")
def carrier_vehicle_delete(
    request: Request,
    vehicle_id: int,
    carrier: User = Depends(require_role("carrier")),
    db: Session = Depends(get_db),
):
    try:
        delete_vehicle(db, carrier_id=carrier.id, vehicle_id=vehicle_id, actor=carrier)
    except DomainError as exc:
        return _render_fleet(
            request, carrier, db, status_code=exc.status_code, error=exc.message
        )
    return RedirectResponse(url="/carrier/fleet?ok=vehicle_deleted", status_code=303)


@router.get("/carrier/trips")
def carrier_trips_page(
    request: Request,
    status: Annotated[str | None, Query(max_length=20)] = None,
    carrier: User = Depends(require_role("carrier")),
    db: Session = Depends(get_db),
):
    company = _company(carrier, db)
    trips = carrier_service.list_trips(db, carrier, status=status or None)
    return render(
        request,
        "carrier/trips.html",
        carrier,
        company=company,
        sidebar_company=company,
        initials=initials(company["representative"]),
        active_key="trips",
        rows=[
            {
                "id": booking.id,
                "title": cargo.title,
                "origin": cargo.origin,
                "destination": cargo.destination,
                "weight": format_number(cargo.weight_kg or 0),
                "price": format_toman(cargo.price),
                "status": booking.status,
                "status_label": carrier_service.TRIP_STATUS_LABELS.get(
                    booking.status, booking.status
                ),
                "date": format_jalali(booking.created_at) if booking.created_at else "—",
            }
            for booking, cargo in trips
        ],
        filters={"status": status or ""},
        status_options=TRIP_STATUS_OPTIONS,
    )


@router.get("/carrier/wallet")
def carrier_wallet_page(
    request: Request,
    carrier: User = Depends(require_role("carrier")),
    db: Session = Depends(get_db),
):
    company = _company(carrier, db)
    entries = carrier_service.wallet_rows(db, carrier)
    return render(
        request,
        "carrier/wallet.html",
        carrier,
        company=company,
        sidebar_company=company,
        initials=initials(company["representative"]),
        active_key="wallet",
        balance=format_toman(carrier.wallet_balance),
        rows=[
            {
                "id": entry.id,
                "type_label": "واریز کرایه" if entry.tx_type == "credit" else "برداشت تسویه",
                "amount": format_toman(entry.amount),
                "reference": entry.reference or "—",
                "status_label": {
                    "pending": "در انتظار",
                    "completed": "تکمیل‌شده",
                    "failed": "ناموفق",
                }.get(entry.status, entry.status),
                "description": entry.description,
                "date": format_jalali(entry.created_at) if entry.created_at else "—",
            }
            for entry in entries
        ],
    )


@router.get("/carrier/reports")
def carrier_reports_page(
    request: Request,
    carrier: User = Depends(require_role("carrier")),
    db: Session = Depends(get_db),
):
    company = _company(carrier, db)
    report = carrier_service.revenue_report(db, carrier)
    return render(
        request,
        "carrier/reports.html",
        carrier,
        company=company,
        sidebar_company=company,
        initials=initials(company["representative"]),
        active_key="reports",
        revenue=format_toman(report["total"]),
        average=format_toman(report["average"]),
        months=report["months"],
        months_fa=[
            {
                "label": month["label"],
                "amount": format_toman(month["amount"]),
                "percent": month["percent"],
            }
            for month in report["months"]
        ],
        trips=[
            {
                "id": booking.id,
                "title": cargo.title,
                "origin": cargo.origin,
                "destination": cargo.destination,
                "price": format_toman(cargo.price),
                "date": format_jalali(booking.created_at) if booking.created_at else "—",
            }
            for booking, cargo in report["trips"]
        ],
    )


@router.get("/carrier/profile")
def carrier_profile_page(
    request: Request,
    ok: str | None = None,
    carrier: User = Depends(require_role("carrier")),
    db: Session = Depends(get_db),
):
    return _render_profile(request, carrier, db, flash=flash_for(ok))


def _render_profile(
    request: Request,
    carrier: User,
    db: Session,
    *,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
    values: dict | None = None,
):
    company = _company(carrier, db)
    return render(
        request,
        "carrier/profile.html",
        carrier,
        status_code=status_code,
        error=error,
        flash=flash,
        company=company,
        sidebar_company=company,
        initials=initials(company["representative"]),
        active_key="profile",
        values=values
        or {
            "company_name": company["name"],
            "representative": company["representative"],
            "declared_fleet_size": company["declared_fleet_size"],
        },
        created=format_jalali(carrier.created_at) if carrier.created_at else "—",
    )


@router.post("/carrier/profile")
def carrier_profile_save(
    request: Request,
    company_name: Annotated[str, Form()] = "",
    representative: Annotated[str, Form()] = "",
    declared_fleet_size: Annotated[str, Form()] = "",
    carrier: User = Depends(require_role("carrier")),
    db: Session = Depends(get_db),
):
    try:
        carrier_service.update_profile(
            db,
            carrier,
            company_name=company_name,
            representative=representative,
            declared_fleet_size=declared_fleet_size,
        )
    except DomainError as exc:
        return _render_profile(
            request,
            carrier,
            db,
            status_code=exc.status_code,
            error=exc.message,
            values={
                "company_name": company_name,
                "representative": representative,
                "declared_fleet_size": declared_fleet_size,
            },
        )
    return RedirectResponse(url="/carrier/profile?ok=profile_saved", status_code=303)
