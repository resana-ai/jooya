import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from py_common.db.session import TimestampedModel
from sqlalchemy import JSON, Date, DateTime, ForeignKey, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column


class WeeklyReport(TimestampedModel):
    """One seeker's compiled week. The unique key keeps a rerun from making a second one."""
    __tablename__ = "weekly_reports"
    __table_args__ = (UniqueConstraint("seeker_id", "week_end", name="uq_weekly_reports_seeker_week"),)

    seeker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("seekers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    week_end: Mapped[Any] = mapped_column(Date, nullable=False)
    report: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
