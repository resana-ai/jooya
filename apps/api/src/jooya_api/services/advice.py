"""Next steps for the person, computed from their own rows. No model is involved, and nobody is scored.

Each piece of advice names one thing to do, the row it rests on and when that row was written. What the
person called not useful stays hidden (``Seeker.hidden_advice``).
"""

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from jooya_agent.models.hunt_run import HuntRun
from jooya_agent.models.opportunity import Opportunity
from jooya_apply.followup.scheduler import TERMINAL_EXTERNAL_STATUSES
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.fact import UserFact
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from py_common.db.session import aware, utcnow
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_api.models.criteria import HuntCriteria
from jooya_api.models.rule import SeekerRule
from jooya_api.models.seeker import Seeker

SHOWN = 4
REMEMBERED = 200  # hidden advice kept per person, newest last
WAITING = timedelta(days=2)  # a letter waits this long before Jooya mentions it
EMPTY_RUNS = 3  # searches in a row without an opening
FEW_FACTS = 3
ORDER = ("offer", "interview", "send", "followup")


@dataclass
class Advice:
    """``at``: when the row it rests on was written, or the time that row names."""

    kind: str
    key: str
    at: Optional[datetime] = None
    title: Optional[str] = None
    company: Optional[str] = None
    detail: Optional[str] = None
    count: Optional[int] = None
    target_id: Optional[uuid.UUID] = None


def _time(value: Any) -> Optional[datetime]:
    return aware(datetime.fromisoformat(str(value).replace("Z", "+00:00"))) if value else None


def on_application(
    seeker: Seeker, sub: ApplicationSubmission, opp: Opportunity, now: datetime
) -> List[Advice]:
    """What an application asks for next: an answer, a preparation, sending it, or a question."""
    about: Dict[str, Any] = {"title": opp.title, "company": opp.company_name, "target_id": sub.id}
    found: List[Advice] = []
    step = sub.next_step or {}
    at = _time(step.get("at"))
    if step.get("kind") == "offer" and (at is None or at > now):
        found.append(Advice("offer", f"offer:{sub.id}", at, **about))
    elif step.get("kind") == "interview" and step.get("state") != "cancelled" and at and at > now:
        found.append(Advice("interview", f"interview:{sub.id}:{step['at']}", at, **about))
    if sub.status == "awaiting_user":
        found.append(Advice("send", f"send:{sub.id}", aware(sub.approved_at), **about))
    sent = aware(sub.submitted_at)
    if (
        sub.status == "submitted"
        and sent is not None
        and 0 < seeker.followup_days <= (now - sent).days
        and sub.followup_status is None
        and (sub.external_status or "") not in TERMINAL_EXTERNAL_STATUSES
        and seeker.status == "active"
    ):
        found.append(Advice("followup", f"followup:{sub.id}", sent, count=(now - sent).days, **about))
    return found


async def _applications(
    session: AsyncSession, seeker: Seeker, now: datetime, submission_id: Optional[uuid.UUID] = None
) -> List[Advice]:
    stmt = (
        select(ApplicationSubmission, Opportunity)
        .join(ApplicationPackage, ApplicationPackage.id == ApplicationSubmission.package_id)
        .join(Opportunity, Opportunity.id == ApplicationPackage.opportunity_id)
        .where(
            ApplicationSubmission.seeker_id == seeker.id,
            ApplicationSubmission.status.in_(("awaiting_user", "submitted")),
        )
        .order_by(ApplicationSubmission.created_at.desc())
        .limit(100)
    )
    if submission_id:
        stmt = stmt.where(ApplicationSubmission.id == submission_id)
    rows = (await session.execute(stmt)).all()
    found = [advice for sub, opp in rows for advice in on_application(seeker, sub, opp, now)]
    return sorted(found, key=lambda a: (ORDER.index(a.kind), a.at or now))


async def _letters(session: AsyncSession, seeker: Seeker, now: datetime) -> List[Advice]:
    stmt = (
        select(ApprovalCard, Opportunity)
        .join(ApplicationPackage, ApplicationPackage.id == ApprovalCard.package_id)
        .join(Opportunity, Opportunity.id == ApplicationPackage.opportunity_id)
        .where(
            ApprovalCard.seeker_id == seeker.id,
            ApprovalCard.decision == "pending",
            ApprovalCard.created_at <= now - WAITING,
        )
        .order_by(ApprovalCard.created_at)
        .limit(1)
    )
    return [
        Advice(
            "letter",
            f"letter:{card.id}",
            aware(card.created_at),
            title=opp.title,
            company=opp.company_name,
            target_id=card.id,
        )
        for card, opp in (await session.execute(stmt)).all()
    ]


