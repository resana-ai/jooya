"""Applications from preparation to delivery.

Nothing leaves Jooya without an approval card the person decided themselves: ``send_submission`` looks
the recorded card up again at the moment of sending. Sending, pausing, approving and erasing all take
the seeker's row lock first, so a pause either stops an application or waits to hear that it went out.
"""

import hashlib
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from jooya_agent.hunt.retrieval import CORE_SOURCE
from jooya_agent.models.opportunity import Opportunity
from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.blocked_employer import (
    BlockedEmployer,
    is_employer_blocked,
    is_unknown_employer,
    normalize_employer_name,
)
from jooya_api.models.seeker import Seeker
from jooya_api.services.seekers import (
    lock_seeker,
    refuse_if_paused,
    skills_of,
    sync_skill_facts,
)
from py_common.core_client import CoreClient, CoreError, get_core_client
from py_common.db.session import aware, utcnow
from py_common.errors import JooyaException, not_found, problem
from py_common.events.outbox import emit_outbox_event
from py_common.links import web_address
from py_common.logging import get_logger
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_apply.adapters.assisted import PersonalContactDetector
from jooya_apply.fact_lock.compiler import FactLockCompiler, FactLockViolationError
from jooya_apply.kit import (
    NOTE_LIMIT,
    chat_choices,
    choose_answers,
    confirm_code,
    digest_of,
    kit_text,
    refuse_if_too_long,
    text_of,
)
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.fact import UserFact
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from jooya_apply.queue.autonomous_evaluator import (
    count_today_submissions,
    is_global_kill_switch_active,
)

logger = get_logger("jooya_apply.service")

RESANA_APPLY, ASSISTED = "resana_apply", "assisted"
UNSENT = ("draft", "queued", "pending", "preparing", "veto_window")
NOT_AN_APPLICATION = ("draft", "cancelled", "failed")  # never went, and is not on its way
EMPLOYER_SPACING = timedelta(days=30)
APPROVAL_LIFETIME = timedelta(days=3)  # an approval Core could not take for this long is not used any more
# limits.submissions_per_month of the default plan in deploy/resana/product.yaml. Core sells plans to
# organizations and a job seeker has none, so every person is on this one.
MONTHLY_LIMIT = 20
GRANT_SCOPE = ["profile.basic", "contact", "resume"]

compiler = FactLockCompiler()


# --- preparing ---------------------------------------------------------------

async def own_opportunity(
    session: AsyncSession, seeker: Seeker, opportunity_id: uuid.UUID
) -> Opportunity:
    stmt = select(Opportunity).where(
        Opportunity.id == opportunity_id, Opportunity.seeker_id == seeker.id
    )
    opp = (await session.execute(stmt)).scalars().first()
    if opp is None:
        raise not_found("Opportunity")
    return opp


def choose_channel(opp: Opportunity, wanted: Optional[str]) -> str:
    """Core can take an application only for a job it lists. Everything else the person sends."""
    in_core = opp.source == CORE_SOURCE and bool(opp.org_id)
    if wanted == RESANA_APPLY and not in_core:
        raise problem(
            422,
            "unsupported-source",
            "Unsupported Channel",
            "This posting is not on Resana, so Jooya cannot hand the application over. Use 'assisted'.",
        )
    return wanted or (RESANA_APPLY if in_core else ASSISTED)


def recipient_of(opp: Opportunity) -> Optional[str]:
    """The contact the posting itself gives, or None. Never a guessed address."""
    contacts = [str(c) for c in opp.raw_posting.get("contacts", [])]
    found = PersonalContactDetector.analyze_contacts(contacts)
    first = found.primary_personal_contact or (contacts[0] if contacts else web_address(opp.job_url))
    return first[:255] if first else None


