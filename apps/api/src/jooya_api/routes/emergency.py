import uuid
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal, Optional

from fastapi import APIRouter, Depends
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.submission import ApplicationSubmission
from jooya_apply.queue.purge import emergency_purge_seeker_queue, resume_seeker_operations
from jooya_apply.service import UNSENT
from py_common.core_auth import Principal, require_person
from py_common.db.deps import Db
from py_common.db.session import utcnow
from pydantic import AwareDatetime, BaseModel, Field, field_validator
from sqlalchemy import func, select

from jooya_api.services.seekers import require_seeker

router = APIRouter(prefix="/v1/emergency", tags=["Emergency Stop & Queue Purge"])

MAX_PAUSE = timedelta(days=90)


class StopRequest(BaseModel):
    reason: Optional[str] = Field(default="user_initiated", max_length=200)
    channel: Literal["web", "bale", "telegram"] = "web"
    scope: Literal["outward", "all"] = "all"
    until: Optional[AwareDatetime] = Field(
        default=None, description="When the pause ends by itself. Empty: until the person resumes."
    )

    @field_validator("until")
    @classmethod
    def _within_reach(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is not None and not utcnow() < value <= utcnow() + MAX_PAUSE:
            raise ValueError("must be in the future and at most 90 days away")
        return value


class EmergencyStopResponse(BaseModel):
    status: str
    seeker_id: uuid.UUID
    scope: str
    until: Optional[datetime] = None
    cancelled_submissions: int
    cancelled_cards: int
    purged_at: datetime
    message: str


class EmergencyResumeResponse(BaseModel):
    status: str
    seeker_id: uuid.UUID
    resumed_at: datetime
    message: str


class EmergencyStatusResponse(BaseModel):
    status: str
    seeker_id: uuid.UUID
    pause_scope: Optional[str] = None
    paused_until: Optional[datetime] = None
    pending_submissions: int
    pending_cards: int


@router.post("/stop", response_model=EmergencyStopResponse)
async def trigger_emergency_stop(
    person: Annotated[Principal, Depends(require_person("jooya.control:write"))],
    session: Db,
    req: Optional[StopRequest] = None,
) -> Any:
    """
    Deterministic emergency stop: in one transaction, cancel every application that has not gone out,
    close the pending cards, pause the profile and write the audit row.
    """
    req = req or StopRequest()
    seeker = await require_seeker(session, person.sub)
    result = await emergency_purge_seeker_queue(
        session,
        seeker.id,
        scope=req.scope,
        until=req.until,
        actor="user" if person.is_human else "agent",
        channel=req.channel,
        reason=req.reason,
    )
    return EmergencyStopResponse(
        status=result.status,
        seeker_id=seeker.id,
        scope=result.scope,
        until=result.until,
        cancelled_submissions=result.cancelled_submissions_count,
        cancelled_cards=result.cancelled_cards_count,
        purged_at=result.purged_at,
        message="Emergency stop executed. All queued activities halted.",
    )


@router.post("/resume", response_model=EmergencyResumeResponse)
async def resume_operations(
    person: Annotated[Principal, Depends(require_person("jooya.control:write", human_only=True))],
    session: Db,
) -> Any:
    """Resume a paused profile. Only the person can; what the stop cancelled stays cancelled."""
    seeker = await require_seeker(session, person.sub)
    result = await resume_seeker_operations(session, seeker.id, channel="web")
    return EmergencyResumeResponse(
        status=result.status,
        seeker_id=seeker.id,
        resumed_at=result.resumed_at,
        message="Operations resumed successfully.",
    )


@router.get("/status", response_model=EmergencyStatusResponse)
async def get_emergency_status(
    person: Annotated[Principal, Depends(require_person("jooya.applications:read"))], session: Db
) -> Any:
    """Query the current seeker status and count of pending submissions and cards."""
    seeker = await require_seeker(session, person.sub)
    submissions = select(func.count(ApplicationSubmission.id)).where(
        ApplicationSubmission.seeker_id == seeker.id, ApplicationSubmission.status.in_(UNSENT)
    )
    cards = select(func.count(ApprovalCard.id)).where(
        ApprovalCard.seeker_id == seeker.id, ApprovalCard.decision == "pending"
    )
    return EmergencyStatusResponse(
        status=seeker.status,
        seeker_id=seeker.id,
        pause_scope=seeker.pause_scope,
        paused_until=seeker.paused_until,
        pending_submissions=(await session.execute(submissions)).scalar_one(),
        pending_cards=(await session.execute(cards)).scalar_one(),
    )
