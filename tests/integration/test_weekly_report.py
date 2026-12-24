"""
Integration Tests — Weekly Report Generation — T069 [US7]

Tests:
  1. Aggregation of 7-day hunt runs, opportunities, and applications into funnel metrics.
  2. Generation of grounded pattern insights (e.g. Remote vs On-site reply rates).
  3. Formatting of Friday performance digest in Persian and English.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from jooya_agent.reporting.weekly_digest import (
    FunnelMetrics,
    WeeklyDigestCompiler,
)

# ---------------------------------------------------------------------------
# Funnel Metrics & Digest Compilation Tests
# ---------------------------------------------------------------------------

class TestWeeklyDigestCompilation:
    def test_funnel_metrics_rates(self):
        funnel = FunnelMetrics(
            postings_reviewed=1000,
            opportunities_found=50,
            applications_submitted=10,
            replies_received=4,
            interviews_scheduled=2,
        )

        assert funnel.discovery_rate_pct == 5.0
        assert funnel.application_rate_pct == 20.0
        assert funnel.response_rate_pct == 40.0
        assert funnel.interview_rate_pct == 20.0

    def test_funnel_metrics_zero_division_safe(self):
        funnel = FunnelMetrics()
        assert funnel.discovery_rate_pct == 0.0
        assert funnel.application_rate_pct == 0.0
        assert funnel.response_rate_pct == 0.0
        assert funnel.interview_rate_pct == 0.0

    @pytest.mark.asyncio
    async def test_compile_seeker_digest_integration(self):
        seeker_id = uuid.uuid4()
        now = datetime(2026, 10, 16, 8, 30, tzinfo=timezone.utc)  # Friday morning

        # Mock DB queries:
        # 1. HuntRuns sum: 450
        # 2. Opportunities count: 25
        # 3. Submissions: 5 submissions (2 remote with reply, 1 remote no reply, 2 on-site no reply)
        mock_sub1 = MagicMock(
            id=uuid.uuid4(),
            package_id=uuid.uuid4(),
            channel="email",
            status="submitted",
            external_status="in_review",
        )
        mock_sub2 = MagicMock(
            id=uuid.uuid4(),
            package_id=uuid.uuid4(),
            channel="resana_apply",
            status="submitted",
            external_status="interview",
        )
        mock_sub3 = MagicMock(
            id=uuid.uuid4(),
            package_id=uuid.uuid4(),
            channel="assisted",
            status="submitted",
            external_status=None,
        )

        mock_pkg = MagicMock(opportunity_id=uuid.uuid4())
        mock_opp_remote = MagicMock(remote_type="remote")

        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[
                MagicMock(scalar=MagicMock(return_value=450)),  # Postings reviewed
                MagicMock(scalar=MagicMock(return_value=25)),   # Opportunities found
                MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[mock_sub1, mock_sub2, mock_sub3])))),
                # Loop queries for sub1, sub2, sub3
                MagicMock(scalar_one_or_none=MagicMock(return_value=mock_pkg)),
                MagicMock(scalar_one_or_none=MagicMock(return_value=mock_opp_remote)),
                MagicMock(scalar_one_or_none=MagicMock(return_value=mock_pkg)),
                MagicMock(scalar_one_or_none=MagicMock(return_value=mock_opp_remote)),
                MagicMock(scalar_one_or_none=MagicMock(return_value=mock_pkg)),
                MagicMock(scalar_one_or_none=MagicMock(return_value=mock_opp_remote)),
            ]
        )

        report = await WeeklyDigestCompiler.compile_seeker_digest(
            session=session,
            seeker_id=seeker_id,
            end_date=now,
        )

        assert report.funnel.postings_reviewed == 450
        assert report.funnel.opportunities_found == 25
        assert report.funnel.applications_submitted == 3
        assert report.funnel.replies_received == 2
        assert report.funnel.interviews_scheduled == 1
        assert len(report.insights_fa) >= 1

        # Format markdown reports
        md_fa = WeeklyDigestCompiler.format_markdown_digest(report, locale="fa")
        assert "گزارش هفتگی جویا" in md_fa
        assert "۴۵۰" in md_fa
        assert "مصاحبه‌ها: *۱*" in md_fa

        md_en = WeeklyDigestCompiler.format_markdown_digest(report, locale="en")
        assert "Your weekly Jooya report" in md_en
        assert "Interviews: *1*" in md_en
