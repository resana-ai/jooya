import os
import uuid
from datetime import datetime, timedelta
from typing import Annotated, Any, List, Literal, Optional, Sequence

from fastapi import APIRouter, Body, Depends, Path, Query, Response, status
from jooya_agent.models.opportunity import Opportunity
from jooya_apply.adapters.assisted import AssistedApplyAdapter, PersonalContactDetector
from jooya_apply.fact_lock.compiler import MAX_LETTER
from jooya_apply.followup.scheduler import TERMINAL_EXTERNAL_STATUSES, FollowupScheduler
from jooya_apply.kit import MAX_ANSWER, MAX_QUESTIONS, chat_choices, confirm_code, kit_text, text_of
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.fact import UserFact
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from jooya_apply.queue.veto_queue import VETO_WINDOW_HOURS, cancel_veto_submission
from jooya_apply.service import (
    GRANT_SCOPE,
    RESANA_APPLY,
    about,
    conflict,
    decide,
    mark_sent_by_person,
    own_opportunity,
    own_submission,
    prepare_application,
    retry_personal_delivery,
    send_submission,
)
from py_common.core_auth import ChatPress, Principal, chat_press, require_person
from py_common.core_client import CoreClient, CoreError, ai_enabled, get_core_client
from py_common.db.deps import Db
from py_common.db.session import count_of, utcnow
from py_common.errors import JooyaException, not_found, problem
from py_common.events.outbox import ProcessedEvent
from py_common.logging import get_logger
from py_common.rates import spend
from py_common.search import has_words
from py_common.siblings import Siblings, get_siblings
from py_common.tehran import TEHRAN
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from jooya_api.ai.answers import answers_with_model, earlier_answers, normalized
from jooya_api.ai.letter import draft_with_model, letter_problems
from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.blocked_employer import is_unknown_employer
from jooya_api.models.offer_handover import OfferHandover
from jooya_api.models.resume import Resume
from jooya_api.models.seeker import Seeker
from jooya_api.services import resumes
from jooya_api.services.seekers import find_seeker, refuse_if_paused, require_seeker

logger = get_logger("jooya_api.routes.approvals")
router = APIRouter(prefix="/v1", tags=["Fact Lock & Application Approvals"])

Applicant = Annotated[Principal, Depends(require_person("jooya.applications:write"))]
ManualApplicant = Annotated[
    Principal, Depends(require_person("jooya.applications:write", human_only=True))
]
Core = Annotated[CoreClient, Depends(get_core_client)]
Reader = Annotated[Principal, Depends(require_person("jooya.applications:read"))]
ApplicationReader = Annotated[Principal, Depends(require_person("jooya.applications:read"))]
ApprovalReader = Annotated[Principal, Depends(require_person("jooya.approvals:read"))]
# An agent can hold a token for the person, but only the person can approve.
Approver = Annotated[Principal, Depends(require_person("jooya.approvals:write", human_only=True))]
Press = Annotated[ChatPress, Depends(chat_press)]
CHAT_PRESS = "chat-press"
YOURS = ("veto_window", "awaiting_user")  # the person still has to do something, or may stop it


# --- Schemas ---


class PreparePackageRequest(BaseModel):
    opportunity_id: uuid.UUID
    channel: Optional[Literal["resana_apply", "assisted"]] = None


class PackageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    opportunity_id: uuid.UUID
    seeker_id: uuid.UUID
    resume_asset_id: Optional[str] = None
    cover_letter: str
    fact_lock_provenance: List[str]
    status: str
    answers: List["Answer"] = Field(default_factory=list)

    @field_validator("resume_asset_id", mode="before")
    @classmethod
    def public_resume_id(cls, value: Any) -> Any:
        if isinstance(value, str) and value.startswith("core:"):
            return value[5:] or None
        return value

    @field_validator("answers", mode="before")
    @classmethod
    def _none_yet(cls, value: Any) -> Any:
        return value or []


