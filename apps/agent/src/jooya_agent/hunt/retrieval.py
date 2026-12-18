"""Openings from Resana Core's job search. There is no local catalogue: when Core cannot answer, the
hunt fails and says so."""

from typing import Any, Dict, List, Optional

from py_common.core_client import CoreClient, get_core_client
from py_common.links import web_address
from py_common.logging import get_logger

logger = get_logger("jooya_agent.hunt.retrieval")

MAX_ROLES = 5
CORE_SOURCE = "core_search"
JARYAN_SOURCE = "jaryan_alert"
PER_PAGE = 50  # Core's largest page
MAX_PAGES = 4  # newest first; older openings were read by an earlier search
REMOTE_TYPES = {"onsite": "on_site", "on_site": "on_site", "remote": "remote", "hybrid": "hybrid"}


def posting_from_core(job: Dict[str, Any]) -> Dict[str, Any]:
    """One of Core's jobs in the shape the filters and the explainer read."""
    return {
        "id": str(job["id"]),
        "external_id": job.get("external_id"),
        "product": job.get("product"),
        "org_id": job.get("org_id"),
        "title": job.get("title") or job.get("title_en") or "",
        "company_name": job.get("org_name") or job.get("org_name_en") or "",
        "company_domain": None,
        "city": job.get("city"),
        "remote_type": REMOTE_TYPES.get(str(job.get("remote_type") or ""), "any"),
        "employment_type": job.get("employment_type"),
        "seniority": job.get("seniority"),
        "salary_amount": job.get("salary_min"),
        "salary_max": job.get("salary_max"),
        "salary_currency": "IRR",
        "requirements": [str(s) for s in job.get("skills") or []],
        "description": job.get("description_fa") or job.get("description_en") or "",
        "url": web_address(job.get("url")),
        "posted_at": job.get("posted_at") or job.get("published_at"),
    }


def posting_from_jaryan(job: Dict[str, Any]) -> Dict[str, Any]:
    """One of Jaryan's openings in the same shape. Jooya cannot hand an application over there, so it
    has no ``org_id`` and the person sends the letter."""
    rials = job.get("salary_currency") in (None, "IRR")
    employer = job.get("employer") or {}
    return {
        "id": str(job["id"]),
        "external_id": str(job["id"]),
        "product": "jaryan",
        "org_id": None,
        "title": job.get("title") or "",
        "company_name": job.get("company") or employer.get("name_fa") or "",
        "company_domain": employer.get("website_domain"),
        "city": job.get("location_city"),
        "remote_type": REMOTE_TYPES.get(str(job.get("remote_mode") or ""), "any"),
        "employment_type": job.get("employment_type"),
        "seniority": job.get("seniority_level"),
        "salary_amount": job.get("salary_min") if rials else None,
        "salary_max": job.get("salary_max") if rials else None,
        "salary_currency": "IRR",
        "requirements": [str(s) for s in job.get("skills") or []],
        "description": job.get("description") or "",
        "url": web_address(job.get("url")),
        "posted_at": job.get("published_at"),
    }


class JobRetrievalAdapter:
    """Reads Core's search. Raises ``CoreError`` when it cannot."""

    def __init__(self, core: Optional[CoreClient] = None):
        self._core = core
        self.asked: List[Dict[str, Any]] = []  # the searches of the last fetch, for the run's history

    @property
    def core(self) -> CoreClient:
        return self._core or get_core_client()

    async def fetch_candidate_postings(self, roles: List[str]) -> List[Dict[str, Any]]:
        """Every opening Core finds for each role. Core ANDs the words of a query, so roles are
        asked for one at a time."""
        found: Dict[str, Dict[str, Any]] = {}
        self.asked = []
        for role in roles[:MAX_ROLES]:
            items: List[Dict[str, Any]] = []
            total = 0
            for number in range(1, MAX_PAGES + 1):
                page = await self.core.call(
                    "GET",
                    "/search/jobs",
                    # Public posting details and disclosed pay are opt-in projections.
                    params={"q": role, "page": number, "per_page": PER_PAGE, "fields": "salary,posting"},
                )
                items += page.get("items", [])
                total = page.get("total") or 0
                if number * PER_PAGE >= total:
                    break
            if total > len(items):
                logger.warning("Older openings were not read", role=role, total=total, read=len(items))
            self.asked.append({"kind": "asked", "source": "core", "query": role, "count": len(items)})
            for job in items:
                found.setdefault(str(job["id"]), posting_from_core(job))
        logger.info("Openings retrieved from Core", roles=len(roles[:MAX_ROLES]), count=len(found))
        return list(found.values())

    async def fetch_job(self, job_id: str) -> Dict[str, Any]:
        return posting_from_core(await self.core.call("GET", f"/jobs/{job_id}"))
