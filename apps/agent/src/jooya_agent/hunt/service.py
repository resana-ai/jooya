"""One job hunt, the same for the button, the daily worker and the MCP tool."""

import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

from jooya_api.models.blocked_employer import BlockedEmployer
from jooya_api.models.criteria import HuntCriteria
from jooya_api.models.rule import SeekerRule
from jooya_api.models.seeker import Seeker
from jooya_api.services.seekers import (
    lock_seeker,
    refuse_if_not_onboarded,
    refuse_if_paused,
    skills_of,
)
from py_common.db.session import aware, utcnow
from py_common.errors import not_found, problem
from py_common.events.outbox import emit_outbox_event
from py_common.links import web_address
from py_common.rates import spend
from py_common.tehran import midnight
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_agent.hunt.dedup import compute_cluster_key, deduplicate_postings
from jooya_agent.hunt.filters import apply_hard_filters
from jooya_agent.hunt.retrieval import CORE_SOURCE, JobRetrievalAdapter
from jooya_agent.hunt.rules import first_match, rules_of
from jooya_agent.matching.evidence import find_evidence
from jooya_agent.matching.explainer import compute_match, compute_match_rationale
from jooya_agent.models.hunt_run import HuntRun
from jooya_agent.models.opportunity import Opportunity

UNDONE = "run_undone"  # why an opening of a search the person took back is out of sight
Rationale = Tuple[int, List[str], List[str]]


@dataclass
class Sifted:
    """What a search leaves of the postings it saw, and what it did to get there."""

    kept: List[Tuple[Dict[str, Any], Rationale]]
    steps: List[Dict[str, Any]]
    blocked: int


@dataclass
class HuntOutcome:
    run: HuntRun
    matches: List[Opportunity] = field(default_factory=list)
    created: List[Opportunity] = field(default_factory=list)


def clip(value: Any, length: int) -> Optional[str]:
    return str(value)[:length] if value else None


async def record_opportunity(
    session: AsyncSession,
    seeker: Seeker,
    posting: Dict[str, Any],
    rationale: Rationale,
    *,
    source: str,
    run: Optional[HuntRun] = None,
) -> Tuple[Opportunity, bool]:
    """Keep one row per seeker and job. Returns it and whether it is new. ``seeker`` is locked."""
    key = posting.get("cluster_key") or compute_cluster_key(
        company_name=posting.get("company_name") or "",
        title=posting.get("title") or "",
        city=posting.get("city"),
    )
    stmt = select(Opportunity).where(
        Opportunity.seeker_id == seeker.id, Opportunity.cluster_key == key
    )
    existing = (await session.execute(stmt)).scalars().first()
    if existing is not None:
        if existing.status != "dismissed" or existing.dismiss_reason != UNDONE or run is None:
            return existing, False
        existing.status, existing.dismiss_reason, existing.hunt_run_id = "discovered", None, run.id
        return existing, True
    score, strengths, gaps = rationale
    url = web_address(posting.get("url"))
    opp = Opportunity(
        seeker_id=seeker.id,
        job_posting_id=clip(posting.get("id"), 128) or key,
        org_id=posting.get("org_id"),
        job_url=url,
        cluster_key=key,
        title=clip(posting.get("title"), 255) or "",
        company_name=clip(posting.get("company_name"), 255) or "",
        company_domain=clip(posting.get("company_domain"), 128),
        city=clip(posting.get("city"), 64),
        remote_type=posting.get("remote_type") or "any",
        salary_floor=posting.get("salary_amount"),
        salary_currency="IRR",
        match_score=score,
        strengths=strengths,
        gaps=gaps,
        status="discovered",
        source=source[:64],
        hunt_run_id=run.id if run else None,
        evidence=find_evidence(posting),
        raw_posting={**posting, "url": url},
    )
    session.add(opp)
    await session.flush()
    return opp, True


async def announce(session: AsyncSession, seeker: Seeker, opp: Opportunity) -> None:
    """Tell Core that Jooya found something while the person was away. Core decides, by the person's own
    notice settings, whether and where that becomes a message. Ids only."""
    await emit_outbox_event(
        session,
        "jooya.match.found",
        "opportunity",
        str(opp.id),
        {
            "opportunity_id": str(opp.id),
            "user_id": seeker.user_id,
            "search_run_id": str(opp.hunt_run_id) if opp.hunt_run_id else None,
        },
    )