async def _same_employer(
    session: AsyncSession, opp: Opportunity, *, exclude: Optional[uuid.UUID] = None
) -> Optional[ApplicationSubmission]:
    """An application already sent (or approved and on its way) for this job, or to this employer in
    the last 30 days."""
    stmt = (
        select(ApplicationSubmission, Opportunity)
        .join(ApplicationPackage, ApplicationPackage.id == ApplicationSubmission.package_id)
        .join(Opportunity, Opportunity.id == ApplicationPackage.opportunity_id)
        .where(
            ApplicationSubmission.seeker_id == opp.seeker_id,
            ApplicationSubmission.status.not_in(NOT_AN_APPLICATION),
        )
    )
    since = utcnow() - EMPLOYER_SPACING
    name = normalize_employer_name(opp.company_name)
    for submission, other in (await session.execute(stmt)).all():
        if submission.id == exclude:
            continue
        if other.id == opp.id or other.cluster_key == opp.cluster_key:
            return submission
        when = aware(submission.submitted_at or submission.approved_at or submission.created_at)
        if when is None or when < since or is_unknown_employer(opp.company_name):
            continue
        if (opp.org_id and opp.org_id == other.org_id) or (
            name and name == normalize_employer_name(other.company_name)
        ):
            return submission
    return None


async def blocked_employers(session: AsyncSession, seeker_id: uuid.UUID) -> List[BlockedEmployer]:
    stmt = select(BlockedEmployer).where(BlockedEmployer.seeker_id == seeker_id)
    return list((await session.execute(stmt)).scalars().all())


async def _refuse(
    session: AsyncSession, seeker: Seeker, opp: Opportunity, *, exclude: Optional[uuid.UUID] = None
) -> None:
    """What stops an application for this job, whether it is being prepared or approved."""
    refuse_if_paused(seeker)
    if opp.status == "closed":
        raise problem(410, "job-closed", "Job Closed", "This job no longer takes applications.")
    blocked = await blocked_employers(session, seeker.id)
    if is_employer_blocked(blocked, opp.company_name, opp.company_domain, opp.org_id):
        raise problem(
            422, "blocked-employer", "Blocked Employer", "This employer is on your blocked list."
        )
    if await _same_employer(session, opp, exclude=exclude):
        raise problem(
            409,
            "duplicate-application",
            "Duplicate Application",
            "You already applied for this job, or to this employer in the last 30 days.",
        )


async def _pending_card(session: AsyncSession, opp: Opportunity) -> Optional[ApprovalCard]:
    stmt = (
        select(ApprovalCard)
        .join(ApplicationPackage, ApplicationPackage.id == ApprovalCard.package_id)
        .where(
            ApplicationPackage.opportunity_id == opp.id,
            ApprovalCard.kind == "application",
            ApprovalCard.decision == "pending",
        )
        .order_by(ApprovalCard.created_at.desc())
    )
    return (await session.execute(stmt)).scalars().first()


