import uuid
from typing import Any, Dict, List

from py_common.db.session import TimestampedModel
from sqlalchemy import JSON, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column


class SeekerRule(TimestampedModel):
    """A reason to leave an opening out, in terms the person can read, change and remove.

    Jooya may only propose one it noticed in their decisions; it works from their yes on."""

    __tablename__ = "seeker_rules"

    seeker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("seekers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # see jooya_agent.hunt.rules.KINDS
    value: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    origin: Mapped[str] = mapped_column(String(16), default="person", nullable=False)  # 'person', 'learned'
    # 'proposed', 'active', 'off', 'declined' (removed by the person: never proposed again)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    # the dismissed openings a learned rule rests on: id, title, company_name
    because: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
