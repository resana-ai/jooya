"""How often a person started expensive work, and indexes for the columns that had none

Revision ID: e19f4b7d0c53
Revises: d8e3a1c02b45
Create Date: 2026-12-23 21:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e19f4b7d0c53"
down_revision: Union[str, None] = "d8e3a1c02b45"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "rate_windows",
        sa.Column("user_id", sa.String(64), primary_key=True),
        sa.Column("work", sa.String(16), primary_key=True),
        sa.Column("hour", sa.Integer(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
    )
    op.create_index(op.f("ix_hunt_runs_criteria_id"), "hunt_runs", ["criteria_id"])
    op.create_index(
        op.f("ix_application_submissions_resume_id"), "application_submissions", ["resume_id"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_application_submissions_resume_id"), "application_submissions")
    op.drop_index(op.f("ix_hunt_runs_criteria_id"), "hunt_runs")
    op.drop_table("rate_windows")
