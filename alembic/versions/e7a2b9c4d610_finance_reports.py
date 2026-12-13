"""wallet ledger, invoices and bills of lading (ADR 016)

Revision ID: e7a2b9c4d610
Revises: a3c9e5f18b42
Create Date: 2026-12-13 10:40:00.000000

Additive only: three new tables and their indexes. No existing table changes.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e7a2b9c4d610"
down_revision: Union[str, None] = "a3c9e5f18b42"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "wallet_transactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=True),
        sa.Column("tx_type", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=0), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=False),
        sa.Column("reference", sa.String(length=50), nullable=True),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="completed",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "tx_type IN ('credit', 'withdraw')", name="ck_wallet_tx_type"
        ),
        sa.CheckConstraint("amount > 0", name="ck_wallet_tx_amount_positive"),
        sa.CheckConstraint(
            "status IN ('pending', 'completed', 'failed')",
            name="ck_wallet_tx_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_wallet_tx_user_created",
        "wallet_transactions",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_wallet_tx_status_created",
        "wallet_transactions",
        ["status", "created_at"],
        unique=False,
    )

    op.create_table(
        "invoices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("invoice_number", sa.String(length=50), nullable=False),
        sa.Column("shipper_id", sa.Integer(), nullable=False),
        sa.Column("cargo_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=0), nullable=False),
        sa.Column(
            "status", sa.String(length=20), nullable=False, server_default="unpaid"
        ),
        sa.Column(
            "issued_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("paid_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint("amount >= 0", name="ck_invoice_amount_non_negative"),
        sa.CheckConstraint(
            "status IN ('unpaid', 'paid', 'cancelled')", name="ck_invoice_status"
        ),
        sa.ForeignKeyConstraint(["shipper_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["cargo_id"], ["cargos.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invoice_number"),
        sa.UniqueConstraint("cargo_id"),
    )
    op.create_index(
        "ix_invoices_status_issued",
        "invoices",
        ["status", "issued_at"],
        unique=False,
    )

    op.create_table(
        "bills_of_lading",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("bol_number", sa.String(length=50), nullable=False),
        sa.Column(
            "status", sa.String(length=20), nullable=False, server_default="issued"
        ),
        sa.Column(
            "issued_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("loaded_at", sa.DateTime(), nullable=True),
        sa.Column("delivered_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "status IN ('issued', 'loaded', 'in_transit', 'delivered', 'cancelled')",
            name="ck_bol_status",
        ),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("booking_id"),
        sa.UniqueConstraint("bol_number"),
    )


def downgrade() -> None:
    op.drop_table("bills_of_lading")
    op.drop_index("ix_invoices_status_issued", table_name="invoices")
    op.drop_table("invoices")
    op.drop_index("ix_wallet_tx_status_created", table_name="wallet_transactions")
    op.drop_index("ix_wallet_tx_user_created", table_name="wallet_transactions")
    op.drop_table("wallet_transactions")
