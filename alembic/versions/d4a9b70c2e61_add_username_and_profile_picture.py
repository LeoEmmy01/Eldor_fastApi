"""Add user display names and profile picture URLs.

Revision ID: d4a9b70c2e61
Revises: b13e2d4c5f6a
Create Date: 2026-11-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4a9b70c2e61"
down_revision: Union[str, Sequence[str], None] = "b13e2d4c5f6a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("username", sa.String(length=80), nullable=True))
    op.add_column("users", sa.Column("profile_picture_url", sa.Text(), nullable=True))

    connection = op.get_bind()
    existing_users = connection.execute(
        sa.text("SELECT id, email FROM users WHERE username IS NULL")
    )
    for user_id, email in existing_users:
        connection.execute(
            sa.text("UPDATE users SET username = :username WHERE id = :user_id"),
            {"username": email.split("@", 1)[0][:80], "user_id": user_id},
        )


def downgrade() -> None:
    op.drop_column("users", "profile_picture_url")
    op.drop_column("users", "username")
