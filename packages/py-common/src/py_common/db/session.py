import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, AsyncGenerator, AsyncIterator, Optional

from sqlalchemy import DateTime, Select, Uuid, func, select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base declarative model for all schemas."""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def aware(value: Optional[datetime]) -> Optional[datetime]:
    """SQLite gives naive datetimes back; every stored time is UTC."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class TimestampedModel(Base):
    __abstract__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    """The process's engine. There is no default database: a missing ``DATABASE_URL`` is an error."""
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    options: dict[str, Any] = {}
    if not url.startswith("sqlite"):
        # connections of all processes and replicas together stay below the database's limit
        options = {
            "pool_size": int(os.environ.get("DB_POOL_SIZE") or 5),
            "max_overflow": int(os.environ.get("DB_MAX_OVERFLOW") or 5),
            "pool_timeout": 10,
            "pool_recycle": 1800,
            "pool_pre_ping": True,
        }
    return create_async_engine(url, **options)


@lru_cache(maxsize=1)
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=get_engine(), class_=AsyncSession, expire_on_commit=False)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: one transaction per request, committed when the route returns."""
    async with session_scope() as session:
        yield session


async def count_of[*Columns](session: AsyncSession, stmt: Select[*Columns]) -> int:
    """How many rows ``stmt`` finds, before a limit."""
    return await session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """The same transaction for workers and MCP tools: ``async with session_scope() as session``."""
    async with get_sessionmaker()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
