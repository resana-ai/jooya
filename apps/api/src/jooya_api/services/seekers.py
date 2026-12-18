"""The signed-in person's Jooya profile. Every lookup starts from the token's subject."""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from jooya_apply.models.fact import UserFact
from py_common.core_auth import Principal
from py_common.db.session import aware, utcnow
from py_common.errors import JooyaException, problem
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.blocked_employer import BlockedEmployer, normalize_employer_name
from jooya_api.models.criteria import HuntCriteria
from jooya_api.models.seeker import Seeker

AUTONOMY_SCOPE = "jooya.autonomy:write"
AUTONOMY_LEVELS = ("act_with_approval", "autonomous_within_limits")
PROFILE_SKILL = "chat_intake"  # UserFact.source for skills the person gave during onboarding


def seeker_missing() -> JooyaException:
    return problem(
        404,
        "seeker-not-found",
        "Seeker Profile Not Found",
        "No Jooya profile exists for you yet. Please complete onboarding.",
    )


def settle_pause(seeker: Seeker, now: Optional[datetime] = None) -> None:
    """A pause with an end time ends by itself. What it cancelled stays cancelled."""
    until = aware(seeker.paused_until)
    if seeker.status == "paused" and until is not None and until <= (now or utcnow()):
        seeker.status, seeker.pause_scope, seeker.paused_until = "active", None, None


async def end_lapsed_pauses(session: AsyncSession, now: Optional[datetime] = None) -> None:
    await session.execute(
        update(Seeker)
        .where(Seeker.status == "paused", Seeker.paused_until <= (now or utcnow()))
        .values(status="active", pause_scope=None, paused_until=None)
        .execution_options(synchronize_session="fetch")
    )


async def find_seeker(session: AsyncSession, user_id: str, *, lock: bool = False) -> Optional[Seeker]:
    stmt = select(Seeker).where(Seeker.user_id == user_id)
    if lock:
        # the row lock serialises sending, pausing, approving and erasing for one person
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    seeker = (await session.execute(stmt)).scalars().first()
    if seeker is not None:
        settle_pause(seeker)
    return seeker


async def require_seeker(session: AsyncSession, user_id: str, *, lock: bool = False) -> Seeker:
    seeker = await find_seeker(session, user_id, lock=lock)
    if seeker is None:
        raise seeker_missing()
    return seeker


