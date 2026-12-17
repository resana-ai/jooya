"""Several searches per person, their own rules, evidence, answers, the exact text approved, the
employer's next step, the résumé that was sent and offers on their way to Separ

Revision ID: d8e3a1c02b45
Revises: c7d2f0a91b34
Create Date: 2026-12-23 19:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d8e3a1c02b45"
down_revision: Union[str, None] = "c7d2f0a91b34"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    zero, true = sa.text("0"), sa.text("true")
    op.add_column("hunt_criteria", sa.Column("is_main", sa.Boolean(), nullable=False, server_default=true))
    op.add_column("hunt_criteria", sa.Column("name", sa.String(80), nullable=True))
    op.add_column("hunt_criteria", sa.Column("hour", sa.Integer(), nullable=False, server_default=sa.text("8")))
    op.add_column(
        "hunt_criteria",
        sa.Column("days", sa.JSON(), nullable=False, server_default=sa.text("'[5, 6, 0, 1, 2]'")),
    )
    op.add_column("hunt_criteria", sa.Column("daily_limit", sa.Integer(), nullable=True))
    # one main search per person; the newest row stays main if an older version left two
    op.execute(
        "UPDATE hunt_criteria SET is_main = false WHERE id NOT IN "
        "(SELECT DISTINCT ON (seeker_id) id FROM hunt_criteria ORDER BY seeker_id, created_at DESC)"
    )
    op.create_index(
        "uq_hunt_criteria_main",
        "hunt_criteria",
        ["seeker_id"],
        unique=True,
        postgresql_where=sa.text("is_main"),
    )
    op.add_column(
        "seekers", sa.Column("followup_days", sa.Integer(), nullable=False, server_default=sa.text("7"))
    )
    op.add_column(
        "seekers", sa.Column("hidden_advice", sa.JSON(), nullable=False, server_default=sa.text("'[]'"))
    )
    op.add_column("hunt_runs", sa.Column("criteria_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_hunt_runs_criteria", "hunt_runs", "hunt_criteria", ["criteria_id"], ["id"], ondelete="SET NULL"
    )
    op.add_column("hunt_runs", sa.Column("search_name", sa.String(80), nullable=True))
    op.add_column("hunt_runs", sa.Column("model_calls", sa.Integer(), nullable=False, server_default=zero))
    op.add_column("hunt_runs", sa.Column("model_tokens", sa.Integer(), nullable=False, server_default=zero))
    op.add_column("opportunities", sa.Column("hunt_run_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_opportunities_hunt_run", "opportunities", "hunt_runs", ["hunt_run_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index(op.f("ix_opportunities_hunt_run_id"), "opportunities", ["hunt_run_id"])
    op.add_column("opportunities", sa.Column("evidence", sa.JSON(), nullable=True))
    op.add_column("application_packages", sa.Column("answers", sa.JSON(), nullable=True))
    op.add_column("approval_cards", sa.Column("approved_digest", sa.String(64), nullable=True))
    op.create_table(
        "seeker_rules",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "seeker_id", sa.Uuid(), sa.ForeignKey("seekers.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("value", sa.String(120), nullable=False),
        sa.Column("origin", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("because", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(op.f("ix_seeker_rules_seeker_id"), "seeker_rules", ["seeker_id"])
    op.add_column("application_submissions", sa.Column("next_step", sa.JSON(), nullable=True))
    op.add_column("application_submissions", sa.Column("resume_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_submissions_resume",
        "application_submissions",
        "resumes",
        ["resume_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_table(
        "offer_handovers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("offer", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(op.f("ix_offer_handovers_user_id"), "offer_handovers", ["user_id"])


def downgrade() -> None:
    op.drop_table("offer_handovers")
    op.drop_column("application_submissions", "resume_id")
    op.drop_column("application_submissions", "next_step")
    op.drop_table("seeker_rules")
    op.drop_column("approval_cards", "approved_digest")
    op.drop_column("application_packages", "answers")
    op.drop_column("opportunities", "evidence")
    op.drop_column("opportunities", "hunt_run_id")
    for column in ("model_tokens", "model_calls", "search_name", "criteria_id"):
        op.drop_column("hunt_runs", column)
    op.drop_column("seekers", "hidden_advice")
    op.drop_column("seekers", "followup_days")
    op.drop_index("uq_hunt_criteria_main", "hunt_criteria")
    op.execute("DELETE FROM hunt_criteria WHERE NOT is_main")
    for column in ("daily_limit", "days", "hour", "name", "is_main"):
        op.drop_column("hunt_criteria", column)
