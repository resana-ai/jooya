"""Core ends a tool call after 30 seconds, and a model can take longer.

The work goes on after the tool has answered "working". The same call again finds the same work, whichever replica
it reaches, so it is done and counted once. A result is given again for a minute after it was told; after that the
same words start new work.

Core also ends other calls that take too long, and its next try carries the same ``Idempotency-Key``. ``once`` keeps
the first answer under that key, so a change is made one time.
"""

import asyncio
import functools
import hashlib
import inspect
import json
import logging
import time
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable, Optional, Tuple

from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic_core import to_jsonable_python
from sqlalchemy import JSON, DateTime, Integer, String, and_, delete, or_, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from py_common.db.session import Base, aware, session_scope, utcnow

logger = logging.getLogger(__name__)

WAIT_SECONDS = 20.0
LOOK_AGAIN = 0.5
NOTHING_YET = frozenset({"requires_human", "waits_for_the_person", "without_ai", "working"})  # no result
LOST = timedelta(minutes=5)  # no work takes so long: the process that did it has ended
KEPT = timedelta(minutes=15)  # nobody came back for it
AGAIN = timedelta(minutes=1)
WORKING = 202  # with the seconds since the work started: Core ends a run whose calls only repeat
REMOVED = timedelta(days=1)

Answer = Tuple[int, Any]
_running: set["asyncio.Task[Any]"] = set()


class ToolCall(Base):
    """An assistant's call that waits for a model. ``key`` is a hash of the tool and its input. Without a
    ``status`` the work still runs. Rows live for a day."""

    __tablename__ = "tool_calls"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[Optional[int]] = mapped_column(Integer)
    answer: Mapped[Optional[Any]] = mapped_column(JSON)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    told_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


def key_of(tool: str, given: Any, org_id: Optional[str]) -> str:
    said = json.dumps([tool, org_id, given], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(said.encode()).hexdigest()


async def remove_old(session: AsyncSession) -> None:
    await session.execute(delete(ToolCall).where(ToolCall.started_at < utcnow() - REMOVED))


async def _claim(user_id: str, key: str, *, keep: bool = False) -> bool:
    """True for the one call that has to do the work. With ``keep`` a result is never made again."""
    now = utcnow()
    fresh = {"started_at": now, "status": None, "answer": None, "told_at": None}
    over = and_(ToolCall.status.is_(None), ToolCall.started_at < now - LOST)
    if not keep:
        over = or_(
            over,
            and_(ToolCall.status.is_not(None), ToolCall.started_at < now - KEPT),
            ToolCall.told_at < now - AGAIN,
        )
    async with session_scope() as session:
        dialect = sqlite if session.get_bind().dialect.name == "sqlite" else postgresql
        stmt = dialect.insert(ToolCall).values(user_id=user_id, key=key, **fresh)
        stmt = stmt.on_conflict_do_update(index_elements=["user_id", "key"], set_=fresh, where=over)
        return (await session.execute(stmt.returning(ToolCall.key))).scalar_one_or_none() is not None


async def _finish(user_id: str, key: str, work: Callable[[], Awaitable[Answer]]) -> None:
    try:
        status, answer = await work()
    except Exception:
        logger.exception("a tool call failed after it had started")
        status, answer = 503, {"code": "unavailable", "detail": "Jooya did not answer."}
    async with session_scope() as session:  # changes nothing when the person has deleted their data meanwhile
        mine = and_(ToolCall.user_id == user_id, ToolCall.key == key)
        await session.execute(update(ToolCall).where(mine).values(status=status, answer=answer))


async def _look(user_id: str, key: str) -> Answer:
    mine = and_(ToolCall.user_id == user_id, ToolCall.key == key)
    async with session_scope() as session:
        row = (await session.execute(select(ToolCall).where(mine))).scalar_one_or_none()
        if row is None:
            return 503, {"code": "unavailable", "detail": "This was not finished."}
        if row.status is None:
            since = aware(row.started_at) or utcnow()
            return WORKING, round((utcnow() - since).total_seconds())
        found = row.status, row.answer
        if row.status >= 400:  # told once; the next try is a new one
            await session.execute(delete(ToolCall).where(mine))
        elif row.told_at is None:
            row.told_at = utcnow()
        return found


async def in_time(user_id: str, key: str, work: Callable[[], Awaitable[Answer]]) -> Answer:
    """The status and body of the work, or ``WORKING`` while it still runs."""
    until = time.monotonic() + WAIT_SECONDS
    if await _claim(user_id, key):
        task = asyncio.create_task(_finish(user_id, key, work))
        _running.add(task)
        task.add_done_callback(_running.discard)
        await asyncio.wait({task}, timeout=WAIT_SECONDS)
    while (found := await _look(user_id, key))[0] == WORKING and time.monotonic() < until:
        await asyncio.sleep(LOOK_AGAIN)
    return found


async def _keep(user_id: str, key: str, work: Callable[[], Awaitable[dict[str, Any]]]) -> dict[str, Any]:
    mine = and_(ToolCall.user_id == user_id, ToolCall.key == key)
    done = False
    try:
        answer: dict[str, Any] = to_jsonable_python(await work())
        done = answer.get("status") not in NOTHING_YET
    finally:
        async with session_scope() as session:  # what changed nothing may be tried again
            values = {"status": 200, "answer": answer} if done else {}
            await session.execute(update(ToolCall).where(mine).values(**values) if done else delete(ToolCall).where(mine))
    return answer


async def once(user_id: str, key: str, work: Callable[[], Awaitable[dict[str, Any]]]) -> dict[str, Any]:
    """The answer of the first call with this key, also while that one still runs."""
    until = time.monotonic() + LOST.total_seconds()
    while time.monotonic() < until:
        if await _claim(user_id, key, keep=True):
            task = asyncio.create_task(_keep(user_id, key, work))
            _running.add(task)
            task.add_done_callback(_running.discard)
            return await asyncio.shield(task)  # it ends even when the caller has gone
        async with session_scope() as session:
            found = (
                await session.execute(
                    select(ToolCall.status, ToolCall.answer).where(ToolCall.user_id == user_id, ToolCall.key == key)
                )
            ).first()
        if found is not None and found[0] is not None:
            return dict(found[1])
        await asyncio.sleep(LOOK_AGAIN)
    raise ToolError("unavailable: it is not known whether this was done. Read the list before trying again")


def once_each(name: str, tool: Callable[..., Any], sign_in: Callable[[Any], Awaitable[Any]]) -> Callable[..., Any]:
    """``tool``, done one time for each ``Idempotency-Key`` of the same person with the same input."""

    @functools.wraps(tool)
    async def call(ctx: Context, **given: Any) -> Any:
        request = ctx.request_context.request
        header = request.headers.get("idempotency-key") if request is not None else None
        if not header:
            return await tool(ctx, **given)
        person = await sign_in(ctx)
        key = key_of(name, [header, to_jsonable_python(given)], person.org_id)
        return await once(person.sub, key, lambda: tool(ctx, **given))

    call.__annotations__ = tool.__annotations__
    call.__signature__ = inspect.signature(tool)  # type: ignore[attr-defined]
    return call
