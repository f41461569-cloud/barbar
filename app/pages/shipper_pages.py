"""Shipper pages: track, orders, payments, settings and suggested drivers.

Route guards use ``require_shipper``; domain errors render ``errors/403.html``
with the real status code, and every write follows PRG with a flash token.
"""

from __future__ import annotations

import math
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.auth.normalization import CARGO_TYPES, TRUCK_TYPES
from app.auth.permissions import require_role
from app.database import get_db
from app.models import User
from app.pages import flash_for, render
from app.pages.dashboard import format_jalali, format_number, format_toman, initials, to_persian
from app.pages.shipper import CARGO_TYPE_OPTIONS
from app.schemas import CargoCreate
from app.services import shipper_pages_service as service
from app.services.errors import CargoLocked, DomainError

router = APIRouter(tags=["pages"])

TRUCK_OPTIONS = [
    (code, service.TRUCK_LABELS[code]) for code in sorted(TRUCK_TYPES)
]
STATUS_OPTIONS = [
    (key, service.BUCKET_LABELS.get(key, "همه")) for key in service.ORDER_FILTERS
]
EDIT_FIELDS = (
    "title",
    "origin",
    "destination",
    "weight_kg",
    "price",
    "cargo_type",
)


def _header(shipper: User) -> dict:
    return {"initials": initials(shipper.name)}


def _render_error(request: Request, shipper: User, exc: DomainError):
    return render(
        request,
        "errors/403.html",
        shipper,
        status_code=exc.status_code,
        message=exc.message,
    )


@router.get("/shipper/track")
def shipper_track_page(
    request: Request,
    q: Annotated[str | None, Query(max_length=100)] = None,
    shipper: User = Depends(require_role("shipper")),
    db: Session = Depends(get_db),
):
    rows = service.track_rows(db, shipper, q=q)
    return render(
        request,
        "shipper/track.html",
        shipper,
        active_key="track",
        **_header(shipper),
        rows=[
            {
                "booking_id": row["booking_id"],
                "cargo_id": row["cargo_id"],
                "title": row["title"],
                "origin": row["origin"],
                "destination": row["destination"],
                "bol_number": row["bol_number"],
                "warehouse": row["warehouse"],
                "slot": format_jalali(row["slot_start"])
                if row["slot_start"]
                else None,
                "stage_label": row["stage_label"],
                "stages": row["stages"],
                "percent": row["percent"],
                "completed": row["completed"],
            }
            for row in rows
        ],
        q=q or "",
        empty=not rows,
    )


@router.get("/shipper/orders")
def shipper_orders_page(
    request: Request,
    status: Annotated[str, Query(max_length=20)] = "all",
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ok: str | None = None,
    shipper: User = Depends(require_role("shipper")),
    db: Session = Depends(get_db),
):
    status = status if status in service.ORDER_FILTERS else "all"
    page_size = min(max(page_size, 1), service.PAGE_SIZE_MAX)
    rows, total = service.orders_list(
        db, shipper, status=status, q=q, page=page, page_size=page_size
    )
    pages = max(math.ceil(total / page_size), 1)
    page = min(max(page, 1), pages)

    return render(
        request,
        "shipper/orders.html",
        shipper,
        flash=flash_for(ok),
        active_key="orders",
        **_header(shipper),
        rows=[
            {
                "id": cargo.id,
                "title": cargo.title,
                "origin": cargo.origin,
                "destination": cargo.destination,
                "weight": format_number(round(cargo.weight_kg or 0)),
                "price": format_toman(cargo.price),
                "bucket": bucket,
                "bucket_label": service.BUCKET_LABELS.get(bucket, bucket),
                "date": format_jalali(cargo.created_at)
                if cargo.created_at
                else "—",
                "locked": bool(locked),
                "editable": not locked and cargo.status != "cancelled",
            }
            for cargo, bucket, locked in rows
        ],
        status=status,
        status_options=STATUS_OPTIONS,
        q=q or "",
        page=page,
        page_fa=to_persian(page),
        pages=pages,
        pages_fa=to_persian(pages),
        page_size=page_size,
        total=total,
        total_fa=to_persian(total),
    )


