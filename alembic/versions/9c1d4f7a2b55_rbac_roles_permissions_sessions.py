"""rbac roles, permissions, assignments and sessions (ADR 012)

Revision ID: 9c1d4f7a2b55
Revises: 3b7c9e15d2a4
Create Date: 2026-12-09 20:40:00.000000

Additive only. Creates the five ADR 012 tables, seeds the four roles and the
permission catalogue from ``app.auth.permissions``, grants the role/permission
matrix, and backfills one ``user_roles`` row per existing user from the primary
``users.role`` value (stored as the enum name, e.g. ``DRIVER``).

No existing table is altered, no column changes type and no row is deleted.
The backfill is idempotent: it inserts only pairs that are not present yet.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.auth.permissions import PERMISSIONS, ROLE_PERMISSIONS, ROLE_TITLES

# revision identifiers, used by Alembic.
revision: str = "9c1d4f7a2b55"
down_revision: Union[str, None] = "3b7c9e15d2a4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROLE_DESCRIPTIONS = {
    "driver": "رانندهٔ مستقل با گواهینامه و مدارک تأییدشده",
    "shipper": "صاحب کالا یا انبار که بار ثبت می‌کند",
    "carrier": "شرکت باربری با ناوگان تحت پوشش",
    "admin": "مدیر سامانه با دسترسی کامل",
}


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("title_fa", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=True),
        sa.Column(
            "is_public_registrable",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_roles_code", "roles", ["code"], unique=True)

    op.create_table(
        "permissions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=60), nullable=False),
        sa.Column("module", sa.String(length=30), nullable=False),
        sa.Column("title_fa", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_permissions_code", "permissions", ["code"], unique=True)
    op.create_index("ix_permissions_module", "permissions", ["module"], unique=False)

    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("assigned_by_id", sa.Integer(), nullable=True),
        sa.Column(
            "assigned_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["assigned_by_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("user_id", "role_id"),
    )
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"], unique=False)

    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.Column(
            "granted_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["permission_id"], ["permissions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_id"),
    )

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_jti", sa.String(length=64), nullable=False),
        sa.Column("ip_address", sa.String(length=60), nullable=True),
        sa.Column("user_agent", sa.String(length=300), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_jti"),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"], unique=False)

    roles = sa.table(
        "roles",
        sa.column("id", sa.Integer),
        sa.column("code", sa.String),
        sa.column("title_fa", sa.String),
        sa.column("description", sa.String),
        sa.column("is_public_registrable", sa.Boolean),
        sa.column("created_at", sa.DateTime),
    )
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Integer),
        sa.column("code", sa.String),
        sa.column("module", sa.String),
        sa.column("title_fa", sa.String),
    )
    user_roles = sa.table(
        "user_roles",
        sa.column("user_id", sa.Integer),
        sa.column("role_id", sa.Integer),
        sa.column("assigned_by_id", sa.Integer),
        sa.column("assigned_at", sa.DateTime),
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Integer),
        sa.column("permission_id", sa.Integer),
        sa.column("granted_at", sa.DateTime),
    )

    connection = op.get_bind()
    now = sa.func.now()

    op.bulk_insert(
        roles,
        [
            {
                "id": index + 1,
                "code": code,
                "title_fa": ROLE_TITLES[code],
                "description": ROLE_DESCRIPTIONS[code],
                "is_public_registrable": code != "admin",
            }
            for index, code in enumerate(("driver", "shipper", "carrier", "admin"))
        ],
    )
    op.bulk_insert(
        permissions,
        [
            {
                "id": index + 1,
                "code": code,
                "module": meta["module"],
                "title_fa": meta["title_fa"],
            }
            for index, (code, meta) in enumerate(PERMISSIONS.items())
        ],
    )

    role_ids = dict(connection.execute(sa.text("SELECT code, id FROM roles")).all())
    permission_ids = dict(
        connection.execute(sa.text("SELECT code, id FROM permissions")).all()
    )

    op.bulk_insert(
        role_permissions,
        [
            {
                "role_id": role_ids[role_code],
                "permission_id": permission_ids[permission_code],
            }
            for role_code, codes in ROLE_PERMISSIONS.items()
            for permission_code in codes
        ],
    )

    # Backfill: one assignment per user from the primary role (enum *name* in DB).
    op.execute(
        sa.text(
            """
            INSERT INTO user_roles (user_id, role_id, assigned_by_id, assigned_at)
            SELECT u.id, r.id, NULL, CURRENT_TIMESTAMP
            FROM users u
            JOIN roles r ON r.code = lower(CAST(u.role AS TEXT))
            WHERE NOT EXISTS (
                SELECT 1 FROM user_roles ur
                WHERE ur.user_id = u.id AND ur.role_id = r.id
            )
            """
        )
    )
    del now


def downgrade() -> None:
    op.drop_index("ix_user_sessions_user_id", table_name="user_sessions")
    op.drop_table("user_sessions")
    op.drop_table("role_permissions")
    op.drop_index("ix_user_roles_role_id", table_name="user_roles")
    op.drop_table("user_roles")
    op.drop_index("ix_permissions_module", table_name="permissions")
    op.drop_index("ix_permissions_code", table_name="permissions")
    op.drop_table("permissions")
    op.drop_index("ix_roles_code", table_name="roles")
    op.drop_table("roles")
