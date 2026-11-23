"""Add paid entitlement and V2 lifetime quota.

Revision ID: b13e2d4c5f6a
Revises: 42ab87c1d9e3
Create Date: 2026-11-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b13e2d4c5f6a"
down_revision: Union[str, Sequence[str], None] = "42ab87c1d9e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_paid", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "users",
        sa.Column(
            "ai_v2_generations_used",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "ai_v2_generations_used")
    op.drop_column("users", "is_paid")
