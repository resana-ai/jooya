"""What each job hunt did, step by step, and the résumé a person took over

Revision ID: c7d2f0a91b34
Revises: a41c5be20d17
Create Date: 2026-12-23 17:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c7d2f0a91b34"
down_revision: Union[str, None] = "a41c5be20d17"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("hunt_runs", sa.Column("steps", sa.JSON(), nullable=True))
    op.create_table(
        "resumes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("handoff_id", sa.String(64), nullable=False, unique=True),
        sa.Column("from_product", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(120), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("file_id", sa.String(64), nullable=True),
        sa.Column("current", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(op.f("ix_resumes_user_id"), "resumes", ["user_id"])
    # Core's word for the stage; the older one was never sent by Core
    op.execute(
        "UPDATE application_submissions SET external_status = 'interview' "
        "WHERE external_status = 'interview_scheduled'"
    )
    # a stage at the employer is not the state of the sending
    op.execute(
        "UPDATE application_submissions SET status = 'submitted' "
        "WHERE status IN ('interview_scheduled', 'rejected', 'offer', 'withdrawn')"
    )


def downgrade() -> None:
    op.drop_table("resumes")
    op.drop_column("hunt_runs", "steps")
