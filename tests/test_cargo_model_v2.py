"""Cargo type and expiry data layer (SPEC-cargo-list-v2 C1/C2, ADR 014).

Written before the implementation (TDD, phase 1).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import inspect

from app.database import SessionLocal
from app.models import Cargo
from app.schemas import CargoCreate
from app.services.cargo_expiry import (
    CARGO_TTL_HOURS,
    default_expiry,
    is_expired,
    remaining_text,
)
from app.services.cargo_service import create_cargo, list_cargos
from tests.support import make_cargo, make_user


def _payload(**overrides) -> CargoCreate:
    data = {
        "title": "بار آزمایشی نوع و مهلت",
        "origin": "تهران",
        "destination": "اصفهان",
        "weight_kg": 1200,
        "price": 25_000_000,
    }
    data.update(overrides)
    return CargoCreate(**data)


def _session():
    db = SessionLocal()
    return db


# --------------------------------------------------------------------------- #
# Schema
# --------------------------------------------------------------------------- #


def test_cargo_has_type_created_and_expires_columns():
    columns = {column.name: column for column in Cargo.__table__.columns}
    assert "cargo_type" in columns
    assert "created_at" in columns
    assert "expires_at" in columns
    for name in ("cargo_type", "created_at", "expires_at"):
        assert columns[name].nullable is True, name

    indexes = {index.name for index in Cargo.__table__.indexes}
    assert "ix_cargos_status_expires" in indexes


def test_cargo_type_must_be_in_cargo_types():
    shipper = make_user("shipper")
    db = _session()
    try:
        with pytest.raises(ValidationError):
            create_cargo(
                db, shipper_id=shipper.id, data=_payload(cargo_type="spaceship")
            )
    finally:
        db.close()


def test_empty_cargo_type_becomes_null():
    shipper = make_user("shipper")
    db = _session()
    try:
        cargo = create_cargo(db, shipper_id=shipper.id, data=_payload(cargo_type=""))
        assert cargo.cargo_type is None
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Create path
# --------------------------------------------------------------------------- #


def test_new_cargo_sets_created_at_and_default_expiry():
    shipper = make_user("shipper")
    db = _session()
    try:
        cargo = create_cargo(
            db, shipper_id=shipper.id, data=_payload(cargo_type="general")
        )
        assert cargo.cargo_type == "general"
        assert cargo.created_at is not None
        assert cargo.expires_at is not None
        delta = cargo.expires_at - cargo.created_at
        assert abs(delta - timedelta(hours=CARGO_TTL_HOURS)) < timedelta(minutes=1)
    finally:
        db.close()


def test_lexpiry_is_not_invented_for_legacy_rows():
    shipper = make_user("shipper")
    db = _session()
    try:
        legacy = Cargo(
            shipper_id=shipper.id,
            title="بار قدیمی بدون زمان",
            origin="شیراز",
            destination="یزد",
            weight_kg=800,
            price=9_000_000,
            status="available",
        )
        db.add(legacy)
        db.commit()
        db.refresh(legacy)
        assert legacy.created_at is None
        assert legacy.expires_at is None
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Expiry helpers (pure)
# --------------------------------------------------------------------------- #


def test_default_expiry_is_48_hours_after_now():
    now = datetime(2026, 12, 9, 12, 0, 0)
    assert default_expiry(now) == now + timedelta(hours=48)


def test_remaining_text_variants():
    now = datetime(2026, 12, 9, 12, 0, 0)

    assert remaining_text(None, now) == "بدون مهلت اعلام‌شده"
    assert remaining_text(now + timedelta(minutes=30), now) == "۳۰ دقیقه دیگر"
    assert remaining_text(now + timedelta(hours=2), now) == "۲ ساعت دیگر"
    assert (
        remaining_text(now + timedelta(hours=1, minutes=30), now)
        == "۱ ساعت و ۳۰ دقیقه دیگر"
    )
    assert remaining_text(now + timedelta(minutes=1), now) == "۱ دقیقه دیگر"
    assert remaining_text(now, now) == "منقضی شده"
    assert remaining_text(now - timedelta(hours=1), now) == "منقضی شده"


def test_is_expired():
    now = datetime(2026, 12, 9, 12, 0, 0)
    assert is_expired(None, now) is False
    assert is_expired(now - timedelta(seconds=1), now) is True
    assert is_expired(now + timedelta(seconds=1), now) is False


# --------------------------------------------------------------------------- #
# Available list
# --------------------------------------------------------------------------- #


def test_expired_cargo_is_hidden_from_available_list():
    shipper = make_user("shipper")
    marker = f"شهر-مهلت-{uuid.uuid4().hex[:8]}"
    db = _session()
    try:
        expired = create_cargo(
            db,
            shipper_id=shipper.id,
            data=_payload(origin=marker, cargo_type="general"),
        )
        expired.expires_at = datetime.utcnow() - timedelta(hours=1)
        db.commit()

        items, total = list_cargos(db, status="available", origin=marker)
        assert expired.id not in [item.id for item in items]
        assert total == 0
    finally:
        db.close()


def test_cargo_without_expiry_stays_in_available_list():
    shipper = make_user("shipper")
    # A unique marker keeps leftovers from earlier runs out of the count.
    marker = f"شهر-بدون-مهلت-{uuid.uuid4().hex[:8]}"
    legacy = make_cargo(shipper, origin=marker)
    db = _session()
    try:
        items, total = list_cargos(db, status="available", origin=marker)
        assert legacy.id in [item.id for item in items]
        assert total == 1
    finally:
        db.close()
