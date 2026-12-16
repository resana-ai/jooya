import uuid
from typing import Any, Dict, List, Optional

from py_common.db.session import TimestampedModel
from py_common.search import search_text
from sqlalchemy import JSON, BigInteger, ForeignKey, Integer, String, Text, Uuid, event
from sqlalchemy.orm import Mapped, mapped_column


class Opportunity(TimestampedModel):
    """
    Evaluated job posting matched to a seeker with grounded strengths,
    constructive gaps, and triage status.
    """
    __tablename__ = "opportunities"

    seeker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("seekers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_posting_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    cluster_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    # the employer's organization in Core, when the posting came from Core's job search
    org_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    job_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    company_domain: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    remote_type: Mapped[str] = mapped_column(String(32), default="any", nullable=False)
    salary_floor: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    salary_currency: Mapped[str] = mapped_column(String(8), default="IRR", nullable=False)
    match_score: Mapped[int] = mapped_column(Integer, nullable=False)
    strengths: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    gaps: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default="discovered",
        nullable=False,
        index=True,
    )  # 'discovered', 'saved', 'preparing', 'submitted', 'dismissed', 'closed'
    dismiss_reason: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="core_search", nullable=False)
    # the search that found it; None: the person or an alert brought it
    hunt_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hunt_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # reasons for and against, each with the posting's own words: see jooya_agent.matching.evidence
    evidence: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    raw_posting: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    search_text: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)


@event.listens_for(Opportunity, "before_insert")
@event.listens_for(Opportunity, "before_update")
def _searchable(mapper: Any, connection: Any, opp: Opportunity) -> None:
    opp.search_text = search_text(opp.title, opp.company_name, opp.city)
