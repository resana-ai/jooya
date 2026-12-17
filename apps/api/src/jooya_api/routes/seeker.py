import uuid
from datetime import datetime
from typing import Annotated, Any, List, Literal, Optional

from fastapi import APIRouter, Depends, status
from jooya_apply.models.fact import UserFact
from py_common.core_auth import Principal, require_person
from py_common.db.deps import Db
from py_common.errors import not_found
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from jooya_api.ai.pii import RE_EMAIL, RE_PHONE, to_ascii_digits
from jooya_api.models.blocked_employer import BlockedEmployer, normalize_employer_name
from jooya_api.services import seekers

router = APIRouter(prefix="/v1/seekers", tags=["Seekers & Onboarding"])

Reader = Annotated[Principal, Depends(require_person("jooya.settings:read"))]
Writer = Annotated[Principal, Depends(require_person("jooya.settings:write"))]

Text = Annotated[str, Field(min_length=1, max_length=120)]
RemotePreference = Literal["remote_only", "hybrid", "on_site", "any"]
ContractTypes = Annotated[List[Literal["full_time", "part_time", "contract", "internship"]], Field(max_length=4)]
Levels = Annotated[List[Literal["intern", "junior", "mid", "senior", "lead"]], Field(max_length=5)]
MaxAge = Annotated[int, Field(ge=1, le=90, description="Days since the opening was published.")]
Autonomy = Literal["act_with_approval", "autonomous_within_limits"]


# --- Schemas ---

class BlockedEmployerCreate(BaseModel):
    employer_name: str = Field(..., min_length=2, max_length=255)
    domains: List[Annotated[str, Field(max_length=253)]] = Field(default_factory=list, max_length=20)
    is_current_employer: bool = False
    core_company_id: Optional[str] = Field(default=None, max_length=64)

    @field_validator("employer_name")
    @classmethod
    def _names_someone(cls, value: str) -> str:
        if not normalize_employer_name(value):
            raise ValueError("give the employer's own name")
        return value


class BlockedEmployerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employer_name: str
    normalized_name: str
    domains: List[str]
    is_current_employer: bool
    core_company_id: Optional[str] = None


class CriteriaUpdate(BaseModel):
    target_roles: List[Text] = Field(..., min_length=1, max_length=10)
    min_salary: Optional[int] = Field(default=None, ge=0, le=10**15)
    salary_currency: Literal["IRR", "IRT"] = "IRR"
    cities: List[Text] = Field(default_factory=list, max_length=20)
    remote_preference: RemotePreference = "any"
    min_match_score: int = Field(default=70, ge=0, le=100)
    contract_types: ContractTypes = Field(default_factory=list, description="Empty: any.")
    levels: Levels = Field(default_factory=list, description="Empty: any.")
    max_age_days: Optional[MaxAge] = None


class CriteriaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    target_roles: List[str]
    min_salary: Optional[int]
    salary_currency: str
    cities: List[str]
    remote_preference: str
    min_match_score: int
    contract_types: List[str]
    levels: List[str]
    max_age_days: Optional[int]
    version: int
    is_active: bool


class SeekerOnboardRequest(BaseModel):
    target_roles: List[Text] = Field(..., min_length=1, max_length=10)
    skills: List[Text] = Field(default_factory=list, max_length=50)
    min_salary: Optional[int] = Field(default=None, ge=0, le=10**15)
    salary_currency: Literal["IRR", "IRT"] = "IRR"
    cities: List[Text] = Field(default_factory=list, max_length=20)
    remote_preference: RemotePreference = "any"
    autonomy_level: Autonomy = "act_with_approval"
    daily_cap: int = Field(default=3, ge=1, le=10)
    primary_channel: Literal["bale", "telegram", "web"] = "web"
    blocked_employers: List[BlockedEmployerCreate] = Field(default_factory=list, max_length=100)


class AutonomyUpdate(BaseModel):
    autonomy_level: Autonomy
    daily_cap: Optional[int] = Field(default=None, ge=1, le=10)
    followup_days: Optional[int] = Field(default=None, ge=0, le=30, description="0: never.")


class LetterStyle(BaseModel):
    """How letters are written. What they may say does not change: only what the person has stated."""

    language: Literal["fa", "en"] = "fa"
    tone: Literal["formal", "plain", "warm"] = "formal"
    length: Literal["short", "medium"] = "medium"
    closing: str = Field(default="", max_length=200, description="A line of the person's own before the end.")

    @field_validator("closing")
    @classmethod
    def _no_contact(cls, value: str) -> str:
        value = " ".join(value.split())
        if RE_EMAIL.search(value) or RE_PHONE.search(to_ascii_digits(value)) or "http" in value.lower():
            raise ValueError("A letter goes out without phone numbers, e-mail addresses and links.")
        return value


class SeekerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: str
    status: str
    pause_scope: Optional[str] = None
    paused_until: Optional[datetime] = None
    autonomy_level: str
    daily_cap: int
    followup_days: int
    primary_channel: str
    letter_style: LetterStyle = Field(default_factory=LetterStyle)
    criteria: Optional[CriteriaResponse] = None
    blocked_employers: List[BlockedEmployerResponse] = Field(default_factory=list)


