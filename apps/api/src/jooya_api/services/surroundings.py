"""What other Resana products know about an opening: the employer and the usual pay from Shafaf, and
where to practise for it in Sohbat. Shafaf is asked by the employer's name and the job title only."""

from typing import Any, Dict, Optional

from py_common.siblings import Siblings
from pydantic import BaseModel

from jooya_api.models.blocked_employer import normalize_employer_name


class EmployerFacts(BaseModel):
    """What people who worked there said, as Shafaf publishes it."""

    name: str
    name_en: Optional[str] = None
    url: str
    rating: Optional[float] = None  # out of 5
    reviews: Optional[str] = None  # a range such as "10-19", never an exact count
    interviews: Optional[str] = None
    pay_on_time: Optional[float] = None  # out of 5


class UsualPay(BaseModel):
    """The middle of the pay people reported for this job, in rials a month."""

    role: str
    role_en: Optional[str] = None
    low: int
    high: int
    people: Optional[str] = None
    published_at: Optional[str] = None
    url: str


class Surroundings(BaseModel):
    employer: Optional[EmployerFacts] = None
    pay: Optional[UsualPay] = None
    shafaf_url: Optional[str] = None
    practice_url: Optional[str] = None
    separ: bool = False  # an offer can be compared there


def _text(value: Any) -> Optional[str]:
    return str(value) if isinstance(value, (str, int, float)) and str(value) not in ("", "0") else None


def _stars(value: Any) -> Optional[float]:
    return round(float(value), 1) if isinstance(value, (int, float)) and value > 0 else None


def employer_facts(found: Dict[str, Any], name: str) -> Optional[EmployerFacts]:
    wanted = normalize_employer_name(name)
    if not wanted:
        return None
    for company in found.get("items") or []:
        names = {normalize_employer_name(str(company.get(k) or "")) for k in ("name_fa", "name_en")}
        if wanted not in names:  # a company with a similar name is another company
            continue
        ratings: Dict[str, Any] = company.get("ratings") or {}
        return EmployerFacts(
            name=str(company.get("name_fa") or company.get("name_en")),
            url=str(company["url"]),
            name_en=_text(company.get("name_en")),
            rating=_stars(ratings.get("overall")),
            reviews=_text(ratings.get("review_count_bucket")),
            interviews=_text(company.get("interview_count_bucket")),
            pay_on_time=_stars(company.get("pay_timeliness")),
        )
    return None


def usual_pay(cell: Dict[str, Any], title: str) -> Optional[UsualPay]:
    if cell.get("status") != "ok":
        return None
    band = cell.get("p50_range") or {}
    low, high = band.get("min"), band.get("max")
    if band.get("currency") != "IRR" or not isinstance(low, int) or not isinstance(high, int):
        return None
    role = cell.get("role") or {}
    return UsualPay(
        role=str(role.get("title_fa") or title),
        role_en=_text(role.get("title_en")),
        low=low,
        high=high,
        people=_text(cell.get("n_bucket")),
        published_at=_text(cell.get("published_at")),
        url=str(cell["url"]),
    )


async def surroundings(siblings: Siblings, *, title: str, company: str) -> Surroundings:
    """``shafaf_url`` is there only if Shafaf answered: "nobody wrote about it" must be its answer."""
    companies = await siblings.read("shafaf", "/v1/companies", q=company[:80], limit="5")
    pay = await siblings.read("shafaf", "/v1/salaries", role=title[:120], basis="nominal")
    shafaf = await siblings.find("shafaf") if companies is not None and pay is not None else None
    sohbat = await siblings.find("sohbat")
    return Surroundings(
        employer=employer_facts(companies or {}, company) if shafaf else None,
        pay=usual_pay(pay or {}, title) if shafaf else None,
        shafaf_url=shafaf.web if shafaf else None,
        separ=await siblings.find("separ") is not None,
        practice_url=f"{sohbat.web}/practice" if sohbat else None,
    )
