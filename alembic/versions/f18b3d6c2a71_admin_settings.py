"""system_settings table and its default rows (ADR 017)

Revision ID: f18b3d6c2a71
Revises: e7a2b9c4d610
Create Date: 2026-12-14 10:00:00.000000

Additive only: one new table and four seed rows. No existing table changes.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f18b3d6c2a71"
down_revision: Union[str, None] = "e7a2b9c4d610"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULTS = (
    (
        "min_withdraw_toman",
        "100000",
        "integer",
        "حداقل مبلغ درخواست تسویهٔ کیف پول",
    ),
    ("max_doc_bytes", "5242880", "integer", "حداکثر حجم فایل مدرک"),
    ("max_cargo_weight_kg", "40000", "integer", "حداکثر وزن مجاز بار"),
    (
        "admin_registration_enabled",
        "1",
        "boolean",
        "فعال بودن امکان ثبت‌نام مدیر",
    ),
)


def upgrade() -> None:
    settings_table = op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=60), nullable=False),
        sa.Column("value", sa.String(length=300), nullable=False),
        sa.Column(
            "value_type",
            sa.String(length=20),
            nullable=False,
            server_default="string",
        ),
        sa.Column("description", sa.String(length=300), nullable=True),
        sa.Column("updated_by_id", sa.Integer(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "value_type IN ('string', 'integer', 'boolean', 'json')",
            name="ck_system_setting_type",
        ),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("key"),
    )
    op.bulk_insert(
        settings_table,
        [
            {
                "key": key,
                "value": value,
                "value_type": value_type,
                "description": description,
            }
            for key, value, value_type, description in DEFAULTS
        ],
    )


def downgrade() -> None:
    op.drop_table("system_settings")
