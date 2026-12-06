"""admin dashboard complaints and indexes

Revision ID: 8f1d2c4b6e70
Revises: 4c9b7d21e5a3
Create Date: 2026-12-03 11:20:00.000000

Adds the read-only `complaints` table and two booking indexes from ADR 010. Additive
and safe to run before the new app code: the previous app ignores the extra table and
indexes. No existing table is altered.

Downgrade drops only these objects; complaint rows are dropped with the table, which
the ADR records (the feature has no production write path yet).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = '8f1d2c4b6e70'
down_revision: Union[str, None] = '4c9b7d21e5a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'complaints',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('cargo_id', sa.Integer(), nullable=True),
        sa.Column('subject', sa.String(length=200), nullable=False),
        sa.Column('description', sa.String(length=1000), nullable=True),
        sa.Column('severity', sa.String(length=20), server_default='medium', nullable=False),
        sa.Column('status', sa.String(length=20), server_default='open', nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('resolved_at', sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "severity IN ('low', 'medium', 'high')",
            name='ck_complaints_severity',
        ),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved')",
            name='ck_complaints_status',
        ),
        sa.ForeignKeyConstraint(['cargo_id'], ['cargos.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_complaints_created_at', 'complaints', ['created_at'], unique=False)
    op.create_index('ix_complaints_status', 'complaints', ['status'], unique=False)

    op.create_index('ix_bookings_created_at', 'bookings', ['created_at'], unique=False)
    op.create_index(
        'ix_bookings_cargo_completed',
        'bookings',
        ['cargo_id'],
        unique=False,
        postgresql_where=sa.text("status = 'completed'"),
        sqlite_where=sa.text("status = 'completed'"),
    )


def downgrade() -> None:
    op.drop_index('ix_bookings_cargo_completed', table_name='bookings')
    op.drop_index('ix_bookings_created_at', table_name='bookings')
    op.drop_index('ix_complaints_status', table_name='complaints')
    op.drop_index('ix_complaints_created_at', table_name='complaints')
    op.drop_table('complaints')