@router.get("/shipper/payments")
def shipper_payments_page(
    request: Request,
    shipper: User = Depends(require_role("shipper")),
    db: Session = Depends(get_db),
):
    data = service.payments_data(db, shipper)
    return render(
        request,
        "shipper/payments.html",
        shipper,
        active_key="payments",
        **_header(shipper),
        balance=format_toman(data["balance"]),
        summary={
            "unpaid": format_toman(data["summary"]["unpaid"]),
            "paid": format_toman(data["summary"]["paid"]),
            "count": format_number(data["summary"]["count"]),
        },
        invoices=[
            {
                "id": invoice.id,
                "number": invoice.invoice_number,
                "title": cargo.title,
                "route": f"{cargo.origin} ← {cargo.destination}",
                "amount": format_toman(invoice.amount),
                "issued": format_jalali(invoice.issued_at)
                if invoice.issued_at
                else "—",
                "paid": format_jalali(invoice.paid_at) if invoice.paid_at else "—",
                "status": invoice.status,
                "status_label": service.INVOICE_STATUS_LABELS.get(
                    invoice.status, invoice.status
                ),
            }
            for invoice, cargo in data["invoices"]
        ],
        payments=[
            {
                "id": entry.id,
                "type": entry.tx_type,
                "type_label": "واریز"
                if entry.tx_type == "credit"
                else "برداشت",
                "amount": format_toman(entry.amount),
                "signed": ("+" if entry.tx_type == "credit" else "−")
                + format_toman(entry.amount),
                "description": entry.description,
                "reference": entry.reference or "—",
                "status_label": {
                    "pending": "در انتظار",
                    "completed": "تکمیل‌شده",
                    "failed": "ناموفق",
                }.get(entry.status, entry.status),
                "date": format_jalali(entry.created_at)
                if entry.created_at
                else "—",
            }
            for entry in data["wallet"]
        ],
        empty=data["empty"],
    )


# --------------------------------------------------------------------------- #
# Settings
# --------------------------------------------------------------------------- #


def _render_settings(
    request: Request,
    shipper: User,
    db: Session,
    *,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
    values: dict | None = None,
):
    data = service.settings_data(db, shipper)
    return render(
        request,
        "shipper/settings.html",
        shipper,
        status_code=status_code,
        error=error,
        flash=flash,
        active_key="settings",
        **_header(shipper),
        profile={
            "phone": data["phone"],
            "national_id": data["national_id"],
            "created": format_jalali(data["created"]) if data["created"] else "—",
        },
        cargo_type_options=CARGO_TYPE_OPTIONS,
        values=values
        or {
            "full_name": data["name"],
            "cargo_type_preference": data["cargo_type_preference"],
        },
    )


@router.get("/shipper/settings")
def shipper_settings_page(
    request: Request,
    ok: str | None = None,
    shipper: User = Depends(require_role("shipper")),
    db: Session = Depends(get_db),
):
    return _render_settings(request, shipper, db, flash=flash_for(ok))


@router.post("/shipper/settings")
def shipper_settings_save(
    request: Request,
    full_name: Annotated[str, Form()] = "",
    cargo_type_preference: Annotated[str, Form()] = "",
    shipper: User = Depends(require_role("shipper")),
    db: Session = Depends(get_db),
):
    try:
        service.update_settings(
            db,
            shipper,
            full_name=full_name,
            cargo_type_preference=cargo_type_preference,
        )
    except DomainError as exc:
        return _render_settings(
            request,
            shipper,
            db,
            status_code=exc.status_code,
            error=exc.message,
            values={
                "full_name": full_name,
                "cargo_type_preference": cargo_type_preference,
            },
        )
    return RedirectResponse(
        url="/shipper/settings?ok=shipper_profile_saved", status_code=303
    )


# --------------------------------------------------------------------------- #
# Cargo edit and cancel
# --------------------------------------------------------------------------- #


