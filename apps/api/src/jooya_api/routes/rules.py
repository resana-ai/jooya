"""The person's own rules, the searches they run, and what either would have done last week."""

import uuid
from typing import Annotated, Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, status
from jooya_agent.hunt.retrieval import JobRetrievalAdapter
from jooya_agent.hunt.rules import MAX_RULES, clean_rule, rules_of
from jooya_agent.hunt.service import Trial, search_of, try_out
from py_common.core_auth import Principal, require_person
from py_common.db.deps import Db
from py_common.errors import not_found, problem
from py_common.rates import spend
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from jooya_api.ai.wishes import read_rule, read_search
from jooya_api.models.criteria import WORKDAYS, HuntCriteria
from jooya_api.models.rule import SeekerRule
from jooya_api.routes.opportunities import HuntStep, retrieval
from jooya_api.routes.seeker import ContractTypes, Levels, MaxAge, RemotePreference, Text
from jooya_api.services.seekers import refuse_if_not_onboarded, require_seeker

router = APIRouter(prefix="/v1", tags=["Searches & Rules"])

Reader = Annotated[Principal, Depends(require_person("jooya.settings:read"))]
# an assistant may do this for the person who asked it: it stays in their account and can be undone
Writer = Annotated[Principal, Depends(require_person("jooya.settings:write"))]
Openings = Annotated[JobRetrievalAdapter, Depends(retrieval)]

Kind = Literal["no_pay", "pay_below", "title_has", "text_has", "company", "city", "mode"]
MAX_SEARCHES = 10
SHOWN = 20


class Sentence(BaseModel):
    text: str = Field(min_length=5, max_length=500)

    @field_validator("text")
    @classmethod
    def substantive(cls, text: str) -> str:
        text = text.strip()
        if len(text) < 5:
            raise ValueError("Write at least five characters.")
        return text


class RuleIn(BaseModel):
    kind: Kind
    value: str = Field(default="", max_length=120, description="Pay in rials a month.")


class RuleUpdate(BaseModel):
    value: Optional[str] = Field(default=None, max_length=120)
    status: Optional[Literal["active", "off"]] = None


class DismissedOpening(BaseModel):
    id: uuid.UUID
    title: str
    company_name: str = ""


class RuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: Kind
    value: str
    origin: Literal["person", "learned"]
    status: Literal["proposed", "active", "off", "declined"]
    because: List[DismissedOpening] = Field(default_factory=list)


class SearchIn(BaseModel):
    name: Optional[str] = Field(default=None, max_length=80)
    target_roles: List[Text] = Field(min_length=1, max_length=5)
    cities: List[Text] = Field(default_factory=list, max_length=20)
    remote_preference: RemotePreference = "any"
    min_salary: Optional[int] = Field(default=None, ge=0, le=10**15, description="Rials a month.")
    min_match_score: int = Field(default=70, ge=0, le=100)
    contract_types: ContractTypes = Field(default_factory=list, description="Empty: any.")
    levels: Levels = Field(default_factory=list, description="Empty: any.")
    max_age_days: Optional[MaxAge] = None
    hour: int = Field(default=8, ge=0, le=23, description="Tehran time.")
    days: List[Annotated[int, Field(ge=0, le=6)]] = Field(
        default_factory=lambda: list(WORKDAYS), max_length=7, description="0 is Monday."
    )
    daily_limit: Optional[int] = Field(default=None, ge=1, le=50)
    is_active: bool = True


