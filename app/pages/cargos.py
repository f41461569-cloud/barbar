"""Driver cargo list and the booking action (SPEC-core §8, SPEC-cargo-list-v2)."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.guards import require_authenticated, require_driver
from app.database import get_db
from app.models import User
from app.pages import flash_for, render
from app.services.cargo_booking_service import book_cargo
from app.services.cargo_expiry import is_expired, remaining_text
from app.services.cargo_list_service import (
    active_cargos,
    city_slug,
    current_trips,
    price_fa,
    suggested_cargos,
    tab_counts,
    weight_label,
)
from app.services.cargo_service import list_cargos
from app.services.document_service import verification_status
from app.services.errors import DomainError, Forbidden

router = APIRouter(tags=["pages"])

CARGO_TYPE_LABELS = {
    "general": "بار عمومی",
    "perishable": "فاسدشدنی",
    "fragile": "شکستنی",
    "bulk": "فله",
    "hazardous": "خطرناک",
    "heavy": "بار سنگین",
}
TAB_LABELS = (
    ("active", "بارهای موجود"),
    ("suggested", "بارهای پیشنهادی"),
    ("trips", "سفرهای جاری"),
)
TAB_TITLES = dict(TAB_LABELS)
SORT_OPTIONS = (
    ("newest", "جدیدترین"),
    ("price_desc", "بیشترین قیمت"),
    ("price_asc", "کمترین قیمت"),
    ("weight_desc", "سنگین‌ترین"),
)
EMPTY_MESSAGES = {
    "active": "باری با این مشخصات پیدا نشد.",
    "suggested": "باری مطابق ترجیح شما پیدا نشد.",
    "trips": "سفر جاری فعالی ندارید.",
}
# City images that exist under static/images/cities (others use the text tile).
CITY_IMAGES = {
    "tehran",
    "isfahan",
    "mashhad",
    "shiraz",
    "tabriz",
    "bandar-abbas",
    "karaj",
    "ahvaz",
}
PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _fa(value) -> str:
    return str(value).translate(PERSIAN_DIGITS)


def _initials(name: str) -> str:
    parts = [part for part in (name or "").split() if part]
    if not parts:
        return "؟"
    if len(parts) == 1:
        return parts[0][:2]
    return (parts[0][:1] + parts[-1][:1]).upper()


def _shipper_names(db: Session, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = db.query(User.id, User.name).filter(User.id.in_(ids)).all()
    return {user_id: name for user_id, name in rows}


def _card(
    cargo,
    *,
    shipper: str,
    now: datetime,
    is_verified: bool,
    reason: str | None = None,
    booking=None,
) -> dict:
    slug = city_slug(cargo.origin)
    image = f"/static/images/cities/{slug}.svg" if slug in CITY_IMAGES else None
    expires_at = cargo.expires_at
    expired = is_expired(expires_at, now)
    countdown_short = remaining_text(expires_at, now)
    if expires_at is None:
        countdown = "بدون مهلت اعلام‌شده"
    else:
        countdown = f"تا پایان آگهی: {countdown_short}"

    origin_text = (cargo.origin or "").strip()
    return {
        "kind": "trip" if booking is not None else "cargo",
        "trip_id": booking.id if booking is not None else None,
        "cargo_id": cargo.id,
        "title": cargo.title,
        "price": price_fa(cargo.price),
        "origin": cargo.origin,
        "destination": cargo.destination,
        "type_label": CARGO_TYPE_LABELS.get(cargo.cargo_type, "بار عمومی"),
        "weight": weight_label(cargo.weight_kg),
        "reason": "مطابق ترجیح شما" if reason == "preference" else None,
        "expires_iso": expires_at.isoformat() if expires_at else "",
        "countdown": countdown,
        "countdown_short": countdown_short,
        "expired": expired,
        "image": image,
        "city_initial": origin_text[:1] or "؟",
        "shipper": shipper,
        "can_accept": bool(is_verified and booking is None and not expired),
    }


def _render_driver_list(
    request: Request,
    user: User,
    db: Session,
    *,
    tab: str = "active",
    q: str = "",
    sort: str = "newest",
    min_weight: float | None = None,
    max_weight: float | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    page: int = 1,
    page_size: int = 20,
    flash: str | None = None,
    error: str | None = None,
    status_code: int = 200,
):
    now = datetime.utcnow()
    tab = tab if tab in TAB_TITLES else "active"
    counts = tab_counts(db, driver=user, now=now)
    state = verification_status(db, user.id)
    is_verified = state == "verified"

    cards: list[dict] = []
    total = 0
    pages = 1

    if error is None:
        if tab == "trips":
            rows, total = current_trips(db, driver=user, page=page, page_size=page_size)
            names = _shipper_names(db, {cargo.shipper_id for _booking, cargo in rows})
            cards = [
                _card(
                    cargo,
                    shipper=names.get(cargo.shipper_id, "—"),
                    now=now,
                    is_verified=is_verified,
                    booking=booking,
                )
                for booking, cargo in rows
            ]
        elif tab == "suggested":
            rows, total = suggested_cargos(
                db, driver=user, q=q, sort=sort, page=page, page_size=page_size, now=now
            )
            names = _shipper_names(db, {cargo.shipper_id for cargo, _reason in rows})
            cards = [
                _card(
                    cargo,
                    shipper=names.get(cargo.shipper_id, "—"),
                    now=now,
                    is_verified=is_verified,
                    reason=reason,
                )
                for cargo, reason in rows
            ]
        else:
            cargos, total = active_cargos(
                db,
                q=q,
                sort=sort,
                min_weight=min_weight,
                max_weight=max_weight,
                min_price=min_price,
                max_price=max_price,
                page=page,
                page_size=page_size,
                now=now,
            )
            names = _shipper_names(db, {cargo.shipper_id for cargo in cargos})
            cards = [
                _card(
                    cargo,
                    shipper=names.get(cargo.shipper_id, "—"),
                    now=now,
                    is_verified=is_verified,
                )
                for cargo in cargos
            ]
        pages = max(math.ceil(total / page_size), 1)
        page = min(max(page, 1), pages)

    def _query(**overrides) -> str:
        params = {
            "tab": tab,
            "q": q or "",
            "sort": sort,
            "min_weight": "" if min_weight is None else min_weight,
            "max_weight": "" if max_weight is None else max_weight,
            "min_price": "" if min_price is None else min_price,
            "max_price": "" if max_price is None else max_price,
            "page": page,
            "page_size": page_size,
        }
        params.update(overrides)
        clean = {key: value for key, value in params.items() if value not in ("", None)}
        return "/cargos?" + urlencode(clean)

    def tab_href(key: str) -> str:
        return _query(tab=key, page=1)

    def page_href(number: int) -> str:
        return _query(page=number)

    return render(
        request,
        "driver/cargos.html",
        user,
        status_code=status_code,
        error=error,
        flash=flash,
        is_driver=True,
        is_verified=is_verified,
        active_nav="cargos",
        tabs=TAB_LABELS,
        active_tab=tab,
        counts=counts,
        counts_fa={key: _fa(value) for key, value in counts.items()},
        cards=cards,
        total=total,
        total_fa=_fa(total),
        pages=pages,
        page=page,
        empty_message=EMPTY_MESSAGES.get(tab, "باری برای نمایش نیست."),
        filters={
            "q": q or "",
            "sort": sort,
            "min_weight": "" if min_weight is None else min_weight,
            "max_weight": "" if max_weight is None else max_weight,
            "min_price": "" if min_price is None else min_price,
            "max_price": "" if max_price is None else max_price,
        },
        sort_options=SORT_OPTIONS,
        tab_href=tab_href,
        page_href=page_href,
        initials=_initials(user.name),
        status_state="verified" if is_verified else "pending",
        status_label="راننده فعال" if is_verified and user.is_active else "در انتظار تأیید مدارک",
        attention_count=0,
        attention_count_fa="۰",
    )


def _render_list(
    request: Request,
    user: User,
    db: Session,
    *,
    status: str = "available",
    origin: str | None = None,
    destination: str | None = None,
    min_weight: float | None = None,
    max_weight: float | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    flash: str | None = None,
    error: str | None = None,
    status_code: int = 200,
):
    cargos, total = list_cargos(
        db,
        status=status,
        origin=origin,
        destination=destination,
        min_weight=min_weight,
        max_weight=max_weight,
        min_price=min_price,
        max_price=max_price,
        limit=100,
    )

    is_driver = user.role.value == "driver"
    state = verification_status(db, user.id) if is_driver else None

    return render(
        request,
        "cargos/list.html",
        user,
        status_code=status_code,
        error=error,
        flash=flash,
        cargos=cargos,
        total=total,
        is_driver=is_driver,
        is_verified=state == "verified",
        verification_state=state,
        active_status=status,
        filters={
            "origin": origin or "",
            "destination": destination or "",
            "min_weight": "" if min_weight is None else min_weight,
            "max_weight": "" if max_weight is None else max_weight,
            "min_price": "" if min_price is None else min_price,
            "max_price": "" if max_price is None else max_price,
        },
    )


@router.get("/cargos")
def cargos_page(
    request: Request,
    status: Literal["available", "booked", "all"] = "available",
    tab: Literal["active", "suggested", "trips"] = "active",
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort: Annotated[str | None, Query(max_length=20)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    origin: Annotated[str | None, Query(max_length=200)] = None,
    destination: Annotated[str | None, Query(max_length=200)] = None,
    min_weight: Annotated[float | None, Query()] = None,
    max_weight: Annotated[float | None, Query()] = None,
    min_price: Annotated[float | None, Query()] = None,
    max_price: Annotated[float | None, Query()] = None,
    ok: str | None = None,
    user: User = Depends(require_authenticated),
    db: Session = Depends(get_db),
):
    is_admin = user.role.value == "admin"
    is_driver = user.role.value == "driver"
    if not is_admin and status != "available":
        raise Forbidden()

    error = None
    if (
        min_weight is not None
        and max_weight is not None
        and min_weight > max_weight
    ):
        error = "کمینه وزن نباید بیشتر از بیشینه وزن باشد."
    elif (
        min_price is not None
        and max_price is not None
        and min_price > max_price
    ):
        error = "کمینه قیمت نباید بیشتر از بیشینه قیمت باشد."

    if is_driver:
        return _render_driver_list(
            request,
            user,
            db,
            tab=tab,
            q=q or "",
            sort=sort or "newest",
            min_weight=min_weight,
            max_weight=max_weight,
            min_price=min_price,
            max_price=max_price,
            page=page,
            page_size=page_size,
            flash=flash_for(ok),
            error=error,
            status_code=422 if error else 200,
        )

    if error:
        return render(
            request,
            "cargos/list.html",
            user,
            status_code=422,
            error=error,
            cargos=[],
            total=0,
            is_driver=False,
            is_verified=False,
            verification_state=None,
            active_status=status,
            filters={
                "origin": origin or "",
                "destination": destination or "",
                "min_weight": "" if min_weight is None else min_weight,
                "max_weight": "" if max_weight is None else max_weight,
                "min_price": "" if min_price is None else min_price,
                "max_price": "" if max_price is None else max_price,
            },
        )

    return _render_list(
        request,
        user,
        db,
        status=status,
        origin=origin,
        destination=destination,
        min_weight=min_weight,
        max_weight=max_weight,
        min_price=min_price,
        max_price=max_price,
        flash=flash_for(ok),
    )


@router.post("/cargos/{cargo_id}/book")
def book_cargo_page(
    request: Request,
    cargo_id: int,
    user: User = Depends(require_driver),
    db: Session = Depends(get_db),
):
    try:
        book_cargo(db, cargo_id=cargo_id, driver=user)
    except DomainError as exc:
        if user.role.value == "driver":
            return _render_driver_list(
                request, user, db, error=exc.message, status_code=exc.status_code
            )
        return _render_list(
            request,
            user,
            db,
            error=exc.message,
            status_code=exc.status_code,
        )

    return RedirectResponse(url="/cargos?ok=booked", status_code=303)
