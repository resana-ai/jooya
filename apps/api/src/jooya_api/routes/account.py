"""The signed-in person: where they stand, what Jooya has done for them, and their data."""

import uuid
from datetime import datetime, timedelta
from typing import Annotated, Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from jooya_agent.models.opportunity import Opportunity
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.queue.autonomous_evaluator import count_today_submissions
from jooya_apply.service import MONTHLY_LIMIT, monthly_count
from py_common.core_auth import Principal, require_person
from py_common.core_client import CoreError, get_core_client
from py_common.db.deps import Db
from py_common.db.session import aware, count_of, utcnow
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from jooya_api.models.action_ledger import ActionLedger
from jooya_api.services import privacy
from jooya_api.services.seekers import find_seeker, require_seeker

router = APIRouter(prefix="/v1", tags=["Account"])

Reader = Annotated[Principal, Depends(require_person("jooya.settings:read"))]
# An agent acting for the person may neither carry their data away nor delete it.
Exporter = Annotated[Principal, Depends(require_person("jooya.settings:read", human_only=True))]
Eraser = Annotated[Principal, Depends(require_person("jooya.settings:write", human_only=True))]


class Workspace(BaseModel):
    id: str
    name: str


class MeResponse(BaseModel):
    id: str
    name: str
    org_id: Optional[str] = None  # only used to open Resana Copilot in the right workspace
    orgs: List[Workspace] = Field(default_factory=list)
    onboarded: bool
    status: str  # new | onboarding | active | paused
    pause_scope: Optional[str] = None
    paused_until: Optional[datetime] = None
    pending_cards: int = 0
    daily_cap: int = 0
    sent_today: int = 0
    monthly_limit: int = MONTHLY_LIMIT
    sent_this_month: int = 0


class ActivityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor: str
    action_type: str
    channel: Optional[str] = None
    details: Dict[str, Any]
    created_at: datetime

    can_undo: bool = Field(default=False, description="At least one unchanged opening can be restored.")

    @field_validator("details")
    @classmethod
    def public_details(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        """The activity reader, including MCP, never gets the private undo snapshot."""
        return {key: val for key, val in value.items() if key != "_bulk_restore"}


@router.get("/me", response_model=MeResponse)
async def get_me(person: Reader, session: Db) -> Any:
    """Works before onboarding too: ``status`` is then ``new``."""
    try:
        profile = await get_core_client().user(person.sub)
    except CoreError:  # a missing name is no reason to refuse the page
        profile = {}
    orgs = [Workspace(id=o["id"], name=o["name"]) for o in profile.get("orgs") or []]
    # A stale workspace selection must not silently open Copilot in a different company.
    selected = next((org.id for org in orgs if org.id == person.org_id), None)
    if person.org_id is None and orgs:
        selected = orgs[0].id
    seeker = await find_seeker(session, person.sub)
    me = MeResponse(
        id=person.sub,
        name=str(profile.get("name") or person.name or ""),
        org_id=selected,
        orgs=orgs,
        onboarded=False,
        status="new",
    )
    if seeker is None:
        return me
    cards = select(func.count(ApprovalCard.id)).where(
        ApprovalCard.seeker_id == seeker.id, ApprovalCard.decision == "pending"
    )
    me.onboarded = seeker.criteria is not None
    me.status = seeker.status
    me.pause_scope = seeker.pause_scope
    me.paused_until = seeker.paused_until
    me.pending_cards = await session.scalar(cards) or 0
    me.daily_cap = seeker.daily_cap
    me.sent_today = await count_today_submissions(session, seeker.id)
    me.sent_this_month = await monthly_count(session, seeker.id)
    return me


@router.get("/me/export")
async def export_my_data(person: Exporter, session: Db) -> Dict[str, List[Dict[str, Any]]]:
    """Everything Jooya holds about the person, by table."""
    return await privacy.export(session, person.sub) or {}


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def erase_my_data(person: Eraser, session: Db) -> None:
    """Delete everything Jooya holds about the person. Applications already sent stay with the
    employer, and the Resana account itself is not touched."""
    await privacy.erase(session, person.sub, get_core_client())


@router.get("/activity", response_model=List[ActivityResponse])
async def list_activity(
    person: Annotated[Principal, Depends(require_person("jooya.applications:read"))],
    session: Db,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> Any:
    """What Jooya and the person did, newest first. ``X-Total-Count`` says how much there is."""
    seeker = await require_seeker(session, person.sub)
    stmt = select(ActionLedger).where(ActionLedger.seeker_id == seeker.id)
    response.headers["X-Total-Count"] = str(await count_of(session, stmt))
    stmt = stmt.order_by(ActionLedger.created_at.desc(), ActionLedger.id).limit(limit).offset(offset)
    rows = (await session.scalars(stmt)).all()
    items = [ActivityResponse.model_validate(row) for row in rows]
    if person.is_human and "jooya.opportunities:write" in person.scopes:
        # Read timestamps only, in one query bounded by the current page of receipts.
        cutoff = utcnow() - timedelta(days=7)
        snapshots = {
            row.id: row.details["_bulk_restore"]["versions"]
            for row in rows
            if row.action_type == "openings_selected" and (aware(row.created_at) or cutoff) >= cutoff
        }
        ids = {uuid.UUID(key) for versions in snapshots.values() for key in versions}
        if ids:
            versions = select(Opportunity.id, Opportunity.updated_at).where(
                Opportunity.seeker_id == seeker.id, Opportunity.id.in_(ids)
            )
            current = {str(key): aware(stamp) for key, stamp in (await session.execute(versions))}
            for item in items:
                item.can_undo = any(
                    current.get(key) == datetime.fromisoformat(stamp)
                    for key, stamp in snapshots.get(item.id, {}).items()
                )
    return items
