import time
import uuid
from datetime import datetime, timedelta
from typing import Annotated, Any, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, Depends, Query, Response
from jooya_agent.hunt.external import evaluate_posting
from jooya_agent.hunt.retrieval import JobRetrievalAdapter
from jooya_agent.hunt.rules import learn
from jooya_agent.hunt.service import (
    UNDONE,
    UNTOUCHED,
    failed_run,
    openings_of,
    own_run,
    run_hunt,
    search_of,
)
from jooya_agent.hunt.url_parser import JobUrlParser
from jooya_agent.models.hunt_run import HuntRun
from jooya_agent.models.opportunity import Opportunity
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from jooya_apply.service import (
    UNSENT,
    cancel_unsent,
    conflict,
    own_opportunity,
    prepare_application,
)
from py_common.core_auth import Principal, require_person
from py_common.core_client import CoreError
from py_common.db.deps import Db
from py_common.db.session import aware, count_of, utcnow
from py_common.errors import problem
from py_common.links import web_address
from py_common.rates import spend
from py_common.search import has_words
from py_common.siblings import Siblings, get_siblings
from pydantic import AliasPath, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import case, func, select

from jooya_api.ai import AIUnavailable
from jooya_api.ai.reading import read_opening
from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.rule import SeekerRule
from jooya_api.services.seekers import refuse_if_paused, require_seeker
from jooya_api.services.surroundings import Surroundings, surroundings

router = APIRouter(prefix="/v1/opportunities", tags=["Job Opportunities & Triage"])


def retrieval() -> JobRetrievalAdapter:
    return JobRetrievalAdapter()


def job_pages() -> JobUrlParser:
    return JobUrlParser()


Reader = Annotated[Principal, Depends(require_person("jooya.opportunities:read"))]
Writer = Annotated[Principal, Depends(require_person("jooya.opportunities:write"))]
Applicant = Annotated[Principal, Depends(require_person("jooya.applications:write"))]
SENT = ("submitted", "interview", "rejected")  # the application already went out


# --- Schemas ---

class MatchFacts(BaseModel):
    """What the score rests on: the title, the requirements covered and those not named."""

    title: bool = False
    matched: List[str] = Field(default_factory=list)
    missing: List[str] = Field(default_factory=list)


class Evidence(BaseModel):
    """A reason for or against, with the posting's own words. No quote: the posting says nothing."""

    side: Literal["for", "against"]
    about: str
    name: Optional[str] = None
    quote: Optional[str] = None
    by: Literal["rule", "model"] = "rule"


class OpportunityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    seeker_id: uuid.UUID
    job_posting_id: str
    cluster_key: str
    title: str
    company_name: str
    company_domain: Optional[str] = None
    job_url: Optional[str] = None
    city: Optional[str] = None
    remote_type: str
    salary_floor: Optional[int] = None
    salary_currency: str
    match_score: int
    strengths: List[str]
    gaps: List[str]
    status: str
    dismiss_reason: Optional[str] = None
    source: str
    created_at: datetime
    match: Optional[MatchFacts] = Field(
        default=None, validation_alias=AliasPath("raw_posting", "match")
    )
    hunt_run_id: Optional[uuid.UUID] = None
    evidence: List[Evidence] = Field(default_factory=list)

    @field_validator("job_url", mode="before")
    @classmethod
    def _only_an_address_that_opens(cls, value: Any) -> Optional[str]:
        return web_address(value)

    @field_validator("evidence", mode="before")
    @classmethod
    def _found_before_there_was_any(cls, value: Any) -> Any:
        return value or []


class OpportunityDetailResponse(OpportunityResponse):
    salary_max: Optional[int] = None
    description: Optional[str] = None
    requirements: List[str] = Field(default_factory=list)
    contacts: List[str] = Field(default_factory=list)
    approval_card_id: Optional[uuid.UUID] = None  # waiting for the person
    submission_id: Optional[uuid.UUID] = None  # the latest application for this job


class HuntStep(BaseModel):
    """One thing a search did: ``asked`` Core for a job title, ``skipped`` openings under one of the
    person's rules, merged ``repeated`` ones, ``kept`` what is left, ``read`` some with a model or
    ``prepared`` letters. ``own_<kind>`` is a rule the person made; ``query`` is then its value."""

    kind: str
    count: int
    source: Optional[str] = None
    query: Optional[str] = None
    rule: Optional[str] = None
    limit: Optional[int] = None


class HuntRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_type: str
    status: str
    postings_evaluated: int
    blocked_filtered: int
    opportunities_found: int
    duration_ms: int
    search_name: Optional[str] = None
    model_calls: int = 0
    model_tokens: int = 0
    created_at: datetime
    steps: List[HuntStep] = Field(default_factory=list)

    @field_validator("steps", mode="before")
    @classmethod
    def _older_runs_have_none(cls, value: Any) -> Any:
        return value or []


class HuntRunDetailResponse(HuntRunResponse):
    openings: List[OpportunityResponse] = Field(default_factory=list)
    can_undo: bool = Field(description="Something it found has not been decided on by the person yet.")


class OvernightItem(OpportunityResponse):
    approval_card_id: Optional[uuid.UUID] = None


class OvernightResponse(BaseModel):
    """What the latest scheduled searches brought, best first."""

    runs: List[HuntRunResponse] = Field(default_factory=list)
    openings: List[OvernightItem] = Field(default_factory=list)


class PreparedOpportunityResponse(OpportunityResponse):
    approval_card_id: uuid.UUID
    package_id: uuid.UUID


class DismissRequest(BaseModel):
    reason: str = Field(default="not_interested", min_length=1, max_length=64)


class HuntSummaryResponse(BaseModel):
    opportunities_found: int
    postings_evaluated: int
    blocked_filtered: int
    duration_ms: int
    opportunities: List[OpportunityResponse] = Field(default_factory=list)


class EvaluateExternalRequest(BaseModel):
    text: Optional[str] = Field(default=None, max_length=20_000)
    url: Optional[str] = Field(default=None, max_length=1024)
    platform: Literal["telegram", "bale", "web"] = "web"
    channel_source: Optional[str] = Field(default=None, max_length=128)
    message_id: Optional[str] = Field(default=None, max_length=64)
    save_as_opportunity: bool = True


class EvaluatedOpportunityResponse(BaseModel):
    opportunity_id: Optional[uuid.UUID] = None
    title: str
    company_name: str
    match_score: int
    strengths: List[str]
    gaps: List[str]
    requirements: List[str]
    contacts: List[str]
    city: Optional[str] = None
    remote_type: str = "any"
    source: str
    channel_source: Optional[str] = None
    has_personal_contact: bool = False
    primary_personal_contact: Optional[str] = None
    recommended_channel: str
    refusal_reason: Optional[str] = None
    blocked_employer: bool = False
    assisted_package: Optional[Dict[str, Any]] = None
    evaluation_duration_ms: int = 0


# --- Endpoints ---

def _opening_status() -> Any:
    """Keep triage state separate from the latest receipt, including on older records."""
    stage = (
        select(ApplicationSubmission.external_status)
        .join(ApplicationPackage, ApplicationPackage.id == ApplicationSubmission.package_id)
        .where(
            ApplicationPackage.opportunity_id == Opportunity.id,
            ApplicationPackage.seeker_id == Opportunity.seeker_id,
            ApplicationSubmission.seeker_id == Opportunity.seeker_id,
            ApplicationSubmission.status == "submitted",
        )
        .order_by(ApplicationSubmission.created_at.desc(), ApplicationSubmission.id.desc())
        .limit(1)
        .correlate(Opportunity)
        .scalar_subquery()
    )
    return case(
        (Opportunity.status.in_(SENT), func.coalesce(stage, Opportunity.status)),
        else_=Opportunity.status,
    )


