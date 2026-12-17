"""The adviser: a few next steps, each with the row it rests on."""

import uuid
from datetime import datetime
from typing import Annotated, Any, List, Literal, Optional

from fastapi import APIRouter, Depends, status
from jooya_apply.service import own_opportunity
from py_common.core_auth import Principal, require_person
from py_common.db.deps import Db
from pydantic import BaseModel, ConfigDict, Field

from jooya_api.services.advice import advice_for, hide
from jooya_api.services.seekers import find_seeker, require_seeker

router = APIRouter(prefix="/v1/advice", tags=["Adviser"])

Reader = Annotated[Principal, Depends(require_person("jooya.applications:read"))]
Writer = Annotated[Principal, Depends(require_person("jooya.settings:write"))]


class AdviceResponse(BaseModel):
    """``target_id`` is the application, letter, opening or search the step is about."""

    model_config = ConfigDict(from_attributes=True)

    kind: Literal[
        "offer",
        "interview",
        "send",
        "followup",
        "letter",
        "rules",
        "facts",
        "empty_search",
        "missing",
        "ask_pay",
        "prepare",
    ]
    key: str
    at: Optional[datetime] = None
    title: Optional[str] = None
    company: Optional[str] = None
    detail: Optional[str] = None
    count: Optional[int] = None
    target_id: Optional[uuid.UUID] = None


class HideAdvice(BaseModel):
    key: str = Field(min_length=1, max_length=120)


@router.get("", response_model=List[AdviceResponse])
async def list_advice(
    person: Reader,
    session: Db,
    opportunity_id: Optional[uuid.UUID] = None,
    submission_id: Optional[uuid.UUID] = None,
) -> Any:
    """At most four next steps, for the whole profile or for one opening or application."""
    seeker = await find_seeker(session, person.sub)
    if seeker is None:
        return []
    opp = await own_opportunity(session, seeker, opportunity_id) if opportunity_id else None
    return await advice_for(session, seeker, opportunity=opp, submission_id=submission_id)


@router.post("/hide", status_code=status.HTTP_204_NO_CONTENT)
async def hide_advice(body: HideAdvice, person: Writer, session: Db) -> None:
    """Not useful: this piece of advice is not shown again."""
    hide(await require_seeker(session, person.sub, lock=True), body.key)
