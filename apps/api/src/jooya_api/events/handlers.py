"""What each consumed event does. The types are exactly ``events.consumes`` in the manifest."""

import uuid
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, Optional, Tuple

from jooya_agent.hunt.filters import apply_hard_filters
from jooya_agent.hunt.retrieval import JARYAN_SOURCE, posting_from_jaryan
from jooya_agent.hunt.rules import first_match, rules_of
from jooya_agent.hunt.service import announce, record_opportunity
from jooya_agent.matching.explainer import compute_match, compute_match_rationale
from jooya_agent.models.opportunity import Opportunity
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from jooya_apply.service import UNSENT, about, cancel_unsent
from py_common.core_client import CoreClient, path_id
from py_common.db.session import utcnow
from py_common.logging import get_logger
from py_common.siblings import get_siblings
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_api.models.action_ledger import ActionLedger
from jooya_api.services import privacy
from jooya_api.services.seekers import find_seeker, hunting_paused, lock_seeker, skills_of

logger = get_logger("jooya_api.events.handlers")

Handler = Callable[[AsyncSession, CoreClient, Dict[str, Any]], Awaitable[None]]


def _user_id(data: Dict[str, Any]) -> str:
    raw = data.get("user_id")
    if not isinstance(raw, str):
        raise ValueError("invalid user_id")
    user_id = raw.removeprefix("user:")
    path_id("user_id", user_id)
    return user_id


async def dsr_requested(session: AsyncSession, core: CoreClient, event: Dict[str, Any]) -> None:
    data = event["data"]
    products = data.get("products", ["jooya"])
    if not isinstance(products, list) or "jooya" not in products:
        return
    # An export upload cannot be rolled back with the database transaction.
    path_id("dsr_id", data.get("dsr_id"))
    subject = data.get("subject")
    if not isinstance(subject, dict):
        raise ValueError("invalid data request subject")
    user_id = _user_id(subject) if "user_id" in subject else None
    dsr_id = data["dsr_id"]
    if data["kind"] == "delete":
        counts = await privacy.erase(session, user_id, core) if user_id else {}
        await core.dsr_result(dsr_id=dsr_id, summary={"erased": counts})
        return
    if data["kind"] != "access":
        raise ValueError(f"unknown data request kind {data['kind']}")
    archive = await privacy.export(session, user_id) if user_id else None
    if archive is None:
        await core.dsr_result(dsr_id=dsr_id, summary={"records": 0})
        return
    stored = await core.store_file(
        name=f"jooya-{dsr_id}.json",
        content_type="application/json",
        data=privacy.as_json(archive),
        purpose="dsr_export",
    )
    counts = {name: len(rows) for name, rows in archive.items()}
    await core.dsr_result(dsr_id=dsr_id, summary=counts, export_file_id=str(stored["file_id"]))


async def user_deleted(session: AsyncSession, core: CoreClient, event: Dict[str, Any]) -> None:
    await privacy.erase(session, _user_id(event["data"]), core)


def _belongs_to(event: Dict[str, Any], subject: str, opp: Opportunity) -> bool:
    """Match Core's subject and tenant to the job, including older envelopes without those fields."""
    if event.get("source") not in {"resana/core", "resana://core"}:
        return False
    if event.get("source") == "resana/core" and not (event.get("subject") and event.get("tenantid")):
        return False
    return event.get("subject", subject) == subject and event.get("tenantid", opp.org_id) == opp.org_id


async def _finish(
    session: AsyncSession,
    sub: ApplicationSubmission,
    opp: Opportunity,
    reason: str,
    event: Dict[str, Any],
) -> None:
    """Keep the original receipt. Revoking access and withdrawing the application are separate acts."""
    if reason == "consent_revoked":
        if sub.status_reason == reason:
            return
        sub.status_reason = reason
    elif sub.external_status == reason:
        return
    if sub.external_status != "withdrawn":
        sub.external_status = reason
    sub.next_step = None
    if opp.status == "interview":
        opp.status = "submitted"
    if sub.followup_status != "sent":
        sub.followup_status = "rejected"
    pending = select(ApprovalCard).where(
        ApprovalCard.submission_id == sub.id,
        ApprovalCard.kind == "followup",
        ApprovalCard.decision == "pending",
    ).with_for_update()
    for card in (await session.scalars(pending)).all():
        card.decision, card.decided_at = "rejected", utcnow()
    session.add(ActionLedger(
        seeker_id=sub.seeker_id,
        actor="user",
        action_type=f"application_{reason}",
        target_id=str(sub.id),
        channel=sub.channel,
        details={**about(opp), "source": "core", "event_id": event["id"]},
    ))


