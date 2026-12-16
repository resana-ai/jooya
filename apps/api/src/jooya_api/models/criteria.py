import uuid
from typing import TYPE_CHECKING, List, Optional

from py_common.db.session import TimestampedModel
from sqlalchemy import JSON, BigInteger, Boolean, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from jooya_api.models.seeker import Seeker

WORKDAYS = (5, 6, 0, 1, 2)  # Saturday to Wednesday


class HuntCriteria(TimestampedModel):
    """One standing search of a person. Everybody has the main one; more can be added."""
    __tablename__ = "hunt_criteria"

    seeker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("seekers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_roles: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    min_salary: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    salary_currency: Mapped[str] = mapped_column(String(8), default="IRR", nullable=False)
    cities: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    remote_preference: Mapped[str] = mapped_column(
        String(32),
        default="any",
        nullable=False,
    )  # 'remote_only', 'hybrid', 'on_site', 'any'
    # kinds of contract and levels of experience; empty: any. A posting that does not say stays
    contract_types: Mapped[List[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    levels: Mapped[List[str]] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    max_age_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # since it was published
    min_match_score: Mapped[int] = mapped_column(Integer, default=70, nullable=False)
    is_main: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    name: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    # when the worker runs it, in Tehran time: from this hour on, on these days (Monday is 0)
    hour: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    days: Mapped[List[int]] = mapped_column(JSON, default=lambda: list(WORKDAYS), nullable=False)
    # new openings a day; None: no limit
    daily_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    seeker: Mapped["Seeker"] = relationship("Seeker", back_populates="criteria")
