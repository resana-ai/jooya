import re
import uuid
from typing import TYPE_CHECKING, List, Optional

from py_common.db.session import TimestampedModel
from sqlalchemy import JSON, Boolean, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from jooya_api.models.seeker import Seeker


# Corporate suffixes and prefixes to strip for normalization
PREFIX_PATTERNS = [
    r"^(شرکت\s+مهندسی\s+فناوری|شرکت\s+مهندسی|شرکت\s+فناوری\s+اطلاعات|شرکت\s+فناوری|شرکت\s+دانش\s+بنیان|شرکت|گروه\s+شرکت‌های|گروه\s+مالی|گروه\s+صنعتی|گروه|هلدینگ|صنایع|سازمان|موسسه|مجموعه|مهندسی|فناوری|صنعتی)\s+",
]

SUFFIX_PATTERNS = [
    r"\s+(شرکت\s+سهامی\s+خاص|سهامی\s+خاص|سهامی\s+عام|با\s+مسئولیت\s+محدود|مسئولیت\s+محدود)$",
    r"\b(company|co\.?|corp\.?|corporation|inc\.?|incorporated|ltd\.?|limited|llc|group|holding)\b",
]


# what a parsed posting says when its text names no employer
UNKNOWN_EMPLOYER = "کارفرمای نامشخص"


def is_unknown_employer(name: Optional[str]) -> bool:
    return not name or name == UNKNOWN_EMPLOYER


def normalize_employer_name(name: str) -> str:
    """
    Standardize Persian and English company names for exact and fuzzy blocklist matching.
    - Unifies Persian characters (ي -> ی, ك -> ک, ۀ/ة -> ه)
    - Removes zero-width non-joiners (نیم‌فاصله) and redundant whitespace
    - Iteratively strips corporate designators ('شرکت', 'مهندسی', 'هلدینگ', 'Inc', 'LLC')
    - Converts English characters to lowercase
    """
    if not name:
        return ""

    text = name.strip().lower()

    # Persian letter normalization
    text = text.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه").replace("ۀ", "ه")
    text = text.replace("\u200c", " ")  # replace ZWNJ with space
    text = text.replace("\u200b", "")   # zero width space
    text = text.replace("ـ", "")        # tatweel

    # Strip punctuation
    text = re.sub(r"[،,;؛.\-_/\\()\[\]{}'\"`«»!؟?]", " ", text)

    # Iteratively strip corporate prefixes and suffixes
    while True:
        prev = text
        for p in PREFIX_PATTERNS:
            text = re.sub(p, " ", text, flags=re.IGNORECASE)
        for s in SUFFIX_PATTERNS:
            text = re.sub(s, " ", text, flags=re.IGNORECASE)
        text = re.sub(r"\s+", " ", text).strip()
        if text == prev:
            break

    return text


def is_employer_blocked(
    blocked_list: List["BlockedEmployer"],
    employer_name: str,
    domain: Optional[str] = None,
    org_id: Optional[str] = None,
) -> bool:
    """
    Determine if a given employer name or job posting domain is blocked by the seeker.
    Checks:
    1. Exact normalized name match
    2. Substring containment if length >= 4
    3. Exact domain match against registered domains
    4. The employer's organization in Core
    """
    norm_candidate = normalize_employer_name(employer_name)
    cand_domain = domain.strip().lower() if domain else None

    # Strip common web prefixes (http://, https://, www.)
    if cand_domain:
        cand_domain = re.sub(r"^https?://", "", cand_domain)
        cand_domain = re.sub(r"^www\.", "", cand_domain).split("/")[0]

    for blocked in blocked_list:
        if org_id and blocked.core_company_id == org_id:
            return True

        # 1. Normalized name match
        norm_blocked = blocked.normalized_name or normalize_employer_name(blocked.employer_name)
        if norm_candidate and norm_candidate == norm_blocked:
            return True
        if len(norm_blocked) >= 4 and len(norm_candidate) >= 4:
            if norm_blocked in norm_candidate or norm_candidate in norm_blocked:
                return True

        # 2. Domain matching
        if cand_domain and blocked.domains:
            for b_dom in blocked.domains:
                clean_b_dom = re.sub(r"^https?://", "", b_dom.strip().lower())
                clean_b_dom = re.sub(r"^www\.", "", clean_b_dom).split("/")[0]
                if clean_b_dom and (cand_domain == clean_b_dom or cand_domain.endswith("." + clean_b_dom)):
                    return True

    return False


class BlockedEmployer(TimestampedModel):
    """Employer or organization blacklisted by seeker for privacy/confidentiality."""
    __tablename__ = "blocked_employers"

    seeker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("seekers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    employer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    domains: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    core_company_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_current_employer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    seeker: Mapped["Seeker"] = relationship("Seeker", back_populates="blocked_employers")

    def __init__(self, **kwargs):
        if "employer_name" in kwargs and "normalized_name" not in kwargs:
            kwargs["normalized_name"] = normalize_employer_name(kwargs["employer_name"])
        super().__init__(**kwargs)