async def _empty_searches(session: AsyncSession, seeker: Seeker) -> List[Advice]:
    """A search that found nothing several times in a row, and the wish that ruled out the most."""
    searches = select(HuntCriteria).where(
        HuntCriteria.seeker_id == seeker.id, HuntCriteria.is_active.is_(True)
    )
    found: List[Advice] = []
    for search in (await session.execute(searches)).scalars().all():
        stmt = (
            select(HuntRun)
            .where(HuntRun.criteria_id == search.id, HuntRun.status == "completed")
            .order_by(HuntRun.created_at.desc())
            .limit(EMPTY_RUNS)
        )
        runs = (await session.execute(stmt)).scalars().all()
        if len(runs) < EMPTY_RUNS or any(run.opportunities_found for run in runs):
            continue
        out: Counter[str] = Counter()
        for run in runs:
            for step in run.steps or []:
                if step.get("kind") == "skipped" and step.get("rule"):
                    out[str(step["rule"])] += int(step["count"])
        rule, count = out.most_common(1)[0] if out else (None, None)
        found.append(
            Advice(
                "empty_search",
                f"empty_search:{search.id}:{search.version}",
                aware(runs[0].created_at),
                title=search.name,
                detail=rule,
                count=count,
                target_id=search.id,
            )
        )
    return found


async def _profile(session: AsyncSession, seeker: Seeker) -> List[Advice]:
    found: List[Advice] = []
    stmt = select(func.count(), func.max(SeekerRule.created_at)).where(
        SeekerRule.seeker_id == seeker.id, SeekerRule.status == "proposed"
    )
    rules, latest = (await session.execute(stmt)).one()
    if rules:
        stamp = aware(latest)
        found.append(Advice("rules", f"rules:{stamp.isoformat() if stamp else ''}", stamp, count=rules))
    known = select(func.count()).select_from(UserFact).where(UserFact.user_id == seeker.user_id)
    facts = await session.scalar(known) or 0
    if facts < FEW_FACTS:
        found.append(Advice("facts", "facts", count=facts))
    return found


def on_opportunity(seeker: Seeker, opp: Opportunity) -> List[Advice]:
    """One opening: say something the posting asks for, ask about the pay, or write the letter."""
    if opp.status not in ("discovered", "saved"):
        return []
    about: Dict[str, Any] = {"title": opp.title, "company": opp.company_name, "target_id": opp.id}
    evidence = opp.evidence or []
    missing = [str(m) for m in ((opp.raw_posting or {}).get("match") or {}).get("missing") or []]
    found: List[Advice] = []
    if missing:
        names = "، ".join(missing[:3])
        found.append(Advice("missing", f"missing:{opp.id}", detail=names, count=len(missing), **about))
    if any(e.get("about") == "no_pay" for e in evidence):
        found.append(Advice("ask_pay", f"ask_pay:{opp.id}", **about))
    quote = next((e["quote"] for e in evidence if e.get("side") == "for" and e.get("quote")), None)
    if quote and seeker.status == "active":
        found.append(Advice("prepare", f"prepare:{opp.id}", detail=quote, **about))
    return found


async def advice_for(
    session: AsyncSession,
    seeker: Seeker,
    *,
    opportunity: Optional[Opportunity] = None,
    submission_id: Optional[uuid.UUID] = None,
    now: Optional[datetime] = None,
) -> List[Advice]:
    now = now or utcnow()
    if opportunity is not None:
        found = on_opportunity(seeker, opportunity)
    elif submission_id is not None:
        found = await _applications(session, seeker, now, submission_id)
    else:
        found = await _applications(session, seeker, now)
        found += await _letters(session, seeker, now)
        found += await _profile(session, seeker)
        found += await _empty_searches(session, seeker)
    hidden = set(seeker.hidden_advice or [])
    return [advice for advice in found if advice.key not in hidden][:SHOWN]


def hide(seeker: Seeker, key: str) -> None:
    kept = [k for k in seeker.hidden_advice or [] if k != key]
    seeker.hidden_advice = [*kept, key][-REMEMBERED:]