def _render_edit(
    request: Request,
    shipper: User,
    *,
    cargo,
    values: dict | None = None,
    errors: dict | None = None,
    error: str | None = None,
    status_code: int = 200,
):
    return render(
        request,
        "shipper/cargo_edit.html",
        shipper,
        status_code=status_code,
        error=error,
        active_key="orders",
        **_header(shipper),
        cargo_id=cargo.id,
        values=values
        or {
            "title": cargo.title,
            "origin": cargo.origin,
            "destination": cargo.destination,
            "weight_kg": int(cargo.weight_kg or 0),
            "price": int(cargo.price or 0),
            "cargo_type": cargo.cargo_type or "",
        },
        errors=errors or {},
        cargo_type_options=CARGO_TYPE_OPTIONS,
    )


@router.get("/shipper/cargos/{cargo_id}/edit")
def shipper_cargo_edit_page(
    request: Request,
    cargo_id: int,
    shipper: User = Depends(require_role("shipper")),
    db: Session = Depends(get_db),
):
    try:
        cargo = service.get_own_cargo(db, shipper, cargo_id)
        if cargo.status == "cancelled":
            raise CargoLocked("بار لغوشده قابل ویرایش نیست.")
        if service.has_blocking_booking(db, cargo_id):
            raise CargoLocked()
    except DomainError as exc:
        return _render_error(request, shipper, exc)
    return _render_edit(request, shipper, cargo=cargo)


@router.post("/shipper/cargos/{cargo_id}/edit")
def shipper_cargo_edit_save(
    request: Request,
    cargo_id: int,
    title: Annotated[str, Form()] = "",
    origin: Annotated[str, Form()] = "",
    destination: Annotated[str, Form()] = "",
    weight_kg: Annotated[str, Form()] = "",
    price: Annotated[str, Form()] = "",
    cargo_type: Annotated[str, Form()] = "",
    shipper: User = Depends(require_role("shipper")),
    db: Session = Depends(get_db),
):
    values = {
        "title": title,
        "origin": origin,
        "destination": destination,
        "weight_kg": weight_kg,
        "price": price,
        "cargo_type": cargo_type,
    }
    try:
        cargo = service.get_own_cargo(db, shipper, cargo_id)
    except DomainError as exc:
        return _render_error(request, shipper, exc)

    try:
        payload = CargoCreate(
            title=title,
            origin=origin,
            destination=destination,
            weight_kg=weight_kg,
            price=price,
            cargo_type=cargo_type or None,
        )
    except ValidationError as exc:
        errors = {str(error["loc"][0]): error["msg"] for error in exc.errors()}
        return _render_edit(
            request,
            shipper,
            cargo=cargo,
            values=values,
            errors=errors,
            error="اطلاعات واردشده معتبر نیست؛ موارد مشخص‌شده را اصلاح کنید.",
            status_code=422,
        )

    try:
        service.update_cargo(db, shipper, cargo_id, data=payload)
    except DomainError as exc:
        return _render_error(request, shipper, exc)
    return RedirectResponse(url="/shipper/orders?ok=cargo_updated", status_code=303)


@router.post("/shipper/cargos/{cargo_id}/delete")
def shipper_cargo_cancel(
    request: Request,
    cargo_id: int,
    shipper: User = Depends(require_role("shipper")),
    db: Session = Depends(get_db),
):
    try:
        service.cancel_cargo(db, shipper, cargo_id)
    except DomainError as exc:
        return _render_error(request, shipper, exc)
    return RedirectResponse(url="/shipper/orders?ok=cargo_cancelled", status_code=303)


# --------------------------------------------------------------------------- #
# Suggested drivers
# --------------------------------------------------------------------------- #


@router.get("/shipper/suggested-drivers")
def shipper_suggested_drivers_page(
    request: Request,
    truck_type: Annotated[str | None, Query(max_length=20)] = None,
    shipper: User = Depends(require_role("shipper")),
    db: Session = Depends(get_db),
):
    truck_type = truck_type if truck_type in TRUCK_TYPES else None
    rows = service.suggested_drivers(db, truck_type=truck_type)
    return render(
        request,
        "shipper/suggested_drivers.html",
        shipper,
        active_key="drivers",
        **_header(shipper),
        rows=[{**row, "initials": initials(row["name"])} for row in rows],
        truck_options=TRUCK_OPTIONS,
        truck_type=truck_type or "",
        empty=not rows,
    )
