"""core_integration: recorded approvals, Core ids, pause scope and stored weekly reports

Revision ID: a41c5be20d17
Revises: 7e303971e0a6
Create Date: 2026-12-23 09:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a41c5be20d17"
down_revision: Union[str, None] = "7e303971e0a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("seekers", sa.Column("pause_scope", sa.String(16), nullable=True))
    op.add_column("seekers", sa.Column("paused_until", sa.DateTime(timezone=True), nullable=True))

    op.add_column("opportunities", sa.Column("org_id", sa.String(64), nullable=True))
    op.add_column("opportunities", sa.Column("job_url", sa.String(1024), nullable=True))

    op.alter_column(
        "application_packages", "resume_asset_id", existing_type=sa.String(128), nullable=True
    )

    op.alter_column(
        "application_submissions", "recipient", existing_type=sa.String(255), nullable=True
    )
    op.add_column("application_submissions", sa.Column("status_reason", sa.String(200), nullable=True))
    op.add_column(
        "application_submissions", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("application_submissions", sa.Column("grant_id", sa.String(64), nullable=True))
    op.create_index(
        op.f("ix_application_submissions_grant_id"), "application_submissions", ["grant_id"]
    )

    op.add_column(
        "approval_cards",
        sa.Column("kind", sa.String(16), server_default="application", nullable=False),
    )
    op.add_column("approval_cards", sa.Column("submission_id", sa.Uuid(), nullable=True))
    op.add_column("approval_cards", sa.Column("decided_by", sa.String(64), nullable=True))
    op.create_foreign_key(
        "fk_approval_cards_submission_id",
        "approval_cards",
        "application_submissions",
        ["submission_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_approval_cards_submission_id"), "approval_cards", ["submission_id"])

    op.create_table(
        "weekly_reports",
        sa.Column("seeker_id", sa.Uuid(), nullable=False),
        sa.Column("week_end", sa.Date(), nullable=False),
        sa.Column("report", sa.JSON(), nullable=False),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["seeker_id"], ["seekers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("seeker_id", "week_end", name="uq_weekly_reports_seeker_week"),
    )
    op.create_index(op.f("ix_weekly_reports_seeker_id"), "weekly_reports", ["seeker_id"])

    # Nobody recorded an approval for these, so they must never be sent.
    op.execute(
        "UPDATE application_submissions SET status = 'cancelled', status_reason = 'no_recorded_approval' "
        "WHERE status IN ('queued', 'pending', 'preparing', 'veto_window')"
    )
    op.execute("UPDATE seekers SET pause_scope = 'all' WHERE status = 'paused'")
    op.execute(
        "UPDATE seekers SET autonomy_level = 'autonomous_within_limits' "
        "WHERE autonomy_level = 'autonomous'"
    )
    # Events of types the product never declared, one of which carried an employer's address.
    op.execute("DELETE FROM outbox_events WHERE event_type NOT LIKE 'jooya.%'")


def downgrade() -> None:
    op.drop_table("weekly_reports")
    op.drop_index(op.f("ix_approval_cards_submission_id"), table_name="approval_cards")
    op.drop_constraint("fk_approval_cards_submission_id", "approval_cards", type_="foreignkey")
    op.drop_column("approval_cards", "decided_by")
    op.drop_column("approval_cards", "submission_id")
    op.drop_column("approval_cards", "kind")
    op.drop_index(
        op.f("ix_application_submissions_grant_id"), table_name="application_submissions"
    )
    op.drop_column("application_submissions", "grant_id")
    op.drop_column("application_submissions", "approved_at")
    op.drop_column("application_submissions", "status_reason")
    op.execute("UPDATE application_submissions SET recipient = '' WHERE recipient IS NULL")
    op.alter_column(
        "application_submissions", "recipient", existing_type=sa.String(255), nullable=False
    )
    op.execute("UPDATE application_packages SET resume_asset_id = '' WHERE resume_asset_id IS NULL")
    op.alter_column(
        "application_packages", "resume_asset_id", existing_type=sa.String(128), nullable=False
    )
    op.drop_column("opportunities", "job_url")
    op.drop_column("opportunities", "org_id")
    op.drop_column("seekers", "paused_until")
    op.drop_column("seekers", "pause_scope")
