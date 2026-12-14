import sqlalchemy as sa
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime
from decimal import Decimal
import enum
from app.database import Base


class UserRole(str, enum.Enum):
    DRIVER = "driver"
    SHIPPER = "shipper"
    CARRIER = "carrier"
    ADMIN = "admin"


class User(Base):
    __tablename__ = "users"
    # Registration v2 (ADR 007): profile columns are nullable so legacy users and
    # direct-insert fixtures keep working; admins have no phone.
    __table_args__ = (
        Index("ix_users_username", "username", unique=True),
        Index("ix_users_national_id", "national_id", unique=True),
        Index("ix_users_license_number", "license_number", unique=True),
        Index("ix_users_plate_number", "plate_number", unique=False),
        # Dashboard v2 (ADR 008): whole Toman, never negative.
        CheckConstraint(
            "wallet_balance >= 0",
            name="ck_users_wallet_balance_non_negative",
        ),
        # Admin dashboard v2 (ADR 011): six-month "new users" series and the
        # trailing-30-day shipper growth counts are range scans on created_at.
        Index("ix_users_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(
        String(20), unique=True, index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole))
    username: Mapped[str] = mapped_column(String(50), nullable=True)
    national_id: Mapped[str] = mapped_column(String(10), nullable=True)
    license_number: Mapped[str] = mapped_column(String(30), nullable=True)
    truck_type: Mapped[str] = mapped_column(String(20), nullable=True)
    plate_number: Mapped[str] = mapped_column(String(20), nullable=True)
    cargo_type_preference: Mapped[str] = mapped_column(String(20), nullable=True)
    # ADR 008: authoritative balance in whole Toman, displayed by the driver
    # dashboard; no ledger exists yet, so nothing writes it from the app.
    wallet_balance: Mapped[Decimal] = mapped_column(
        Numeric(14, 0), nullable=False, default=0, server_default="0"
    )
    # ADR 011: account status for the admin "system status" donut. Additive with a
    # server default, and no write path yet (there is no user-management screen), so
    # every existing row stays active; no other feature reads it.
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Warehouse(Base):
    __tablename__ = "warehouses"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str] = mapped_column(String(500))
    timezone: Mapped[str] = mapped_column(String(50), default="Asia/Tehran")


class TimeSlot(Base):
    __tablename__ = "time_slots"
    id: Mapped[int] = mapped_column(primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"))
    start_time: Mapped[datetime] = mapped_column(DateTime, index=True)
    end_time: Mapped[datetime] = mapped_column(DateTime)
    capacity: Mapped[int] = mapped_column(Integer, default=1)
    __table_args__ = (
        UniqueConstraint("warehouse_id", "start_time", name="uq_warehouse_slot"),
    )


class Cargo(Base):
    __tablename__ = "cargos"
    id: Mapped[int] = mapped_column(primary_key=True)
    shipper_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(200))
    weight_kg: Mapped[float] = mapped_column(Float)
    origin: Mapped[str] = mapped_column(String(200))
    destination: Mapped[str] = mapped_column(String(200))
    price: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(50), default="available")
    # ADR 014: optional cargo type. NULL means "not stated" and renders as «بار عمومی».
    cargo_type: Mapped[str] = mapped_column(String(20), nullable=True)
    # ADR 014: nullable on purpose. Legacy rows keep NULL until a timestamp is known;
    # the migration never invents a date.
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    __table_args__ = (
        # Dashboard v2 counts available cargos on every load (ADR 008).
        Index("ix_cargos_status", "status"),
        # Shipper dashboard v2 scopes every count to one shipper (ADR 009).
        Index("ix_cargos_shipper_status", "shipper_id", "status"),
        # Cargo list v2: "available and not expired" (ADR 014).
        Index("ix_cargos_status_expires", "status", "expires_at"),
    )


