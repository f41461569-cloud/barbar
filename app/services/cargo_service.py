"""Cargo create/list/detail queries (SPEC-core §5.2, §7.4)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.auth.normalization import CARGO_TYPES
from app.models import Cargo
from app.schemas import CargoCreate
from app.services.cargo_expiry import default_expiry
from app.services.errors import CargoNotFound


def create_cargo(db: Session, *, shipper_id: int, data: CargoCreate) -> Cargo:
    now = datetime.utcnow()
    cargo = Cargo(
        shipper_id=shipper_id,
        title=data.title,
        origin=data.origin,
        destination=data.destination,
        weight_kg=data.weight_kg,
        price=data.price,
        status="available",
        # ADR 014: optional type and a 48-hour ad lifetime.
        cargo_type=data.cargo_type,
        created_at=now,
        expires_at=default_expiry(now),
    )
    db.add(cargo)
    db.commit()
    db.refresh(cargo)
    return cargo


SORTABLE = ("newest", "price_desc", "price_asc", "weight_desc")


def _apply_sort(query, sort: str | None):
    """Order the list. ``None`` keeps the legacy ``id DESC`` order."""

    if sort == "price_desc":
        return query.order_by(Cargo.price.desc(), Cargo.id.desc())
    if sort == "price_asc":
        return query.order_by(Cargo.price.asc(), Cargo.id.desc())
    if sort == "weight_desc":
        return query.order_by(Cargo.weight_kg.desc(), Cargo.id.desc())
    if sort == "newest":
        # Legacy rows have NULL created_at; keep them last on every database.
        return query.order_by(Cargo.created_at.desc().nullslast(), Cargo.id.desc())
    return query.order_by(Cargo.id.desc())


def list_cargos(
    db: Session,
    *,
    status: str = "available",
    origin: str | None = None,
    destination: str | None = None,
    q: str | None = None,
    sort: str | None = None,
    cargo_type: str | None = None,
    min_weight: float | None = None,
    max_weight: float | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Cargo], int]:
    query = db.query(Cargo)

    if status != "all":
        query = query.filter(Cargo.status == status)
    if status == "available":
        # ADR 014: expired ads leave the open list; rows without a stated
        # expiry stay visible (legacy data).
        query = query.filter(
            or_(Cargo.expires_at.is_(None), Cargo.expires_at > datetime.utcnow())
        )
    if origin is not None:
        query = query.filter(
            func.lower(Cargo.origin).contains(origin.strip().lower())
        )
    if destination is not None:
        query = query.filter(
            func.lower(Cargo.destination).contains(
                destination.strip().lower()
            )
        )
    text = (q or "").strip()
    if text:
        like = f"%{text.lower()}%"
        query = query.filter(
            func.lower(Cargo.origin).like(like)
            | func.lower(Cargo.destination).like(like)
        )
    if cargo_type in CARGO_TYPES:
        query = query.filter(Cargo.cargo_type == cargo_type)
    if min_weight is not None:
        query = query.filter(Cargo.weight_kg >= min_weight)
    if max_weight is not None:
        query = query.filter(Cargo.weight_kg <= max_weight)
    if min_price is not None:
        query = query.filter(Cargo.price >= min_price)
    if max_price is not None:
        query = query.filter(Cargo.price <= max_price)

    total = query.count()
    items = _apply_sort(query, sort).offset(offset).limit(limit).all()
    return items, total


def get_cargo(db: Session, cargo_id: int) -> Cargo:
    cargo = db.get(Cargo, cargo_id)
    if cargo is None:
        raise CargoNotFound()
    return cargo
