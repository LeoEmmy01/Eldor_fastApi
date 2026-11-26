"""Add paid subscription expiry and Flutterwave transactions.

Revision ID: a91c4f72e5b3
Revises: 8c4f1b7a2d90
Create Date: 2026-11-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a91c4f72e5b3"
down_revision: Union[str, Sequence[str], None] = "8c4f1b7a2d90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("paid_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "payment_transactions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("tx_ref", sa.String(length=100), nullable=False),
        sa.Column("checkout_url", sa.Text(), nullable=True),
        sa.Column("provider_transaction_id", sa.String(length=100), nullable=True),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_transaction_id"),
        sa.UniqueConstraint("tx_ref"),
    )
    op.create_index(
        "ix_payment_transactions_user_id",
        "payment_transactions",
        ["user_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_payment_transactions_user_id",
        table_name="payment_transactions",
    )
    op.drop_table("payment_transactions")
    op.drop_column("users", "paid_until")