class Booking(Base):
    __tablename__ = "bookings"
    id: Mapped[int] = mapped_column(primary_key=True)
    # Nullable: a cargo booking has no warehouse time slot (ADR 005).
    # Annotation stays non-union because SQLAlchemy 2.0.35 cannot parse
    # `Optional[...]` mapped annotations on Python 3.14; `nullable=True` is
    # authoritative here.
    time_slot_id: Mapped[int] = mapped_column(
        ForeignKey("time_slots.id"), nullable=True
    )
    driver_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    cargo_id: Mapped[int] = mapped_column(
        ForeignKey("cargos.id"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(50), default="confirmed")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__ = (
        # Dashboard v2 filters by driver + status for counts and the trip card.
        Index("ix_bookings_driver_status", "driver_id", "status"),
        UniqueConstraint("time_slot_id", "driver_id", name="uq_slot_driver"),
        # Database backstop for "at most one confirmed booking per cargo" (ADR 005).
        Index(
            "uq_bookings_cargo_confirmed",
            "cargo_id",
            unique=True,
            postgresql_where=text("status = 'confirmed'"),
            sqlite_where=text("status = 'confirmed'"),
        ),
        # Admin dashboard (ADR 010): bounded weekly range query for the chart.
        Index("ix_bookings_created_at", "created_at"),
        # Admin dashboard (ADR 010): delivered EXISTS / delivered-income sum. The
        # confirmed index above is unique and covers 'confirmed' only.
        Index(
            "ix_bookings_cargo_completed",
            "cargo_id",
            postgresql_where=text("status = 'completed'"),
            sqlite_where=text("status = 'completed'"),
        ),
    )


@event.listens_for(User, "after_insert")
def _assign_primary_role(_mapper, connection, target: User) -> None:
    """Every new user gets a ``user_roles`` row for the primary role (ADR 012)."""

    role_id = connection.execute(
        sa.select(Role.__table__.c.id).where(Role.__table__.c.code == target.role.value)
    ).scalar()
    if role_id is None:
        return
    connection.execute(
        UserRoleAssignment.__table__.insert().values(
            user_id=target.id,
            role_id=role_id,
            assigned_at=datetime.utcnow(),
        )
    )


class DriverDocument(Base):
    """One active license or national-ID row per driver (ADR 006)."""

    __tablename__ = "driver_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    doc_type: Mapped[str] = mapped_column(String(20))
    stored_path: Mapped[str] = mapped_column(String(500))
    original_filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    rejection_reason: Mapped[str] = mapped_column(String(500), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    reviewed_by_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    __table_args__ = (
        UniqueConstraint(
            "driver_id", "doc_type", name="uq_driver_document_type"
        ),
        CheckConstraint(
            "doc_type IN ('license', 'national_id')",
            name="ck_driver_document_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_driver_document_status",
        ),
        Index(
            "ix_driver_documents_status_uploaded",
            "status",
            "uploaded_at",
        ),
    )


class DriverProfile(Base):
    """Driver-specific profile (ADR 013). Mirrors the legacy ``users`` columns."""

    __tablename__ = "driver_profiles"
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    national_id: Mapped[str] = mapped_column(String(10), nullable=True)
    license_number: Mapped[str] = mapped_column(String(30), nullable=True)
    truck_type: Mapped[str] = mapped_column(String(20), nullable=True)
    plate_number: Mapped[str] = mapped_column(String(20), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, server_default=text("CURRENT_TIMESTAMP")
    )


class CarrierProfile(Base):
    """Carrier company profile (ADR 013).

    ``company_reg_number`` is nullable because legacy carrier accounts were
    created before the field existed; the admin page fills it in.
    """

    __tablename__ = "carrier_profiles"
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    national_id: Mapped[str] = mapped_column(String(10), nullable=True)
    company_name: Mapped[str] = mapped_column(String(200))
    company_reg_number: Mapped[str] = mapped_column(
        String(50), nullable=True, unique=True
    )
    declared_fleet_size: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, server_default=text("CURRENT_TIMESTAMP")
    )


class FleetVehicle(Base):
    """One vehicle in a carrier's fleet (ADR 013)."""

    __tablename__ = "fleet_vehicles"
    id: Mapped[int] = mapped_column(primary_key=True)
    carrier_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    driver_name: Mapped[str] = mapped_column(String(100))
    driver_phone: Mapped[str] = mapped_column(String(20))
    plate_number: Mapped[str] = mapped_column(String(20))
    truck_type: Mapped[str] = mapped_column(String(20))
    capacity_kg: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(
        String(20), default="available", server_default="available"
    )
    current_location: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    __table_args__ = (
        UniqueConstraint("carrier_id", "plate_number", name="uq_fleet_carrier_plate"),
        CheckConstraint(
            "capacity_kg > 0 AND capacity_kg <= 60000",
            name="ck_fleet_capacity",
        ),
        CheckConstraint(
            "status IN ('available', 'on_trip', 'maintenance')",
            name="ck_fleet_status",
        ),
        Index("ix_fleet_carrier_status", "carrier_id", "status"),
    )


class SystemLog(Base):
    """Read-only activity log for the admin dashboard feed (ADR 011).

    No producer is wired in this change: tests insert rows directly and the
    dashboard shows an empty state in production until a writer exists. The
    dashboard route itself never writes here.
    """

    __tablename__ = "system_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # Machine code (``document.approved``); the page maps it to a Persian label
    # and falls back to the escaped raw code.
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(30), nullable=True)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=True)
    message: Mapped[str] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__ = (
        # Latest-five ordering of the activity feed.
        Index("ix_system_logs_created_at", "created_at"),
    )


class SystemSetting(Base):
    """Editable global setting for ``/admin/settings`` (ADR 017).

    ``key`` is the primary key; the service validates and normalizes each value
    before it is stored here. Environment secrets (``SECRET_KEY``,
    ``ADMIN_CODE``) are deliberately not part of this table.
    """

    __tablename__ = "system_settings"
    __table_args__ = (
        CheckConstraint(
            "value_type IN ('string', 'integer', 'boolean', 'json')",
            name="ck_system_setting_type",
        ),
    )

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(String(300), nullable=False)
    value_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="string", server_default="string"
    )
    description: Mapped[str] = mapped_column(String(300), nullable=True)
    updated_by_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, server_default=text("CURRENT_TIMESTAMP")
    )


