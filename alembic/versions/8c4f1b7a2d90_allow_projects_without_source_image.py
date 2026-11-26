"""Allow projects to be created without an uploaded room photo.

Revision ID: 8c4f1b7a2d90
Revises: 66226c8ab37d
Create Date: 2026-11-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8c4f1b7a2d90"
down_revision: Union[str, Sequence[str], None] = "66226c8ab37d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("projects") as batch_op:
        batch_op.alter_column(
            "original_image_url",
            existing_type=sa.Text(),
            nullable=True,
        )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE projects SET original_image_url = '' "
            "WHERE original_image_url IS NULL"
        )
    )
    with op.batch_alter_table("projects") as batch_op:
        batch_op.alter_column(
            "original_image_url",
            existing_type=sa.Text(),
            nullable=False,
        )
