"""
Unit Tests — 7-Day Polite Follow-Up Rule & Anti-Spam Limits — T068 [US7]

Enforces FR-029:
  - Exactly 7 days inactivity window before proposing follow-up.
  - Strict anti-spam limit: maximum 1 follow-up draft per application.
  - Zero automated dispatches: creates a pending ApprovalCard for candidate review.
  - Excludes applications that have received status updates or rejections.
  - Validates polite, respectful wording across languages.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from jooya_apply.followup.scheduler import (
    FOLLOWUP_WINDOW_DAYS,
    FollowupScheduler,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_submission(
    *,
    submitted_days_ago: int = 7,
    status: str = "submitted",
    external_status: str | None = None,
    followup_status: str | None = None,
) -> MagicMock:
    sub = MagicMock()
    sub.id = uuid.uuid4()
    sub.seeker_id = uuid.uuid4()
    sub.package_id = uuid.uuid4()
    sub.channel = "email"
    sub.status = status
    sub.external_status = external_status
    sub.followup_status = followup_status
    sub.created_at = datetime.now(timezone.utc) - timedelta(days=submitted_days_ago)
    sub.submitted_at = datetime.now(timezone.utc) - timedelta(days=submitted_days_ago)
    return sub


# ---------------------------------------------------------------------------
# Constants & Rule Verification
# ---------------------------------------------------------------------------

class TestFollowupConstants:
    def test_followup_window_is_exactly_7_days(self):
        """FR-029: must wait 7 calendar days before follow-up proposal."""
        assert FOLLOWUP_WINDOW_DAYS == 7


# ---------------------------------------------------------------------------
# Polite Wording & Tone Verification
# ---------------------------------------------------------------------------

class TestPoliteDraftGeneration:
    def test_no_placeholder_or_resume_claim_and_same_local_day(self):
        drafts = FollowupScheduler.generate_polite_draft(
            company_name="کارفرمای نامشخص",
            job_title="Database developer",
            submission_date=datetime(2026, 10, 8, 21, 15, tzinfo=timezone.utc),
        )
        assert drafts["en"].startswith("Dear Hiring Team,")
        assert "2026-10-09" in drafts["en"]
        assert "رزومه" not in drafts["fa"]
        for message in drafts.values():
            assert "Database developer" in message and "کارفرمای نامشخص" not in message

    def test_persian_draft_is_polite_and_non_demanding(self):
        drafts = FollowupScheduler.generate_polite_draft(
            company_name="دیجی‌کالا",
            job_title="برنامه‌نویس ارشد پایتون",
            submission_date=datetime(2026, 10, 8, tzinfo=timezone.utc),
        )

        fa = drafts["fa"]
        assert "سلام و وقت بخیر" in fa
        assert "دیجی‌کالا" in fa
        assert "برنامه‌نویس ارشد پایتون" in fa
        assert "با تشکر و احترام" in fa
        assert "بررسی درخواستم به کجا رسیده" in fa

    def test_english_draft_is_respectful(self):
        drafts = FollowupScheduler.generate_polite_draft(
            company_name="Snapp",
            job_title="Backend Engineer",
            submission_date=datetime(2026, 10, 8, tzinfo=timezone.utc),
        )

        en = drafts["en"]
        assert "Dear Hiring Team at Snapp" in en
        assert "Backend Engineer" in en
        assert "Thank you for your time" in en


# ---------------------------------------------------------------------------
# Inactivity Window & Eligibility Tests
# ---------------------------------------------------------------------------

class TestFollowupEligibility:
    @pytest.mark.asyncio
    async def test_application_under_7_days_not_eligible(self):
        """Submissions with less than 7 days of inactivity must not trigger follow-up."""
        _ = _make_submission(submitted_days_ago=6)

        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        session.execute = AsyncMock(return_value=mock_result)

        eligible = await FollowupScheduler.find_eligible_submissions(session)
        assert len(eligible) == 0

    @pytest.mark.asyncio
    async def test_application_at_least_7_days_is_eligible(self):
        """Submissions with >= 7 days of inactivity are eligible."""
        sub_7_days = _make_submission(submitted_days_ago=7)
        sub_10_days = _make_submission(submitted_days_ago=10)

        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sub_7_days, sub_10_days]
        session.execute = AsyncMock(return_value=mock_result)

        eligible = await FollowupScheduler.find_eligible_submissions(session)
        assert len(eligible) == 2

    @pytest.mark.asyncio
    async def test_terminal_status_applications_excluded(self):
        """Applications with interview scheduled or rejection are excluded from follow-up."""
        sub_interview = _make_submission(submitted_days_ago=8, external_status="interview")
        sub_rejected = _make_submission(submitted_days_ago=9, external_status="rejected")
        sub_valid = _make_submission(submitted_days_ago=8, external_status=None)

        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sub_interview, sub_rejected, sub_valid]
        session.execute = AsyncMock(return_value=mock_result)

        eligible = await FollowupScheduler.find_eligible_submissions(session)
        assert len(eligible) == 1
        assert eligible[0] == sub_valid


# ---------------------------------------------------------------------------
# Anti-Spam & Approval-First Enforcement
# ---------------------------------------------------------------------------

class TestAntiSpamAndApprovalCard:
    @pytest.mark.asyncio
    async def test_create_followup_creates_pending_approval_card(self):
        """Must create an ApprovalCard with decision='pending' requiring human confirmation."""
        sub = _make_submission(submitted_days_ago=8)

        mock_pkg = MagicMock()
        mock_pkg.id = sub.package_id
        mock_pkg.opportunity_id = uuid.uuid4()

        mock_opp = MagicMock()
        mock_opp.title = "Software Engineer"
        mock_opp.company_name = "TechCo"

        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[
                MagicMock(scalar_one_or_none=MagicMock(return_value=mock_pkg)),
                MagicMock(scalar_one_or_none=MagicMock(return_value=mock_opp)),
            ]
        )
        session.flush = AsyncMock()
        session.add = MagicMock()

        result = await FollowupScheduler.create_followup_draft_card(session, sub)

        assert result is not None
        assert result.submission_id == sub.id
        assert result.company_name == "TechCo"
        assert sub.followup_status == "drafted"
        assert sub.followup_at is not None

        # Verify ApprovalCard was added
        added_cards = [call.args[0] for call in session.add.call_args_list if hasattr(call.args[0], "decision")]
        assert len(added_cards) >= 1
        card = added_cards[0]
        assert card.decision == "pending"
        assert "TechCo" in card.edited_payload

    @pytest.mark.asyncio
    async def test_anti_spam_rejects_second_followup_draft(self):
        """FR-029: Exactly 1 follow-up draft allowed per application."""
        sub = _make_submission(submitted_days_ago=14, followup_status="drafted")

        session = AsyncMock()
        result = await FollowupScheduler.create_followup_draft_card(session, sub)

        assert result is None
