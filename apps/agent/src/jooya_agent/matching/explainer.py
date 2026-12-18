import re
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple


def mentions(requirement: str, skill: str) -> bool:
    """The skill as a whole word in the requirement: "Go" is not in "Django"."""
    return bool(
        re.search(rf"(?<![\w+#]){re.escape(skill)}(?![\w+#])", requirement, flags=re.IGNORECASE)
    )


@dataclass(frozen=True)
class Match:
    """What the score rests on, before it is put into words."""

    score: int
    title: bool  # the posting's title fits a role the person wants
    matched: List[str]  # requirements the person's skills cover
    missing: List[str]  # requirements they have not named

    def as_dict(self) -> Dict[str, Any]:
        return {"title": self.title, "matched": self.matched, "missing": self.missing}


def compute_match(
    candidate_skills: List[str], target_roles: List[str], posting: Dict[str, Any]
) -> Match:
    title = (posting.get("title") or "").strip().lower()
    reqs = [r.strip() for r in posting.get("requirements") or [] if r.strip()]
    skills = [s.strip() for s in candidate_skills if s.strip()]
    roles = [r.strip().lower() for r in target_roles if r.strip()]
    matched = [r for r in reqs if any(mentions(r, s) for s in skills)]
    overlap = bool(title) and any(role in title or title in role for role in roles)
    score = 0
    if matched or overlap:
        score = min((60 if overlap else 40) + min(len(matched) * 10, 35), 98)
    return Match(score, overlap, matched, [r for r in reqs if r not in matched])


def compute_match_rationale(
    candidate_skills: List[str],
    target_roles: List[str],
    posting: Dict[str, Any],
) -> Tuple[int, List[str], List[str]]:
    """
    Score a posting and explain the score with statements that can be checked against the data:
    - Up to 2 strengths, each naming the skill or role overlap it rests on. A posting with nothing in
      common has none.
    - Exactly 1 gap: the first requirement the person has not named, or what the posting leaves open.
    Enforces Constitution Principle 3: Grounded Explanations with zero sycophancy.
    """
    match = compute_match(candidate_skills, target_roles, posting)
    title = (posting.get("title") or "").strip()
    matched, unmatched, title_overlap = match.matched, match.missing, match.title
    total = len(matched) + len(unmatched)

    strengths = []
    if matched:
        strengths.append(f"مهارت‌هایی که گفته‌اید و این آگهی می‌خواهد: {', '.join(matched[:3])}")
    if title_overlap:
        strengths.append(f"عنوان «{title}» به شغلی که دنبالش هستید می‌خورد")
    if matched and len(strengths) < 2:
        strengths.append(
            f"از {total} شرط آگهی، {len(matched)} مورد را دارید"
        )

    if unmatched:
        gap = f"آگهی «{unmatched[0]}» می‌خواهد و شما نگفته‌اید که بلدید."
    elif total:
        gap = "آگهی شرط دیگری ننوشته است. جزئیات کار را از کارفرما بپرسید."
    else:
        gap = "آگهی ننوشته چه مهارت‌هایی لازم است. از کارفرما بپرسید."

    return match.score, strengths, [gap]