class StatedFact(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category: str
    content: str


class ApprovalCardResponse(BaseModel):
    id: uuid.UUID
    package_id: uuid.UUID
    seeker_id: uuid.UUID
    submission_id: Optional[uuid.UUID] = None
    kind: str
    decision: str
    edited_payload: Optional[str] = None
    decided_at: Optional[datetime] = None
    created_at: datetime
    channel: Optional[str] = None
    job_title: Optional[str] = None
    company_name: Optional[str] = None
    package: Optional[PackageResponse] = None
    confirm: str = Field(description="The code of this text and recipient; goes with the yes.")
    recipient: Optional[str] = None  # who the person writes to, when Jooya cannot send it
    shares: List[str] = Field(
        default_factory=list,
        description="What the employer may read in Core once this is approved.",
    )
    facts: List[StatedFact] = Field(
        default_factory=list, description="The person's own statements the letter rests on."
    )


class ApprovalSummary(BaseModel):
    """What one yes does, for a place outside Jooya such as Core's chat button. ``line`` may be shown in a
    messenger. ``recipient`` and ``text`` belong on the second screen, just before the yes."""

    approval_id: uuid.UUID
    submission_id: Optional[uuid.UUID] = Field(
        default=None,
        description="The applicant's existing submission after approval. Use it to reopen the receipt without sending again.",
    )
    kind: Literal["application", "followup"]
    status: str
    sends: bool = Field(
        description="True: a yes hands it to the employer. False: the person sends it."
    )
    line: dict[str, str]
    job_title: str
    company_name: str
    recipient: Optional[str] = Field(
        description="The employer, or the contact the person writes to."
    )
    text: str = Field(description="Exactly what would be sent.")
    shares: List[str] = Field(
        description="What the employer may read in Core once this is approved."
    )
    confirm: str = Field(description="Send it back with the yes. Another text has another code.")
    review_url: str
    documents: List[dict[str, str]] = Field(
        description="Names, in fa and en, of what would go. No text and nothing personal: a messenger may show it."
    )
    chat_choices: List[Literal["approve", "reject"]] = Field(
        description="What a button in the person's chat may do. Without ``approve`` they open review_url."
    )


class Answer(BaseModel):
    """One question of the employer's form. ``by`` says who worded the answer: the ``person``, the
    ``model``, or the person ``before`` in an earlier application."""

    id: str
    question: str
    answer: str = ""
    by: Literal["person", "model", "before"] = "person"
    send: bool = False


class QuestionList(BaseModel):
    questions: List[Annotated[str, Field(min_length=3, max_length=300)]] = Field(
        min_length=1, max_length=MAX_QUESTIONS
    )

    @field_validator("questions")
    @classmethod
    def clean_questions(cls, values: List[str]) -> List[str]:
        questions = [" ".join(value.split()) for value in values]
        if any(len(value) < 3 for value in questions):
            raise ValueError("A question needs at least three characters.")
        return questions


class ManualQuestionsRequest(QuestionList):
    model_config = ConfigDict(extra="forbid")


class QuestionsRequest(QuestionList):
    language: Literal["fa", "en"] = "fa"


class AnswersResponse(BaseModel):
    answers: List[Answer]
    model_answered: bool = Field(
        description="False for manual entry or when suggestions are unavailable. The person writes."
    )


class DraftRequest(BaseModel):
    language: Optional[Literal["fa", "en"]] = None  # None: as the person set it for all letters


class DraftResponse(BaseModel):
    letter: str


class LetterChange(BaseModel):
    text: str = Field(min_length=80, max_length=2000, description="The whole new letter.")


class LetterChanged(BaseModel):
    letter: str
    before: str = Field(description="The letter until now; send it to put it back.")


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    expected_resume_id: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=80,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="The reviewed Core résumé version. Explicit null means the person saw no résumé.",
    )
    edited_cover_letter: Optional[str] = Field(default=None, min_length=1, max_length=2000)
    answers: Optional[dict[str, Annotated[str, Field(min_length=1, max_length=MAX_ANSWER)]]] = (
        Field(
            default=None,
            max_length=MAX_QUESTIONS,
            description="The answers approved together with the letter, by id. Others are left out.",
        )
    )
    confirm: Optional[str] = Field(
        default=None,
        max_length=64,
        description="The code of what the person was shown. An approval without it, or with an old one, is refused.",
    )
    cancel_window_hours: Optional[int] = Field(
        default=None,
        ge=VETO_WINDOW_HOURS,
        le=48,
        description="Keep the approved application this long before sending, so it can be taken back.",
    )


class ApprovalDecisionResponse(BaseModel):
    card_id: uuid.UUID
    decision: str
    submission_id: uuid.UUID
    external_id: Optional[str] = None
    status: str
    status_reason: Optional[str] = None
    channel: str
    veto_until: Optional[datetime] = None
    dispatched: bool


class NextStep(BaseModel):
    """What the employer planned, as Core tells the applicant. ``at`` is when the interview starts, or
    until when an offer waits for an answer."""

    kind: Literal["interview", "offer"]
    state: Literal["scheduled", "rescheduled", "cancelled", "sent"]
    at: Optional[datetime] = None
    source: str


class SentResume(BaseModel):
    """The version of the résumé that was current when the person sent the application."""

    name: str
    from_product: str
    received_at: datetime
    available: bool


class SubmissionResponse(BaseModel):
    id: uuid.UUID
    package_id: uuid.UUID
    opportunity_id: uuid.UUID
    job_title: str
    company_name: str
    channel: str
    recipient: Optional[str] = None
    status: str
    status_reason: Optional[str] = None
    external_id: Optional[str] = None
    external_status: Optional[str] = None
    next_step: Optional[NextStep] = None
    followup_status: Optional[str] = None
    followup_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    veto_until: Optional[datetime] = None
    submitted_at: Optional[datetime] = None
    created_at: datetime


class MarkSentRequest(BaseModel):
    with_resume: bool = False


class ResumeFile(BaseModel):
    url: str


class OfferLink(BaseModel):
    """Open ``url`` with ``?from=jooya&handover=<handover>``."""

    url: str
    handover: uuid.UUID


class EmployerUpdate(BaseModel):
    """One dated change on the applicant's own receipt. No addresses, notes or invitation links."""

    kind: str
    at: datetime


_RECEIPT_EVENTS = {
    "application_viewed",
    "application_in_review",
    "application_interview",
    "application_offer",
    "application_hired",
    "application_rejected",
    "application_withdrawn",
    "application_consent_revoked",
    "step_interview_scheduled",
    "step_interview_rescheduled",
    "step_interview_cancelled",
    "step_offer_sent",
}


async def _employer_updates(session: Db, sub: ApplicationSubmission) -> list[EmployerUpdate]:
    rows = await session.execute(
        select(
            ActionLedger.action_type,
            ActionLedger.created_at,
            ActionLedger.details["core_time"].as_string(),
        )
        .where(
            ActionLedger.seeker_id == sub.seeker_id,
            ActionLedger.target_id == str(sub.id),
            ActionLedger.actor == "employer",
            ActionLedger.action_type.in_(_RECEIPT_EVENTS),
        )
        .order_by(ActionLedger.created_at.desc(), ActionLedger.id.desc())
    )
    updates = []
    for kind, recorded, event_time in rows:
        at = recorded
        if event_time:
            try:
                happened = datetime.fromisoformat(event_time.replace("Z", "+00:00"))
                if happened.tzinfo is not None:
                    at = happened
            except ValueError:
                pass  # Old imports may have only the ledger's timestamp.
        updates.append(EmployerUpdate(kind=kind, at=at))
    return sorted(updates, key=lambda change: change.at, reverse=True)