def sift(
    postings: List[Dict[str, Any]],
    criteria: HuntCriteria,
    blocked: List[BlockedEmployer],
    rules: Sequence[SeekerRule],
    skills: List[str],
) -> Sifted:
    """Filters, the person's own rules, duplicates and the lowest fit, in that order. It reads and
    writes nothing, so a trial run is the same work as a real one."""
    passed, stopped = apply_hard_filters(postings, criteria, blocked)
    allowed, by_rule = [], Counter[Tuple[str, str]]()
    for posting in passed:
        rule = first_match(rules, posting)
        if rule is None:
            allowed.append(posting)
        else:
            by_rule[(rule.kind, rule.value)] += 1
    distinct, roles, weak = deduplicate_postings(allowed), criteria.target_roles, 0
    kept = []
    for posting in distinct:
        rationale = compute_match_rationale(skills, roles, posting)
        if rationale[0] < criteria.min_match_score:
            weak += 1
            continue
        posting["match"] = compute_match(skills, roles, posting).as_dict()
        kept.append((posting, rationale))
    kept.sort(key=lambda item: item[1][0], reverse=True)
    limits = {"pay": criteria.min_salary, "age": criteria.max_age_days}
    steps: List[Dict[str, Any]] = [
        *({"kind": "skipped", "rule": k, "count": n, "limit": limits.get(k)} for k, n in stopped.items()),
        *(
            {"kind": "skipped", "rule": f"own_{kind}", "query": value, "count": n}
            for (kind, value), n in by_rule.items()
        ),
        {"kind": "repeated", "count": len(allowed) - len(distinct)},
        {"kind": "skipped", "rule": "score", "count": weak, "limit": criteria.min_match_score},
    ]
    return Sifted(kept, [step for step in steps if step["count"]], stopped["blocked"])


async def search_of(
    session: AsyncSession, seeker: Seeker, criteria_id: Optional[uuid.UUID]
) -> HuntCriteria:
    """One of the person's searches; the main one when none is named."""
    if criteria_id is None:
        return refuse_if_not_onboarded(seeker)
    stmt = (
        select(HuntCriteria)
        .where(HuntCriteria.id == criteria_id, HuntCriteria.seeker_id == seeker.id)
        .execution_options(populate_existing=True)
    )
    criteria = (await session.execute(stmt)).scalars().first()
    if criteria is None:
        raise not_found("Search")
    return criteria


async def room_today(
    session: AsyncSession, criteria: HuntCriteria, now: datetime
) -> Optional[int]:
    """How many more new openings this search may bring today; None: as many as there are."""
    if criteria.daily_limit is None:
        return None
    stmt = select(func.coalesce(func.sum(HuntRun.opportunities_found), 0)).where(
        HuntRun.criteria_id == criteria.id, HuntRun.created_at >= midnight(now)
    )
    return max(criteria.daily_limit - int((await session.execute(stmt)).scalar_one()), 0)


async def ran_today(session: AsyncSession, criteria: HuntCriteria, run_type: str) -> bool:
    """Two workers may take the same search; the one that comes second leaves it."""
    stmt = select(HuntRun.id).where(
        HuntRun.criteria_id == criteria.id,
        HuntRun.run_type == run_type,
        HuntRun.status != "failed",
        HuntRun.created_at >= midnight(utcnow()),
    )
    return (await session.execute(stmt.limit(1))).first() is not None


async def run_hunt(
    session: AsyncSession,
    seeker: Seeker,
    *,
    adapter: Optional[JobRetrievalAdapter] = None,
    run_type: str = "on_demand",
    criteria_id: Optional[uuid.UUID] = None,
) -> HuntOutcome:
    """Search Core, filter, deduplicate, score and save. Raises ``CoreError`` if Core cannot answer."""
    refuse_if_paused(seeker, hunting=True)
    criteria = await search_of(session, seeker, criteria_id)
    if run_type == "on_demand":
        await spend(session, seeker.user_id, "search")
    await session.commit()  # hold no connection while Core answers
    start = time.monotonic()
    adapter = adapter or JobRetrievalAdapter()
    postings = await adapter.fetch_candidate_postings(criteria.target_roles)

    # The search took a while: read the profile again under its lock before writing anything.
    locked = await lock_seeker(session, seeker.id)
    if locked is None:
        raise LookupError("seeker was erased during the hunt")
    refuse_if_paused(locked, hunting=True)
    criteria = await search_of(session, locked, criteria_id)
    if run_type != "on_demand" and await ran_today(session, criteria, run_type):
        raise problem(409, "already-searched", "Already Searched", "Another worker did this search.")
    result = sift(
        postings, criteria, locked.blocked_employers, await rules_of(session, locked), skills_of(locked)
    )
    room = await room_today(session, criteria, utcnow())
    outcome = HuntOutcome(
        run=HuntRun(
            seeker_id=locked.id,
            run_type=run_type,
            criteria_id=criteria.id,
            search_name=criteria.name,
            postings_evaluated=len(postings),
            blocked_filtered=result.blocked,
            opportunities_found=0,
            status="completed",
        )
    )
    session.add(outcome.run)
    await session.flush()  # the openings point to it
    held = 0
    for posting, rationale in result.kept:
        if room is not None and len(outcome.created) >= room and not await known(session, locked, posting):
            held += 1
            continue
        opp, new = await record_opportunity(
            session, locked, posting, rationale, source=CORE_SOURCE, run=outcome.run
        )
        if opp.status in ("dismissed", "closed"):
            continue
        outcome.matches.append(opp)
        if new:
            outcome.created.append(opp)
    outcome.run.opportunities_found = len(outcome.created)
    limit = {"kind": "skipped", "rule": "limit", "count": held, "limit": criteria.daily_limit}
    outcome.run.steps = [
        *adapter.asked,
        *result.steps,
        *([limit] if held else []),
        {"kind": "kept", "count": len(outcome.matches)},
    ]
    outcome.run.duration_ms = int((time.monotonic() - start) * 1000)
    await session.flush()
    return outcome


