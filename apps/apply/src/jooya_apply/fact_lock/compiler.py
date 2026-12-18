import uuid
from typing import Any, List, Mapping, Optional

from jooya_agent.models.opportunity import Opportunity
from jooya_api.models.blocked_employer import is_unknown_employer
from py_common.logging import get_logger

from jooya_apply.models.fact import UserFact
from jooya_apply.models.package import ApplicationPackage

logger = get_logger("jooya_apply.fact_lock.compiler")

MAX_LETTER = 2000  # what Core accepts as an application's note


class FactLockViolationError(Exception):
    """Raised when an application claim cannot be traced to a verified UserFact."""
    pass


class FactLockCompiler:
    """
    Fact Lock Engine.
    Enforces Constitution Principle 1: Fact Lock Engine (Zero Fabrication).
    Compiles cover letters strictly from verified UserFact records.
    """

    def compile_package(
        self,
        seeker_id: uuid.UUID,
        opportunity: Opportunity,
        facts: List[UserFact],
        resume_asset_id: Optional[str] = None,
        style: Optional[Mapping[str, Any]] = None,
    ) -> ApplicationPackage:
        """
        Compile an ApplicationPackage where every statement in the cover letter
        and screening answers is strictly grounded in candidate facts.
        """
        if not facts:
            raise FactLockViolationError("Cannot compile application package without verified UserFacts.")

        fact_dict = {str(f.id): f for f in facts}

        # Select relevant facts based on opportunity requirements
        relevant_skills = [
            f for f in facts
            if f.category == "skill" and any(r.lower() in f.content.lower() for r in opportunity.raw_posting.get("requirements", []))
        ]
        if not relevant_skills:
            relevant_skills = [f for f in facts if f.category == "skill"]

        experience_facts = [f for f in facts if f.category in ("experience", "project", "education")]

        style = style or {}
        short = style.get("length") == "short"
        provenance_used: List[str] = []

        # Construct Grounded Cover Letter
        skills_text_parts = []
        for sf in relevant_skills[: 2 if short else 4]:
            skills_text_parts.append(sf.content)
            provenance_used.append(str(sf.id))

        exp_text_parts = []
        for ef in experience_facts[: 1 if short else 2]:
            exp_text_parts.append(ef.content)
            provenance_used.append(str(ef.id))

        cover_letter = self._letter(opportunity, skills_text_parts, exp_text_parts, style)
        while len(cover_letter) > MAX_LETTER and (exp_text_parts or len(skills_text_parts) > 1):
            (exp_text_parts or skills_text_parts).pop()
            cover_letter = self._letter(opportunity, skills_text_parts, exp_text_parts, style)
        kept = {*skills_text_parts, *exp_text_parts}
        provenance_used = [pid for pid in provenance_used if fact_dict[pid].content in kept]

        # Standard screening answers grounded in facts
        screening_answers = {
            "primary_skills": [f.content for f in relevant_skills],
            "experience_summary": [f.content for f in experience_facts],
            "provenance_mapping": {pid: fact_dict[pid].category for pid in provenance_used if pid in fact_dict},
        }

        # Deduplicate provenance list
        provenance_used = list(dict.fromkeys(provenance_used))

        # Validate before returning
        self.validate_provenance(cover_letter, provenance_used, facts)

        package = ApplicationPackage(
            id=uuid.uuid4(),
            opportunity_id=opportunity.id,
            seeker_id=seeker_id,
            resume_asset_id=resume_asset_id,
            cover_letter=cover_letter,
            screening_answers=screening_answers,
            fact_lock_provenance=provenance_used,
            status="prepared",
        )

        logger.info(
            "Application package compiled under Fact Lock",
            opportunity_id=str(opportunity.id),
            provenance_count=len(provenance_used),
        )
        return package

    @staticmethod
    def _letter(
        opportunity: Opportunity, skills: List[str], experience: List[str], style: Mapping[str, Any]
    ) -> str:
        """Only the posting's own title and employer, and sentences for facts that exist."""
        company = "" if is_unknown_employer(opportunity.company_name) else opportunity.company_name
        english, tone = style.get("language") == "en", style.get("tone") or "formal"
        claims = []
        if english:
            if skills:
                claims.append(f"My skills in this area: {', '.join(skills)}.")
            if experience:
                claims.append(f"From my background: {' and '.join(experience)}.")
            greeting = "Dear hiring manager," if tone == "formal" else "Hello,"
            employer = f" at {company}" if company else ""
            opening = {
                "formal": f"I would like to apply for the position of {opportunity.title}{employer}.",
                "plain": f"I am applying for the {opportunity.title} role{employer}.",
                "warm": f"I saw your opening for {opportunity.title}{employer} and would be glad to join your team.",
            }[tone]
            ending = {
                "formal": "I look forward to hearing from you.\n\nKind regards",
                "plain": "I am happy to talk whenever it suits you.\n\nRegards",
                "warm": "I would enjoy talking with you about it.\n\nWarm regards",
            }[tone]
        else:
            if skills:
                claims.append(f"مهارت‌های من در این زمینه‌هاست: {'، '.join(skills)}.")
            if experience:
                claims.append(f"از سوابق من: {' و '.join(experience)}.")
            name = f" {company}" if company else ""
            greeting = f"مدیر محترم منابع انسانی{name}،\n\nبا سلام و احترام،"
            if tone != "formal":
                greeting = f"سلام به همکاران{name}،" if company else "سلام،"
            opening = {
                "formal": f"به موقعیت شغلی «{opportunity.title}» علاقه‌مندم و مایلم برای آن درخواست بدهم.",
                "plain": f"برای موقعیت شغلی «{opportunity.title}» درخواست می‌دهم.",
                "warm": f"آگهی «{opportunity.title}» را خواندم و خوشحال می‌شوم در این کار کنارتان باشم.",
            }[tone]
            ending = {
                "formal": "امیدوارم فرصتی برای گفت‌وگو با شما پیدا کنم.\n\nبا تشکر و احترام",
                "plain": "هر زمان که مناسب شما باشد، برای گفت‌وگو آماده‌ام.\n\nبا احترام",
                "warm": "از گفت‌وگو با شما خوشحال می‌شوم.\n\nبا مهر و احترام",
            }[tone]
        gap = "\n" if tone == "formal" and not english else "\n\n"
        body = f"{greeting}{gap}{' '.join([opening, *claims])}"
        return "\n\n".join(part for part in (body, style.get("closing"), ending) if part)

    def validate_provenance(
        self,
        text: str,
        provenance_ids: List[str],
        available_facts: List[UserFact],
    ) -> bool:
        """
        Verify that all provenance IDs are valid and belong to the candidate.
        Raises FactLockViolationError if empty or invalid.
        """
        available_id_set = {str(f.id) for f in available_facts}

        if not provenance_ids:
            raise FactLockViolationError("Fact Lock Violation: Output contains zero verified provenance claims.")

        for pid in provenance_ids:
            if pid not in available_id_set:
                raise FactLockViolationError(
                    f"Fact Lock Violation: Provenance ID '{pid}' does not exist in candidate verified facts."
                )

        return True
