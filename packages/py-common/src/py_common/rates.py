"""How often one person may start expensive work in an hour. Counted in the database, so every replica
sees the same number."""

import os
import time
from typing import Literal

from sqlalchemy import Integer, String, case
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from py_common.db.session import Base
from py_common.errors import problem

Work = Literal["search", "ai", "page"]
PER_HOUR: dict[Work, int] = {"search": 30, "ai": 60, "page": 40}


class RateWindow(Base):
    """One row per person and kind of work; a new hour starts the count again."""

    __tablename__ = "rate_windows"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    work: Mapped[str] = mapped_column(String(16), primary_key=True)
    hour: Mapped[int] = mapped_column(Integer, nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False)


def per_hour(work: Work) -> int:
    return int(os.environ.get(f"JOOYA_{work.upper()}_PER_HOUR") or PER_HOUR[work])


def now_hour() -> int:
    return int(time.time() // 3600)


async def spend(session: AsyncSession, user_id: str, work: Work) -> None:
    """Count one piece of work and commit, so it also counts when the work fails, and no connection or
    lock is held while Core, a model or a job page answers. Refuses with 429 above the limit."""
    hour = now_hour()
    dialect = sqlite if session.get_bind().dialect.name == "sqlite" else postgresql
    stmt = dialect.insert(RateWindow).values(user_id=user_id, work=work, hour=hour, count=1)
    stmt = stmt.on_conflict_do_update(
        index_elements=["user_id", "work"],
        set_={"count": case((RateWindow.hour == hour, RateWindow.count + 1), else_=1), "hour": hour},
    )
    count = (await session.execute(stmt.returning(RateWindow.count))).scalar_one()
    await session.commit()
    if count > per_hour(work):
        raise problem(
            429, "too-many-requests", "Too Many Requests", "Too much in one hour. Try again later."
        )
