"""driver/carrier profiles and fleet vehicles (ADR 013)

Revision ID: b7e2c8a41d90
Revises: 9c1d4f7a2b55
Create Date: 2026-12-09 21:20:00.000000

Additive only: three new tables plus a backfill that copies the legacy
``users`` columns into ``driver_profiles`` and creates one ``carrier_profiles``
row per carrier account. No existing table or column changes.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e2c8a41d90"
down_revision: Union[str, None] = "9c1d4f7a2b55"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "driver_profiles",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("national_id", sa.String(length=10), nullable=True),
        sa.Column("license_number", sa.String(length=30), nullable=True),
        sa.Column("truck_type", sa.String(length=20), nullable=True),
        sa.Column("plate_number", sa.String(length=20), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )

    op.create_table(
        "carrier_profiles",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("national_id", sa.String(length=10), nullable=True),
        sa.Column("company_name", sa.String(length=200), nullable=False),
        sa.Column("company_reg_number", sa.String(length=50), nullable=True),
        sa.Column(
            "declared_fleet_size",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
        sa.UniqueConstraint("company_reg_number"),
    )

    op.create_table(
        "fleet_vehicles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("carrier_id", sa.Integer(), nullable=False),
        sa.Column("driver_name", sa.String(length=100), nullable=False),
        sa.Column("driver_phone", sa.String(length=20), nullable=False),
        sa.Column("plate_number", sa.String(length=20), nullable=False),
        sa.Column("truck_type", sa.String(length=20), nullable=False),
        sa.Column("capacity_kg", sa.Integer(), nullable=False),
        sa.Column(
            "status", sa.String(length=20), nullable=False, server_default="available"
        ),
        sa.Column("current_location", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "capacity_kg > 0 AND capacity_kg <= 60000", name="ck_fleet_capacity"
        ),
        sa.CheckConstraint(
            "status IN ('available', 'on_trip', 'maintenance')", name="ck_fleet_status"
        ),
        sa.ForeignKeyConstraint(["carrier_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("carrier_id", "plate_number", name="uq_fleet_carrier_plate"),
    )
    op.create_index(
        "ix_fleet_vehicles_carrier_id", "fleet_vehicles", ["carrier_id"], unique=False
    )
    op.create_index(
        "ix_fleet_carrier_status",
        "fleet_vehicles",
        ["carrier_id", "status"],
        unique=False,
    )

    # Backfill driver profiles from the legacy users columns.
    op.execute(
        sa.text(
            """
            INSERT INTO driver_profiles
                (user_id, national_id, license_number, truck_type, plate_number, updated_at)
            SELECT u.id, u.national_id, u.license_number, u.truck_type, u.plate_number,
                   CURRENT_TIMESTAMP
            FROM users u
            WHERE lower(CAST(u.role AS TEXT)) = 'driver'
              AND (u.national_id IS NOT NULL OR u.license_number IS NOT NULL
                   OR u.plate_number IS NOT NULL)
              AND NOT EXISTS (
                  SELECT 1 FROM driver_profiles p WHERE p.user_id = u.id
              )
            """
        )
    )

    # Backfill carrier profiles; the registration number stays empty until an
    # admin fills it in (legacy accounts never had one).
    op.execute(
        sa.text(
            """
            INSERT INTO carrier_profiles
                (user_id, national_id, company_name, company_reg_number,
                 declared_fleet_size, updated_at)
            SELECT u.id, u.national_id, u.name, NULL, 1, CURRENT_TIMESTAMP
            FROM users u
            WHERE lower(CAST(u.role AS TEXT)) = 'carrier'
              AND NOT EXISTS (
                  SELECT 1 FROM carrier_profiles p WHERE p.user_id = u.id
              )
            """
        )
    )


def downgrade() -> None:
    op.drop_index("ix_fleet_carrier_status", table_name="fleet_vehicles")
    op.drop_index("ix_fleet_vehicles_carrier_id", table_name="fleet_vehicles")
    op.drop_table("fleet_vehicles")
    op.drop_table("carrier_profiles")
    op.drop_table("driver_profiles")