class SubmissionPackageResponse(BaseModel):
    employer_updates: list[EmployerUpdate] = Field(default_factory=list)
    submission: SubmissionResponse
    package: PackageResponse
    assisted_package: Optional[dict[str, Any]] = None
    text: str = Field(
        description="Exactly what the employer reads: the letter and the approved answers."
    )
    resume: Optional[SentResume] = None
    followup_card_id: Optional[uuid.UUID] = None  # waits for the person
    followup_text: Optional[str] = None  # approved; the person sends it


HANDOVER = timedelta(minutes=15)


def aware_day(value: str) -> Optional[str]:
    """The day in Tehran of an ISO time; None if there is none."""
    try:
        return (
            datetime.fromisoformat(value.replace("Z", "+00:00"))
            .astimezone(TEHRAN)
            .date()
            .isoformat()
        )
    except ValueError:
        return None


def card_view(
    card: ApprovalCard,
    package: ApplicationPackage,
    opp: Opportunity,
    submission: Optional[ApplicationSubmission],
    facts: Sequence[UserFact] = (),
) -> ApprovalCardResponse:
    channel = submission.channel if submission else None
    return ApprovalCardResponse(
        id=card.id,
        package_id=card.package_id,
        seeker_id=card.seeker_id,
        submission_id=card.submission_id,
        kind=card.kind,
        decision=card.decision,
        edited_payload=card.edited_payload,
        decided_at=card.decided_at,
        created_at=card.created_at,
        channel=channel,
        job_title=opp.title,
        company_name=opp.company_name,
        package=PackageResponse.model_validate(package),
        confirm=confirm_code(card, submission, text_of(card, package), opp),
        recipient=submission.recipient if submission else None,
        shares=GRANT_SCOPE if channel == RESANA_APPLY and card.kind == "application" else [],
        facts=[
            StatedFact.model_validate(f)
            for f in facts
            if str(f.id) in set(package.fact_lock_provenance)
        ],
    )


async def facts_of(session: Db, user_id: str) -> Sequence[UserFact]:
    stmt = (
        select(UserFact)
        .where(UserFact.user_id == user_id)
        .order_by(UserFact.created_at, UserFact.id)
        .execution_options(populate_existing=True)
    )
    return (await session.execute(stmt)).scalars().all()


async def sent_resume(session: Db, sub: ApplicationSubmission) -> Optional[SentResume]:
    found = await session.get(Resume, sub.resume_id) if sub.resume_id else None
    if found is None:
        return None
    return SentResume(
        name=found.name,
        from_product=found.from_product,
        received_at=found.created_at,
        available=found.file_id is not None,
    )


def submission_view(sub: ApplicationSubmission, opp: Opportunity) -> SubmissionResponse:
    return SubmissionResponse(
        id=sub.id,
        package_id=sub.package_id,
        opportunity_id=opp.id,
        job_title=opp.title,
        company_name=opp.company_name,
        channel=sub.channel,
        recipient=sub.recipient,
        status=sub.status,
        status_reason=sub.status_reason,
        external_id=sub.external_id,
        external_status=sub.external_status,
        next_step=NextStep.model_validate(sub.next_step) if sub.next_step else None,
        followup_status=sub.followup_status,
        followup_at=sub.followup_at,
        approved_at=sub.approved_at,
        veto_until=sub.veto_until,
        submitted_at=sub.submitted_at,
        created_at=sub.created_at,
    )


# --- Endpoints ---


@router.post(
    "/packages/prepare", response_model=ApprovalCardResponse, status_code=status.HTTP_201_CREATED
)
async def prepare_application_package(
    req: PreparePackageRequest, person: Applicant, session: Db
) -> Any:
    """
    Prepare Fact-Locked application package and generate an Approval Card.
    Guarantees that every statement is backed by a fact the person stated.
    """
    seeker = await require_seeker(session, person.sub, lock=True)
    opp = await own_opportunity(session, seeker, req.opportunity_id)
    actor = "user" if person.is_human else "agent"
    card, package = await prepare_application(
        session, seeker, opp, channel=req.channel, actor=actor
    )
    submission = await session.get(ApplicationSubmission, card.submission_id)
    return card_view(card, package, opp, submission, await facts_of(session, person.sub))


