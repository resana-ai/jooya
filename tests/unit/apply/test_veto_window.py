"""
Unit Tests — Veto Window Calculation and Rule Re-verification — T055 [US5]

Tests for:
  - autonomous_evaluator.py (AutonomousEvalResult, evaluate_autonomous_eligibility)
  - veto_queue.py (open_cancel_window, cancel_veto_submission, VETO_WINDOW_HOURS)
  - veto_notification.py (build_veto_card, VetoCard.minutes_remaining, channel renderers)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from jooya_apply.models.submission import ApplicationSubmission
from jooya_apply.queue.autonomous_evaluator import (
    DEFAULT_AUTONOMOUS_THRESHOLD,
    AutonomousEvalResult,
    evaluate_autonomous_eligibility,
)
from jooya_apply.queue.veto_queue import (
    VETO_WINDOW_HOURS,
    cancel_veto_submission,
    open_cancel_window,
)
from jooya_chat.cards.veto_notification import VetoCard, build_veto_card

# ---------------------------------------------------------------------------
# Helpers / Fixtures
# ---------------------------------------------------------------------------

def _make_seeker(
    *,
    autonomy_level: str = "autonomous_within_limits",
    status: str = "active",
    daily_cap: int = 3,
) -> MagicMock:
    seeker = MagicMock()
    seeker.id = uuid.uuid4()
    seeker.autonomy_level = autonomy_level
    seeker.status = status
    seeker.daily_cap = daily_cap
    return seeker


def _make_opportunity(
    *,
    match_score: int = 90,
    status: str = "proposed",
) -> MagicMock:
    opp = MagicMock()
    opp.id = uuid.uuid4()
    opp.match_score = match_score
    opp.status = status
    opp.company_name = "Snapp!"
    return opp


# ---------------------------------------------------------------------------
# T055-A: AutonomousEvalResult dataclass
# ---------------------------------------------------------------------------

class TestAutonomousEvalResult:
    def test_eligible_when_no_reasons(self):
        result = AutonomousEvalResult(eligible=True, reasons=[])
        assert result.eligible is True
        assert result.failure_summary == "all checks passed"

    def test_failure_summary_joins_reasons(self):
        result = AutonomousEvalResult(
            eligible=False,
            reasons=["daily_cap_reached", "seeker_not_active"],
        )
        assert "daily_cap_reached" in result.failure_summary
        assert "seeker_not_active" in result.failure_summary

    def test_evaluated_at_is_utc(self):
        result = AutonomousEvalResult(eligible=True)
        assert result.evaluated_at.tzinfo == timezone.utc


# ---------------------------------------------------------------------------
# T055-B: evaluate_autonomous_eligibility
# ---------------------------------------------------------------------------

class TestEvaluateAutonomousEligibility:
    @pytest.mark.asyncio
    async def test_eligible_when_all_rules_pass(self):
        seeker = _make_seeker()
        opp = _make_opportunity(match_score=90)
        session = AsyncMock()

        with patch(
            "jooya_apply.queue.autonomous_evaluator.count_today_submissions",
            new=AsyncMock(return_value=1),
        ):
            result = await evaluate_autonomous_eligibility(session, seeker, opp)

        assert result.eligible is True
        assert result.reasons == []

    @pytest.mark.asyncio
    async def test_rejected_when_global_kill_switch_active(self, monkeypatch):
        monkeypatch.setenv("JOOYA_KILL_SWITCH", "1")
        seeker = _make_seeker()
        opp = _make_opportunity()
        session = AsyncMock()

        result = await evaluate_autonomous_eligibility(session, seeker, opp)

        assert result.eligible is False
        assert any("global_kill_switch" in r for r in result.reasons)

    @pytest.mark.asyncio
    async def test_rejected_when_wrong_autonomy_level(self):
        seeker = _make_seeker(autonomy_level="act_with_approval")
        opp = _make_opportunity(match_score=95)
        session = AsyncMock()

        with patch(
            "jooya_apply.queue.autonomous_evaluator.count_today_submissions",
            new=AsyncMock(return_value=0),
        ):
            result = await evaluate_autonomous_eligibility(session, seeker, opp)

        assert result.eligible is False
        assert any("autonomy_level_not_autonomous" in r for r in result.reasons)

    @pytest.mark.asyncio
    async def test_rejected_when_seeker_paused(self):
        seeker = _make_seeker(status="paused")
        opp = _make_opportunity(match_score=95)
        session = AsyncMock()

        with patch(
            "jooya_apply.queue.autonomous_evaluator.count_today_submissions",
            new=AsyncMock(return_value=0),
        ):
            result = await evaluate_autonomous_eligibility(session, seeker, opp)

        assert result.eligible is False
        assert any("seeker_not_active" in r for r in result.reasons)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("score,threshold,expect_eligible", [
        (85, 85, True),   # exactly at threshold → eligible
        (84, 85, False),  # one below threshold → rejected
        (100, 85, True),  # well above → eligible
        (0, 85, False),   # far below → rejected
    ])
    async def test_match_score_threshold_boundary(self, score, threshold, expect_eligible):
        seeker = _make_seeker()
        opp = _make_opportunity(match_score=score)
        session = AsyncMock()

        with patch(
            "jooya_apply.queue.autonomous_evaluator.count_today_submissions",
            new=AsyncMock(return_value=0),
        ):
            result = await evaluate_autonomous_eligibility(
                session, seeker, opp, autonomous_threshold=threshold
            )

        assert result.eligible is expect_eligible, (
            f"score={score} threshold={threshold} expected eligible={expect_eligible}, "
            f"got reasons={result.reasons}"
        )

    @pytest.mark.asyncio
    async def test_rejected_when_daily_cap_reached(self):
        seeker = _make_seeker(daily_cap=2)
        opp = _make_opportunity(match_score=95)
        session = AsyncMock()

        with patch(
            "jooya_apply.queue.autonomous_evaluator.count_today_submissions",
            new=AsyncMock(return_value=2),  # already at cap
        ):
            result = await evaluate_autonomous_eligibility(session, seeker, opp)

        assert result.eligible is False
        assert any("daily_cap_reached" in r for r in result.reasons)

    @pytest.mark.asyncio
    async def test_rejected_when_opportunity_in_invalid_state(self):
        seeker = _make_seeker()
        opp = _make_opportunity(match_score=95, status="dismissed")
        session = AsyncMock()

        with patch(
            "jooya_apply.queue.autonomous_evaluator.count_today_submissions",
            new=AsyncMock(return_value=0),
        ):
            result = await evaluate_autonomous_eligibility(session, seeker, opp)

        assert result.eligible is False
        assert any("opportunity_not_active" in r for r in result.reasons)

    @pytest.mark.asyncio
    async def test_multiple_failures_all_captured(self):
        """All failing rules should be reported simultaneously."""
        seeker = _make_seeker(autonomy_level="observe", status="paused", daily_cap=1)
        opp = _make_opportunity(match_score=50, status="dismissed")
        session = AsyncMock()

        with patch(
            "jooya_apply.queue.autonomous_evaluator.count_today_submissions",
            new=AsyncMock(return_value=5),
        ):
            result = await evaluate_autonomous_eligibility(session, seeker, opp)

        assert result.eligible is False
        assert len(result.reasons) >= 3


# ---------------------------------------------------------------------------
# T055-C: Veto queue — VETO_WINDOW_HOURS constant and open_cancel_window
# ---------------------------------------------------------------------------

class TestVetoQueueConstants:
    def test_minimum_veto_window_is_two_hours(self):
        """FR-025: mandatory minimum is exactly 2 hours."""
        assert VETO_WINDOW_HOURS == 2

    def test_default_threshold_is_85(self):
        assert DEFAULT_AUTONOMOUS_THRESHOLD == 85


class TestOpenCancelWindow:
    def _approved(self) -> ApplicationSubmission:
        return ApplicationSubmission(status="draft", approved_at=datetime.now(timezone.utc))

    def test_raises_if_veto_hours_less_than_minimum(self):
        submission = self._approved()
        with pytest.raises(ValueError, match="at least 2 hours"):
            open_cancel_window(submission, datetime.now(timezone.utc), hours=1)
        assert submission.status == "draft"

    def test_waits_exactly_two_hours_by_default(self):
        submission = self._approved()
        now = datetime.now(timezone.utc)
        assert open_cancel_window(submission, now) == now + timedelta(hours=2)
        assert submission.status == "veto_window"
        assert submission.veto_until == now + timedelta(hours=2)

    def test_refuses_what_nobody_approved(self):
        submission = ApplicationSubmission(status="draft")
        with pytest.raises(ValueError, match="approved"):
            open_cancel_window(submission, datetime.now(timezone.utc))
        assert submission.status == "draft"


class TestCancelVetoSubmission:
    @pytest.mark.asyncio
    async def test_cancel_returns_false_when_submission_not_found(self):
        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=mock_result)

        result = await cancel_veto_submission(
            session,
            submission_id=uuid.uuid4(),
            seeker_id=uuid.uuid4(),
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_cancel_returns_false_when_veto_expired(self):
        seeker_id = uuid.uuid4()
        submission = MagicMock()
        submission.id = uuid.uuid4()
        submission.seeker_id = seeker_id
        submission.status = "veto_window"
        # veto already expired 5 minutes ago
        submission.veto_until = datetime.now(timezone.utc) - timedelta(minutes=5)

        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = submission
        session.execute = AsyncMock(return_value=mock_result)

        result = await cancel_veto_submission(
            session,
            submission_id=submission.id,
            seeker_id=seeker_id,
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_cancel_returns_true_within_window(self):
        seeker_id = uuid.uuid4()
        submission = MagicMock()
        submission.id = uuid.uuid4()
        submission.seeker_id = seeker_id
        submission.status = "veto_window"
        # Veto window still open for 90 minutes
        submission.veto_until = datetime.now(timezone.utc) + timedelta(minutes=90)

        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = submission
        session.execute = AsyncMock(return_value=mock_result)
        session.flush = AsyncMock()

        result = await cancel_veto_submission(
            session,
            submission_id=submission.id,
            seeker_id=seeker_id,
        )
        assert result is True
        assert submission.status == "cancelled"


# ---------------------------------------------------------------------------
# T055-D: VetoCard — channel renderers and minutes_remaining
# ---------------------------------------------------------------------------

class TestVetoCard:
    @pytest.fixture
    def card(self) -> VetoCard:
        return build_veto_card(
            submission_id=uuid.uuid4(),
            seeker_id=uuid.uuid4(),
            company_name="Digikala",
            job_title="Senior Backend Engineer",
            veto_until=datetime.now(timezone.utc) + timedelta(hours=2),
            channel="bale",
        )

    def test_minutes_remaining_approximately_120(self, card: VetoCard):
        # Allow ±2 minutes for test execution time
        assert 118 <= card.minutes_remaining <= 120

    def test_minutes_remaining_zero_when_expired(self):
        card = build_veto_card(
            submission_id=uuid.uuid4(),
            seeker_id=uuid.uuid4(),
            company_name="Test Co",
            job_title="Developer",
            veto_until=datetime.now(timezone.utc) - timedelta(minutes=5),
            channel="bale",
        )
        assert card.minutes_remaining == 0

    def test_bale_message_contains_persian_text(self, card: VetoCard):
        msg = card.to_bale_message()
        assert "ارسال خودکار" in msg["text"]
        assert "Senior Backend Engineer" in msg["text"]
        assert "Digikala" in msg["text"]

    def test_bale_message_has_cancel_button(self, card: VetoCard):
        msg = card.to_bale_message()
        keyboard = msg["reply_markup"]["inline_keyboard"]
        assert len(keyboard) > 0
        buttons = keyboard[0]
        cancel_button = next(
            (b for b in buttons if "لغو" in b.get("text", "")), None
        )
        assert cancel_button is not None

    def test_cancel_url_contains_submission_id(self, card: VetoCard):
        assert str(card.submission_id) in card.cancel_url
        assert "veto-cancel" in card.cancel_url

    def test_web_notification_has_correct_type(self, card: VetoCard):
        notif = build_veto_card(
            submission_id=card.submission_id,
            seeker_id=card.seeker_id,
            company_name=card.company_name,
            job_title=card.job_title,
            veto_until=card.veto_until,
            channel="web",
        )
        payload = notif.to_web_notification()
        assert payload["type"] == "veto_notification"
        assert len(payload["actions"]) == 2

    def test_telegram_message_same_as_bale(self, card: VetoCard):
        assert card.to_telegram_message() == card.to_bale_message()

    def test_build_veto_card_custom_api_base_url(self):
        sub_id = uuid.uuid4()
        card = build_veto_card(
            submission_id=sub_id,
            seeker_id=uuid.uuid4(),
            company_name="Snapp",
            job_title="Driver Partner",
            veto_until=datetime.now(timezone.utc) + timedelta(hours=2),
            channel="telegram",
            api_base_url="https://custom.api.example.com",
        )
        assert "custom.api.example.com" in card.cancel_url
        assert str(sub_id) in card.cancel_url