class FactCreate(BaseModel):
    category: Literal["skill", "experience", "education", "project"]
    content: str = Field(..., min_length=2, max_length=300)


class FactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    category: str
    content: str
    source: str


# --- Endpoints ---

@router.post("/onboard", response_model=SeekerResponse, status_code=status.HTTP_201_CREATED)
async def onboard_seeker(req: SeekerOnboardRequest, person: Writer, session: Db) -> Any:
    """Save the person's own answers: profile, search criteria, skills and blocked employers."""
    return await seekers.save_profile(session, person, req.model_dump(), channel="web")


@router.get("/me", response_model=SeekerResponse)
async def get_my_profile(person: Reader, session: Db) -> Any:
    """Retrieve candidate seeker profile, search criteria, and blocked employers."""
    return await seekers.require_seeker(session, person.sub)


@router.put("/me/criteria", response_model=CriteriaResponse)
async def update_criteria(req: CriteriaUpdate, person: Writer, session: Db) -> Any:
    """Update job search criteria for current seeker."""
    seeker = await seekers.require_seeker(session, person.sub, lock=True)
    return await seekers.save_criteria(session, seeker, req.model_dump())


@router.put("/me/autonomy", response_model=SeekerResponse)
async def update_autonomy(
    req: AutonomyUpdate,
    person: Annotated[Principal, Depends(require_person(seekers.AUTONOMY_SCOPE, human_only=True))],
    session: Db,
) -> Any:
    """What Jooya may do alone. At either level nothing is sent without an approval of its own:
    ``autonomous_within_limits`` lets it *prepare* strong matches by itself."""
    seeker = await seekers.require_seeker(session, person.sub, lock=True)
    seeker.autonomy_level = req.autonomy_level
    if req.daily_cap is not None:
        seeker.daily_cap = req.daily_cap
    if req.followup_days is not None:
        seeker.followup_days = req.followup_days
    return seeker


@router.put("/me/letters", response_model=LetterStyle)
async def update_letters(req: LetterStyle, person: Writer, session: Db) -> Any:
    """Used by every letter written from now on. Letters that wait for a yes stay as they are."""
    seeker = await seekers.require_seeker(session, person.sub, lock=True)
    seeker.letter_style = req.model_dump()
    return req


@router.post(
    "/me/blocked-employers",
    response_model=BlockedEmployerResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_blocked_employer(req: BlockedEmployerCreate, person: Writer, session: Db) -> Any:
    """Add an employer to the blocklist and cancel anything still waiting to go to them."""
    seeker = await seekers.require_seeker(session, person.sub, lock=True)
    return await seekers.block_employer(session, seeker, req.model_dump())


@router.get("/me/blocked-employers", response_model=List[BlockedEmployerResponse])
async def list_blocked_employers(person: Reader, session: Db) -> Any:
    """List all blocked employers for current seeker."""
    seeker = await seekers.require_seeker(session, person.sub)
    stmt = select(BlockedEmployer).where(BlockedEmployer.seeker_id == seeker.id)
    return (await session.execute(stmt.order_by(BlockedEmployer.created_at))).scalars().all()


@router.delete("/me/blocked-employers/{employer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_blocked_employer(
    employer_id: uuid.UUID,
    person: Annotated[Principal, Depends(require_person("jooya.settings:write", human_only=True))],
    session: Db,
) -> None:
    """Remove an employer from the blocklist. Only the person can lift their own protection."""
    seeker = await seekers.require_seeker(session, person.sub, lock=True)
    stmt = select(BlockedEmployer).where(
        BlockedEmployer.id == employer_id, BlockedEmployer.seeker_id == seeker.id
    )
    blocked = (await session.execute(stmt)).scalars().first()
    if blocked is None:
        raise not_found("Blocked Employer")
    await session.delete(blocked)


@router.get("/me/facts", response_model=List[FactResponse])
async def list_facts(person: Reader, session: Db) -> Any:
    """What the person has told Jooya about themselves: the only source for a cover letter."""
    stmt = select(UserFact).where(UserFact.user_id == person.sub).order_by(UserFact.created_at)
    return (await session.execute(stmt)).scalars().all()


@router.post("/me/facts", response_model=FactResponse, status_code=status.HTTP_201_CREATED)
async def add_fact(
    req: FactCreate,
    person: Annotated[Principal, Depends(require_person("jooya.settings:write", human_only=True))],
    session: Db,
) -> Any:
    """Only the person can state a fact about themselves; an agent acting for them cannot."""
    await seekers.require_seeker(session, person.sub)
    fact = UserFact(
        user_id=person.sub, category=req.category, content=req.content.strip(), source="user_explicit"
    )
    session.add(fact)
    await session.flush()
    return fact


@router.delete("/me/facts/{fact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_fact(
    fact_id: uuid.UUID,
    person: Annotated[Principal, Depends(require_person("jooya.settings:write", human_only=True))],
    session: Db,
) -> None:
    stmt = select(UserFact).where(UserFact.id == fact_id, UserFact.user_id == person.sub)
    fact = (await session.execute(stmt)).scalars().first()
    if fact is None:
        raise not_found("Fact")
    await session.delete(fact)
