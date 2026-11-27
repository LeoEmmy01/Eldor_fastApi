"""Store the current project render and base prompt.

Revision ID: c61d2a7f9e30
Revises: a91c4f72e5b3
Create Date: 2026-11-27
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c61d2a7f9e30"
down_revision: Union[str, Sequence[str], None] = "a91c4f72e5b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("current_image_url", sa.Text(), nullable=True))
    op.add_column("projects", sa.Column("prompt", sa.Text(), nullable=True))
    op.execute(
        """
        UPDATE projects
        SET current_image_url = (
            SELECT generation_jobs.output_url
            FROM generation_jobs
            WHERE generation_jobs.project_id = projects.id
              AND generation_jobs.status = 'completed'
              AND generation_jobs.output_url IS NOT NULL
            ORDER BY generation_jobs.created_at DESC
            LIMIT 1
        )
        """
    )
    op.execute(
        """
        UPDATE projects
        SET prompt = (
            SELECT design_versions.prompt_used
            FROM design_versions
            WHERE design_versions.project_id = projects.id
            ORDER BY design_versions.version_number DESC
            LIMIT 1
        )
        WHERE prompt IS NULL
        """
    )


def downgrade() -> None:
    op.drop_column("projects", "prompt")
    op.drop_column("projects", "current_image_url")