async def consent_revoked(session: AsyncSession, core: CoreClient, event: Dict[str, Any]) -> None:
    """The person withdrew the consent an application rests on: it must not go out, and nobody
    writes to that employer again on its account."""
    grant_id = event["data"].get("grant_id")
    if not grant_id:
        return
    issuer = event["data"].get("product", "jooya")
    stmt = select(ApplicationSubmission).where(ApplicationSubmission.grant_id == str(grant_id))
    for found in (await session.execute(stmt)).scalars().all():
        await lock_seeker(session, found.seeker_id)
        await session.refresh(found)
        package = await session.get(ApplicationPackage, found.package_id)
        if package is None or found.grant_id != grant_id:
            continue
        opp = await session.get(Opportunity, package.opportunity_id)
        if not opp or not _belongs_to(event, grant_id, opp):
            continue
        if event["data"].get("resource") not in (None, opp.job_posting_id):
            continue
        # A personal submission grants the publisher access, never Jooya's service.
        # Check Core's complete envelope and the exact, previously stored grant and job.
        if issuer != "jooya" and not (
            found.status == "submitted"
            and found.external_id
            and event.get("source") == "resana/core"
            and opp.source == "core_search"
            and issuer
            and issuer == opp.raw_posting.get("product")
            and event["data"].get("purpose") == "application"
            and event["data"].get("resource") == opp.job_posting_id
        ):
            continue
        if found.status == "submitted":
            await _finish(session, found, opp, "consent_revoked", event)
            continue
        await cancel_unsent(
            session,
            found.seeker_id,
            "consent_revoked",
            opportunity_ids=[package.opportunity_id],
            statuses=(*UNSENT, "awaiting_user"),
        )
        if found.external_id is None:
            found.grant_id = None  # nothing is left to withdraw


async def job_closed(session: AsyncSession, core: CoreClient, event: Dict[str, Any]) -> None:
    """The opening is gone: close it for everyone who has it and stop what was waiting."""
    data = event["data"]
    ids = {str(data[k]) for k in ("job_id", "external_id", "job_ref") if data.get(k)}
    if not ids:
        return
    from_core = event["type"] == "core.job.closed"
    external = Opportunity.raw_posting["external_id"].as_string().in_(ids)
    match: ColumnElement[bool]
    if from_core:
        match = Opportunity.job_posting_id.in_(ids)
    else:  # Jaryan names the job by its own id, which Core keeps as external_id
        match = or_(
            Opportunity.job_posting_id.in_(ids),
            external & (Opportunity.raw_posting["product"].as_string() == "jaryan"),
        )
    stmt = select(Opportunity).where(
        match,
        Opportunity.source.in_(("core_search", JARYAN_SOURCE)),
        Opportunity.status.in_(("discovered", "saved", "preparing")),
    ).order_by(Opportunity.seeker_id)
    for opp in (await session.execute(stmt)).scalars().all():
        await lock_seeker(session, opp.seeker_id)
        await session.refresh(opp)
        if opp.status not in ("discovered", "saved", "preparing"):
            continue
        await cancel_unsent(
            session,
            opp.seeker_id,
            "job_closed",
            opportunity_ids=[opp.id],
            statuses=(*UNSENT, "awaiting_user"),
            package_status="expired",
        )
        opp.status = "closed"


# Core's stages of an application, without the first one ("submitted"), which Jooya sets itself
STAGES = frozenset({"viewed", "in_review", "interview", "offer", "hired", "rejected", "withdrawn"})
OPPORTUNITY_STATUS = {"interview": "interview", "rejected": "rejected"}


