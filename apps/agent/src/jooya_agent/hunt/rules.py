"""The person's own reasons to leave an opening out, and what their decisions suggest.

A rule is a kind and a value, so the pages can say it in plain words in either language and nothing is
hidden in a score. What a posting does not say never matches a rule about it, except ``no_pay``."""

import re
from collections import Counter, defaultdict
from datetime import timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from jooya_api.models.blocked_employer import is_unknown_employer, normalize_employer_name
from jooya_api.models.rule import SeekerRule
from jooya_api.models.seeker import Seeker
from py_common.db.session import utcnow
from py_common.errors import problem
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_agent.hunt.dedup import normalize_title
from jooya_agent.models.opportunity import Opportunity

KINDS = ("no_pay", "pay_below", "title_has", "text_has", "company", "city", "mode")
MODES = ("remote", "hybrid", "on_site")
MAX_RULES = 40
LOOK_BACK = timedelta(days=60)
ENOUGH = 3  # dismissals that make a habit; two are enough for one and the same employer


def clean_rule(kind: str, value: str) -> str:
    """The value as it is kept, or a refusal the form can show."""
    value = " ".join(value.split())
    ok = {
        "no_pay": True,
        "pay_below": value.isdecimal() and 0 < int(value) <= 10**12,  # rials a month
        "mode": value in MODES,
        "company": bool(normalize_employer_name(value)),
    }.get(kind, 2 <= len(value) <= 120)
    if kind not in KINDS or not ok:
        raise problem(422, "invalid-rule", "Invalid Rule", "This rule needs a different value.")
    return "" if kind == "no_pay" else value[:120]


def _has(text: str, words: str) -> bool:
    return f" {normalize_title(words)} " in f" {normalize_title(text)} "


def matches(kind: str, value: str, posting: Dict[str, Any]) -> bool:
    low, high = posting.get("salary_amount"), posting.get("salary_max")
    if kind == "no_pay":
        return not low and not high
    if kind == "pay_below":
        return bool(high or low) and int(high or low or 0) < int(value)
    if kind == "title_has":
        return _has(posting.get("title") or "", value)
    if kind == "text_has":
        return _has(f"{posting.get('title') or ''} {posting.get('description') or ''}", value)
    if kind == "company":
        return normalize_employer_name(posting.get("company_name") or "") == normalize_employer_name(value)
    if kind == "city":
        return normalize_title(posting.get("city") or "") == normalize_title(value)
    return kind == "mode" and posting.get("remote_type") == value


def first_match(rules: Iterable[SeekerRule], posting: Dict[str, Any]) -> Optional[SeekerRule]:
    return next((r for r in rules if matches(r.kind, r.value, posting)), None)


async def rules_of(
    session: AsyncSession, seeker: Seeker, statuses: Sequence[str] = ("active",)
) -> List[SeekerRule]:
    stmt = select(SeekerRule).where(
        SeekerRule.seeker_id == seeker.id, SeekerRule.status.in_(statuses)
    )
    return list((await session.execute(stmt.order_by(SeekerRule.created_at))).scalars().all())


def habits(
    dismissed: Sequence[Opportunity], liked_titles: Sequence[str], roles: Sequence[str]
) -> List[Tuple[str, str, List[Opportunity]]]:
    """Rules the reasons of the dismissed openings point to: kind, value and the openings."""
    by: Dict[str, List[Opportunity]] = defaultdict(list)
    for opp in dismissed:
        by[opp.dismiss_reason or ""].append(opp)
    found: List[Tuple[str, str, List[Opportunity]]] = []

    silent = [o for o in by["low_salary"] if not o.salary_floor and not o.raw_posting.get("salary_max")]
    if len(silent) >= ENOUGH:
        found.append(("no_pay", "", silent))
    paid = [
        (int(o.raw_posting.get("salary_max") or o.salary_floor or 0), o)
        for o in by["low_salary"]
        if o.raw_posting.get("salary_max") or o.salary_floor
    ]
    if len(paid) >= ENOUGH:  # "less than" the best pay they still found too low
        found.append(("pay_below", str(max(pay for pay, _ in paid) + 1), [o for _, o in paid]))

    def common(kind: str, reason: str, value_of: Any, enough: int = ENOUGH) -> None:
        groups: Dict[str, List[Opportunity]] = defaultdict(list)
        for opp in by[reason]:
            if value := value_of(opp):
                groups[value].append(opp)
        for value, opps in groups.items():
            if len(opps) >= enough:
                found.append((kind, value, opps))

    common("city", "wrong_place", lambda o: o.city)
    common("mode", "wrong_place", lambda o: o.remote_type if o.remote_type == "on_site" else None)
    common(
        "company",
        "employer",
        lambda o: None if is_unknown_employer(o.company_name) else o.company_name,
        enough=2,
    )
    wanted = {w for text in (*roles, *liked_titles) for w in normalize_title(text).split()}
    words = Counter(
        w
        for o in by["wrong_role"]
        for w in set(re.findall(r"[^\W\d_]{3,}", normalize_title(o.title))) - wanted
    )
    for word, count in words.most_common(1):
        if count >= ENOUGH:
            found.append(("title_has", word, [o for o in by["wrong_role"] if _has(o.title, word)]))
    return found


async def learn(session: AsyncSession, seeker: Seeker) -> List[SeekerRule]:
    """Propose the rules the last decisions point to. A rule the person has, or removed, stays as it
    is. ``seeker`` is locked."""
    stmt = select(Opportunity).where(
        Opportunity.seeker_id == seeker.id, Opportunity.updated_at >= utcnow() - LOOK_BACK
    )
    openings = (await session.execute(stmt)).scalars().all()
    dismissed = [o for o in openings if o.status == "dismissed"]
    liked = [o.title for o in openings if o.status in ("saved", "preparing", "submitted")]
    roles = seeker.criteria.target_roles if seeker.criteria else []
    stmt_known = select(SeekerRule).where(SeekerRule.seeker_id == seeker.id)
    known = {(r.kind, r.value): r for r in (await session.execute(stmt_known)).scalars()}
    pay = [r for r in known.values() if r.kind == "pay_below" and r.status != "declined"]
    proposed = []
    for kind, value, opps in habits(dismissed, liked, roles):
        if (kind, value) in known or (kind == "pay_below" and pay) or len(known) >= MAX_RULES:
            continue
        rule = SeekerRule(
            seeker_id=seeker.id,
            kind=kind,
            value=value[:120],
            origin="learned",
            status="proposed",
            because=[
                {"id": str(o.id), "title": o.title, "company_name": o.company_name} for o in opps[:10]
            ],
        )
        session.add(rule)
        proposed.append(rule)
    await session.flush()
    return proposed