async def prepare_application(
    session: AsyncSession,
    seeker: Seeker,
    opp: Opportunity,
    *,
    channel: Optional[str] = None,
    actor: str = "user",
) -> Tuple[ApprovalCard, ApplicationPackage]:
    """Write the letter from the person's own facts and ask for their approval. ``seeker`` is locked."""
    await _refuse(session, seeker, opp)
    waiting = await _pending_card(session, opp)
    if waiting is not None:  # asked twice: the same card, not a second application
        package = await session.get(ApplicationPackage, waiting.package_id)
        assert package is not None
        return waiting, package

    chosen = choose_channel(opp, channel)
    stmt = select(UserFact).where(UserFact.user_id == seeker.user_id).order_by(UserFact.created_at)
    facts = list((await session.execute(stmt)).scalars().all())
    if not facts and skills_of(seeker):
        await sync_skill_facts(session, seeker.user_id, skills_of(seeker))
        await session.flush()
        facts = list((await session.execute(stmt)).scalars().all())
    try:
        package = compiler.compile_package(
            seeker_id=seeker.id, opportunity=opp, facts=facts, style=seeker.letter_style
        )
    except FactLockViolationError as err:
        raise problem(
            422,
            "fact-lock",
            "Fact Lock Violation",
            "Tell Jooya at least one skill or experience first; it writes only what you have stated.",
        ) from err
    session.add(package)
    await session.flush()
    submission = ApplicationSubmission(
        package_id=package.id,
        seeker_id=seeker.id,
        channel=chosen,
        recipient=recipient_of(opp) if chosen == ASSISTED else None,
        status="draft",
    )
    session.add(submission)
    await session.flush()
    card = ApprovalCard(
        package_id=package.id,
        seeker_id=seeker.id,
        kind="application",
        submission_id=submission.id,
        decision="pending",
    )
    session.add(card)
    await session.flush()
    opp.status, opp.dismiss_reason = "preparing", None
    session.add(
        ActionLedger(
            seeker_id=seeker.id,
            actor="agent",  # Jooya writes the letter, whoever asked for it
            action_type="package_prepared",
            target_id=str(opp.id),
            channel=chosen,
            details={
                "requested_by": actor,
                "package_id": str(package.id),
                **about(opp),
                "provenance_count": len(package.fact_lock_provenance),
            },
        )
    )
    await emit_outbox_event(
        session,
        "jooya.application.prepared",
        "application",
        str(submission.id),
        {
            "application_id": str(submission.id),
            "user_id": seeker.user_id,
            "job_ref": job_ref(opp),
            "channel": chosen,
            "requires_approval": True,
            "approval_id": str(card.id),
        },
    )
    return card, package


def about(opp: Opportunity) -> Dict[str, str]:
    """Which job a line of the action ledger is about, so the person can read it later."""
    return {"opportunity_title": opp.title, "company_name": opp.company_name}


def job_ref(opp: Opportunity) -> Dict[str, str]:
    source = "core" if opp.source == CORE_SOURCE else "url" if opp.source.startswith("url") else "text"
    return {"source": source, "id": opp.job_posting_id if source == "core" else str(opp.id)}


def employer_key(opp: Opportunity) -> str:
    """Tells two applications to one employer apart from two employers, without naming it."""
    raw = opp.org_id or normalize_employer_name(opp.company_name) or str(opp.id)
    return "emp_" + hashlib.sha256(raw.encode()).hexdigest()[:24]


# --- deciding ----------------------------------------------------------------

async def monthly_count(session: AsyncSession, seeker_id: uuid.UUID) -> int:
    month = utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    stmt = select(func.count(ApplicationSubmission.id)).where(
        ApplicationSubmission.seeker_id == seeker_id,
        ApplicationSubmission.channel == RESANA_APPLY,
        ApplicationSubmission.status.not_in((*NOT_AN_APPLICATION, "awaiting_user")),
        ApplicationSubmission.approved_at >= month,
    )
    return int((await session.execute(stmt)).scalar_one())


