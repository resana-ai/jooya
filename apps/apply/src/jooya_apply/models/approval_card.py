import uuid
from datetime import datetime
from typing import Optional

from py_common.db.session import TimestampedModel
from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column


class ApprovalCard(TimestampedModel):
    """
    Approval-First interaction card presented to the candidate.
    Supports inline editing of the tailored cover letter prior to dispatch.
    """
    __tablename__ = "approval_cards"

    package_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("application_packages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    seeker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("seekers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(
        String(16), default="application", server_default="application", nullable=False
    )  # 'application', 'followup' (approving a follow-up never sends the application again)
    submission_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("application_submissions.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    decision: Mapped[str] = mapped_column(
        String(32),
        default="pending",
        nullable=False,
        index=True,
    )  # 'pending', 'approved', 'rejected', 'edited'
    edited_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # SHA-256 of the exact text the person said yes to; another text needs another yes
    approved_digest: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    decided_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
