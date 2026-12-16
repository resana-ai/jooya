import uuid
from typing import Any, Dict, List, Optional

from py_common.db.session import TimestampedModel
from sqlalchemy import JSON, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column


class HuntRun(TimestampedModel):
    """Audit ledger tracking each automated or on-demand job hunt execution."""
    __tablename__ = "hunt_runs"

    seeker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("seekers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    run_type: Mapped[str] = mapped_column(
        String(32),
        default="scheduled_daily",
        nullable=False,
    )  # 'scheduled_daily', 'on_demand'
    # which search it was; the name stays readable when that search is gone
    criteria_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hunt_criteria.id", ondelete="SET NULL"), nullable=True, index=True
    )
    search_name: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    postings_evaluated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    blocked_filtered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    opportunities_found: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    # 'working' (still reading and preparing), 'completed', 'stopped', 'undone', 'failed'
    model_calls: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    model_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    # what the search did, in order: see HuntStep in jooya_api.routes.opportunities
    steps: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(JSON, nullable=True)
