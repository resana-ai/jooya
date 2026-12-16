from datetime import datetime
from typing import Any, Dict

from py_common.db.session import TimestampedModel
from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column


class OfferHandover(TimestampedModel):
    """An offer on its way to Separ, readable by its id for a quarter of an hour."""

    __tablename__ = "offer_handovers"

    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    offer: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