@router.get("/approvals/pending", response_model=List[ApprovalCardResponse])
async def list_pending_approvals(
    person: ApprovalReader,
    session: Db,
    response: Response,
    card_id: Annotated[
        Optional[uuid.UUID],
        Query(
            description="Look up a pending card directly, including one outside the latest 500 reviews."
        ),
    ] = None,
) -> Any:
    """List up to 500 pending reviews for the signed-in person, or one of their pending cards by ID."""
    response.headers["Cache-Control"] = "private, no-store"
    seeker = await find_seeker(session, person.sub)
    if not seeker:
        return []
    stmt = (
        select(ApprovalCard, ApplicationPackage, Opportunity, ApplicationSubmission)
        .join(ApplicationPackage, ApplicationPackage.id == ApprovalCard.package_id)
        .join(Opportunity, Opportunity.id == ApplicationPackage.opportunity_id)
        .outerjoin(ApplicationSubmission, ApplicationSubmission.id == ApprovalCard.submission_id)
        .where(
            ApprovalCard.seeker_id == seeker.id,
            ApplicationPackage.seeker_id == seeker.id,
            Opportunity.seeker_id == seeker.id,
            ApprovalCard.submission_id.is_(None)
            | (
                (ApplicationSubmission.seeker_id == seeker.id)
                & (ApplicationSubmission.package_id == ApplicationPackage.id)
            ),
            ApprovalCard.decision == "pending",
        )
        .order_by(ApprovalCard.created_at.desc(), ApprovalCard.id.desc())
    )
    if card_id is not None:
        stmt = stmt.where(ApprovalCard.id == card_id)
    stmt = stmt.limit(500 if card_id is None else 1)
    facts = await facts_of(session, person.sub)
    return [
        card_view(card, package, opp, submission, facts)
        for card, package, opp, submission in (await session.execute(stmt)).all()
    ]


def _line(kind: str, sends: bool, company: str) -> dict[str, str]:
    if kind == "followup":
        return {
            "fa": "یک پیام پیگیری منتظر تأیید شماست.",
            "en": "A follow-up waits for your approval.",
        }
    if sends:
        return {
            "fa": f"یک درخواست برای {company} آماده است. با تأیید شما فرستاده می‌شود.",
            "en": f"An application to {company} is ready. It is sent when you approve it.",
        }
    return {
        "fa": f"متن درخواست برای {company} آماده است. پس از تأیید، خودتان آن را می‌فرستید.",
        "en": f"The text of an application to {company} is ready. You send it yourself after approving.",
    }


def _documents(kind: str, sends: bool, package: ApplicationPackage) -> List[dict[str, str]]:
    if kind == "followup":
        return [{"fa": "پیام پیگیری", "en": "Follow-up message"}]
    names = [{"fa": "نامهٔ درخواست", "en": "Letter"}]
    if package.answers:
        names.append({"fa": "پاسخ به سؤال‌های کارفرما", "en": "Answers to the employer's questions"})
    if sends:
        names.append({"fa": "رزومهٔ شما در حساب رسانا", "en": "The résumé in your Resana account"})
    return names


