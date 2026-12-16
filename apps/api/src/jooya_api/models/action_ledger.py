import uuid
from typing import Any, Dict, Optional

from py_common.db.session import TimestampedModel
from sqlalchemy import JSON, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column


class ActionLedger(TimestampedModel):
    """
    Immutable audit ledger recording all significant agent actions, user approvals,
    vetoes, and delivery dispatches.
    """
    __tablename__ = "action_ledger"

    seeker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("seekers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor: Mapped[str] = mapped_column(String(32), nullable=False)  # 'user', 'agent'
    action_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )  # 'package_prepared', 'submission_approved', 'submission_vetoed', 'submission_dispatched'
    target_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    channel: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    policy_receipt: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
