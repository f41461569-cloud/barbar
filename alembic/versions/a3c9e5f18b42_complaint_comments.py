"""complaint_comments conversation table (ADR 015)

Revision ID: a3c9e5f18b42
Revises: d4f1c7a92e30
Create Date: 2026-12-10 09:15:00.000000

Additive only: one new table plus its index. `complaints` is unchanged.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3c9e5f18b42"
down_revision: Union[str, None] = "d4f1c7a92e30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "complaint_comments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("complaint_id", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"], ["complaints.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_complaint_comments_complaint",
        "complaint_comments",
        ["complaint_id", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_complaint_comments_complaint", table_name="complaint_comments")
    op.drop_table("complaint_comments")
