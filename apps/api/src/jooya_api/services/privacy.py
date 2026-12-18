"""Everything Jooya holds about one person: exported or erased as a whole."""

import json
from typing import Any, Dict, List, Optional

from jooya_agent.models.hunt_run import HuntRun
from jooya_agent.models.opportunity import Opportunity
from jooya_agent.models.weekly_report import WeeklyReport
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.fact import UserFact
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from py_common.core_client import CoreClient, CoreError, path_id
from py_common.events.outbox import OutboxEvent
from py_common.rates import RateWindow
from py_common.waiting import ToolCall
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.blocked_employer import BlockedEmployer
from jooya_api.models.criteria import HuntCriteria
from jooya_api.models.offer_handover import OfferHandover
from jooya_api.models.resume import Resume
from jooya_api.models.rule import SeekerRule
from jooya_api.models.seeker import Seeker

# children before parents, so erasing does not depend on the database's cascades
BY_SEEKER: List[Any] = [
    ApprovalCard,
    ApplicationSubmission,
    ApplicationPackage,
    Opportunity,
    HuntRun,
    SeekerRule,
    WeeklyReport,
    ActionLedger,
    HuntCriteria,
    BlockedEmployer,
]


def _row(record: Any) -> Dict[str, Any]:
    return {c.key: getattr(record, c.key) for c in record.__mapper__.column_attrs}


def as_json(archive: Dict[str, Any]) -> bytes:
    return json.dumps(archive, ensure_ascii=False, indent=2, default=str).encode()


async def export(session: AsyncSession, user_id: str) -> Optional[Dict[str, List[Dict[str, Any]]]]:
    """Every row about the person by table, or ``None`` if there is none."""
    archive: Dict[str, List[Dict[str, Any]]] = {}
    for model in (Seeker, UserFact, Resume, OfferHandover, ToolCall):
        rows = (await session.execute(select(model).where(model.user_id == user_id))).scalars()
        archive[model.__tablename__] = [_row(r) for r in rows]
    for seeker in archive["seekers"][:1]:
        for model in BY_SEEKER:
            stmt = select(model).where(model.seeker_id == seeker["id"]).order_by(model.created_at)
            archive[model.__tablename__] = [_row(r) for r in (await session.execute(stmt)).scalars()]
    return archive if any(archive.values()) else None


async def erase(session: AsyncSession, user_id: str, core: CoreClient) -> Dict[str, int]:
    """Delete every row about the person, and the events about them that have not left yet. The lock
    makes an application that is being sent finish first; a waiting one is gone with the rows."""
    counts: Dict[str, int] = {}
    stmt = select(Seeker).where(Seeker.user_id == user_id).with_for_update()
    seeker = (await session.execute(stmt)).scalars().first()
    if seeker is not None:
        submissions = (
            await session.execute(
                select(
                    ApplicationSubmission.id,
                    ApplicationSubmission.grant_id,
                    ApplicationSubmission.external_id,
                ).where(ApplicationSubmission.seeker_id == seeker.id)
            )
        ).all()
        for _, grant_id, external_id in submissions:
            if grant_id and not external_id:  # a consent for an application that never went out
                try:
                    await core.call("DELETE", f"/grants/{path_id('grant_id', grant_id)}")
                except CoreError as exc:
                    if exc.status not in (403, 404):
                        raise
        reports = (
            await session.execute(select(WeeklyReport.id).where(WeeklyReport.seeker_id == seeker.id))
        ).scalars()
        about = [str(s.id) for s in submissions] + [str(r) for r in reports]
        await _delete(session, counts, OutboxEvent, OutboxEvent.aggregate_id.in_(about))
        for model in BY_SEEKER:
            await _delete(session, counts, model, model.seeker_id == seeker.id)
    files = select(Resume.file_id).where(Resume.user_id == user_id, Resume.file_id.is_not(None))
    for file_id in (await session.execute(files)).scalars().all():
        await core.delete_file(str(file_id))
    await _delete(session, counts, OfferHandover, OfferHandover.user_id == user_id)
    await _delete(session, counts, Resume, Resume.user_id == user_id)
    await _delete(session, counts, RateWindow, RateWindow.user_id == user_id)
    await _delete(session, counts, ToolCall, ToolCall.user_id == user_id)
    await _delete(session, counts, UserFact, UserFact.user_id == user_id)
    await _delete(session, counts, Seeker, Seeker.user_id == user_id)
    session.expire_all()
    return counts


async def _delete(session: AsyncSession, counts: Dict[str, int], model: Any, where: Any) -> None:
    result: Any = await session.execute(
        delete(model).where(where).execution_options(synchronize_session=False)
    )
    counts[model.__tablename__] = result.rowcount
