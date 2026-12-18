"""
Autonomous Rule Evaluation Engine — T057 [US5]

Decides whether Jooya may *prepare* an application by itself after a hunt, for a seeker who chose
``autonomous_within_limits``. It never decides about sending: every application waits for an approval
card the person decides (``jooya_apply.service``).

Rules enforced (all must pass):
  1. Seeker autonomy_level == 'autonomous_within_limits'
  2. Seeker status == 'active'
  3. match_score >= the autonomous threshold (default 85)
  4. daily cap not reached
  5. global kill switch inactive
  6. Opportunity still open for an application
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional

from jooya_agent.models.opportunity import Opportunity
from jooya_api.models.seeker import Seeker
from py_common.logging import get_logger
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_apply.models.submission import ApplicationSubmission

logger = get_logger("jooya_apply.queue.autonomous_evaluator")

# Hard minimum match threshold for autonomous mode (overridable per seeker)
DEFAULT_AUTONOMOUS_THRESHOLD = 85


def is_global_kill_switch_active() -> bool:
    """Operators stop all sending with JOOYA_KILL_SWITCH=1 on the API and the workers."""
    return os.environ.get("JOOYA_KILL_SWITCH", "0").lower() in {"1", "true"}


@dataclass
class AutonomousEvalResult:
    """Outcome of an autonomous-submission eligibility check."""
    eligible: bool
    reasons: List[str] = field(default_factory=list)
    seeker_id: Optional[uuid.UUID] = None
    opportunity_id: Optional[uuid.UUID] = None
    match_score: Optional[int] = None
    evaluated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def failure_summary(self) -> str:
        return "; ".join(self.reasons) if self.reasons else "all checks passed"


async def count_today_submissions(
    session: AsyncSession,
    seeker_id: uuid.UUID,
    exclude: Optional[uuid.UUID] = None,
) -> int:
    """Applications approved today (UTC) that went out or are on their way through Resana."""
    today_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    stmt = select(func.count(ApplicationSubmission.id)).where(
        ApplicationSubmission.seeker_id == seeker_id,
        ApplicationSubmission.channel == "resana_apply",
        ApplicationSubmission.status.not_in(["draft", "cancelled", "failed", "awaiting_user"]),
        ApplicationSubmission.approved_at >= today_start,
    )
    if exclude is not None:
        stmt = stmt.where(ApplicationSubmission.id != exclude)
    result = await session.execute(stmt)
    return result.scalar_one()


async def evaluate_autonomous_eligibility(
    session: AsyncSession,
    seeker: Seeker,
    opportunity: Opportunity,
    autonomous_threshold: Optional[int] = None,
) -> AutonomousEvalResult:
    """
    Evaluate all autonomous preparation rules for a given seeker + opportunity.

    Args:
        session: Async SQLAlchemy session.
        seeker: The job seeker profile to evaluate.
        opportunity: The matched opportunity to prepare for.
        autonomous_threshold: Override match score threshold (default 85).

    Returns:
        AutonomousEvalResult with eligible flag and failure reasons.
    """
    reasons: List[str] = []
    threshold = autonomous_threshold if autonomous_threshold is not None else DEFAULT_AUTONOMOUS_THRESHOLD

    result = AutonomousEvalResult(
        eligible=False,
        seeker_id=seeker.id,
        opportunity_id=opportunity.id,
        match_score=opportunity.match_score,
    )

    # Rule 1: Global kill-switch
    if is_global_kill_switch_active():
        reasons.append("global_kill_switch_active")
        result.reasons = reasons
        logger.warning(
            "Autonomous eval blocked by global kill-switch",
            seeker_id=str(seeker.id),
        )
        return result

    # Rule 2: Seeker must be in autonomous mode
    if seeker.autonomy_level != "autonomous_within_limits":
        reasons.append(
            f"autonomy_level_not_autonomous: actual={seeker.autonomy_level}"
        )

    # Rule 3: Seeker must be active
    if seeker.status != "active":
        reasons.append(f"seeker_not_active: status={seeker.status}")

    # Rule 4: Match score threshold
    if opportunity.match_score < threshold:
        reasons.append(
            f"match_score_below_threshold: score={opportunity.match_score} threshold={threshold}"
        )

    # Rule 5: Daily cap check
    today_count = await count_today_submissions(session, seeker.id)
    if today_count >= seeker.daily_cap:
        reasons.append(
            f"daily_cap_reached: submitted={today_count} cap={seeker.daily_cap}"
        )

    # Rule 6: Opportunity must still be in an appliable state
    if opportunity.status not in {"discovered", "proposed", "prepared", "saved"}:
        reasons.append(f"opportunity_not_active: status={opportunity.status}")

    result.reasons = reasons
    result.eligible = len(reasons) == 0

    if result.eligible:
        logger.info(
            "Autonomous preparation allowed",
            seeker_id=str(seeker.id),
            opportunity_id=str(opportunity.id),
            match_score=opportunity.match_score,
            threshold=threshold,
        )
    else:
        logger.info(
            "Autonomous preparation not allowed",
            seeker_id=str(seeker.id),
            opportunity_id=str(opportunity.id),
            reasons=reasons,
        )

    return result
