"""cargo type, created_at and expires_at (ADR 014)

Revision ID: d4f1c7a92e30
Revises: b7e2c8a41d90
Create Date: 2026-12-09 23:10:00.000000

Additive only. Legacy rows keep NULL timestamps; the migration does not invent
dates. No API or response schema changes.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4f1c7a92e30"
down_revision: Union[str, None] = "b7e2c8a41d90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("cargos") as batch_op:
        batch_op.add_column(sa.Column("cargo_type", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("created_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("expires_at", sa.DateTime(), nullable=True))
        batch_op.create_index(
            "ix_cargos_status_expires", ["status", "expires_at"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("cargos") as batch_op:
        batch_op.drop_index("ix_cargos_status_expires")
        batch_op.drop_column("expires_at")
        batch_op.drop_column("created_at")
        batch_op.drop_column("cargo_type")
