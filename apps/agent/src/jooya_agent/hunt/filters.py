from collections import Counter
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from jooya_api.models.blocked_employer import BlockedEmployer, is_employer_blocked
from jooya_api.models.criteria import HuntCriteria
from py_common.db.session import aware, utcnow
from py_common.logging import get_logger
from py_common.search import squeezed

logger = get_logger("jooya_agent.hunt.filters")

CONTRACTS = ("full_time", "part_time", "contract", "internship")
LEVELS = ("intern", "junior", "mid", "senior", "lead")
# hybrid is open to remote work too; on site leaves out only what is fully remote
NOT_WANTED = {
    "remote_only": ("on_site", "hybrid"),
    "hybrid": ("on_site",),
    "on_site": ("remote",),
}


def older_than(posted_at: Any, days: int) -> bool:
    try:
        when = aware(datetime.fromisoformat(str(posted_at or "").replace("Z", "+00:00")))
    except ValueError:
        return False
    return when is not None and when < utcnow() - timedelta(days=days)


def apply_hard_filters(
    postings: List[Dict[str, Any]],
    criteria: Optional[HuntCriteria],
    blocked_employers: List[BlockedEmployer],
) -> Tuple[List[Dict[str, Any]], Counter[str]]:
    """
    Apply strict exclusion filters on raw candidate job postings:
    1. Blacklisted / Confidential employers and domains (100% hard veto)
    2. Salary floor requirement
    3. Location and remote mode mismatch

    Returns the postings that passed, and how many each rule stopped: ``blocked``, ``pay``,
    ``remote``, ``city``, ``contract``, ``level`` or ``age``.
    """
    passed = []
    stopped: Counter[str] = Counter()

    for posting in postings:
        company_name = posting.get("company_name", "")
        domain = posting.get("company_domain")

        # 1. Blocklist Filter (Non-negotiable Privacy Rule)
        if is_employer_blocked(blocked_employers, company_name, domain, posting.get("org_id")):
            logger.info("Hard-filtered blocked employer", posting_id=posting.get("id"))
            stopped["blocked"] += 1
            continue

        if not criteria:
            passed.append(posting)
            continue

        # 2. Salary Floor Filter
        min_salary_req = criteria.min_salary
        if min_salary_req and min_salary_req > 0:
            offered_salary = posting.get("salary_max") or posting.get("salary_amount")
            # If posting has an explicit salary that is below the seeker's floor
            if offered_salary and offered_salary < min_salary_req:
                logger.debug(
                    "Filtered out by salary floor",
                    offered=offered_salary,
                    required=min_salary_req,
                    posting_id=posting.get("id"),
                )
                stopped["pay"] += 1
                continue

        # 3. Remote / Location Filter
        remote_mode = posting.get("remote_type", "any")  # 'remote', 'hybrid', 'on_site'
        if remote_mode in NOT_WANTED.get(criteria.remote_preference or "any", ()):
            logger.debug("Filtered out by way of working", posting_id=posting.get("id"))
            stopped["remote"] += 1
            continue

        if criteria.cities and len(criteria.cities) > 0 and remote_mode == "on_site":
            posting_city = posting.get("city")
            if posting_city and not any(squeezed(c) in squeezed(posting_city) for c in criteria.cities):
                logger.debug(
                    "Filtered out posting outside target cities",
                    city=posting_city,
                    allowed=criteria.cities,
                )
                stopped["city"] += 1
                continue

        # 4. Contract, level and age. What a posting does not say never counts against it
        kind, level = posting.get("employment_type"), posting.get("seniority")
        if criteria.contract_types and kind in CONTRACTS and kind not in criteria.contract_types:
            stopped["contract"] += 1
            continue
        if criteria.levels and level in LEVELS and level not in criteria.levels:
            stopped["level"] += 1
            continue
        if criteria.max_age_days and older_than(posting.get("posted_at"), criteria.max_age_days):
            stopped["age"] += 1
            continue

        passed.append(posting)

    return passed, stopped