async def lock_seeker(session: AsyncSession, seeker_id: uuid.UUID) -> Optional[Seeker]:
    stmt = (
        select(Seeker)
        .where(Seeker.id == seeker_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    seeker = (await session.execute(stmt)).scalars().first()
    if seeker is not None:
        settle_pause(seeker)
    return seeker


def hunting_paused(seeker: Seeker) -> bool:
    """A pause of outgoing work only leaves the search on."""
    return seeker.status == "paused" and seeker.pause_scope != "outward"


def refuse_if_paused(seeker: Seeker, *, hunting: bool = False) -> None:
    if seeker.status != "paused" or (hunting and seeker.pause_scope == "outward"):
        return
    raise problem(423, "jooya-paused", "Jooya Is Paused", "Resume Jooya before asking it to work.")


def refuse_if_not_onboarded(seeker: Seeker) -> HuntCriteria:
    if seeker.criteria is None or not seeker.criteria.target_roles:
        raise problem(
            409, "onboarding-required", "Onboarding Required", "Tell Jooya which roles you want first."
        )
    return seeker.criteria


def skills_of(seeker: Seeker) -> List[str]:
    return [str(s) for s in (seeker.intake_state or {}).get("skills", [])]


def check_autonomy(principal: Principal, current: str, wanted: str) -> None:
    """Only the person, in their own session and with the autonomy scope, may change the level."""
    if wanted == current:
        return
    if not principal.is_human or AUTONOMY_SCOPE not in principal.scopes:
        raise problem(
            403,
            "autonomy-change-forbidden",
            "Autonomy Change Forbidden",
            f"Only you can change what Jooya may do alone, with the scope {AUTONOMY_SCOPE}.",
        )


async def sync_skill_facts(session: AsyncSession, user_id: str, skills: List[str]) -> None:
    """The skills the person typed are facts they stated; keep exactly the current list."""
    stmt = select(UserFact).where(
        UserFact.user_id == user_id, UserFact.category == "skill", UserFact.source == PROFILE_SKILL
    )
    known = {f.content: f for f in (await session.execute(stmt)).scalars()}
    for content, fact in known.items():
        if content not in skills:
            await session.delete(fact)
    for skill in dict.fromkeys(skills):
        if skill not in known:
            session.add(
                UserFact(user_id=user_id, category="skill", content=skill, source=PROFILE_SKILL)
            )


async def save_profile(
    session: AsyncSession, principal: Principal, data: Dict[str, Any], *, channel: str
) -> Seeker:
    """Create or update the profile. A paused person stays paused."""
    seeker = await find_seeker(session, principal.sub, lock=True)
    current = seeker.autonomy_level if seeker else AUTONOMY_LEVELS[0]
    check_autonomy(principal, current, data["autonomy_level"])

    skills = [s.strip() for s in data["skills"] if s.strip()]
    if seeker is None:
        seeker = Seeker(user_id=principal.sub, status="active", intake_state={})
        session.add(seeker)
    elif seeker.status == "onboarding":
        seeker.status = "active"
    seeker.autonomy_level = data["autonomy_level"]
    seeker.daily_cap = data["daily_cap"]
    seeker.primary_channel = data["primary_channel"]
    seeker.intake_step = 8
    seeker.intake_state = {"skills": skills}
    await session.flush()
    await sync_skill_facts(session, principal.sub, skills)
    await save_criteria(session, seeker, data)
    for item in data["blocked_employers"]:
        await block_employer(session, seeker, item)
    session.add(
        ActionLedger(
            seeker_id=seeker.id,
            actor="user" if principal.is_human else "agent",
            action_type="profile_saved",
            target_id=str(seeker.id),
            channel=channel,
            details={"autonomy_level": seeker.autonomy_level, "daily_cap": seeker.daily_cap},
        )
    )
    await session.flush()
    await session.refresh(seeker)
    return seeker


async def save_criteria(session: AsyncSession, seeker: Seeker, data: Dict[str, Any]) -> HuntCriteria:
    stmt = select(HuntCriteria).where(HuntCriteria.seeker_id == seeker.id, HuntCriteria.is_main)
    criteria = (await session.execute(stmt)).scalars().first()
    if criteria is None:
        criteria = HuntCriteria(seeker_id=seeker.id, version=0, is_active=True)
        session.add(criteria)
    salary, currency = data.get("min_salary"), data.get("salary_currency", "IRR")
    if salary is not None and currency == "IRT":
        salary *= 10  # postings carry rials, so the floor is kept in rials too
    criteria.target_roles = data["target_roles"]
    criteria.min_salary = salary
    criteria.salary_currency = "IRR"
    criteria.cities = data["cities"]
    criteria.remote_preference = data["remote_preference"]
    if "min_match_score" in data:
        criteria.min_match_score = data["min_match_score"]
    for name in ("contract_types", "levels", "max_age_days"):
        if name in data:
            setattr(criteria, name, data[name])
    criteria.version += 1
    await session.flush()
    return criteria


async def block_employer(session: AsyncSession, seeker: Seeker, data: Dict[str, Any]) -> BlockedEmployer:
    """Add an employer to the blocklist once, and stop anything still waiting to go to them."""
    from jooya_apply.service import cancel_for_blocked_employer

    normalized = normalize_employer_name(data["employer_name"])
    stmt = select(BlockedEmployer).where(
        BlockedEmployer.seeker_id == seeker.id, BlockedEmployer.normalized_name == normalized
    )
    blocked = (await session.execute(stmt)).scalars().first()
    if blocked is None:
        blocked = BlockedEmployer(
            seeker_id=seeker.id,
            employer_name=data["employer_name"],
            normalized_name=normalized,
            domains=[],
        )
        session.add(blocked)
    blocked.domains = sorted({*(blocked.domains or []), *data.get("domains", [])})
    blocked.core_company_id = data.get("core_company_id") or blocked.core_company_id
    blocked.is_current_employer = bool(data.get("is_current_employer") or blocked.is_current_employer)
    await session.flush()
    await cancel_for_blocked_employer(session, seeker.id, blocked)
    return blocked
