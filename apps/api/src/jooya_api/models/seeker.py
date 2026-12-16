from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from py_common.db.session import TimestampedModel
from sqlalchemy import JSON, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from jooya_api.models.blocked_employer import BlockedEmployer
    from jooya_api.models.criteria import HuntCriteria


class Seeker(TimestampedModel):
    """Candidate job seeker profile managed by Jooya."""
    __tablename__ = "seekers"

    user_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(32),
        default="onboarding",
        nullable=False,
        index=True,
    )  # 'onboarding', 'active', 'paused'
    autonomy_level: Mapped[str] = mapped_column(
        String(32),
        default="act_with_approval",
        nullable=False,
    )  # 'act_with_approval', 'autonomous_within_limits'
    # 'outward' stops only sending; 'all' stops hunting too. No end time means until the person resumes.
    pause_scope: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    paused_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    daily_cap: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    # days of silence before a follow-up is proposed; 0: never
    followup_days: Mapped[int] = mapped_column(
        Integer, default=7, server_default="7", nullable=False
    )
    # advice the person called not useful, by key: see jooya_api.services.advice
    hidden_advice: Mapped[List[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    # how letters are written: language, tone, length, closing. Empty: as Jooya does by itself
    letter_style: Mapped[Dict[str, Any]] = mapped_column(
        JSON, default=dict, server_default="{}", nullable=False
    )
    digest_time: Mapped[str] = mapped_column(String(8), default="08:30:00", nullable=False)
    primary_channel: Mapped[str] = mapped_column(String(32), default="bale", nullable=False)
    intake_step: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    intake_state: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    last_interaction_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    criteria: Mapped[Optional["HuntCriteria"]] = relationship(
        "HuntCriteria",
        primaryjoin="and_(Seeker.id == HuntCriteria.seeker_id, HuntCriteria.is_main)",
        back_populates="seeker",
        uselist=False,
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    blocked_employers: Mapped[List["BlockedEmployer"]] = relationship(
        "BlockedEmployer",
        back_populates="seeker",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
