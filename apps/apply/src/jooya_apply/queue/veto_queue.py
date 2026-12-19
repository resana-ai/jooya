"""
2-Hour Veto Window — T058 [US5]

After approving an application the person may ask for a window in which they can still take it back
(FR-025: at least 2 hours). The approved submission waits as ``veto_window`` until ``veto_until``;
the worker (``veto_worker``) sends it afterwards, and ``cancel_veto_submission`` or a pause stops it.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from py_common.db.session import aware
from py_common.logging import get_logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_apply.models.submission import ApplicationSubmission

logger = get_logger("jooya_apply.queue.veto_queue")

# Mandatory minimum veto window enforced by the spec (FR-025).
VETO_WINDOW_HOURS: int = 2


def open_cancel_window(
    submission: ApplicationSubmission, now: datetime, hours: int = VETO_WINDOW_HOURS
) -> datetime:
    """Hold an approved submission until ``now + hours``. Refuses one nobody approved."""
    if hours < VETO_WINDOW_HOURS:
        raise ValueError(
            f"Veto window must be at least {VETO_WINDOW_HOURS} hours (FR-025); received {hours}."
        )
    if submission.approved_at is None:
        raise ValueError("Only an approved submission can wait to be sent.")
    submission.status = "veto_window"
    submission.veto_until = now + timedelta(hours=hours)
    return submission.veto_until


async def cancel_veto_submission(
    session: AsyncSession,
    submission_id: uuid.UUID,
    seeker_id: uuid.UUID,
) -> bool:
    """
    Take back a submission that is still inside its window. Returns False when it is not the
    seeker's, is not waiting any more, or its window has ended.
    """
    stmt = (
        select(ApplicationSubmission)
        .where(
            ApplicationSubmission.id == submission_id,
            ApplicationSubmission.seeker_id == seeker_id,
            ApplicationSubmission.status == "veto_window",
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    submission = (await session.execute(stmt)).scalar_one_or_none()
    if submission is None:
        return False
    veto_until = aware(submission.veto_until)
    if veto_until and veto_until <= datetime.now(timezone.utc):
        return False

    submission.status = "cancelled"
    submission.status_reason = "cancelled_by_user"
    await session.flush()
    logger.info(
        "Submission cancelled inside its window",
        submission_id=str(submission_id),
        seeker_id=str(seeker_id),
    )
    return True