def _step(event: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """What the applicant is told comes next, with the time it names and where it came from."""
    step = event["data"].get("step") or {}
    kind, state = step.get("kind"), step.get("state")
    known = {"interview": ("scheduled", "rescheduled", "cancelled"), "offer": ("sent",)}
    if state not in known.get(str(kind), ()):
        return None
    at = step.get("starts_at") if kind == "interview" else step.get("respond_by")
    source = str(event["data"]["product"])
    return {"kind": kind, "state": state, "at": at, "time": event.get("time"), "source": source}


def _plan(step: Dict[str, Any]) -> Tuple[Any, Any, Any]:
    return step.get("kind"), step.get("state"), step.get("at")


def _timestamp(at: Any) -> str:
    if not at:
        return ""
    value = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Core event time must specify a timezone")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


async def application_status_changed(
    session: AsyncSession, core: CoreClient, event: Dict[str, Any]
) -> None:
    """The employer moved an application on. Core tells the person itself; here it changes what the
    application, the weekly report and the follow-up rules see."""
    data = event["data"]
    stage = "withdrawn" if event["type"] == "core.application.withdrawn" else str(data["status"])
    step = _step(event)
    if stage not in STAGES and step is None:
        return
    stmt = select(ApplicationSubmission).where(
        ApplicationSubmission.external_id == str(data["application_id"])
    )
    found = (await session.execute(stmt)).scalars().first()
    if found is None:  # an application the person made without Jooya
        return
    await lock_seeker(session, found.seeker_id)
    await session.refresh(found)
    package = await session.get(ApplicationPackage, found.package_id)
    opp = await session.get(Opportunity, package.opportunity_id) if package else None
    if not opp or not _belongs_to(event, str(data["application_id"]), opp):
        return
    if stage == "withdrawn":
        await _finish(session, found, opp, stage, event)
        return
    if found.external_status in ("withdrawn", "consent_revoked"):
        return
    before = found.next_step or {}
    # A status without a next step still advances the clock. Normalize offsets before comparing.
    happened = _timestamp(event.get("time"))
    last = await session.scalar(select(func.max(ActionLedger.details["core_time"].as_string())).where(
        ActionLedger.seeker_id == found.seeker_id,
        ActionLedger.target_id == str(found.id),
    ))
    if max(last or "", _timestamp(before.get("time"))) > happened:
        return
    planned = step is not None and _plan(step) != _plan(before)
    moved = stage in STAGES and found.external_status != stage
    if not planned and not moved:
        return
    found.next_step = step
    if moved:
        found.external_status = stage
        opp.status = OPPORTUNITY_STATUS.get(stage, opp.status)
    about_step = f"step_{step['kind']}_{step['state']}" if step and planned else None
    session.add(
        ActionLedger(
            seeker_id=found.seeker_id,
            actor="employer",
            action_type=about_step or f"application_{stage}",
            target_id=str(found.id),
            channel=found.channel,
            details={**about(opp), "source": str(data["product"]), "event_id": str(event["id"]), "core_time": happened},
        )
    )


async def alert_matched(session: AsyncSession, core: CoreClient, event: Dict[str, Any]) -> None:
    """An alert the person set in Jaryan found an opening: Jooya weighs it like any other. The
    event has ids only, so the opening is read from Jaryan's public page of it."""
    data = event["data"]
    seeker = await find_seeker(session, str(data["user_id"]))
    if seeker is None or seeker.criteria is None or hunting_paused(seeker):
        return
    job = await get_siblings().read("jaryan", f"/v1/jobs/{uuid.UUID(str(data['job_id']))}")
    if job is None or job.get("status") != "active":
        logger.info("Jaryan has no such open job", event_id=event["id"])
        return
    seeker = await lock_seeker(session, seeker.id)
    if seeker is None or seeker.criteria is None or hunting_paused(seeker):
        return
    posting = posting_from_jaryan(job)
    passed, _ = apply_hard_filters([posting], seeker.criteria, seeker.blocked_employers)
    if not passed or first_match(await rules_of(session, seeker), posting):
        return
    skills, roles = skills_of(seeker), seeker.criteria.target_roles
    posting["match"] = compute_match(skills, roles, posting).as_dict()
    opp, new = await record_opportunity(
        session,
        seeker,
        posting,
        compute_match_rationale(skills, roles, posting),
        source=JARYAN_SOURCE,
    )
    if new:
        await announce(session, seeker, opp)
        session.add(
            ActionLedger(
                seeker_id=seeker.id,
                actor="agent",
                action_type="alert_matched",
                target_id=str(opp.id),
                details={**about(opp), "source": "jaryan", "event_id": str(event["id"])},
            )
        )


async def nothing_to_do(session: AsyncSession, core: CoreClient, event: Dict[str, Any]) -> None:
    """Declared in the manifest, but without an effect here today:

    - ``core.entitlement.changed``: plans belong to organizations, a job seeker has none.
    - ``core.approval.decided``: Jooya asks the person on its own cards, never through Core.
    - ``vitrin.resume.exported``: the event names no person, and Core attaches the person's default
      résumé itself.
    """
    logger.info("Event has no effect in Jooya", type=event["type"], event_id=event["id"])


HANDLERS: Dict[str, Handler] = {
    "core.dsr.requested": dsr_requested,
    "core.user.deleted": user_deleted,
    "core.consent.revoked": consent_revoked,
    "core.application.status_changed": application_status_changed,
    "core.application.withdrawn": application_status_changed,
    "core.job.closed": job_closed,
    "jaryan.alert.matched": alert_matched,
    "jaryan.job.closed": job_closed,
    "core.entitlement.changed": nothing_to_do,
    "core.approval.decided": nothing_to_do,
    "vitrin.resume.exported": nothing_to_do,
}
