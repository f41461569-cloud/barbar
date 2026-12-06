"""admin dashboard v2 system log and user active flag

Revision ID: 3b7c9e15d2a4
Revises: 8f1d2c4b6e70
Create Date: 2026-12-04 09:40:00.000000

Adds ADR 011's two objects for the v2 admin dashboard: the read-only `system_logs`
table (with its created_at index) and `users.is_active` (with its default), plus
ix_users_created_at for the six-month / 30-day range queries.

Additive only: no existing table is altered beyond the one defaulted column, no
column type changes and no data is rewritten. Safe to run before the new app code
because the previous app ignores both objects.

Downgrade drops the index, the column, the log index and the table in reverse
order. Log rows are new data with no producer, so they are dropped with the table,
which the ADR records.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = '3b7c9e15d2a4'
down_revision: Union[str, None] = '8f1d2c4b6e70'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'system_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('entity_type', sa.String(length=30), nullable=True),
        sa.Column('entity_id', sa.Integer(), nullable=True),
        sa.Column('message', sa.String(length=300), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'ix_system_logs_created_at', 'system_logs', ['created_at'], unique=False
    )

    # Portable default: `true` is a literal in both PostgreSQL and SQLite (3.23+),
    # and existing rows take it, so no backfill is needed.
    op.add_column(
        'users',
        sa.Column(
            'is_active',
            sa.Boolean(),
            nullable=False,
            server_default=sa.text('true'),
        ),
    )
    op.create_index('ix_users_created_at', 'users', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_users_created_at', table_name='users')
    op.drop_column('users', 'is_active')
    op.drop_index('ix_system_logs_created_at', table_name='system_logs')
    op.drop_table('system_logs')
