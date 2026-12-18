"""Scoring one posting the person found themselves: a pasted text, a job page or a job on Resana."""

import hashlib
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from jooya_api.models.blocked_employer import is_employer_blocked, is_unknown_employer
from jooya_api.models.seeker import Seeker
from jooya_api.services.seekers import (
    lock_seeker,
    refuse_if_not_onboarded,
    refuse_if_paused,
    skills_of,
)
from jooya_apply.adapters.assisted import (
    AssistedApplyAdapter,
    PersonalContactCheckResult,
    PersonalContactDetector,
)
from jooya_chat.forwarding.extractor import ForwardedMessageInfo, ForwardedPostExtractor
from py_common.core_client import CoreError
from py_common.errors import not_found, problem
from py_common.rates import spend
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_agent.hunt.retrieval import CORE_SOURCE, JobRetrievalAdapter
from jooya_agent.hunt.service import record_opportunity
from jooya_agent.hunt.url_parser import JobUrlParser
from jooya_agent.matching.explainer import compute_match, compute_match_rationale
from jooya_agent.models.opportunity import Opportunity


@dataclass
class Evaluation:
    posting: Dict[str, Any]
    source: str
    match_score: int
    strengths: List[str]
    gaps: List[str]
    contact: PersonalContactCheckResult
    recommended_channel: str
    blocked_employer: bool
    assisted_package: Optional[Dict[str, Any]] = None
    opportunity: Optional[Opportunity] = None


async def read_url(url: str, parser: Optional[JobUrlParser] = None) -> Dict[str, Any]:
    parsed, verdict = await (parser or JobUrlParser()).parse_url(url)
    if parsed is not None:
        return {**parsed.to_dict(), "url": url}
    detail = verdict.error_reason or "Could not extract job posting from URL."
    if verdict.tos_restricted:
        raise problem(422, "unsupported-source", "Unsupported Source", detail)
    if verdict.unreachable:
        raise problem(503, "source-unavailable", "Job Site Unavailable", detail)
    raise problem(400, "invalid-job-url", "Invalid Job URL", detail)


def read_text(
    text: str, *, platform: str, channel_source: Optional[str] = None, message_id: Optional[str] = None
) -> Dict[str, Any]:
    info = ForwardedMessageInfo(
        text=text,
        channel_source=channel_source,
        message_id=message_id,
        platform=platform,
        is_forwarded=True,
    )
    return ForwardedPostExtractor.parse_job_text(text, source_info=info).to_dict()


async def evaluate_posting(
    session: AsyncSession,
    seeker: Seeker,
    *,
    url: Optional[str] = None,
    text: Optional[str] = None,
    job_id: Optional[str] = None,
    platform: str = "web",
    channel_source: Optional[str] = None,
    message_id: Optional[str] = None,
    save: bool = True,
    parser: Optional[JobUrlParser] = None,
    adapter: Optional[JobRetrievalAdapter] = None,
) -> Evaluation:
    refuse_if_paused(seeker, hunting=True)
    criteria = refuse_if_not_onboarded(seeker)
    await spend(session, seeker.user_id, "page")  # commits: no lock is held while the page answers
    if job_id:
        try:
            posting = await (adapter or JobRetrievalAdapter()).fetch_job(job_id)
        except CoreError as exc:
            if exc.status == 404:
                raise not_found("Job") from exc
            raise
        posting["contacts"] = []
        source = CORE_SOURCE
    else:
        if url:
            posting = await read_url(url, parser)
        else:
            posting = read_text(
                text or "", platform=platform, channel_source=channel_source, message_id=message_id
            )
        source = posting["source"]
        ref = hashlib.sha256((url or text or "").strip().encode()).hexdigest()[:16]
        posting["id"] = f"ext_{ref}"
        if is_unknown_employer(posting["company_name"]):
            # two unnamed employers with the same job title are not one posting
            posting["cluster_key"] = f"clk_{ref}"

    score, strengths, gaps = compute_match_rationale(
        skills_of(seeker), criteria.target_roles, posting
    )
    posting["match"] = compute_match(skills_of(seeker), criteria.target_roles, posting).as_dict()
    contacts = posting["contacts"]
    contact = PersonalContactDetector.analyze_contacts(contacts, text=posting.get("raw_text"))
    in_core = source == CORE_SOURCE and bool(posting.get("org_id"))
    result = Evaluation(
        posting=posting,
        source=source,
        match_score=score,
        strengths=strengths,
        gaps=gaps,
        contact=contact,
        recommended_channel="resana_apply" if in_core else "assisted",
        blocked_employer=is_employer_blocked(
            seeker.blocked_employers,
            posting["company_name"],
            posting.get("company_domain"),
            posting.get("org_id"),
        ),
    )
    target = contact.primary_personal_contact or (contacts[0] if contacts else None)
    if target and not in_core:
        kind = next((c.contact_type for c in contact.contacts if c.value == target), "url")
        result.assisted_package = AssistedApplyAdapter.assemble_package(
            title=posting["title"],
            company_name=posting["company_name"],
            contact_target=target,
            contact_type=kind,
        ).to_dict()

    if save and not result.blocked_employer:
        locked = await lock_seeker(session, seeker.id)
        if locked is None:
            raise not_found("Seeker")
        result.opportunity, _ = await record_opportunity(
            session, locked, posting, (score, strengths, gaps), source=source
        )
    return result
