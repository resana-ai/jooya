"""
The searches the person scheduled — K8S-001

Every search has its own hour and days in Tehran time. After a search the worker reads the best new
openings with a model, quoting the posting, and for a person who chose ``autonomous_within_limits`` it
prepares letters up to the daily cap. A prepared application only waits for approval. Each opening is
a transaction of its own, so the person can stop the run in between and sees how far it got.
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncContextManager, Callable, Dict, List, Optional, Tuple
from uuid import UUID

from jooya_api.ai import AIUnavailable
from jooya_api.ai.reading import read_opening
from jooya_api.models.criteria import HuntCriteria
from jooya_api.models.seeker import Seeker
from jooya_api.services.seekers import end_lapsed_pauses, lock_seeker
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.queue.autonomous_evaluator import evaluate_autonomous_eligibility
from jooya_apply.service import prepare_application
from py_common.core_client import CoreError
from py_common.db.session import session_scope
from py_common.environment import check_environment
from py_common.errors import JooyaException
from py_common.logging import configure_logging, get_logger
from py_common.tehran import TEHRAN, midnight
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_agent.hunt.retrieval import JobRetrievalAdapter
from jooya_agent.hunt.service import announce, failed_run, run_hunt
from jooya_agent.models.hunt_run import HuntRun
from jooya_agent.models.opportunity import Opportunity

logger = get_logger("jooya_agent.hunt.daily_hunt")

RUN_TYPE = "scheduled_daily"
READ_PER_RUN = 5  # a free model takes up to a minute for each
GIVEN_UP = timedelta(hours=2)  # a worker that died left its run "working"
RETRY = timedelta(minutes=50)  # Core did not answer: the next hourly tick tries again

Sessions = Callable[[], AsyncContextManager[AsyncSession]]


async def due_searches(session: AsyncSession, now: datetime) -> List[Tuple[UUID, UUID]]:
    """``(seeker, search)`` whose hour has come today and that has not run yet today."""
    local = now.astimezone(TEHRAN)
    done = select(HuntRun.criteria_id).where(
        HuntRun.run_type == RUN_TYPE,
        HuntRun.criteria_id.is_not(None),
        or_(
            (HuntRun.status != "failed") & (HuntRun.created_at >= midnight(now)),
            (HuntRun.status == "failed") & (HuntRun.created_at >= now - RETRY),
        ),
    )
    stmt = (
        select(Seeker.id, HuntCriteria.id, HuntCriteria.days)
        .join(HuntCriteria, HuntCriteria.seeker_id == Seeker.id)
        .where(
            or_(
                Seeker.status == "active",
                (Seeker.status == "paused") & (Seeker.pause_scope == "outward"),
            ),
            HuntCriteria.is_active,
            HuntCriteria.hour <= local.hour,
            HuntCriteria.id.not_in(done),
        )
        .order_by(Seeker.id, HuntCriteria.is_main.desc(), HuntCriteria.created_at)
    )
    rows = (await session.execute(stmt)).all()
    return [(seeker, search) for seeker, search, days in rows if local.weekday() in days]


async def _still_working(session: AsyncSession, run_id: UUID) -> Optional[HuntRun]:
    """The run, unless the person stopped it or erased everything."""
    run = await session.get(HuntRun, run_id, populate_existing=True)
    return run if run is not None and run.status == "working" else None


async def read_best(sessions: Sessions, run_id: UUID, openings: List[UUID]) -> Dict[str, int]:
    """Reasons for and against, in the posting's own words. Without a model the ones found by rule stay."""
    meter = {"calls": 0, "tokens": 0, "read": 0}
    for opp_id in openings[:READ_PER_RUN]:
        async with sessions() as session:
            if await _still_working(session, run_id) is None:
                break
            opp = await session.get(Opportunity, opp_id)
            posting = dict(opp.raw_posting) if opp is not None else None
        if posting is None:
            continue
        try:
            evidence = await read_opening(posting, meter=meter)
        except AIUnavailable:
            logger.info("No model answered; the reasons found by rule stay")
            break
        async with sessions() as session:
            run = await _still_working(session, run_id)
            opp = await session.get(Opportunity, opp_id)
            if run is None or opp is None:
                break
            if evidence:
                opp.evidence = evidence
                meter["read"] += 1
            run.model_calls, run.model_tokens = meter["calls"], meter["tokens"]
    return meter


