"""
7-Day Polite Follow-Up Draft Scheduler — T071 [US7]

Enforces FR-029:
  "System MUST propose at most one polite follow-up draft for unanswered
   applications after 7 days, requiring explicit user approval before sending."

Seven days is the default; the person may choose another number or none.
Scans for applications that have been silent that long,
and generates a polite, non-intrusive draft in the candidate's Approval Inbox.
Enforces strict anti-spam limits: exactly 1 follow-up per application,
with 0 automated transmissions without candidate consent.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from jooya_agent.models.opportunity import Opportunity
from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.blocked_employer import is_unknown_employer
from jooya_api.models.seeker import Seeker
from jooya_api.services.seekers import lock_seeker
from py_common.db.session import aware
from py_common.logging import get_logger
from py_common.tehran import TEHRAN, jalali
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission

logger = get_logger("jooya_apply.followup.scheduler")

# Days of silence unless the person chose another number
FOLLOWUP_WINDOW_DAYS: int = 7

MAX_DRAFTS: int = 200

# Terminal or active statuses that preclude follow-up
TERMINAL_EXTERNAL_STATUSES = {
    "interview",
    "offer",
    "hired",
    "rejected",
    "withdrawn",
    "consent_revoked",
    "cancelled",
}


@dataclass
class FollowupDraftResult:
    """Outcome of generating a 7-day polite follow-up draft."""
    submission_id: uuid.UUID
    seeker_id: uuid.UUID
    approval_card_id: uuid.UUID
    company_name: str
    job_title: str
    draft_message_fa: str
    draft_message_en: str
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class FollowupScheduler:
    """
    Identifies qualifying unanswered submissions and generates approval cards.
    """

    @staticmethod
    def language(seeker: Seeker) -> str:
        """A new message uses the applicant's writing preference, independent of UI language."""
        return "en" if (seeker.letter_style or {}).get("language") == "en" else "fa"

    @classmethod
    def generate_polite_draft(
        cls,
        company_name: str,
        job_title: str,
        submission_date: datetime,
    ) -> Dict[str, str]:
        """
        Create respectful, humble follow-up messages in Persian and English.
        """
        local_day = (aware(submission_date) or submission_date).astimezone(TEHRAN).date()
        date_str_en = local_day.isoformat()
        date_str_fa = jalali(local_day)
        known = not is_unknown_employer(company_name)
        employer_fa = f" در «{company_name}»" if known else ""
        employer_en = f" at {company_name}" if known else ""

        draft_fa = (
            f"سلام و وقت بخیر،\n"
            f"در تاریخ {date_str_fa} برای موقعیت شغلی «{job_title}»{employer_fa} درخواست دادم. "
            f"می‌خواستم بدانم بررسی درخواستم به کجا رسیده است.\n"
            f"اگر اطلاعات بیشتر یا نمونه‌کار لازم است، با کمال میل می‌فرستم.\n\n"
            f"با تشکر و احترام"
        )

        draft_en = (
            f"Dear Hiring Team{employer_en},\n\n"
            f"I hope this message finds you well. I am following up on my application submitted on {date_str_en} "
            f"for the '{job_title}' role.\n"
            f"I remain very interested in the opportunity and would be glad to provide any additional information "
            f"or portfolio details that might be helpful.\n\n"
            f"Thank you for your time and consideration."
        )

        return {"fa": draft_fa, "en": draft_en}

    @classmethod
    async def find_eligible_submissions(
        cls,
        session: AsyncSession,
        now: Optional[datetime] = None,
        seeker_id: Optional[uuid.UUID] = None,
        days: int = FOLLOWUP_WINDOW_DAYS,
    ) -> List[ApplicationSubmission]:
        """
        Find submissions sent ``days`` ago or earlier, by people who chose that many days, that have
        never received a follow-up.
        """
        current_time = now or datetime.now(timezone.utc)
        cutoff_date = current_time - timedelta(days=days)

        stmt = select(ApplicationSubmission).where(
            ApplicationSubmission.status.in_(["submitted", "delivered"]),
            ApplicationSubmission.submitted_at <= cutoff_date,
            ApplicationSubmission.followup_status.is_(None),  # Anti-spam: max 1
            ApplicationSubmission.seeker_id.in_(
                select(Seeker.id).where(Seeker.followup_days == days, Seeker.status == "active")
            ),
        ).order_by(ApplicationSubmission.seeker_id).limit(MAX_DRAFTS)

        if seeker_id:
            stmt = stmt.where(ApplicationSubmission.seeker_id == seeker_id)

        res = await session.execute(stmt)
        candidates = list(res.scalars().all())

        # Filter out applications that received a reply or terminal status
        eligible = []
        for s in candidates:
            if s.external_status and s.external_status.lower() in TERMINAL_EXTERNAL_STATUSES:
                continue
            eligible.append(s)

        return eligible

    @classmethod
    async def draft_due_followups(cls, session: AsyncSession, now: Optional[datetime] = None) -> int:
        """Put a draft in the inbox of every active seeker with a silent application. The person
        sends it themselves; approving the card only records that they want it."""
        drafted = 0
        chosen = select(Seeker.followup_days).where(Seeker.followup_days > 0).distinct()
        due: List[ApplicationSubmission] = []
        for days in (await session.execute(chosen)).scalars().all():
            due += await cls.find_eligible_submissions(session, now, days=days)
        for submission in due:
            seeker = await lock_seeker(session, submission.seeker_id)
            if seeker is None or seeker.status != "active":
                continue
            await session.refresh(submission)  # another worker may have drafted it meanwhile
            if await cls.create_followup_draft_card(session, submission, now, locale=cls.language(seeker)):
                drafted += 1
        return drafted

    @classmethod
    async def create_followup_draft_card(
        cls,
        session: AsyncSession,
        submission: ApplicationSubmission,
        now: Optional[datetime] = None,
        locale: str = "fa",
    ) -> Optional[FollowupDraftResult]:
        """
        Create a single polite follow-up draft in the candidate's Approval Inbox.
        Strictly enforces max 1 follow-up draft per application.
        """
        current_time = now or datetime.now(timezone.utc)

        # Anti-spam guard: refuse if already drafted
        if submission.followup_status is not None:
            logger.warning(
                "Follow-up draft rejected: application already has follow-up",
                submission_id=str(submission.id),
                status=submission.followup_status,
            )
            return None

        # Fetch package and opportunity details for context
        pkg_res = await session.execute(
            select(ApplicationPackage).where(ApplicationPackage.id == submission.package_id)
        )
        package = pkg_res.scalar_one_or_none()
        if not package:
            logger.error("Package not found for submission", submission_id=str(submission.id))
            return None

        opp_res = await session.execute(
            select(Opportunity).where(Opportunity.id == package.opportunity_id)
        )
        opp = opp_res.scalar_one_or_none()

        job_title = opp.title if opp else "موقعیت شغلی"
        company_name = opp.company_name if opp else "کارفرما"
        sub_date = submission.submitted_at or submission.created_at
        sent_at = aware(submission.submitted_at)

        drafts = cls.generate_polite_draft(
            company_name=company_name,
            job_title=job_title,
            submission_date=sub_date,
        )

        chosen_draft = drafts["fa"] if locale == "fa" else drafts["en"]

        # Create ApprovalCard for human authorization (Approval-First principle)
        approval_card = ApprovalCard(
            package_id=package.id,
            seeker_id=submission.seeker_id,
            kind="followup",
            submission_id=submission.id,
            decision="pending",
            edited_payload=chosen_draft,
        )
        session.add(approval_card)
        await session.flush()

        # Update submission state (Anti-spam marker)
        submission.followup_status = "drafted"
        submission.followup_at = current_time

        # Audit logging in ActionLedger
        ledger = ActionLedger(
            seeker_id=submission.seeker_id,
            actor="agent",
            action_type="followup_draft_created",
            target_id=str(submission.id),
            channel=submission.channel,
            details={
                "approval_card_id": str(approval_card.id),
                "company_name": company_name,
                "job_title": job_title,
                "opportunity_title": job_title,
                "inactivity_days": (current_time - sent_at).days if sent_at else None,
            },
        )
        session.add(ledger)

        logger.info(
            "Polite follow-up draft created in Approval Inbox",
            submission_id=str(submission.id),
            seeker_id=str(submission.seeker_id),
            approval_card_id=str(approval_card.id),
        )

        return FollowupDraftResult(
            submission_id=submission.id,
            seeker_id=submission.seeker_id,
            approval_card_id=approval_card.id,
            company_name=company_name,
            job_title=job_title,
            draft_message_fa=drafts["fa"],
            draft_message_en=drafts["en"],
            created_at=current_time,
        )
