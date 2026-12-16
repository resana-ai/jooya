from py_common.db.session import TimestampedModel
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column


class UserFact(TimestampedModel):
    """
    One thing the candidate stated about themselves: the only source for the Fact Lock engine.
    """
    __tablename__ = "user_facts"

    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    category: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
    )  # 'skill', 'experience', 'education', 'preference', 'project'
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(
        String(32),
        default="chat_intake",
        nullable=False,
    )  # 'user_explicit', 'resume_parser', 'chat_intake'
