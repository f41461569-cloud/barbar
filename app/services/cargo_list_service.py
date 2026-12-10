"""Driver cargo list tabs (SPEC-cargo-list-v2 D6-D8, D11).

Page-level queries only. The JSON API keeps using ``cargo_service.list_cargos``
with its old defaults, so API output does not change.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.auth.normalization import CARGO_TYPES
from app.models import Booking, Cargo, User
from app.services.cargo_service import SORTABLE, list_cargos

TABS = ("active", "suggested", "trips")
PAGE_SIZE_MAX = 100

CITY_SLUGS = {
    "تهران": "tehran",
    "اصفهان": "isfahan",
    "مشهد": "mashhad",
    "شیراز": "shiraz",
    "تبریز": "tabriz",
    "بندرعباس": "bandar-abbas",
    "کرج": "karaj",
    "اهواز": "ahvaz",
    "قم": "qom",
    "کرمان": "kerman",
    "رشت": "rasht",
    "یزد": "yazd",
    "اراک": "arak",
    "کرمانشاه": "kermanshah",
}
_SLUGS = set(CITY_SLUGS.values())

_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_DECIMAL = "٫"
_THOUSANDS = "٬"


def _fa(text: str) -> str:
    return text.translate(_PERSIAN_DIGITS)


def _normalize_page(page: int, page_size: int) -> tuple[int, int]:
    return max(page, 1), min(max(page_size, 1), PAGE_SIZE_MAX)


def _clean_sort(sort: str | None, fallback: str = "newest") -> str:
    return sort if sort in SORTABLE else fallback


def weight_label(weight_kg: float) -> str:
    """«۱۵ تن», «۱٫۵ تن», «۸۰۰ کیلوگرم»."""

    value = float(weight_kg or 0)
    if value < 1000:
        return f"{_fa(str(int(round(value))))} کیلوگرم"

    tons = value / 1000
    if abs(tons - round(tons)) < 0.05:
        return f"{_fa(str(int(round(tons))))} تن"
    text = f"{tons:.1f}".rstrip("0").rstrip(".")
    return f"{_fa(text).replace('.', _DECIMAL)} تن"


def price_fa(price: float) -> str:
    """«۲۵٬۰۰۰٬۰۰۰ تومان»."""

    value = int(round(float(price or 0)))
    return f"{_fa(f'{value:,}').replace(',', _THOUSANDS)} تومان"


def city_slug(city: str | None) -> str | None:
    """Slug of a known city, else ``None`` (the template shows a text tile)."""

    if not city:
        return None
    text = str(city).strip()
    if not text:
        return None

    compact = text.replace(" ", "").replace("‌", "")
    for name, slug in CITY_SLUGS.items():
        if compact == name.replace(" ", ""):
            return slug

    lowered = text.lower().replace(" ", "-")
    return lowered if lowered in _SLUGS else None


def active_cargos(
    db: Session,
    *,
    q: str | None = None,
    sort: str | None = "newest",
    cargo_type: str | None = None,
    origin: str | None = None,
    destination: str | None = None,
    min_weight: float | None = None,
    max_weight: float | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    page: int = 1,
    page_size: int = 20,
    now: datetime | None = None,
) -> tuple[list[Cargo], int]:
    page, page_size = _normalize_page(page, page_size)
    return list_cargos(
        db,
        status="available",
        q=q,
        sort=_clean_sort(sort),
        cargo_type=cargo_type,
        origin=origin,
        destination=destination,
        min_weight=min_weight,
        max_weight=max_weight,
        min_price=min_price,
        max_price=max_price,
        limit=page_size,
        offset=(page - 1) * page_size,
    )


def suggested_cargos(
    db: Session,
    *,
    driver: User,
    q: str | None = None,
    sort: str | None = "price_desc",
    page: int = 1,
    page_size: int = 20,
    now: datetime | None = None,
) -> tuple[list[tuple[Cargo, str]], int]:
    """Available cargos that match the driver's preference (D7).

    Each row carries its reason: ``"preference"`` when the type matched,
    ``"all"`` when the driver has no preference and every open cargo is shown.
    """

    preference = (driver.cargo_type_preference or "").lower()
    reason = "preference" if preference in CARGO_TYPES else "all"

    items, total = active_cargos(
        db,
        q=q,
        sort=_clean_sort(sort, fallback="price_desc"),
        cargo_type=preference if reason == "preference" else None,
        page=page,
        page_size=page_size,
        now=now,
    )
    return [(cargo, reason) for cargo in items], total


def current_trips(
    db: Session,
    *,
    driver: User,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[Booking, Cargo]], int]:
    """This driver's ``confirmed`` bookings, newest first (D8)."""

    page, page_size = _normalize_page(page, page_size)
    query = (
        db.query(Booking, Cargo)
        .join(Cargo, Booking.cargo_id == Cargo.id)
        .filter(Booking.driver_id == driver.id, Booking.status == "confirmed")
    )
    total = query.count()
    rows = (
        query.order_by(Booking.created_at.desc().nullslast(), Booking.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return [(booking, cargo) for booking, cargo in rows], total


def tab_counts(db: Session, *, driver: User, now: datetime | None = None) -> dict[str, int]:
    active_total = active_cargos(db, page_size=1, now=now)[1]
    suggested_total = suggested_cargos(db, driver=driver, page_size=1, now=now)[1]
    trips_total = current_trips(db, driver=driver, page_size=1)[1]
    return {
        "active": active_total,
        "suggested": suggested_total,
        "trips": trips_total,
    }
