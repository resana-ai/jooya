"""
Sending Worker — T060 [US5]

Every 60 seconds: ends lapsed pauses, sends approved applications whose cancel window has ended or
that Core could not take earlier, withdraws consents that ended up unused, and drafts follow-ups.

``jooya_apply.service.send_submission`` re-checks every rule (FR-026) under the seeker's row lock:
the recorded approval, pause, kill switch, daily cap, blocked employers and the state of the posting.
Each application has its own transaction, so one failure never holds back or repeats another.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import AsyncContextManager, Callable, Dict, List, Optional
from uuid import UUID

from jooya_agent.models.opportunity import Opportunity
from jooya_api.services.seekers import end_lapsed_pauses
from py_common.core_client import CoreClient, CoreError, get_core_client
from py_common.db.session import session_scope
from py_common.logging import get_logger
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_apply.followup.scheduler import FollowupScheduler
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from jooya_apply.service import send_submission

logger = get_logger("jooya_apply.queue.veto_worker")

# Worker polling interval (seconds). Spec says "every 60 seconds".
POLL_INTERVAL_SECONDS: int = 60

# Maximum submissions processed per tick to avoid starvation of other tasks.
MAX_BATCH_SIZE: int = 50

Sessions = Callable[[], AsyncContextManager[AsyncSession]]


async def due_submissions(
    session: AsyncSession, now: datetime, batch_size: int = MAX_BATCH_SIZE
) -> List[UUID]:
    """Approved applications that may go out now, oldest approval first."""
    stmt = (
        select(ApplicationSubmission.id)
        .where(
            or_(
                ApplicationSubmission.status == "queued",
                and_(
                    ApplicationSubmission.status == "veto_window",
                    ApplicationSubmission.veto_until <= now,
                ),
            )
        )
        .order_by(ApplicationSubmission.approved_at)
        .limit(batch_size)
    )
    return list((await session.execute(stmt)).scalars().all())


async def run_release_tick(
    sessions: Sessions = session_scope,
    *,
    core: Optional[CoreClient] = None,
    now: Optional[datetime] = None,
) -> Dict[str, int]:
    """One pass over the queue. Returns ``{processed, dispatched, cancelled, waiting}``."""
    now = now or datetime.now(timezone.utc)
    stats = {"processed": 0, "dispatched": 0, "cancelled": 0, "waiting": 0}
    async with sessions() as session:
        await end_lapsed_pauses(session, now)
    async with sessions() as session:
        due = await due_submissions(session, now)

    for submission_id in due:
        stats["processed"] += 1
        try:
            async with sessions() as session:
                sent = await send_submission(session, submission_id, core=core, now=now)
                status = sent.status if sent is not None else "cancelled"
        except Exception as exc:  # the row keeps its state and is tried again on the next tick
            logger.error("Sending failed", submission_id=str(submission_id), error=type(exc).__name__)
            stats["waiting"] += 1
            continue
        if status == "submitted":
            stats["dispatched"] += 1
        elif status in ("cancelled", "failed"):
            stats["cancelled"] += 1
        else:  # Core is unreachable, or the person has to send it themselves
            stats["waiting"] += 1
    if due:
        logger.info("Release tick completed", **stats)
    return stats


async def withdraw_unused_consents(
    sessions: Sessions = session_scope, *, core: Optional[CoreClient] = None
) -> int:
    """An employer must not keep a consent for an application that was stopped before it went out."""
    client, withdrawn = core or get_core_client(), 0
    async with sessions() as session:
        stmt = (
            select(ApplicationSubmission, Opportunity.org_id)
            .join(ApplicationPackage, ApplicationPackage.id == ApplicationSubmission.package_id)
            .join(Opportunity, Opportunity.id == ApplicationPackage.opportunity_id)
            .where(
                ApplicationSubmission.status.in_(["cancelled", "failed"]),
                ApplicationSubmission.grant_id.is_not(None),
                ApplicationSubmission.external_id.is_(None),
            )
            .limit(MAX_BATCH_SIZE)
        )
        for submission, org_id in (await session.execute(stmt)).all():
            try:
                await client.call("DELETE", f"/grants/{submission.grant_id}", org_id=org_id)
            except CoreError as exc:
                if exc.status != 404:
                    logger.warning("Consent not withdrawn yet", status=exc.status)
                    continue
            submission.grant_id = None
            withdrawn += 1
    return withdrawn


async def run_worker_tick(sessions: Sessions = session_scope) -> Dict[str, int]:
    stats = await run_release_tick(sessions)
    stats["consents_withdrawn"] = await withdraw_unused_consents(sessions)
    async with sessions() as session:
        stats["followups"] = await FollowupScheduler.draft_due_followups(session)
    return stats


async def release_worker(poll_interval: int = POLL_INTERVAL_SECONDS) -> None:  # pragma: no cover
    logger.info("Sending worker started", poll_interval_seconds=poll_interval)
    while True:
        try:
            await run_worker_tick()
        except Exception as exc:
            logger.error("Sending worker tick failed", error=type(exc).__name__)
        await asyncio.sleep(poll_interval)
