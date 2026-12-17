"""What was refused for good is set aside where it can be seen; a data request stays open until done

Revision ID: a7d3e5b81c42
Revises: f2a8c6d91e37
Create Date: 2026-12-24 19:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a7d3e5b81c42"
down_revision: Union[str, None] = "f2a8c6d91e37"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("outbox_events", sa.Column("set_aside_at", sa.DateTime(timezone=True)))
    op.add_column("outbox_events", sa.Column("last_error", sa.Text()))
    op.add_column("processed_events", sa.Column("open_event", sa.JSON()))
    op.add_column("processed_events", sa.Column("last_error", sa.Text()))


def downgrade() -> None:
    op.drop_column("processed_events", "last_error")
    op.drop_column("processed_events", "open_event")
    op.drop_column("outbox_events", "last_error")
    op.drop_column("outbox_events", "set_aside_at")
