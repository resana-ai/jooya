import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from py_common.db.session import TimestampedModel
from sqlalchemy import JSON, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column


class ApplicationSubmission(TimestampedModel):
    """
    Tracks the delivery of an application the person approved through
    supported channels (resana_apply, assisted).
    """
    __tablename__ = "application_submissions"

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
    channel: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )  # 'resana_apply', 'assisted'
    # who the person writes to in an assisted application; None when Core hands it over
    recipient: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32),
        default="draft",
        nullable=False,
        index=True,
    )  # 'draft', 'queued', 'veto_window', 'awaiting_user', 'submitted', 'cancelled', 'failed'
    status_reason: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    grant_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    veto_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )  # The person chose to keep a cancel window after approving
    external_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    submitted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    external_status: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
    )  # the employer's stage in Core: 'viewed', 'interview', 'offer', …
    # what the employer planned, as Core tells it: kind, state, at (the time it names), time, source
    next_step: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON(none_as_null=True), nullable=True)
    # the résumé file the person had when they sent it themselves
    resume_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    followup_status: Mapped[Optional[str]] = mapped_column(
        String(32),
        nullable=True,
    )  # None, 'drafted', 'approved', 'rejected'
    followup_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

