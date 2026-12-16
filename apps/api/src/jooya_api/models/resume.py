from typing import Optional

from py_common.db.session import TimestampedModel
from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column


class Resume(TimestampedModel):
    """A résumé file the person took over from another product. One is ``current``; the others stay
    as a record that their hand-off was used, without a file."""
    __tablename__ = "resumes"

    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    handoff_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    from_product: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