class SearchResponse(SearchIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    is_main: bool
    version: int


class SearchDraft(BaseModel):
    """What a model understood; the person checks it before it is saved."""

    name: str
    target_roles: List[str]
    cities: List[str]
    remote_preference: RemotePreference
    min_salary: Optional[int]
    hour: int
    days: List[int]


class TrialRequest(BaseModel):
    rule: RuleIn
    rule_id: Optional[uuid.UUID] = None  # the rule being changed, so it does not count twice
    search_id: Optional[uuid.UUID] = None


class TrialOpening(BaseModel):
    title: str
    company_name: str
    city: Optional[str] = None
    salary_floor: Optional[int] = None
    salary_max: Optional[int] = None
    match_score: Optional[int] = None
    url: Optional[str] = None


class TrialResponse(BaseModel):
    """Openings Core published in the last seven days. Nothing was saved and nothing was sent."""

    days: int = 7
    looked: int
    kept_count: int
    kept: List[TrialOpening]
    left_out_count: int
    left_out: List[TrialOpening]
    steps: List[HuntStep]


def _opening(posting: Dict[str, Any], score: Optional[int] = None) -> TrialOpening:
    return TrialOpening(
        title=posting["title"],
        company_name=posting["company_name"],
        city=posting.get("city"),
        salary_floor=posting.get("salary_amount"),
        salary_max=posting.get("salary_max"),
        match_score=score,
        url=posting.get("url"),
    )


def trial_view(trial: Trial) -> TrialResponse:
    return TrialResponse(
        looked=trial.looked,
        kept_count=len(trial.kept),
        kept=[_opening(posting, rationale[0]) for posting, rationale in trial.kept[:SHOWN]],
        left_out_count=len(trial.left_out),
        left_out=[_opening(posting) for posting in trial.left_out[:SHOWN]],
        steps=[HuntStep.model_validate(step) for step in trial.steps],
    )


# --- rules ---

async def _own_rule(session: Db, seeker_id: uuid.UUID, rule_id: uuid.UUID) -> SeekerRule:
    stmt = select(SeekerRule).where(
        SeekerRule.id == rule_id,
        SeekerRule.seeker_id == seeker_id,
        SeekerRule.status != "declined",
    )
    rule = (await session.execute(stmt)).scalars().first()
    if rule is None:
        raise not_found("Rule")
    return rule


async def _twin(
    session: Db, seeker_id: uuid.UUID, kind: str, value: str
) -> Optional[SeekerRule]:
    stmt = select(SeekerRule).where(
        SeekerRule.seeker_id == seeker_id, SeekerRule.kind == kind, SeekerRule.value == value
    )
    return (await session.execute(stmt)).scalars().first()


@router.get("/rules", response_model=List[RuleResponse])
async def list_rules(person: Reader, session: Db) -> Any:
    """What Jooya leaves out, and what it proposes to leave out after the person's decisions."""
    seeker = await require_seeker(session, person.sub)
    return await rules_of(session, seeker, ("proposed", "active", "off"))


@router.post("/rules", response_model=RuleResponse, status_code=status.HTTP_201_CREATED)
async def add_rule(req: RuleIn, person: Writer, session: Db) -> Any:
    seeker = await require_seeker(session, person.sub, lock=True)
    value = clean_rule(req.kind, req.value)
    rule = await _twin(session, seeker.id, req.kind, value)
    if rule is not None:
        rule.status = "active"
        return rule
    count = select(func.count(SeekerRule.id)).where(SeekerRule.seeker_id == seeker.id)
    if int((await session.execute(count)).scalar_one()) >= MAX_RULES:
        raise problem(409, "too-many-rules", "Too Many Rules", f"At most {MAX_RULES} rules.")
    rule = SeekerRule(
        seeker_id=seeker.id, kind=req.kind, value=value, origin="person", status="active", because=[]
    )
    session.add(rule)
    await session.flush()
    return rule


@router.put("/rules/{rule_id}", response_model=RuleResponse)
async def change_rule(rule_id: uuid.UUID, req: RuleUpdate, person: Writer, session: Db) -> Any:
    """Change the value, switch a rule off or on, or say yes to a proposed one."""
    seeker = await require_seeker(session, person.sub, lock=True)
    rule = await _own_rule(session, seeker.id, rule_id)
    if req.value is not None:
        value = clean_rule(rule.kind, req.value)
        twin = await _twin(session, seeker.id, rule.kind, value)
        if twin is not None and twin.id != rule.id:
            if twin.status != "declined":
                raise problem(409, "same-rule", "Same Rule", "You already have this rule.")
            await session.delete(twin)
        rule.value = value
    if req.status is not None:
        rule.status = req.status
    await session.flush()
    return rule


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_rule(rule_id: uuid.UUID, person: Writer, session: Db) -> None:
    """A learned rule leaves a mark behind, so Jooya does not propose it again."""
    seeker = await require_seeker(session, person.sub, lock=True)
    rule = await _own_rule(session, seeker.id, rule_id)
    if rule.origin == "learned":
        rule.status, rule.because = "declined", []
    else:
        await session.delete(rule)


@router.post("/rules/read", response_model=RuleIn)
async def understand_rule(req: Sentence, person: Writer, session: Db) -> Any:
    """A sentence as a rule, for the person to check. Nothing is saved."""
    await require_seeker(session, person.sub)
    await spend(session, person.sub, "ai")
    kind, value = await read_rule(req.text)
    return {"kind": kind, "value": value}


@router.post("/rules/trial", response_model=TrialResponse)
async def try_rule(req: TrialRequest, person: Writer, session: Db, adapter: Openings) -> Any:
    """What this rule would have taken out of last week's openings."""
    seeker = await require_seeker(session, person.sub)
    criteria = await search_of(session, seeker, req.search_id)
    if req.rule_id is not None:
        await _own_rule(session, seeker.id, req.rule_id)
    rule = SeekerRule(
        id=req.rule_id or uuid.uuid4(),
        seeker_id=seeker.id,
        kind=req.rule.kind,
        value=clean_rule(req.rule.kind, req.rule.value),
    )
    return trial_view(
        await try_out(session, seeker, criteria=criteria, rule=rule, adapter=adapter)
    )


# --- searches ---

async def _own_search(session: Db, seeker_id: uuid.UUID, search_id: uuid.UUID) -> HuntCriteria:
    stmt = select(HuntCriteria).where(
        HuntCriteria.id == search_id, HuntCriteria.seeker_id == seeker_id
    )
    search = (await session.execute(stmt)).scalars().first()
    if search is None:
        raise not_found("Search")
    return search


def _fill(search: HuntCriteria, req: SearchIn) -> None:
    for name, value in req.model_dump().items():
        setattr(search, name, value)
    search.name = " ".join((req.name or "").split()) or None
    search.days = sorted(set(req.days))
    search.salary_currency = "IRR"
    search.version = (search.version or 0) + 1


@router.get("/searches", response_model=List[SearchResponse])
async def list_searches(person: Reader, session: Db) -> Any:
    seeker = await require_seeker(session, person.sub)
    stmt = select(HuntCriteria).where(HuntCriteria.seeker_id == seeker.id)
    stmt = stmt.order_by(HuntCriteria.is_main.desc(), HuntCriteria.created_at)
    return (await session.execute(stmt)).scalars().all()


@router.post("/searches", response_model=SearchResponse, status_code=status.HTTP_201_CREATED)
async def add_search(req: SearchIn, person: Writer, session: Db) -> Any:
    seeker = await require_seeker(session, person.sub, lock=True)
    refuse_if_not_onboarded(seeker)
    count = select(func.count(HuntCriteria.id)).where(HuntCriteria.seeker_id == seeker.id)
    if int((await session.execute(count)).scalar_one()) >= MAX_SEARCHES:
        raise problem(409, "too-many-searches", "Too Many Searches", f"At most {MAX_SEARCHES} searches.")
    search = HuntCriteria(seeker_id=seeker.id, is_main=False)
    _fill(search, req)
    session.add(search)
    await session.flush()
    return search


@router.put("/searches/{search_id}", response_model=SearchResponse)
async def change_search(search_id: uuid.UUID, req: SearchIn, person: Writer, session: Db) -> Any:
    seeker = await require_seeker(session, person.sub, lock=True)
    search = await _own_search(session, seeker.id, search_id)
    _fill(search, req)
    await session.flush()
    return search


@router.delete("/searches/{search_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_search(search_id: uuid.UUID, person: Writer, session: Db) -> None:
    """What it found stays. The main search can be switched off, not removed."""
    seeker = await require_seeker(session, person.sub, lock=True)
    search = await _own_search(session, seeker.id, search_id)
    if search.is_main:
        raise problem(409, "main-search", "Main Search", "Switch the main search off instead.")
    await session.delete(search)


@router.post("/searches/read", response_model=SearchDraft)
async def understand_search(req: Sentence, person: Writer, session: Db) -> Any:
    """A sentence as a search, for the person to check. Nothing is saved."""
    await require_seeker(session, person.sub)
    await spend(session, person.sub, "ai")
    return await read_search(req.text)


@router.post("/searches/trial", response_model=TrialResponse)
async def try_search(req: SearchIn, person: Writer, session: Db, adapter: Openings) -> Any:
    """What this search would have brought from last week's openings, saved or not."""
    seeker = await require_seeker(session, person.sub)
    criteria = HuntCriteria(seeker_id=seeker.id, is_main=False)
    _fill(criteria, req)
    return trial_view(await try_out(session, seeker, criteria=criteria, adapter=adapter))
