"""Separ reads an offer for the person who sent it there, with that person's own delegated token."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Path, Response
from py_common.core_auth import CurrentPrincipal
from py_common.db.deps import Db
from py_common.db.session import aware, utcnow
from py_common.errors import not_found
from pydantic import BaseModel

from jooya_api.models.offer_handover import OfferHandover

router = APIRouter(prefix="/v1", tags=["Offers"])


class OfferTerms(BaseModel):
    """What the offer says. Jooya knows no pay or terms, so those stay empty for the person."""

    title: str
    company: Optional[str] = None
    job_title: Optional[str] = None
    city: Optional[str] = None
    monthly_gross_irr: Optional[int] = None
    weekly_hours: Optional[int] = None
    contract_months: Optional[int] = None
    probation_months: Optional[int] = None
    leave_days: Optional[int] = None
    remote_days: Optional[int] = None
    starts_on: Optional[str] = None
    notice_days: Optional[int] = None
    benefits: Optional[List[str]] = None
    answer_by: Optional[str] = None


class OfferHandoverResponse(BaseModel):
    id: uuid.UUID
    product: str = "jooya"
    user_id: str
    expires_at: datetime
    offer: OfferTerms


def handover_id(handover: Annotated[str, Path(max_length=64)]) -> uuid.UUID:
    try:
        return uuid.UUID(handover)
    except ValueError as exc:
        raise not_found("Offer") from exc  # the same answer as for an unknown one


@router.get("/offer-handovers/{handover}", response_model=OfferHandoverResponse)
async def read_offer(
    person: CurrentPrincipal,
    handover: Annotated[uuid.UUID, Depends(handover_id)],
    session: Db,
    response: Response,
) -> Any:
    """For a quarter of an hour, and only for the person who made it. No scope is asked for, so Separ
    needs no access to the person's other applications: making the hand-over was their consent."""
    found = await session.get(OfferHandover, handover)
    if found is None or found.user_id != person.sub or (aware(found.expires_at) or utcnow()) <= utcnow():
        raise not_found("Offer")
    response.headers["Cache-Control"] = "no-store"
    offer: Dict[str, Any] = found.offer
    return OfferHandoverResponse(
        id=found.id,
        user_id=found.user_id,
        expires_at=found.expires_at,
        offer=OfferTerms.model_validate(offer),
    )
