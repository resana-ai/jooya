import uuid
from typing import Any, Dict, List, Optional

from py_common.db.session import TimestampedModel
from sqlalchemy import JSON, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column


class ApplicationPackage(TimestampedModel):
    """
    Tailored job application package consisting of a tailored résumé reference,
    fact-locked cover letter, and screening answers strictly grounded in candidate facts.
    """
    __tablename__ = "application_packages"

    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("opportunities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    seeker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("seekers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Direct approval stores core:<file-id>, or core: when no file was reviewed. Legacy null
    # does not authorize attaching a résumé. Other values are tailored résumé references.
    resume_asset_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    cover_letter: Mapped[str] = mapped_column(Text, nullable=False)
    screening_answers: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    # the form's questions: id, question, answer, by ('person', 'model', 'before'), send
    answers: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    fact_lock_provenance: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default="prepared",
        nullable=False,
        index=True,
    )  # 'prepared', 'approved', 'rejected', 'cancelled', 'expired'