async def known(session: AsyncSession, seeker: Seeker, posting: Dict[str, Any]) -> bool:
    stmt = select(Opportunity.id).where(
        Opportunity.seeker_id == seeker.id, Opportunity.cluster_key == posting["cluster_key"]
    )
    return (await session.execute(stmt)).scalars().first() is not None


def failed_run(seeker: Seeker, run_type: str, criteria: Optional[HuntCriteria] = None) -> HuntRun:
    """The record of a hunt that found nothing because Core did not answer."""
    return HuntRun(
        seeker_id=seeker.id,
        run_type=run_type,
        status="failed",
        criteria_id=criteria.id if criteria else None,
        search_name=criteria.name if criteria else None,
    )


# --- trying it out -----------------------------------------------------------

WEEK = timedelta(days=7)


@dataclass
class Trial:
    """What a search or a rule would have done with last week's postings. Nothing was saved."""

    looked: int
    kept: List[Tuple[Dict[str, Any], Rationale]]
    left_out: List[Dict[str, Any]]  # what the rule on trial takes away
    steps: List[Dict[str, Any]]


def posted_since(posting: Dict[str, Any], since: datetime) -> bool:
    try:
        when = aware(datetime.fromisoformat(str(posting.get("posted_at") or "").replace("Z", "+00:00")))
    except ValueError:
        return False
    return when is not None and when >= since


async def try_out(
    session: AsyncSession,
    seeker: Seeker,
    *,
    criteria: HuntCriteria,
    rule: Optional[SeekerRule] = None,
    adapter: Optional[JobRetrievalAdapter] = None,
    now: Optional[datetime] = None,
) -> Trial:
    """Ask Core for the openings of the last seven days and sift them, with and without ``rule``."""
    adapter = adapter or JobRetrievalAdapter()
    since = (now or utcnow()) - WEEK
    rules = await rules_of(session, seeker)
    blocked, skills = list(seeker.blocked_employers), skills_of(seeker)
    await spend(session, seeker.user_id, "search")
    found = await adapter.fetch_candidate_postings(criteria.target_roles)
    postings = [p for p in found if posted_since(p, since)]
    others = [r for r in rules if rule is None or r.id != rule.id]
    result = sift(postings, criteria, blocked, others, skills)
    kept, left_out = result.kept, []
    if rule is not None:
        left_out = [posting for posting, _ in kept if first_match([rule], posting)]
        kept = [item for item in kept if not first_match([rule], item[0])]
    return Trial(len(postings), kept, left_out, [*adapter.asked, *result.steps])


# --- taking a search back ----------------------------------------------------

UNTOUCHED = ("discovered", "preparing")


async def own_run(
    session: AsyncSession, seeker: Seeker, run_id: uuid.UUID, *, lock: bool = False
) -> HuntRun:
    stmt = select(HuntRun).where(HuntRun.id == run_id, HuntRun.seeker_id == seeker.id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    run = (await session.execute(stmt)).scalars().first()
    if run is None:
        raise not_found("Search")
    return run


async def openings_of(session: AsyncSession, run: HuntRun) -> List[Opportunity]:
    stmt = select(Opportunity).where(Opportunity.hunt_run_id == run.id)
    stmt = stmt.order_by(Opportunity.match_score.desc(), Opportunity.created_at)
    return list((await session.execute(stmt)).scalars().all())
