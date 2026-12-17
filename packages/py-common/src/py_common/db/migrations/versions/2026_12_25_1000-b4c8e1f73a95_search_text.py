"""Openings are searched in the database, whichever keyboard was used. A search knows contract, level and age;
a person says once how letters are written

Revision ID: b4c8e1f73a95
Revises: a7d3e5b81c42
Create Date: 2026-12-25 10:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from py_common.search import search_text

revision: str = "b4c8e1f73a95"
down_revision: Union[str, None] = "a7d3e5b81c42"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

opportunities = sa.table(
    "opportunities",
    sa.column("id", sa.Uuid()),
    sa.column("title", sa.String()),
    sa.column("company_name", sa.String()),
    sa.column("city", sa.String()),
    sa.column("search_text", sa.Text()),
)


def upgrade() -> None:
    for name in ("contract_types", "levels"):
        op.add_column("hunt_criteria", sa.Column(name, sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("hunt_criteria", sa.Column("max_age_days", sa.Integer(), nullable=True))
    op.add_column("seekers", sa.Column("letter_style", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("opportunities", sa.Column("search_text", sa.Text(), nullable=False, server_default=""))
    bind = op.get_bind()
    columns = (opportunities.c.id, opportunities.c.title, opportunities.c.company_name, opportunities.c.city)
    for ident, *parts in bind.execute(sa.select(*columns)).all():
        bind.execute(
            opportunities.update().where(opportunities.c.id == ident).values(search_text=search_text(*parts))
        )


def downgrade() -> None:
    op.drop_column("opportunities", "search_text")
    op.drop_column("seekers", "letter_style")
    for name in ("max_age_days", "levels", "contract_types"):
        op.drop_column("hunt_criteria", name)