class Role(Base):
    """Assignable role (ADR 012). ``users.role`` stays the primary role."""

    __tablename__ = "roles"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    title_fa: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(String(200), nullable=True)
    is_public_registrable: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Permission(Base):
    """Fine-grained operation permission (``cargo:book``)."""

    __tablename__ = "permissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    module: Mapped[str] = mapped_column(String(30), index=True)
    title_fa: Mapped[str] = mapped_column(String(100))


class UserRoleAssignment(Base):
    """Many-to-many ``user_roles`` row (ADR 012)."""

    __tablename__ = "user_roles"
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    assigned_by_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__ = (Index("ix_user_roles_role_id", "role_id"),)


class RolePermission(Base):
    """Many-to-many ``role_permissions`` row (ADR 012)."""

    __tablename__ = "role_permissions"
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    permission_id: Mapped[int] = mapped_column(
        ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True
    )
    granted_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class UserSession(Base):
    """One row per issued JWT so an admin can revoke access (ADR 012, D9)."""

    __tablename__ = "user_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_jti: Mapped[str] = mapped_column(String(64), unique=True)
    ip_address: Mapped[str] = mapped_column(String(60), nullable=True)
    user_agent: Mapped[str] = mapped_column(String(300), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class WalletTransaction(Base):
    """Immutable wallet ledger row (ADR 016).

    Rows are never edited or deleted. The only write after insert is
    ``settle_payout``: a ``pending`` withdrawal becomes ``completed``.
    """

    __tablename__ = "wallet_transactions"
    __table_args__ = (
        CheckConstraint(
            "tx_type IN ('credit', 'withdraw')", name="ck_wallet_tx_type"
        ),
        CheckConstraint("amount > 0", name="ck_wallet_tx_amount_positive"),
        CheckConstraint(
            "status IN ('pending', 'completed', 'failed')",
            name="ck_wallet_tx_status",
        ),
        Index("ix_wallet_tx_user_created", "user_id", "created_at"),
        Index("ix_wallet_tx_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="SET NULL"), nullable=True
    )
    tx_type: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 0))
    description: Mapped[str] = mapped_column(String(300))
    reference: Mapped[str] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="completed", server_default="completed"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, server_default=text("CURRENT_TIMESTAMP")
    )


class Invoice(Base):
    """One invoice per shipper cargo (ADR 016)."""

    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_invoice_amount_non_negative"),
        CheckConstraint(
            "status IN ('unpaid', 'paid', 'cancelled')", name="ck_invoice_status"
        ),
        Index("ix_invoices_status_issued", "status", "issued_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_number: Mapped[str] = mapped_column(String(50), unique=True)
    shipper_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    cargo_id: Mapped[int] = mapped_column(ForeignKey("cargos.id"), unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 0))
    status: Mapped[str] = mapped_column(
        String(20), default="unpaid", server_default="unpaid"
    )
    issued_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    paid_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)


class BillOfLading(Base):
    """Digital bill of lading, one per booking (ADR 016).

    The table is created in phase 5; the shipper tracking UI lands in phase 8.
    """

    __tablename__ = "bills_of_lading"
    __table_args__ = (
        CheckConstraint(
            "status IN ('issued', 'loaded', 'in_transit', 'delivered', 'cancelled')",
            name="ck_bol_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), unique=True
    )
    bol_number: Mapped[str] = mapped_column(String(50), unique=True)
    status: Mapped[str] = mapped_column(
        String(20), default="issued", server_default="issued"
    )
    issued_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    loaded_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    delivered_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)


class Complaint(Base):
    """Support ticket / complaint (ADR 010 read model, ADR 015 write flow)."""

    __tablename__ = "complaints"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cargo_id: Mapped[int] = mapped_column(
        ForeignKey("cargos.id", ondelete="SET NULL"), nullable=True
    )
    subject: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(1000), nullable=True)
    severity: Mapped[str] = mapped_column(
        String(20), default="medium", server_default="medium"
    )
    status: Mapped[str] = mapped_column(
        String(20), default="open", server_default="open"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    resolved_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    __table_args__ = (
        CheckConstraint(
            "severity IN ('low', 'medium', 'high')",
            name="ck_complaints_severity",
        ),
        CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved')",
            name="ck_complaints_status",
        ),
        Index("ix_complaints_created_at", "created_at"),
        Index("ix_complaints_status", "status"),
    )


class ComplaintComment(Base):
    """One message on a support ticket (ADR 015)."""

    __tablename__ = "complaint_comments"
    id: Mapped[int] = mapped_column(primary_key=True)
    complaint_id: Mapped[int] = mapped_column(
        ForeignKey("complaints.id", ondelete="CASCADE")
    )
    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    __table_args__ = (
        Index("ix_complaint_comments_complaint", "complaint_id", "id"),
    )
