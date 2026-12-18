from typing import List

from jooya_agent.models.opportunity import Opportunity
from jooya_apply.models.fact import UserFact


class MissingQualificationPrompter:
    """
    Identifies unverified qualifications in target job requirements
    and generates interactive clarification dialogs for Bale, Telegram, or Web.
    Prevents hallucination by acquiring explicit truth from candidate.
    """

    def find_missing_qualifications(
        self,
        opportunity: Opportunity,
        verified_facts: List[UserFact],
    ) -> List[str]:
        """Find requirements mentioned in posting but missing from candidate UserFacts."""
        verified_content = " ".join([f.content.lower() for f in verified_facts])
        posting_reqs = opportunity.raw_posting.get("requirements", [])

        missing = []
        for req in posting_reqs:
            clean_req = req.strip()
            if clean_req and clean_req.lower() not in verified_content:
                missing.append(clean_req)

        return missing

    def generate_gap_question(
        self,
        opportunity: Opportunity,
        missing_skill: str,
        locale: str = "fa",
    ) -> str:
        """Generate targeted question for missing qualification."""
        if locale == "fa":
            return (
                f"برای شغل «{opportunity.title}» در {opportunity.company_name} تجربهٔ «{missing_skill}» لازم است.\n"
                f"تا حالا در کار یا پروژه‌ای از «{missing_skill}» استفاده کرده‌اید؟\n"
                f"(اگر بله، بنویسید چقدر بلدید یا در چه پروژه‌ای بوده تا به اطلاعات شما اضافه شود.)"
            )
        else:
            return (
                f"The job '{opportunity.title}' at {opportunity.company_name} requires experience with '{missing_skill}'.\n"
                f"Do you have prior experience with '{missing_skill}'?\n"
                f"(If so, please briefly specify so Jooya can ground it in your verified facts)."
            )

    def create_fact_from_response(
        self,
        user_id: str,
        category: str,
        content: str,
    ) -> UserFact:
        """Create verified UserFact from seeker's direct answer."""
        return UserFact(
            user_id=user_id,
            category=category,
            content=content.strip(),
            source="user_explicit",
        )