async def prepare_best(
    sessions: Sessions, seeker_id: UUID, run_id: UUID, openings: List[UUID]
) -> int:
    """Up to ``daily_cap`` cards may wait for the person at once."""
    prepared = 0
    for opp_id in openings:
        async with sessions() as session:
            seeker = await lock_seeker(session, seeker_id)
            if (
                seeker is None
                or seeker.status != "active"
                or seeker.autonomy_level != "autonomous_within_limits"
                or await _still_working(session, run_id) is None
            ):
                break
            waiting = select(func.count(ApprovalCard.id)).where(
                ApprovalCard.seeker_id == seeker.id, ApprovalCard.decision == "pending"
            )
            if int((await session.execute(waiting)).scalar_one()) >= seeker.daily_cap:
                break
            opp = await session.get(Opportunity, opp_id, populate_existing=True)
            if opp is None or not (await evaluate_autonomous_eligibility(session, seeker, opp)).eligible:
                continue
            try:
                await prepare_application(session, seeker, opp, actor="agent")
                prepared += 1
            except JooyaException as exc:  # e.g. applied to this employer this month
                logger.info("Not prepared", opportunity_id=str(opp_id), reason=exc.problem_type)
    return prepared


async def hunt_for(
    sessions: Sessions, seeker_id: UUID, criteria_id: Optional[UUID], adapter: JobRetrievalAdapter
) -> Optional[Dict[str, Any]]:
    """One search of one person, so a failure never undoes another person's hunt."""
    async with sessions() as session:
        seeker = await session.get(Seeker, seeker_id)
        if seeker is None:
            return None
        try:
            outcome = await run_hunt(
                session, seeker, adapter=adapter, run_type=RUN_TYPE, criteria_id=criteria_id
            )
        except CoreError as exc:
            criteria = await session.get(HuntCriteria, criteria_id) if criteria_id else seeker.criteria
            session.add(failed_run(seeker, RUN_TYPE, criteria))
            logger.warning("Daily hunt failed: Core did not answer", status=exc.status)
            return {"seeker_id": str(seeker_id), "status": "failed"}
        except JooyaException as exc:  # paused or not onboarded
            return {"seeker_id": str(seeker_id), "status": "skipped", "reason": exc.problem_type}
        run = outcome.run
        stats: Dict[str, Any] = {
            "seeker_id": str(seeker_id),
            "status": "completed",
            "postings_evaluated": run.postings_evaluated,
            "blocked_filtered": run.blocked_filtered,
            "opportunities_found": run.opportunities_found,
            "prepared": 0,
            "duration_ms": run.duration_ms,
        }
        best = sorted(outcome.created, key=lambda o: o.match_score, reverse=True)
        if not best:
            return stats
        for opp in best:
            await announce(session, seeker, opp)
        run.status, run_id, openings = "working", run.id, [o.id for o in best]

    meter = await read_best(sessions, run_id, openings)
    stats["prepared"] = await prepare_best(sessions, seeker_id, run_id, openings)
    async with sessions() as session:
        run_now = await session.get(HuntRun, run_id, populate_existing=True, with_for_update=True)
        if run_now is not None:
            steps = [
                {"kind": "read", "count": meter["read"], "source": "model"},
                {"kind": "prepared", "count": stats["prepared"]},
            ]
            run_now.steps = [*(run_now.steps or []), *(s for s in steps if s["count"])]
            if run_now.status == "working":
                run_now.status = "completed"
            stats["status"] = run_now.status
    return stats


async def run_daily_hunt(
    sessions: Sessions = session_scope, adapter: Optional[JobRetrievalAdapter] = None
) -> List[Dict[str, Any]]:
    """Run every search whose time has come today. Called every hour."""
    now = datetime.now(timezone.utc)
    async with sessions() as session:
        await end_lapsed_pauses(session, now)
        await session.execute(
            update(HuntRun)
            .where(HuntRun.status == "working", HuntRun.updated_at < now - GIVEN_UP)
            .values(status="stopped")
            .execution_options(synchronize_session=False)
        )
    async with sessions() as session:
        due = await due_searches(session, now)
    at_once = asyncio.Semaphore(int(os.environ.get("JOOYA_SEARCHES_AT_ONCE") or 8))

    async def one(seeker_id: UUID, criteria_id: UUID) -> Optional[Dict[str, Any]]:
        async with at_once:
            try:
                return await hunt_for(sessions, seeker_id, criteria_id, adapter or JobRetrievalAdapter())
            except Exception as exc:
                logger.error("Daily hunt failed", seeker_id=str(seeker_id), error=type(exc).__name__)
                return None

    results = [stats for stats in await asyncio.gather(*(one(*pair) for pair in due)) if stats]
    logger.info("Daily hunt job completed", due=len(due), total_processed=len(results))
    return results


def main() -> None:
    check_environment()
    configure_logging(service_name="jooya-daily-hunt")
    asyncio.run(run_daily_hunt())


if __name__ == "__main__":
    main()
