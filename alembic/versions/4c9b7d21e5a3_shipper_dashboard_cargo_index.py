"""shipper dashboard cargo index

Revision ID: 4c9b7d21e5a3
Revises: 214e0f17ac3a
Create Date: 2026-11-29 10:04:11.312004

Adds the per-shipper cargo status index from ADR 009. Additive and safe to run before
the new app code: the previous app ignores the extra index.

Downgrade drops only this index; no data is touched.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '4c9b7d21e5a3'
down_revision: Union[str, None] = '214e0f17ac3a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        'ix_cargos_shipper_status',
        'cargos',
        ['shipper_id', 'status'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index('ix_cargos_shipper_status', table_name='cargos')
