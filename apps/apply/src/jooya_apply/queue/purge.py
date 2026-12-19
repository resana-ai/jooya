import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from jooya_api.models.action_ledger import ActionLedger
from jooya_api.services.seekers import lock_seeker
from py_common.db.session import aware, utcnow
from py_common.logging import get_logger
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_apply.service import cancel_unsent

logger = get_logger("jooya_apply.queue.purge")


@dataclass
class PurgeResult:
    seeker_id: uuid.UUID
    cancelled_submissions_count: int
    cancelled_cards_count: int
    status: str
    purged_at: datetime
    scope: str = "all"
    until: Optional[datetime] = None


@dataclass
class ResumeResult:
    seeker_id: uuid.UUID
    status: str
    resumed_at: datetime


async def emergency_purge_seeker_queue(
    session: AsyncSession,
    seeker_id: uuid.UUID,
    *,
    scope: str = "all",
    until: Optional[datetime] = None,
    actor: str = "user",
    channel: Optional[str] = None,
    reason: Optional[str] = None,
) -> PurgeResult:
    """
    Pause a seeker and stop everything that has not gone out, in one transaction.
    - Takes the seeker's row lock first. An application being handed to Core holds the same lock, so
      it is either cancelled here or already recorded as sent.
    - Cancels every unsent submission (draft, queued or inside its cancel window).
    - Closes all pending approval cards and their packages.
    - ``scope='outward'`` leaves the job search running; ``'all'`` stops it too.
    - A second pause can only make the first one wider or longer, never shorter.
    """
    now = utcnow()
    seeker = await lock_seeker(session, seeker_id)
    if seeker is None:
        raise LookupError("seeker not found")

    if seeker.status == "paused":
        if seeker.pause_scope != "outward":
            scope = "all"
        current = aware(seeker.paused_until)
        until = None if current is None or until is None else max(current, until)
    # an unfinished onboarding has nothing to go back to, so only a working profile is paused
    if seeker.status != "onboarding":
        seeker.status, seeker.pause_scope, seeker.paused_until = "paused", scope, until

    submissions, cards = await cancel_unsent(session, seeker_id, "emergency_stopped")
    session.add(
        ActionLedger(
            seeker_id=seeker_id,
            actor=actor,
            action_type="emergency_stop",
            target_id=str(seeker_id),
            channel=channel,
            details={
                "reason": reason,
                "scope": scope,
                "until": until.isoformat() if until else None,
                "cancelled_submissions": submissions,
                "cancelled_cards": cards,
                "purged_at": now.isoformat(),
            },
        )
    )
    await session.flush()
    logger.warning(
        "Emergency stop purge executed",
        seeker_id=str(seeker_id),
        cancelled_submissions=submissions,
        cancelled_cards=cards,
    )
    return PurgeResult(
        seeker_id=seeker_id,
        cancelled_submissions_count=submissions,
        cancelled_cards_count=cards,
        status=seeker.status,
        purged_at=now,
        scope=scope,
        until=until,
    )


async def resume_seeker_operations(
    session: AsyncSession,
    seeker_id: uuid.UUID,
    *,
    channel: Optional[str] = None,
) -> ResumeResult:
    """Resume a paused profile. Only ever called for the person themselves. What the pause cancelled
    stays cancelled: each application needs a new approval."""
    now = utcnow()
    seeker = await lock_seeker(session, seeker_id)
    if seeker is None:
        raise LookupError("seeker not found")
    if seeker.status == "paused":
        seeker.status, seeker.pause_scope, seeker.paused_until = "active", None, None
        session.add(
            ActionLedger(
                seeker_id=seeker_id,
                actor="user",
                action_type="operations_resumed",
                target_id=str(seeker_id),
                channel=channel,
                details={"resumed_at": now.isoformat()},
            )
        )
        await session.flush()
        logger.info("Seeker operations resumed", seeker_id=str(seeker_id))
    return ResumeResult(seeker_id=seeker_id, status=seeker.status, resumed_at=now)
