"""Tool calls that wait for a model: the same words again find the same call

Revision ID: f2a8c6d91e37
Revises: e19f4b7d0c53
Create Date: 2026-12-24 15:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f2a8c6d91e37"
down_revision: Union[str, None] = "e19f4b7d0c53"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tool_calls",
        sa.Column("user_id", sa.String(64), primary_key=True),
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("status", sa.Integer()),
        sa.Column("answer", sa.JSON()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("told_at", sa.DateTime(timezone=True)),
    )
    op.create_index(op.f("ix_tool_calls_started_at"), "tool_calls", ["started_at"])


def downgrade() -> None:
    op.drop_table("tool_calls")