async def decide(
    session: AsyncSession,
    seeker: Seeker,
    card_id: uuid.UUID,
    *,
    approve: bool,
    decided_by: str,
    edited_letter: Optional[str] = None,
    answers: Optional[Dict[str, str]] = None,
    cancel_window_hours: Optional[int] = None,
    confirm: Optional[str] = None,
    chat: Optional[str] = None,
    reviewed_resume: bool = False,
    expected_resume_id: Optional[str] = None,
) -> Tuple[ApprovalCard, ApplicationSubmission]:
    """Record the person's decision about exactly this letter and these ``answers`` (id to text); an
    answer that is not named is left out. An approved application is queued here and sent afterwards, so
    the approval is committed before anything can go out. ``confirm`` is the code of what the person was
    shown: another recipient or text since then needs another look. ``chat`` names the messenger the decision came
    from; there a no must match what was shown too. ``seeker`` is locked."""
    from jooya_apply.queue.veto_queue import open_cancel_window

    stmt = (
        select(ApprovalCard)
        .where(ApprovalCard.id == card_id, ApprovalCard.seeker_id == seeker.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    card = (await session.execute(stmt)).scalars().first()
    if card is None:
        raise not_found("Approval Card")
    if card.decision != "pending":
        raise problem(
            409, "already-decided", "Already Decided", f"This card was already {card.decision}."
        )
    package = await session.get(ApplicationPackage, card.package_id, populate_existing=True)
    submission = await _submission_of(session, card)
    if package is None or submission is None:
        raise not_found("Approval Card")
    opp = await session.get(Opportunity, package.opportunity_id)
    if opp is None:
        raise not_found("Approval Card")

    shown = confirm_code(card, submission, text_of(card, package), opp)
    if (approve or chat) and confirm is not None and confirm != shown:
        raise problem(
            409, "text-changed", "Text Changed", "The application changed. Read it again before you approve."
        )
    if chat and ("approve" if approve else "reject") not in chat_choices(card, package, submission):
        raise problem(409, "open-jooya", "Open Jooya", "This one is decided in Jooya, not in a chat.")
    now = utcnow()
    if card.kind == "followup":
        if approve:
            refuse_if_paused(seeker)
            card.edited_payload = edited_letter or card.edited_payload
        submission.followup_status = "approved" if approve else "rejected"
    elif approve:
        await _refuse(session, seeker, opp, exclude=submission.id)
        if submission.channel == RESANA_APPLY:
            await _check_limits(session, seeker)
        if edited_letter:
            card.edited_payload = package.cover_letter = edited_letter
        choose_answers(package, answers)
        if submission.channel == RESANA_APPLY:
            refuse_if_too_long(package)
            if reviewed_resume:
                # A bare prefix is explicit consent to no résumé. Null is a legacy package.
                package.resume_asset_id = f"core:{expected_resume_id or ''}"
        card.approved_digest = digest_of(package)
        package.status = "approved"
        submission.approved_at = now
        if submission.channel == ASSISTED:
            submission.status = "awaiting_user"
        elif cancel_window_hours:
            open_cancel_window(submission, now, cancel_window_hours)
        else:
            submission.status = "queued"
    else:
        package.status = "rejected"
        submission.status, submission.status_reason = "cancelled", "rejected_by_user"
        if opp.status == "preparing":
            opp.status = "saved"

    card.decision = "approved" if approve else "rejected"
    card.decided_at, card.decided_by = now, decided_by
    session.add(
        ActionLedger(
            seeker_id=seeker.id,
            actor="user",
            action_type=("submission_" if card.kind == "application" else "followup_") + card.decision,
            target_id=str(submission.id),
            channel=submission.channel,
            details={
                **about(opp),
                "card_id": str(card.id),
                "letter_edited": bool(approve and edited_letter),
                **({"chat": chat} if chat else {}),
            },
        )
    )
    await session.flush()
    return card, submission


async def _submission_of(
    session: AsyncSession, card: ApprovalCard
) -> Optional[ApplicationSubmission]:
    if card.submission_id:
        return await session.get(ApplicationSubmission, card.submission_id, populate_existing=True)
    # cards made before they carried the submission's id
    stmt = select(ApplicationSubmission).where(ApplicationSubmission.package_id == card.package_id)
    submission = (await session.execute(stmt)).scalars().first()
    if submission is not None:
        card.submission_id = submission.id
    return submission


async def _check_limits(session: AsyncSession, seeker: Seeker) -> None:
    if await count_today_submissions(session, seeker.id) >= seeker.daily_cap:
        raise problem(
            422,
            "daily-cap-reached",
            "Daily Cap Reached",
            f"You set a limit of {seeker.daily_cap} applications a day. Approve this one tomorrow.",
        )
    if await monthly_count(session, seeker.id) >= MONTHLY_LIMIT:
        raise problem(
            402,
            "quota-exceeded",
            "Monthly Limit Reached",
            f"Your plan covers {MONTHLY_LIMIT} applications a month.",
        )


# --- sending -----------------------------------------------------------------

async def recorded_approval(
    session: AsyncSession, submission: ApplicationSubmission, seeker: Seeker
) -> Optional[ApprovalCard]:
    """The card on which this person approved this application."""
    stmt = select(ApprovalCard).where(
        ApprovalCard.submission_id == submission.id,
        ApprovalCard.seeker_id == seeker.id,
        ApprovalCard.kind == "application",
        ApprovalCard.decision == "approved",
        ApprovalCard.decided_by == seeker.user_id,
    )
    return (await session.execute(stmt)).scalars().first()


async def release_refusal(
    session: AsyncSession,
    submission: ApplicationSubmission,
    seeker: Optional[Seeker],
    package: Optional[ApplicationPackage],
    opp: Optional[Opportunity],
    now: datetime,
) -> Optional[str]:
    """Every rule, checked again at the moment of sending. ``None`` means it may go."""
    if is_global_kill_switch_active():
        return "global_kill_switch_active"
    if seeker is None:
        return "seeker_not_found"
    if seeker.status != "active":
        return f"seeker_not_active:status={seeker.status}"
    card = await recorded_approval(session, submission, seeker)
    if card is None:
        return "no_recorded_approval"
    approved_at = aware(submission.approved_at)
    if approved_at is None or now - approved_at > APPROVAL_LIFETIME:
        return "approval_expired"
    if await count_today_submissions(session, seeker.id, exclude=submission.id) >= seeker.daily_cap:
        return f"daily_cap_reached:cap={seeker.daily_cap}"
    if package is None:
        return "package_not_found"
    if package.status != "approved":
        return f"package_{package.status}"
    # cards approved before 2026-12-23 19:00 have no digest; they expire within three days
    if card.approved_digest and card.approved_digest != digest_of(package):
        return "text_changed_after_approval"
    if opp is None:
        return "opportunity_not_found"
    if opp.status in {"dismissed", "submitted", "closed"}:
        return f"opportunity_status_ineligible:status={opp.status}"
    blocked = await blocked_employers(session, seeker.id)
    if is_employer_blocked(blocked, opp.company_name, opp.company_domain, opp.org_id):
        return "employer_now_blocked"
    return None


async def retry_personal_delivery(
    session: AsyncSession,
    seeker: Seeker,
    submission_id: uuid.UUID,
    expected_resume_id: Optional[str],
) -> tuple[ApprovalCard, ApplicationSubmission]:
    """Only the original owner may retry the unchanged, already approved package."""
    sub, package, opp = await own_submission(session, seeker, submission_id)
    if (
        sub.status != "awaiting_user"
        or sub.status_reason not in {"org_not_installed", "review_delivery"}
        or sub.external_id or sub.grant_id or not opp.org_id
        or package.resume_asset_id != f"core:{expected_resume_id or ''}"
    ):
        raise conflict("Review the original application and résumé before trying again.")
    card = await recorded_approval(session, sub, seeker)
    if card is None or not card.approved_digest or card.approved_digest != digest_of(package):
        raise conflict("Review the application again.")
    await _refuse(session, seeker, opp, exclude=sub.id)
    await _check_limits(session, seeker)
    sub.channel = RESANA_APPLY
    sub.status, sub.status_reason = "queued", "review_delivery"
    return card, sub


async def send_submission(
    session: AsyncSession,
    submission_id: uuid.UUID,
    *,
    core: Optional[CoreClient] = None,
    applicant_token: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Optional[ApplicationSubmission]:
    """Hand one approved application to Core, in the transaction that holds the seeker's lock.

    The submission's id is the Idempotency-Key, so a crash between Core's answer and our commit is
    repeated safely. If Core cannot be reached the application stays queued for the worker."""
    now = now or utcnow()
    submission = await session.get(ApplicationSubmission, submission_id)
    if submission is None:
        return None
    seeker = await lock_seeker(session, submission.seeker_id)
    submission = await session.get(
        ApplicationSubmission, submission_id, populate_existing=True, with_for_update=True
    )
    if submission is None:
        return None
    window = aware(submission.veto_until)
    due = submission.status == "queued" or (
        submission.status == "veto_window" and window is not None and window <= now
    )
    if not due:
        return submission

    package = await session.get(ApplicationPackage, submission.package_id, populate_existing=True)
    opp = (
        await session.get(Opportunity, package.opportunity_id, populate_existing=True)
        if package
        else None
    )
    refusal = await release_refusal(session, submission, seeker, package, opp, now)
    if refusal or package is None or opp is None or seeker is None:
        _give_up(submission, package, opp, "cancelled", refusal or "missing")
        await session.flush()
        logger.warning("Application not sent", submission_id=str(submission.id), reason=refusal)
        return submission

    if not opp.org_id:
        _hand_back(submission, opp, "not_on_resana")
        return submission
    client = core or get_core_client()
    submission.status = "queued"
    if submission.status_reason == "review_delivery":
        # If the process stopped after recording a personal decision, a worker must never
        # replace the applicant's identity with a service credential. No token is stored.
        version = package.resume_asset_id or ""
        if not applicant_token or not version.startswith("core:"):
            submission.status = "awaiting_user"
            return submission
        try:
            answer = await client.call(
                "POST",
                "/me/applications",
                applicant_token=applicant_token,
                key=f"jooya-application-{submission.id}",
                json={
                    "org_id": opp.org_id,
                    "job_id": opp.job_posting_id,
                    "expected_resume_id": version[5:] or None,
                    "note": kit_text(package.cover_letter, package.answers)[:NOTE_LIMIT],
                },
            )
        except CoreError as exc:
            code = exc.code.rsplit("/", 1)[-1]
            if exc.status >= 500 or exc.status in (401, 403, 408, 425, 429) or code == "idempotency_key_in_flight":
                submission.status = "awaiting_user"
            elif code == "questions_required":
                _hand_back(submission, opp, code)
            else:
                _on_core_refusal(submission, package, opp, exc)
            await session.flush()
            return submission
        submission.grant_id = str(answer["grant_id"])
        submission.external_id = str(answer["application_id"])
        await _mark_sent(session, submission, opp, seeker, mode="approved", now=now)
        return submission
    try:
        if submission.grant_id is None:
            grant = await client.call(
                "POST",
                "/grants",
                org_id=opp.org_id,
                key=f"jooya-grant-{submission.id}",
                json={
                    "org_id": opp.org_id,
                    "purpose": "application",
                    "user_id": seeker.user_id,
                    "resource": opp.job_posting_id,
                    "scope": GRANT_SCOPE,
                },
            )
            submission.grant_id = str(grant["grant_id"])
        version = package.resume_asset_id or ""
        answer = await client.call(
            "POST",
            "/applications",
            org_id=opp.org_id,
            key=f"jooya-application-{submission.id}",
            json={
                "org_id": opp.org_id,
                "job_id": opp.job_posting_id,
                "candidate_user_id": seeker.user_id,
                "grant_id": submission.grant_id,
                "source": "jooya",
                # Old queue entries and chat decisions cannot authorize attaching a new file.
                "expected_resume_id": (version[5:] or None) if version.startswith("core:") else None,
                "note": kit_text(package.cover_letter, package.answers)[:NOTE_LIMIT],
            },
        )
    except CoreError as exc:
        _on_core_refusal(submission, package, opp, exc)
        if (
            submission.status_reason in {"resume_changed", "already_applied", "consent_required"}
            and submission.status == "failed"
            and submission.grant_id
            and not submission.external_id
        ):
            try:
                await client.call("DELETE", f"/grants/{submission.grant_id}", org_id=opp.org_id)
            except CoreError as revoke_error:
                if revoke_error.status == 404:
                    submission.grant_id = None
                # Retain the ID for withdraw_unused_consents if Core is unavailable.
            else:
                submission.grant_id = None
        await session.flush()
        return submission

    submission.external_id = str(answer["application_id"])
    await _mark_sent(session, submission, opp, seeker, mode="approved", now=now)
    return submission


def _on_core_refusal(
    submission: ApplicationSubmission, package: ApplicationPackage, opp: Opportunity, exc: CoreError
) -> None:
    logger.warning(
        "Core did not take the application",
        submission_id=str(submission.id),
        status=exc.status,
        code=exc.code,
    )
    code = exc.code.rsplit("/", 1)[-1][:120]
    if exc.status >= 500 or exc.status in (401, 408, 425, 429):
        submission.status, submission.status_reason = "queued", "core_unavailable"
    elif code == "org_not_installed":
        _hand_back(submission, opp, code)
    else:
        if code == "job_not_open" or exc.status == 404:
            opp.status = "closed"
        _give_up(submission, package, opp, "failed", code or f"core_{exc.status}")


def _hand_back(submission: ApplicationSubmission, opp: Opportunity, reason: str) -> None:
    """Jooya cannot deliver this one; the approved letter waits for the person to send it."""
    submission.channel, submission.status = ASSISTED, "awaiting_user"
    submission.status_reason = reason
    submission.recipient = submission.recipient or recipient_of(opp)


def _give_up(
    submission: ApplicationSubmission,
    package: Optional[ApplicationPackage],
    opp: Optional[Opportunity],
    status: str,
    reason: str,
) -> None:
    submission.status, submission.status_reason = status, reason[:200]
    if package is not None:
        package.status = "cancelled"
    if opp is not None and opp.status == "preparing":
        opp.status = "saved"


async def _mark_sent(
    session: AsyncSession,
    submission: ApplicationSubmission,
    opp: Opportunity,
    seeker: Seeker,
    *,
    mode: str,
    now: datetime,
) -> None:
    submission.status, submission.status_reason = "submitted", None
    submission.submitted_at = now
    opp.status = "submitted"
    card = await recorded_approval(session, submission, seeker)
    approval_id = str(card.id) if card else None
    session.add(
        ActionLedger(
            seeker_id=seeker.id,
            actor="agent" if mode == "approved" else "user",
            action_type="submission_dispatched",
            target_id=str(submission.id),
            channel=submission.channel,
            policy_receipt={"approval_id": approval_id, "core_application_id": submission.external_id},
            details={**about(opp), "mode": mode},
        )
    )
    await emit_outbox_event(
        session,
        "jooya.application.submitted",
        "application",
        str(submission.id),
        {
            "application_id": str(submission.id),
            "user_id": seeker.user_id,
            "job_ref": job_ref(opp),
            "employer_key": employer_key(opp),
            "channel": submission.channel,
            "mode": mode,
            "approval_id": approval_id,
            "core_application_id": submission.external_id,
            "submitted_at": now.isoformat(),
        },
    )
    await session.flush()


async def own_submission(
    session: AsyncSession, seeker: Seeker, submission_id: uuid.UUID
) -> Tuple[ApplicationSubmission, ApplicationPackage, Opportunity]:
    stmt = (
        select(ApplicationSubmission, ApplicationPackage, Opportunity)
        .join(ApplicationPackage, ApplicationPackage.id == ApplicationSubmission.package_id)
        .join(Opportunity, Opportunity.id == ApplicationPackage.opportunity_id)
        .where(
            ApplicationSubmission.id == submission_id, ApplicationSubmission.seeker_id == seeker.id
        )
        .execution_options(populate_existing=True)
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        raise not_found("Application")
    return row[0], row[1], row[2]


async def mark_sent_by_person(
    session: AsyncSession, seeker: Seeker, submission_id: uuid.UUID, *, resume_id: Optional[uuid.UUID] = None
) -> ApplicationSubmission:
    """The person says they sent the assisted application themselves. ``seeker`` is locked."""
    submission, _, opp = await own_submission(session, seeker, submission_id)
    if submission.status == "submitted" and submission.channel == ASSISTED:
        return submission
    if submission.status != "awaiting_user" or submission.channel != ASSISTED:
        raise conflict("Only an approved application waiting for you can be marked as sent.")
    # A second tab can report the same event after a different file became current.
    # Attach a version only on the original transition to submitted.
    if submission.resume_id is None and resume_id is not None:
        submission.resume_id = resume_id
    await _mark_sent(session, submission, opp, seeker, mode="assisted", now=utcnow())
    return submission


def conflict(detail: str) -> JooyaException:
    return problem(409, "conflict", "Conflict", detail)


# --- cancelling --------------------------------------------------------------

async def cancel_unsent(
    session: AsyncSession,
    seeker_id: uuid.UUID,
    reason: str,
    *,
    opportunity_ids: Optional[Iterable[uuid.UUID]] = None,
    statuses: Sequence[str] = UNSENT,
    package_status: str = "cancelled",
) -> Tuple[int, int]:
    """Stop everything that has not gone out: ``(applications, approval cards)`` cancelled."""
    ids = None if opportunity_ids is None else list(opportunity_ids)
    packages_stmt = select(ApplicationPackage).where(ApplicationPackage.seeker_id == seeker_id)
    if ids is not None:
        packages_stmt = packages_stmt.where(ApplicationPackage.opportunity_id.in_(ids))
    fresh: Dict[str, Any] = {"populate_existing": True}
    packages = {
        p.id: p for p in (await session.execute(packages_stmt.execution_options(**fresh))).scalars()
    }
    if not packages:
        return 0, 0

    submissions = (
        await session.execute(
            select(ApplicationSubmission)
            .where(
                ApplicationSubmission.package_id.in_(packages),
                ApplicationSubmission.status.in_(statuses),
            )
            .with_for_update()
            .execution_options(**fresh)
        )
    ).scalars().all()
    stopped = {p.id for p in packages.values() if p.status in ("prepared", "draft")}
    for submission in submissions:
        submission.status, submission.status_reason = "cancelled", reason
        stopped.add(submission.package_id)

    cards = (
        await session.execute(
            select(ApprovalCard)
            .where(ApprovalCard.package_id.in_(packages), ApprovalCard.decision == "pending")
            .with_for_update()
            .execution_options(**fresh)
        )
    ).scalars().all()
    for card in cards:
        card.decision, card.decided_at = "rejected", utcnow()  # decided_by stays empty: not the person
        if card.kind == "followup" and card.submission_id:
            sent = await session.get(ApplicationSubmission, card.submission_id)
            if sent is not None:
                sent.followup_status = "rejected"

    touched = set()
    for package_id in stopped:
        packages[package_id].status = package_status
        touched.add(packages[package_id].opportunity_id)
    if touched:
        stmt = select(Opportunity).where(
            Opportunity.id.in_(touched), Opportunity.status == "preparing"
        )
        for opp in (await session.execute(stmt)).scalars():
            opp.status, opp.dismiss_reason = "saved", reason[:64]
    await session.flush()
    return len(submissions), len(cards)


async def cancel_for_blocked_employer(
    session: AsyncSession, seeker_id: uuid.UUID, blocked: BlockedEmployer
) -> None:
    stmt = select(Opportunity).where(
        Opportunity.seeker_id == seeker_id, Opportunity.status.not_in(("submitted", "closed"))
    )
    ids = [
        opp.id
        for opp in (await session.execute(stmt)).scalars()
        if is_employer_blocked([blocked], opp.company_name, opp.company_domain, opp.org_id)
    ]
    if ids:
        await cancel_unsent(
            session,
            seeker_id,
            "employer_blocked",
            opportunity_ids=ids,
            statuses=(*UNSENT, "awaiting_user"),
        )