@router.get("/approvals/{card_id}/summary", response_model=ApprovalSummary)
async def approval_summary(
    card_id: uuid.UUID, person: ApprovalReader, session: Db, response: Response
) -> Any:
    """Recipient and content of one waiting approval, with the code the yes must carry."""
    response.headers["Cache-Control"] = "no-store"
    seeker = await require_seeker(session, person.sub)
    stmt = (
        select(ApprovalCard, ApplicationPackage, Opportunity, ApplicationSubmission)
        .join(ApplicationPackage, ApplicationPackage.id == ApprovalCard.package_id)
        .join(Opportunity, Opportunity.id == ApplicationPackage.opportunity_id)
        .join(ApplicationSubmission, ApplicationSubmission.id == ApprovalCard.submission_id)
        .where(
            ApprovalCard.id == card_id,
            ApprovalCard.seeker_id == seeker.id,
            ApplicationPackage.seeker_id == seeker.id,
            Opportunity.seeker_id == seeker.id,
            ApplicationSubmission.seeker_id == seeker.id,
            ApplicationSubmission.package_id == ApplicationPackage.id,
        )
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        raise not_found("Approval Card")
    card, package, opp, sub = row
    sends = card.kind == "application" and sub.channel == RESANA_APPLY
    unknown = is_unknown_employer(opp.company_name)
    company = {"fa": "یک کارفرما", "en": "an employer"} if unknown else None
    line = {
        lang: _line(card.kind, sends, company[lang] if company else opp.company_name)[lang]
        for lang in ("fa", "en")
    }
    return ApprovalSummary(
        approval_id=card.id,
        submission_id=sub.id
        if card.decision == "approved" and sub.seeker_id == seeker.id
        else None,
        kind="followup" if card.kind == "followup" else "application",
        status=card.decision,
        sends=sends,
        line=line,
        job_title=opp.title,
        company_name=opp.company_name,
        recipient=opp.company_name if sends else sub.recipient,
        text=text_of(card, package),
        shares=GRANT_SCOPE if sends else [],
        confirm=confirm_code(card, sub, text_of(card, package), opp),
        review_url=f"{os.environ.get('JOOYA_WEB_URL', 'http://localhost:3340').rstrip('/')}/approvals/{card.id}",
        documents=_documents(card.kind, sends, package),
        chat_choices=chat_choices(card, package, sub),
    )


def _application_inputs(
    seeker: Seeker, package: ApplicationPackage, opp: Opportunity, facts: Sequence[UserFact]
) -> tuple[Any, ...]:
    # A second ORM read refreshes the same objects. Compare immutable values, not ORM identities.
    return (
        seeker.id,
        tuple(sorted((seeker.letter_style or {}).items())),
        package.id,
        package.cover_letter,
        opp.id,
        opp.title,
        opp.company_name,
        tuple(str(item) for item in (opp.raw_posting or {}).get("requirements") or []),
        tuple((f.id, f.category, f.content) for f in facts),
    )


@router.post("/approvals/{card_id}/draft", response_model=DraftResponse)
async def draft_letter(
    card_id: uuid.UUID, person: Applicant, session: Db, req: Optional[DraftRequest] = None
) -> Any:
    """Ask the model for another wording of the letter. It is only a proposal: nothing is stored, and
    a text that says something the person has not stated is refused."""
    seeker = await require_seeker(session, person.sub)
    refuse_if_paused(seeker)
    package, opp = await pending_package(session, seeker, card_id)
    if not ai_enabled():
        raise problem(503, "ai-unavailable", "Model Unavailable", "The letter is unchanged.")
    facts = await facts_of(session, person.sub)
    original = _application_inputs(seeker, package, opp, facts)
    await spend(session, person.sub, "ai")
    style = seeker.letter_style or {}
    language = (req.language if req else None) or style.get("language") or "fa"
    letter = await draft_with_model(opp, facts, language, style)
    seeker = await require_seeker(session, person.sub, lock=True)
    refuse_if_paused(seeker)
    package, opp = await pending_package(session, seeker, card_id)
    if _application_inputs(seeker, package, opp, await facts_of(session, person.sub)) != original:
        raise conflict(
            "The facts, posting, letter or language settings changed. Reload before rewriting."
        )
    closing = style.get("closing")
    if closing and closing not in letter and len(letter) + len(closing) + 2 <= MAX_LETTER:
        body, _, ending = letter.rpartition("\n")
        letter = (
            f"{body.rstrip()}\n\n{closing}\n\n{ending}"
            if "\n" in body
            else f"{letter}\n\n{closing}"
        )
    return DraftResponse(letter=letter)


@router.put("/approvals/{card_id}/letter", response_model=LetterChanged)
async def change_letter(
    card_id: uuid.UUID, req: LetterChange, person: Applicant, session: Db
) -> Any:
    """Put another letter up for approval. The same check as for a model's letter applies, because an
    assistant may have written it; approving stays a separate step with a new code."""
    seeker = await require_seeker(session, person.sub, lock=True)
    refuse_if_paused(seeker)
    package, opp = await pending_package(session, seeker, card_id)
    letter = req.text.strip()
    wrong = letter_problems(
        letter,
        [f.content for f in await facts_of(session, person.sub)],
        title=opp.title,
        company="" if is_unknown_employer(opp.company_name) else opp.company_name,
        requirements=[str(r) for r in (opp.raw_posting or {}).get("requirements") or []],
    )
    if wrong:
        raise problem(
            422,
            "letter-refused",
            "Letter Refused",
            "The letter says something the person has not stated, or has a contact, a placeholder or the "
            f"wrong length ({', '.join(wrong)}). The old letter is unchanged.",
        )
    before, package.cover_letter = package.cover_letter, letter
    session.add(
        ActionLedger(
            seeker_id=seeker.id,
            actor="user" if person.is_human else "agent",
            action_type="letter_changed",
            target_id=str(card_id),
            channel="web" if person.is_human else "mcp",
            details=about(opp),
        )
    )
    return LetterChanged(letter=letter, before=before)


async def pending_package(
    session: Db, seeker: Seeker, card_id: uuid.UUID
) -> tuple[ApplicationPackage, Opportunity]:
    stmt = (
        select(ApplicationPackage, Opportunity)
        .join(ApprovalCard, ApprovalCard.package_id == ApplicationPackage.id)
        .join(Opportunity, Opportunity.id == ApplicationPackage.opportunity_id)
        .where(
            ApprovalCard.id == card_id,
            ApprovalCard.seeker_id == seeker.id,
            ApprovalCard.kind == "application",
            ApprovalCard.decision == "pending",
            ApplicationPackage.seeker_id == seeker.id,
            Opportunity.seeker_id == seeker.id,
        )
        .execution_options(populate_existing=True)
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        raise not_found("Approval Card")
    return row[0], row[1]


@router.post("/approvals/{card_id}/questions", response_model=AnswersResponse)
async def add_questions(
    card_id: uuid.UUID, req: ManualQuestionsRequest, person: ManualApplicant, session: Db
) -> AnswersResponse:
    """Add blank employer questions for the signed-in applicant to answer manually.

    New questions start unselected. Identical questions keep their existing text and choices.
    No previous answers, model, AI quota or approval are used. A paused applicant receives 423.
    """
    return await _store_questions(session, person, card_id, req.questions)


@router.post("/approvals/{card_id}/answers", response_model=AnswersResponse)
async def answer_questions(
    card_id: uuid.UUID, req: QuestionsRequest, person: Applicant, session: Db
) -> Any:
    """Add the questions of the employer's form and propose answers: the one the person approved for
    the same question before, or a model's from their own statements. Nothing is approved by this.

    The questions are stored before the model is asked, so they stay when it is silent. The same questions sent again
    ask the model once more for those that still have no answer. If AI is disabled,
    missing answers stay blank and no AI quota is used."""
    return await _store_questions(session, person, card_id, req.questions, req.language)


async def _store_questions(
    session: Db,
    person: Principal,
    card_id: uuid.UUID,
    asked: List[str],
    language: Optional[Literal["fa", "en"]] = None,
) -> AnswersResponse:
    seeker = await require_seeker(session, person.sub, lock=True)
    refuse_if_paused(seeker)
    package, opp = await pending_package(session, seeker, card_id)
    present = {a["question"] for a in package.answers or []}
    fresh = [q for q in dict.fromkeys(asked) if q not in present]
    if len(present) + len(fresh) > MAX_QUESTIONS:
        raise problem(
            422, "too-many-questions", "Too Many Questions", f"At most {MAX_QUESTIONS} questions."
        )
    before = await earlier_answers(session, seeker.id) if language is not None else {}
    rows = list(package.answers or [])
    for question in fresh:
        said = before.get(normalized(question)) or ""
        by = "before" if said else "person"
        rows.append(
            {
                "id": uuid.uuid4().hex[:8],
                "question": question,
                "answer": said,
                "by": by,
                "send": False,
            }
        )
    package.answers = rows
    unknown = [a["question"] for a in rows if a["question"] in asked and not a["answer"]]
    if language is None or (unknown and not ai_enabled()):
        return AnswersResponse(
            answers=[Answer.model_validate(a) for a in rows], model_answered=False
        )
    drafts: Optional[dict[str, str]] = {}
    if unknown:
        facts = await facts_of(session, person.sub)
        source = _application_inputs(seeker, package, opp, facts)
        pending = {a["id"]: a["question"] for a in rows if a["question"] in unknown}
        try:
            await spend(
                session, person.sub, "ai"
            )  # commits, so the questions are stored from here on
            drafts = await answers_with_model(opp, facts, unknown, language)
        except JooyaException:  # too often in this hour: the person answers themselves
            drafts = None
        seeker = await require_seeker(session, person.sub, lock=True)
        refuse_if_paused(seeker)
        package, opp = await pending_package(session, seeker, card_id)
        current = {a["id"]: a["question"] for a in package.answers or []}
        if any(current.get(key) != question for key, question in pending.items()) or (
            _application_inputs(seeker, package, opp, await facts_of(session, person.sub)) != source
        ):
            # Questions were kept before the request. Discard only the outdated proposal.
            drafts = None
        package.answers = [  # what the person wrote or removed meanwhile stays so
            {**a, "answer": text, "by": "model"}
            if a["id"] in pending
            and not a["answer"]
            and (text := (drafts or {}).get(a["question"]))
            else a
            for a in package.answers or []
        ]
    return AnswersResponse(
        answers=[Answer.model_validate(a) for a in package.answers or []],
        model_answered=drafts is not None,
    )


@router.delete("/approvals/{card_id}/answers/{answer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_question(
    card_id: uuid.UUID,
    answer_id: Annotated[str, Path(max_length=32)],
    person: Applicant,
    session: Db,
) -> None:
    seeker = await require_seeker(session, person.sub, lock=True)
    package, _ = await pending_package(session, seeker, card_id)
    left = [a for a in package.answers or [] if a["id"] != answer_id]
    if len(left) == len(package.answers or []):
        raise not_found("Question")
    package.answers = left or None


@router.post("/approvals/{card_id}/decision", response_model=ApprovalDecisionResponse)
async def submit_approval_decision(
    card_id: uuid.UUID, req: ApprovalDecisionRequest, person: Approver, session: Db
) -> Any:
    """
    The person's decision on one card. An approval is committed first; only then is the application
    handed to Core. If Core cannot take it now, it stays ``queued`` and the worker tries again.
    """
    seeker = await require_seeker(session, person.sub, lock=True)
    card, submission = await decide(
        session,
        seeker,
        card_id,
        approve=req.decision == "approved",
        decided_by=person.sub,
        edited_letter=req.edited_cover_letter,
        answers=req.answers,
        cancel_window_hours=req.cancel_window_hours,
        confirm=req.confirm or "",  # a yes without the code is a yes to nothing in particular
        reviewed_resume="expected_resume_id" in req.model_fields_set,
        expected_resume_id=req.expected_resume_id,
    )
    token = _personal_token(person)
    if (
        token
        and submission.status == "queued"
        and card.kind == "application"
        and ("expected_resume_id" in req.model_fields_set)
    ):
        submission.status_reason = "review_delivery"
    return await finish(session, card, submission, applicant_token=token)


def _personal_token(person: Principal) -> Optional[str]:
    if person.is_human and person.client_id == "jooya-web" and "core.apply:write" in person.scopes:
        return person.token
    return None


class RetryDelivery(BaseModel, extra="forbid"):
    expected_resume_id: Optional[str] = Field(min_length=1, max_length=40)


@router.post("/submissions/{submission_id}/retry", response_model=ApprovalDecisionResponse)
async def retry_application(
    submission_id: uuid.UUID, req: RetryDelivery, person: Approver, session: Db
) -> ApprovalDecisionResponse:
    """Resume one personal handoff with the same reviewed letter and résumé."""
    token = _personal_token(person)
    if not token:
        raise problem(403, "sign-in-again", "Sign In Again", "Sign in to Jooya again to send.")
    seeker = await require_seeker(session, person.sub, lock=True)
    card, submission = await retry_personal_delivery(
        session, seeker, submission_id, req.expected_resume_id
    )
    return await finish(session, card, submission, applicant_token=token)


@router.post("/approvals/{card_id}/chat-decision", response_model=ApprovalDecisionResponse)
async def decide_in_chat(card_id: uuid.UUID, press: Press, session: Db) -> Any:
    """Approve or Reject pressed in the person's verified Telegram or Bale chat. Core signs who pressed,
    which approval and which version they were shown. A press counts once, also when it is refused, and
    anything that changed since is decided in Jooya."""
    if press.approval_id != str(card_id):
        raise problem(
            403, "decision-mismatch", "Decision Mismatch", "The press names another approval."
        )
    session.add(ProcessedEvent(id=press.id, consumer_name=CHAT_PRESS))
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise problem(409, "button-used", "Button Used", "This button was already used.") from exc
    seeker = await find_seeker(session, press.sub, lock=True)
    if seeker is None:
        raise not_found("Approval Card")
    card, submission = await decide(
        session,
        seeker,
        card_id,
        approve=press.approve,
        decided_by=press.sub,
        confirm=press.version,
        chat=press.via,
    )
    return await finish(session, card, submission)


async def finish(
    session: Db,
    card: ApprovalCard,
    submission: ApplicationSubmission,
    *,
    applicant_token: Optional[str] = None,
) -> ApprovalDecisionResponse:
    """Commit the decision; only then hand an approved application to Core."""
    await session.commit()
    sent_now = False
    if card.kind == "application" and submission.status == "queued":
        submission_id = submission.id
        try:
            submission = (
                await send_submission(session, submission_id, applicant_token=applicant_token)
                or submission
            )
            await session.commit()
            sent_now = submission.status == "submitted"
        except Exception as exc:
            await session.rollback()
            await session.refresh(card)
            logger.error(
                "Sending failed; the worker will retry",
                submission_id=str(submission_id),
                error=type(exc).__name__,
            )
            submission = (
                await session.get(ApplicationSubmission, submission_id, populate_existing=True)
                or submission
            )

    return ApprovalDecisionResponse(
        card_id=card.id,
        decision=card.decision,
        submission_id=submission.id,
        external_id=submission.external_id,
        status=submission.status,
        status_reason=submission.status_reason,
        channel=submission.channel,
        veto_until=submission.veto_until,
        dispatched=sent_now,
    )


@router.get("/submissions", response_model=List[SubmissionResponse])
async def list_submissions(
    person: ApplicationReader,
    session: Db,
    response: Response,
    sub_status: Annotated[Optional[str], Query(alias="status", max_length=32)] = None,
    group: Annotated[
        Optional[Literal["yours", "rest"]],
        Query(
            description="yours: the person can still act or stop it. rest: the others, without drafts"
        ),
    ] = None,
    q: Annotated[
        Optional[str], Query(max_length=120, description="Words of the title, employer or city")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> Any:
    """The person's applications, newest first. Search and filters look at all of them; ``X-Total-Count``
    says how many fit."""
    seeker = await require_seeker(session, person.sub)
    stmt = (
        select(ApplicationSubmission, Opportunity)
        .join(ApplicationPackage, ApplicationPackage.id == ApplicationSubmission.package_id)
        .join(Opportunity, Opportunity.id == ApplicationPackage.opportunity_id)
        .where(ApplicationSubmission.seeker_id == seeker.id)
    )
    # A delayed worker must not leave a closed cancellation window on the action list.
    elapsed = (
        (ApplicationSubmission.status == "veto_window")
        & ApplicationSubmission.veto_until.is_not(None)
        & (ApplicationSubmission.veto_until <= utcnow())
    )
    if sub_status == "elapsed":
        stmt = stmt.where(elapsed)
    elif sub_status:
        stmt = stmt.where(ApplicationSubmission.status == sub_status)
    if group == "yours":
        stmt = stmt.where(ApplicationSubmission.status.in_(YOURS), ~elapsed)
    elif group == "rest":
        stmt = stmt.where(ApplicationSubmission.status.not_in((*YOURS, "draft")) | elapsed)
    if q and q.strip():
        stmt = stmt.where(has_words(Opportunity.search_text, q))
    response.headers["X-Total-Count"] = str(
        await count_of(session, stmt.with_only_columns(ApplicationSubmission.id))
    )
    newest = (ApplicationSubmission.created_at.desc(), ApplicationSubmission.id)
    if group == "yours":
        stmt = stmt.order_by(ApplicationSubmission.veto_until.asc().nulls_last())
    stmt = stmt.order_by(*newest).limit(limit).offset(offset)
    return [submission_view(sub, opp) for sub, opp in (await session.execute(stmt)).all()]


@router.get("/submissions/{submission_id}/package", response_model=SubmissionPackageResponse)
async def get_submission_package(
    submission_id: uuid.UUID, person: ApplicationReader, session: Db, response: Response
) -> Any:
    """The letter of one application and, when the person sends it themselves, how to."""
    seeker = await require_seeker(session, person.sub)
    sub, package, opp = await own_submission(session, seeker, submission_id)
    assisted = None
    if sub.channel == "assisted" and sub.recipient:
        contacts = PersonalContactDetector.analyze_contacts([sub.recipient]).contacts
        assisted = AssistedApplyAdapter.assemble_package(
            title=opp.title,
            company_name=opp.company_name,
            contact_target=sub.recipient,
            contact_type=contacts[0].contact_type if contacts else "url",
        ).to_dict()
    stmt = select(ApprovalCard).where(
        ApprovalCard.submission_id == sub.id, ApprovalCard.kind == "followup"
    )
    followup = (await session.execute(stmt)).scalars().first()
    if sub.external_status in ("consent_revoked", "withdrawn"):
        followup = None
    response.headers["Cache-Control"] = "private, no-store"
    return SubmissionPackageResponse(
        employer_updates=await _employer_updates(session, sub),
        submission=submission_view(sub, opp),
        package=PackageResponse.model_validate(package),
        assisted_package=assisted,
        text=kit_text(package.cover_letter, package.answers),
        resume=await sent_resume(session, sub),
        followup_card_id=followup.id if followup and followup.decision == "pending" else None,
        followup_text=followup.edited_payload
        if followup and followup.decision == "approved"
        else None,
    )


@router.post("/submissions/{submission_id}/veto-cancel", response_model=SubmissionResponse)
async def cancel_waiting_submission(
    submission_id: uuid.UUID,
    person: Annotated[Principal, Depends(require_person("jooya.control:write"))],
    session: Db,
) -> Any:
    """Take back an approved application while its cancel window is open."""
    seeker = await require_seeker(session, person.sub, lock=True)
    sub, package, opp = await own_submission(session, seeker, submission_id)
    if not await cancel_veto_submission(session, submission_id, seeker.id):
        raise conflict(f"This application is {sub.status}; its cancel window is not open.")
    package.status = "cancelled"
    if opp.status == "preparing":
        opp.status = "saved"
    session.add(
        ActionLedger(
            seeker_id=seeker.id,
            actor="user" if person.is_human else "agent",
            action_type="submission_vetoed",
            target_id=str(submission_id),
            channel=sub.channel,
            details={"opportunity_title": opp.title, "company_name": opp.company_name},
        )
    )
    return submission_view(sub, opp)


@router.post("/submissions/{submission_id}/followup", response_model=ApprovalCardResponse)
async def propose_followup(submission_id: uuid.UUID, person: Applicant, session: Db) -> Any:
    """Word a follow-up now instead of waiting for the chosen number of days. It waits for approval,
    and the person sends it themselves."""
    seeker = await require_seeker(session, person.sub, lock=True)
    refuse_if_paused(seeker)
    sub, package, opp = await own_submission(session, seeker, submission_id)
    if sub.status != "submitted" or (sub.external_status or "") in TERMINAL_EXTERNAL_STATUSES:
        raise conflict("Only an application without an answer can be followed up.")
    draft = await FollowupScheduler.create_followup_draft_card(
        session, sub, locale=FollowupScheduler.language(seeker)
    )
    if draft is None:
        raise conflict("This application already had its follow-up.")
    card = await session.get(ApprovalCard, draft.approval_card_id)
    assert card is not None
    return card_view(card, package, opp, sub)


@router.post("/submissions/{submission_id}/followup/mark-sent", response_model=SubmissionResponse)
async def mark_followup_sent(
    submission_id: uuid.UUID,
    person: Annotated[
        Principal, Depends(require_person("jooya.applications:write", human_only=True))
    ],
    session: Db,
) -> Any:
    """The person tells Jooya that they sent the approved follow-up."""
    seeker = await require_seeker(session, person.sub, lock=True)
    sub, _, opp = await own_submission(session, seeker, submission_id)
    if sub.followup_status == "approved":
        sub.followup_status, sub.followup_at = "sent", utcnow()
        session.add(
            ActionLedger(
                seeker_id=seeker.id,
                actor="user",
                action_type="followup_sent",
                target_id=str(sub.id),
                channel=sub.channel,
                details=about(opp),
            )
        )
    elif sub.followup_status != "sent":
        raise conflict("Approve the follow-up first.")
    return submission_view(sub, opp)


@router.get("/submissions/{submission_id}/resume", response_model=ResumeFile)
async def submission_resume(
    submission_id: uuid.UUID, person: Reader, session: Db, core: Core
) -> Any:
    """A link, for five minutes, to the very file that went with this application."""
    seeker = await require_seeker(session, person.sub)
    sub, _, _ = await own_submission(session, seeker, submission_id)
    if sub.resume_id is None:
        raise not_found("Résumé")
    resume = await resumes.sent_with(session, person.sub, sub.resume_id)
    await session.commit()  # hold no connection while Core answers
    try:
        return ResumeFile(url=await core.file_url(str(resume.file_id), download=True))
    except CoreError as exc:
        raise problem(
            503, "core-unavailable", "Resana Is Unavailable", "Resana did not answer. Try again."
        ) from exc


@router.post("/submissions/{submission_id}/offer-handover", response_model=OfferLink)
async def compare_offer(
    submission_id: uuid.UUID,
    person: Annotated[
        Principal, Depends(require_person("jooya.applications:write", human_only=True))
    ],
    session: Db,
    siblings: Annotated[Siblings, Depends(get_siblings)],
) -> Any:
    """On the person's click: put what Jooya knows about their offer behind a link for Separ, for a
    quarter of an hour. Separ shows it to them and stores nothing before they save."""
    seeker = await require_seeker(session, person.sub)
    sub, _, opp = await own_submission(session, seeker, submission_id)
    if sub.external_status != "offer" and (sub.next_step or {}).get("kind") != "offer":
        raise conflict("There is no offer for this application.")
    separ = await siblings.find("separ")
    if separ is None:
        raise problem(
            503, "separ-unavailable", "Separ Is Unavailable", "Separ is not available here."
        )
    now = utcnow()
    await session.execute(delete(OfferHandover).where(OfferHandover.expires_at < now))
    step = sub.next_step or {}
    until = str(step.get("at") or "") if step.get("kind") == "offer" else ""
    handover = OfferHandover(
        user_id=person.sub,
        expires_at=now + HANDOVER,
        offer={
            "title": opp.title,
            "company": None if is_unknown_employer(opp.company_name) else opp.company_name,
            "job_title": opp.title,
            "city": opp.city,
            "answer_by": aware_day(until),
        },
    )
    session.add(handover)
    await session.flush()
    return OfferLink(url=f"{separ.web}/offers", handover=handover.id)


@router.post("/submissions/{submission_id}/mark-sent", response_model=SubmissionResponse)
async def mark_submission_sent(
    submission_id: uuid.UUID,
    person: Annotated[
        Principal, Depends(require_person("jooya.applications:write", human_only=True))
    ],
    session: Db,
    req: Annotated[MarkSentRequest, Body(default_factory=MarkSentRequest)],
) -> Any:
    """The person tells Jooya that they sent an assisted application themselves, and whether their
    résumé went with it: that version is then kept with the application."""
    seeker = await require_seeker(session, person.sub, lock=True)
    resume = await resumes.current(session, person.sub) if req.with_resume else None
    sub = await mark_sent_by_person(
        session, seeker, submission_id, resume_id=resume.id if resume else None
    )
    _, _, opp = await own_submission(session, seeker, submission_id)
    return submission_view(sub, opp)
