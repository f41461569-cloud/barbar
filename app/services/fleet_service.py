"""Fleet vehicle CRUD (SPEC A.5, ADR 013).

Shared by the admin company page now and by the carrier panel later, so every
rule lives here: validation, per-carrier plate uniqueness, ownership and the
audit trail.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.normalization import TRUCK_TYPES, normalize_phone
from app.models import FleetVehicle, SystemLog, User
from app.services.errors import (
    DuplicatePlate,
    Forbidden,
    InvalidVehicleData,
    VehicleNotFound,
    VehicleOnTrip,
)

VEHICLE_STATUSES = ("available", "on_trip", "maintenance")
STATUS_LABELS = {
    "available": "آماده",
    "on_trip": "در سفر",
    "maintenance": "تعمیرگاه",
}
CAPACITY_MIN, CAPACITY_MAX = 1, 60000


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _fail(message: str) -> None:
    raise InvalidVehicleData(message)


def _clean(data: dict, *, partial: bool) -> dict:
    """Validate the payload and return only the accepted fields."""

    clean: dict = {}

    if "plate_number" in data or not partial:
        plate = str(data.get("plate_number", "")).strip()
        if not 5 <= len(plate) <= 20:
            _fail("شماره پلاک باید بین ۵ تا ۲۰ کاراکتر باشد.")
        clean["plate_number"] = plate

    if "driver_name" in data or not partial:
        name = str(data.get("driver_name", "")).strip()
        if not 2 <= len(name) <= 100:
            _fail("نام رانندهٔ ناوگان معتبر نیست.")
        clean["driver_name"] = name

    if "driver_phone" in data or not partial:
        phone = normalize_phone(str(data.get("driver_phone", "")))
        if phone is None:
            _fail("شماره تلفن رانندهٔ ناوگان معتبر نیست.")
        clean["driver_phone"] = phone

    if "truck_type" in data or not partial:
        truck_type = str(data.get("truck_type", "")).strip().lower()
        if truck_type not in TRUCK_TYPES:
            _fail("نوع خودرو معتبر نیست.")
        clean["truck_type"] = truck_type

    if "capacity_kg" in data or not partial:
        try:
            capacity = int(data.get("capacity_kg"))
        except (TypeError, ValueError):
            _fail("ظرفیت خودرو باید عدد باشد.")
        if not CAPACITY_MIN <= capacity <= CAPACITY_MAX:
            _fail("ظرفیت خودرو باید بین ۱ تا ۶۰٬۰۰۰ کیلوگرم باشد.")
        clean["capacity_kg"] = capacity

    if "status" in data or not partial:
        status = str(data.get("status", "")).strip().lower()
        if status not in VEHICLE_STATUSES:
            _fail("وضعیت خودرو معتبر نیست.")
        clean["status"] = status

    if "current_location" in data or not partial:
        location = str(data.get("current_location", "")).strip()
        if not 2 <= len(location) <= 200:
            _fail("موقعیت فعلی خودرو معتبر نیست.")
        clean["current_location"] = location

    return clean


def _log(db: Session, *, action: str, vehicle: FleetVehicle, actor: User | None, message: str) -> None:
    db.add(
        SystemLog(
            actor_id=actor.id if actor is not None else None,
            action=action,
            entity_type="vehicle",
            entity_id=vehicle.id,
            message=message[:300],
        )
    )


def _owned(db: Session, *, carrier_id: int, vehicle_id: int) -> FleetVehicle:
    vehicle = db.get(FleetVehicle, vehicle_id)
    if vehicle is None:
        raise VehicleNotFound()
    if vehicle.carrier_id != carrier_id:
        raise Forbidden()
    return vehicle


def create_vehicle(
    db: Session, *, carrier_id: int, data: dict, actor: User | None = None
) -> FleetVehicle:
    values = _clean(data, partial=False)

    exists = (
        db.query(FleetVehicle)
        .filter(
            FleetVehicle.carrier_id == carrier_id,
            FleetVehicle.plate_number == values["plate_number"],
        )
        .one_or_none()
    )
    if exists is not None:
        raise DuplicatePlate()

    vehicle = FleetVehicle(carrier_id=carrier_id, **values)
    db.add(vehicle)
    try:
        db.flush()
        _log(
            db,
            action="fleet.vehicle_created",
            vehicle=vehicle,
            actor=actor,
            message=f"خودرو {vehicle.plate_number} به ناوگان اضافه شد",
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DuplicatePlate()
    db.refresh(vehicle)
    return vehicle


def update_vehicle(
    db: Session,
    *,
    carrier_id: int,
    vehicle_id: int,
    data: dict,
    actor: User | None = None,
) -> FleetVehicle:
    vehicle = _owned(db, carrier_id=carrier_id, vehicle_id=vehicle_id)
    values = _clean(data, partial=True)

    # A vehicle in transit cannot be sent to the workshop or freed: the trip
    # must be completed first (SPEC D.2 error case).
    if (
        vehicle.status == "on_trip"
        and "status" in values
        and values["status"] != "on_trip"
    ):
        raise VehicleOnTrip()

    if "plate_number" in values and values["plate_number"] != vehicle.plate_number:
        clash = (
            db.query(FleetVehicle)
            .filter(
                FleetVehicle.carrier_id == carrier_id,
                FleetVehicle.plate_number == values["plate_number"],
                FleetVehicle.id != vehicle.id,
            )
            .one_or_none()
        )
        if clash is not None:
            raise DuplicatePlate()

    for key, value in values.items():
        setattr(vehicle, key, value)

    try:
        _log(
            db,
            action="fleet.vehicle_updated",
            vehicle=vehicle,
            actor=actor,
            message=f"خودرو {vehicle.plate_number} ویرایش شد",
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DuplicatePlate()
    db.refresh(vehicle)
    return vehicle


def delete_vehicle(
    db: Session, *, carrier_id: int, vehicle_id: int, actor: User | None = None
) -> None:
    vehicle = _owned(db, carrier_id=carrier_id, vehicle_id=vehicle_id)
    _log(
        db,
        action="fleet.vehicle_deleted",
        vehicle=vehicle,
        actor=actor,
        message=f"خودرو {vehicle.plate_number} از ناوگان حذف شد",
    )
    db.delete(vehicle)
    db.commit()


def list_vehicles(
    db: Session, *, carrier_id: int, status: str | None = None
) -> list[FleetVehicle]:
    query = db.query(FleetVehicle).filter(FleetVehicle.carrier_id == carrier_id)
    if status in VEHICLE_STATUSES:
        query = query.filter(FleetVehicle.status == status)
    return query.order_by(FleetVehicle.id.asc()).all()