@router.get("", response_model=List[OpportunityResponse])
async def list_opportunities(
    person: Reader,
    session: Db,
    response: Response,
    opp_status: Annotated[Optional[str], Query(alias="status", max_length=32)] = None,
    q: Annotated[Optional[str], Query(max_length=120, description="Words of the title, employer or city")] = None,
    mode: Annotated[Optional[Literal["remote", "hybrid", "on_site"]], Query()] = None,
    min_score: Annotated[Optional[int], Query(ge=0, le=100)] = None,
    pay_from: Annotated[Optional[int], Query(ge=0, description="Rials a month; without stated pay left out")] = None,
    sort: Literal["fit", "newest", "pay"] = "fit",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> Any:
    """The person's openings. Search and filters look at all of them; ``X-Total-Count`` says how many fit."""
    seeker = await require_seeker(session, person.sub)
    stmt = select(Opportunity).where(Opportunity.seeker_id == seeker.id)
    status = _opening_status()
    if opp_status == "submitted":
        # The Sent tab includes all delivered applications even after a reply.
        stmt = stmt.where(Opportunity.status.in_(SENT))
    elif opp_status:
        stage_filter = opp_status in {
            "viewed", "in_review", "interview", "offer", "hired",
            "withdrawn", "rejected", "consent_revoked",
        }
        stmt = stmt.where((status if stage_filter else Opportunity.status) == opp_status)
    if q and q.strip():
        stmt = stmt.where(has_words(Opportunity.search_text, q))
    if mode:
        stmt = stmt.where(Opportunity.remote_type == mode)
    if min_score is not None:
        stmt = stmt.where(Opportunity.match_score >= min_score)
    if pay_from is not None:
        stmt = stmt.where(Opportunity.salary_floor >= pay_from)
    response.headers["X-Total-Count"] = str(await count_of(session, stmt))
    newest = (Opportunity.created_at.desc(), Opportunity.id)
    orders: Dict[str, Tuple[Any, ...]] = {
        "fit": (Opportunity.match_score.desc(),),
        "newest": (),
        "pay": (Opportunity.salary_floor.desc().nulls_last(),),
    }
    stmt = stmt.order_by(*orders[sort], *newest)
    results = await session.execute(stmt.add_columns(status).limit(limit).offset(offset))
    return [
        OpportunityResponse.model_validate(opening).model_copy(update={"status": stage})
        for opening, stage in results
    ]


@router.post("/hunt", response_model=HuntSummaryResponse)
async def run_job_hunt(
    person: Writer,
    session: Db,
    adapter: Annotated[JobRetrievalAdapter, Depends(retrieval)],
    search_id: Optional[uuid.UUID] = None,
) -> Any:
    """Search Resana's openings now: hard filters, deduplication, a grounded score, and an audit row."""
    seeker = await require_seeker(session, person.sub)
    try:
        outcome = await run_hunt(session, seeker, adapter=adapter, criteria_id=search_id)
    except CoreError:
        criteria = await search_of(session, seeker, search_id)
        session.add(failed_run(seeker, "on_demand", criteria))
        await session.commit()
        raise
    return HuntSummaryResponse(
        opportunities_found=len(outcome.matches),
        postings_evaluated=outcome.run.postings_evaluated,
        blocked_filtered=outcome.run.blocked_filtered,
        duration_ms=outcome.run.duration_ms,
        opportunities=[OpportunityResponse.model_validate(o) for o in outcome.matches],
    )


@router.get("/hunts", response_model=List[HuntRunResponse])
async def list_hunts(
    person: Reader,
    session: Db,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> Any:
    """The latest hunts, by the person or by the daily worker, with what each one looked at.
    ``X-Total-Count`` says how many there are."""
    seeker = await require_seeker(session, person.sub)
    stmt = select(HuntRun).where(HuntRun.seeker_id == seeker.id)
    response.headers["X-Total-Count"] = str(await count_of(session, stmt))
    stmt = stmt.order_by(HuntRun.created_at.desc(), HuntRun.id).limit(limit).offset(offset)
    return (await session.execute(stmt)).scalars().all()


async def waiting_cards(session: Db, opp_ids: List[uuid.UUID]) -> Dict[uuid.UUID, uuid.UUID]:
    """The letter that waits for the person, by opening."""
    stmt = (
        select(ApplicationPackage.opportunity_id, ApprovalCard.id)
        .join(ApprovalCard, ApprovalCard.package_id == ApplicationPackage.id)
        .where(
            ApplicationPackage.opportunity_id.in_(opp_ids),
            ApprovalCard.kind == "application",
            ApprovalCard.decision == "pending",
        )
    )
    return {opp_id: card_id for opp_id, card_id in (await session.execute(stmt)).all()}


@router.get("/overnight", response_model=OvernightResponse)
async def overnight(person: Reader, session: Db) -> Any:
    """The undecided openings of the last scheduled searches: all that ran within twelve hours of the
    latest one."""
    seeker = await require_seeker(session, person.sub)
    scheduled = select(HuntRun).where(
        HuntRun.seeker_id == seeker.id, HuntRun.run_type == "scheduled_daily"
    )
    latest = (
        await session.execute(scheduled.order_by(HuntRun.created_at.desc()).limit(1))
    ).scalars().first()
    if latest is None:
        return OvernightResponse()
    recent = scheduled.where(HuntRun.created_at >= latest.created_at - timedelta(hours=12))
    runs = (await session.execute(recent.order_by(HuntRun.created_at.desc()))).scalars().all()
    stmt = select(Opportunity).where(
        Opportunity.hunt_run_id.in_([run.id for run in runs]), Opportunity.status.in_(UNTOUCHED)
    )
    stmt = stmt.order_by(Opportunity.match_score.desc(), Opportunity.created_at).limit(200)
    openings = (await session.execute(stmt)).scalars().all()
    cards = await waiting_cards(session, [o.id for o in openings])
    return OvernightResponse(
        runs=[HuntRunResponse.model_validate(run) for run in runs],
        openings=[
            OvernightItem(
                **OpportunityResponse.model_validate(o).model_dump(), approval_card_id=cards.get(o.id)
            )
            for o in openings
        ],
    )


def run_view(run: HuntRun, openings: List[Opportunity]) -> HuntRunDetailResponse:
    visible = [o for o in openings if o.dismiss_reason != UNDONE]
    return HuntRunDetailResponse(
        **HuntRunResponse.model_validate(run).model_dump(),
        openings=[OpportunityResponse.model_validate(o) for o in visible],
        can_undo=run.status in ("completed", "stopped") and any(o.status in UNTOUCHED for o in visible),
    )


@router.get("/hunts/{run_id}", response_model=HuntRunDetailResponse)
async def get_hunt(run_id: uuid.UUID, person: Reader, session: Db) -> Any:
    """One search: every step, what a model was asked for, and the openings it brought."""
    seeker = await require_seeker(session, person.sub)
    run = await own_run(session, seeker, run_id)
    return run_view(run, await openings_of(session, run))


@router.post("/hunts/{run_id}/stop", response_model=HuntRunDetailResponse)
async def stop_hunt(run_id: uuid.UUID, person: Writer, session: Db) -> Any:
    """Stop a search that is still reading or preparing. What it found stays."""
    seeker = await require_seeker(session, person.sub)
    run = await own_run(session, seeker, run_id, lock=True)
    if run.status == "working":
        run.status = "stopped"
    await session.flush()
    return run_view(run, await openings_of(session, run))


@router.post("/hunts/{run_id}/undo", response_model=HuntRunDetailResponse)
async def undo_hunt(run_id: uuid.UUID, person: Writer, session: Db) -> Any:
    """Take back what a search brought, as far as the person has not decided on it: its openings leave
    the list and the letters prepared for them are cancelled. A later search may find them again."""
    seeker = await require_seeker(session, person.sub, lock=True)
    run = await own_run(session, seeker, run_id, lock=True)
    if run.status == "working":
        raise conflict("Stop this search first.")
    openings = await openings_of(session, run)
    untouched = [o for o in openings if o.status in UNTOUCHED]
    if not untouched:
        raise conflict("You have already decided on everything this search found.")
    approved = select(ApplicationPackage.opportunity_id).where(
        ApplicationPackage.opportunity_id.in_([o.id for o in untouched]),
        ApplicationPackage.status == "approved",
    )
    decided = set((await session.execute(approved)).scalars().all())
    back = [o for o in untouched if o.id not in decided]
    if not back:
        raise conflict("You have already decided on everything this search found.")
    await cancel_unsent(session, seeker.id, UNDONE, opportunity_ids=[o.id for o in back])
    for opp in back:
        opp.status, opp.dismiss_reason = "dismissed", UNDONE
    run.status = "undone"
    session.add(
        ActionLedger(
            seeker_id=seeker.id,
            actor="user" if person.is_human else "agent",
            action_type="search_undone",
            target_id=str(run.id),
            details={"count": len(back)},
        )
    )
    await session.flush()
    return run_view(run, openings)


@router.post("/{opp_id}/read", response_model=OpportunityResponse)
async def read_with_model(opp_id: uuid.UUID, person: Writer, session: Db) -> Any:
    """Let a model pick the posting's own words that speak for and against. Quotes that do not stand
    in the posting are dropped."""
    seeker = await require_seeker(session, person.sub)
    refuse_if_paused(seeker, hunting=True)
    opp = await own_opportunity(session, seeker, opp_id)
    posting = dict(opp.raw_posting or {})
    prior = opp.evidence
    await spend(session, person.sub, "ai")
    try:
        evidence = await read_opening(posting)
    except AIUnavailable as exc:
        raise problem(503, "ai-unavailable", "Model Unavailable", "No model answered.") from exc
    if not evidence:
        raise problem(
            422, "nothing-to-quote", "Nothing To Quote", "The model found nothing it could quote."
        )
    # spend() released the transaction before inference. Re-read under a
    # short owner-scoped lock and never attach quotes to a changed posting.
    latest = await session.scalar(
        select(Opportunity)
        .where(Opportunity.id == opp_id, Opportunity.seeker_id == seeker.id)
        .execution_options(populate_existing=True)
        .with_for_update()
    )
    if latest is None or latest.raw_posting != posting or latest.evidence != prior:
        raise conflict("The posting or its evidence changed. Reload it before reading again.")
    opp = latest
    opp.evidence = evidence
    await session.flush()
    return opp


@router.get("/{opp_id}", response_model=OpportunityDetailResponse)
async def get_opportunity(opp_id: uuid.UUID, person: Reader, session: Db) -> Any:
    """One opening with the posting's own text, and its application if there is one."""
    seeker = await require_seeker(session, person.sub)
    opp = await own_opportunity(session, seeker, opp_id)
    of_this_job = (
        select(ApplicationSubmission.id)
        .join(ApplicationPackage, ApplicationPackage.id == ApplicationSubmission.package_id)
        .where(
            ApplicationPackage.opportunity_id == opp.id,
            ApplicationPackage.seeker_id == seeker.id,
            ApplicationSubmission.seeker_id == seeker.id,
        )
    )
    submission = select(
        ApplicationSubmission.id, ApplicationSubmission.status, ApplicationSubmission.external_status
    ).where(ApplicationSubmission.id.in_(of_this_job), ApplicationSubmission.status != "draft")
    card = select(ApprovalCard.id).where(
        ApprovalCard.submission_id.in_(of_this_job),
        ApprovalCard.kind == "application",
        ApprovalCard.decision == "pending",
    )
    latest = submission.order_by(
        ApplicationSubmission.created_at.desc(), ApplicationSubmission.id.desc()
    ).limit(1)
    receipt = (await session.execute(latest)).first()
    info = OpportunityResponse.model_validate(opp)
    if receipt and receipt.status == "submitted" and receipt.external_status and opp.status in SENT:
        info.status = receipt.external_status
    posting = opp.raw_posting or {}
    return OpportunityDetailResponse(
        **info.model_dump(),
        salary_max=posting.get("salary_max"),
        description=(posting.get("description") or posting.get("raw_text") or "")[:20_000] or None,
        requirements=posting.get("requirements") or [],
        contacts=[str(c) for c in posting.get("contacts") or []],
        approval_card_id=await session.scalar(card.limit(1)),
        submission_id=receipt.id if receipt else None,
    )


@router.get("/{opp_id}/surroundings", response_model=Surroundings)
async def get_surroundings(
    opp_id: uuid.UUID,
    person: Reader,
    session: Db,
    siblings: Annotated[Siblings, Depends(get_siblings)],
) -> Any:
    """What Shafaf publishes about this employer and this job, and where to practise the interview.
    A part is missing when that product is not there or knows nothing."""
    seeker = await require_seeker(session, person.sub)
    opp = await own_opportunity(session, seeker, opp_id)
    title, company = opp.title, opp.company_name
    await session.commit()  # hold no connection while other products answer
    return await surroundings(siblings, title=title, company=company)


@router.post("/{opp_id}/prepare", response_model=PreparedOpportunityResponse)
async def triage_prepare_opportunity(opp_id: uuid.UUID, person: Applicant, session: Db) -> Any:
    """Triage action: write the letter and put an approval card in the inbox. Nothing is sent."""
    seeker = await require_seeker(session, person.sub, lock=True)
    opp = await own_opportunity(session, seeker, opp_id)
    actor = "user" if person.is_human else "agent"
    card, package = await prepare_application(session, seeker, opp, actor=actor)
    return PreparedOpportunityResponse(
        **OpportunityResponse.model_validate(opp).model_dump(),
        approval_card_id=card.id,
        package_id=package.id,
    )


@router.post("/{opp_id}/save", response_model=OpportunityResponse)
async def triage_save_opportunity(opp_id: uuid.UUID, person: Writer, session: Db) -> Any:
    """Triage action: Bookmark / save opportunity for later review."""
    seeker = await require_seeker(session, person.sub, lock=True)
    opp = await own_opportunity(session, seeker, opp_id)
    if opp.status in (*SENT, "preparing", "closed"):
        raise conflict(f"This opportunity is {opp.status} and cannot be saved for later.")
    opp.status, opp.dismiss_reason = "saved", None
    return opp


@router.post("/{opp_id}/dismiss", response_model=OpportunityResponse)
async def triage_dismiss_opportunity(
    opp_id: uuid.UUID, req: DismissRequest, person: Writer, session: Db
) -> Any:
    """Triage action: Dismiss opportunity, and stop its application if one is waiting."""
    seeker = await require_seeker(session, person.sub, lock=True)
    opp = await own_opportunity(session, seeker, opp_id)
    if opp.status in SENT:
        raise conflict("The application for this job has already been sent.")
    await cancel_unsent(
        session,
        seeker.id,
        "opportunity_dismissed",
        opportunity_ids=[opp.id],
        statuses=(*UNSENT, "awaiting_user"),
    )
    opp.status, opp.dismiss_reason = "dismissed", req.reason
    await session.flush()
    if person.is_human:  # an agent's choices say nothing about the person's
        await learn(session, seeker)
    return opp


class SeveralRequest(BaseModel):
    ids: List[uuid.UUID] = Field(min_length=1, max_length=50)
    expected_status: Optional[Literal["discovered", "saved", "dismissed"]] = Field(
        default=None, description="Skip rows that have moved out of the selected view."
    )
    decision: Literal["save", "dismiss", "back"] = Field(description="back: to the new ones again")
    reason: str = Field(default="not_interested", min_length=1, max_length=64)


class SeveralResponse(BaseModel):
    changed: List[uuid.UUID]
    left: int = Field(description="Number skipped, including unchanged or no longer eligible openings.")
    undo_id: Optional[uuid.UUID] = Field(
        default=None,
        description="Signed-in person's receipt for Undo, valid for seven days on unchanged rows.",
    )


def _version(row: Opportunity | SeekerRule) -> str:
    # SQLite round-trips UTC timestamps without their offset.
    stamp = aware(row.updated_at)
    assert stamp is not None
    return stamp.isoformat(timespec="microseconds")


@router.post("/several", response_model=SeveralResponse)
async def decide_several(req: SeveralRequest, person: Writer, session: Db) -> Any:
    """One decision for several openings. An opening with a letter or an application is not touched."""
    seeker = await require_seeker(session, person.sub, lock=True)
    ids = set(req.ids)
    stmt = select(Opportunity).where(
        Opportunity.seeker_id == seeker.id,
        Opportunity.id.in_(ids),
        Opportunity.status.in_(("discovered", "saved", "dismissed")),
    )
    if req.expected_status is not None:
        stmt = stmt.where(Opportunity.status == req.expected_status)
    candidates = (await session.scalars(stmt.order_by(Opportunity.id).with_for_update())).all()
    status, reason = {
        "save": ("saved", None),
        "dismiss": ("dismissed", req.reason),
        "back": ("discovered", None),
    }[req.decision]
    rows = [o for o in candidates if (o.status, o.dismiss_reason) != (status, reason)]
    before = {str(o.id): {"status": o.status, "reason": o.dismiss_reason} for o in rows}
    # A single timestamp marks this selection. A per-row SQLAlchemy onupdate
    # during executemany can leave later instances with the first row's value.
    selected_at = utcnow()
    for opp in rows:
        opp.status, opp.dismiss_reason = status, reason
        opp.updated_at = selected_at
    await session.flush()

    receipt = None
    if rows and person.is_human:
        # Dismissals can generate rule proposals. Never undo an accepted or edited proposal.
        rules = await learn(session, seeker) if req.decision == "dismiss" else []
        receipt = uuid.uuid4()
        session.add(
            ActionLedger(
                id=receipt,
                seeker_id=seeker.id,
                actor="user",
                action_type="openings_selected",
                details={
                    "count": len(rows),
                    "_bulk_restore": {
                        "before": before,
                        "versions": {str(o.id): _version(o) for o in rows},
                        "status": status,
                        "reason": reason,
                        "rules": {str(r.id): _version(r) for r in rules},
                    },
                },
            )
        )
        await session.flush()
    return SeveralResponse(
        changed=[o.id for o in rows], left=len(ids) - len(rows), undo_id=receipt
    )


@router.post("/several/{receipt_id}/undo", response_model=SeveralResponse)
async def undo_several(
    receipt_id: uuid.UUID,
    person: Annotated[Principal, Depends(require_person("jooya.opportunities:write", human_only=True))],
    session: Db,
) -> SeveralResponse:
    """Restore each opening's original status and reason. Later decisions take precedence."""
    seeker = await require_seeker(session, person.sub, lock=True)
    receipt = await session.scalar(
        select(ActionLedger).where(
            ActionLedger.id == receipt_id,
            ActionLedger.seeker_id == seeker.id,
            ActionLedger.actor == "user",
            ActionLedger.action_type == "openings_selected",
        )
    )
    if receipt is None:
        raise problem(404, "unknown-selection", "Selection not found", "No such selection.")
    created = aware(receipt.created_at)
    if created is None or created < utcnow() - timedelta(days=7):
        raise problem(410, "selection-expired", "Selection expired", "Undo is available for seven days.")

    undo = receipt.details["_bulk_restore"]
    before = undo["before"]
    stmt = (
        select(Opportunity)
        .where(
            Opportunity.seeker_id == seeker.id,
            Opportunity.id.in_([uuid.UUID(key) for key in before]),
            Opportunity.status == undo["status"],
            Opportunity.dismiss_reason == undo["reason"],
        )
        .order_by(Opportunity.id)
        .with_for_update()
    )
    changed = []
    for row in (await session.scalars(stmt)).all():
        key = str(row.id)
        if _version(row) != undo["versions"][key]:
            continue
        row.status = before[key]["status"]
        row.dismiss_reason = before[key]["reason"]
        changed.append(row.id)

    if changed:
        restored = {str(key) for key in changed}
        if undo["rules"]:
            proposals = select(SeekerRule).where(
                SeekerRule.seeker_id == seeker.id,
                SeekerRule.id.in_([uuid.UUID(key) for key in undo["rules"]]),
                SeekerRule.origin == "learned",
                SeekerRule.status == "proposed",
            )
            for rule in (await session.scalars(proposals.with_for_update())).all():
                if _version(rule) == undo["rules"][str(rule.id)] and any(
                    reason.get("id") in restored for reason in rule.because
                ):
                    await session.delete(rule)
        session.add(
            ActionLedger(
                seeker_id=seeker.id,
                actor="user",
                action_type="openings_restored",
                target_id=str(receipt_id),
                details={"count": len(changed)},
            )
        )
        await session.flush()
    return SeveralResponse(changed=changed, left=len(before) - len(changed))


@router.post("/evaluate-external", response_model=EvaluatedOpportunityResponse)
async def evaluate_external_posting(
    req: EvaluateExternalRequest,
    person: Writer,
    session: Db,
    parser: Annotated[JobUrlParser, Depends(job_pages)],
) -> Any:
    """
    Evaluate a forwarded Telegram/Bale posting or a job page (FR-027), and route a posting whose
    contact is a recruiter's personal account to Assisted Apply (FR-028).
    """
    start_time = time.monotonic()
    if not req.url and not (req.text or "").strip():
        raise problem(
            400,
            "missing-content",
            "Missing Content",
            "Either 'url' or 'text' must be provided for evaluation.",
        )
    seeker = await require_seeker(session, person.sub)
    result = await evaluate_posting(
        session,
        seeker,
        url=req.url,
        text=req.text,
        platform=req.platform,
        channel_source=req.channel_source,
        message_id=req.message_id,
        save=req.save_as_opportunity,
        parser=parser,
    )
    posting = result.posting
    return EvaluatedOpportunityResponse(
        opportunity_id=result.opportunity.id if result.opportunity else None,
        title=posting["title"],
        company_name=posting["company_name"],
        match_score=result.match_score,
        strengths=result.strengths,
        gaps=result.gaps,
        requirements=posting["requirements"],
        contacts=posting["contacts"],
        city=posting["city"],
        remote_type=posting["remote_type"],
        source=result.source,
        channel_source=posting["channel_source"],
        has_personal_contact=result.contact.has_personal_contact,
        primary_personal_contact=result.contact.primary_personal_contact,
        recommended_channel=result.recommended_channel,
        refusal_reason=result.contact.refusal_reason,
        blocked_employer=result.blocked_employer,
        assisted_package=result.assisted_package,
        evaluation_duration_ms=int((time.monotonic() - start_time) * 1000),
    )
