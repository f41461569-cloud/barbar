"""dashboard v2 wallet balance

Revision ID: 214e0f17ac3a
Revises: 3c0fb3fec533
Create Date: 2026-11-28 20:12:42.850273

Adds the driver wallet balance from ADR 008 (whole Toman, non-negative) and the two
indexes the dashboard counts rely on. Additive and safe to run before the new app code.

Downgrade drops the column, so every stored balance returns to the ``0`` default when
the migration is re-applied.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '214e0f17ac3a'
down_revision: Union[str, None] = '3c0fb3fec533'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'users',
        sa.Column(
            'wallet_balance',
            sa.Numeric(precision=14, scale=0),
            server_default='0',
            nullable=False,
        ),
    )

    # batch_alter_table keeps the check constraint valid on SQLite (which cannot add
    # a CHECK with ALTER TABLE) as well as PostgreSQL. Existing rows already hold '0'.
    with op.batch_alter_table('users') as batch_op:
        batch_op.create_check_constraint(
            'ck_users_wallet_balance_non_negative', 'wallet_balance >= 0'
        )

    op.create_index(
        'ix_bookings_driver_status',
        'bookings',
        ['driver_id', 'status'],
        unique=False,
    )
    op.create_index('ix_cargos_status', 'cargos', ['status'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_cargos_status', table_name='cargos')
    op.drop_index('ix_bookings_driver_status', table_name='bookings')

    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_constraint(
            'ck_users_wallet_balance_non_negative', type_='check'
        )
        batch_op.drop_column('wallet_balance')
