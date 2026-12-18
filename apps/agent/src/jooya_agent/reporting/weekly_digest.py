"""
Friday Weekly Performance Digest & Funnel Analytics Generator — T072 [US7]

Enforces FR-030:
  "System MUST deliver a structured weekly analytics digest every Friday
   summarizing funnel statistics and pattern insights."

Aggregates:
  1. Discovery Funnel: Postings Evaluated -> Opportunities Found -> Applications Sent -> Replies -> Interviews.
  2. Actionable Pattern Insights: Remote vs On-Site reply rates, high-score conversion tiers, channel effectiveness.
  3. Formatted Markdown digests for Telegram, Bale, and Web dashboard display.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, AsyncContextManager, Callable, Dict, List, Optional

from jooya_api.models.seeker import Seeker
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from py_common.core_client import CoreClient, get_core_client
from py_common.db.session import session_scope, utcnow
from py_common.environment import check_environment
from py_common.events.outbox import emit_outbox_event
from py_common.logging import configure_logging, get_logger
from py_common.tehran import DIGITS, TEHRAN, jalali
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_agent.models.hunt_run import HuntRun
from jooya_agent.models.opportunity import Opportunity
from jooya_agent.models.weekly_report import WeeklyReport

# a stage the employer chose; having looked at an application is not a reply
REPLIES = {"in_review", "interview", "offer", "hired", "rejected"}

logger = get_logger("jooya_agent.reporting.weekly_digest")


@dataclass
class FunnelMetrics:
    """Funnel statistics for the 7-day reporting period."""
    postings_reviewed: int = 0
    opportunities_found: int = 0
    applications_submitted: int = 0
    replies_received: int = 0
    interviews_scheduled: int = 0

    @property
    def discovery_rate_pct(self) -> float:
        return round((self.opportunities_found / self.postings_reviewed * 100), 1) if self.postings_reviewed > 0 else 0.0

    @property
    def application_rate_pct(self) -> float:
        return round((self.applications_submitted / self.opportunities_found * 100), 1) if self.opportunities_found > 0 else 0.0

    @property
    def response_rate_pct(self) -> float:
        return round((self.replies_received / self.applications_submitted * 100), 1) if self.applications_submitted > 0 else 0.0

    @property
    def interview_rate_pct(self) -> float:
        return round((self.interviews_scheduled / self.applications_submitted * 100), 1) if self.applications_submitted > 0 else 0.0


@dataclass
class WeeklyDigestReport:
    """Complete weekly report structure."""
    seeker_id: uuid.UUID
    report_start_date: datetime
    report_end_date: datetime
    funnel: FunnelMetrics
    insights_fa: List[str] = field(default_factory=list)
    insights_en: List[str] = field(default_factory=list)
    channel_breakdown: Dict[str, int] = field(default_factory=dict)
    remote_breakdown: Dict[str, Dict[str, int]] = field(default_factory=dict)
    generated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "seeker_id": str(self.seeker_id),
            "report_start_date": self.report_start_date.isoformat(),
            "report_end_date": self.report_end_date.isoformat(),
            "funnel": {
                "postings_reviewed": self.funnel.postings_reviewed,
                "opportunities_found": self.funnel.opportunities_found,
                "applications_submitted": self.funnel.applications_submitted,
                "replies_received": self.funnel.replies_received,
                "interviews_scheduled": self.funnel.interviews_scheduled,
                "discovery_rate_pct": self.funnel.discovery_rate_pct,
                "application_rate_pct": self.funnel.application_rate_pct,
                "response_rate_pct": self.funnel.response_rate_pct,
                "interview_rate_pct": self.funnel.interview_rate_pct,
            },
            "insights_fa": self.insights_fa,
            "insights_en": self.insights_en,
            "channel_breakdown": self.channel_breakdown,
            "remote_breakdown": self.remote_breakdown,
            "generated_at": self.generated_at.isoformat(),
        }


class WeeklyDigestCompiler:
    """
    Compiles Friday performance digest by aggregating hunt runs, opportunities,
    and submissions over the prior 7 days.
    """

    @classmethod
    async def compile_seeker_digest(
        cls,
        session: AsyncSession,
        seeker_id: uuid.UUID,
        end_date: Optional[datetime] = None,
    ) -> WeeklyDigestReport:
        """Compile weekly metrics and generate grounded pattern insights."""
        current_end = end_date or datetime.now(timezone.utc)
        start_date = current_end - timedelta(days=7)

        # 1. Aggregate HuntRuns (postings evaluated)
        stmt_hunts = select(func.sum(HuntRun.postings_evaluated)).where(
            HuntRun.seeker_id == seeker_id,
            HuntRun.created_at >= start_date,
            HuntRun.created_at <= current_end,
        )
        res_hunts = await session.execute(stmt_hunts)
        postings_reviewed = res_hunts.scalar() or 0

        # 2. Count opportunities found
        stmt_opps = select(func.count(Opportunity.id)).where(
            Opportunity.seeker_id == seeker_id,
            Opportunity.created_at >= start_date,
            Opportunity.created_at <= current_end,
        )
        res_opps = await session.execute(stmt_opps)
        opportunities_found = res_opps.scalar() or 0

        # 3. Query ApplicationSubmissions
        stmt_subs = select(ApplicationSubmission).where(
            ApplicationSubmission.seeker_id == seeker_id,
            ApplicationSubmission.submitted_at >= start_date,
            ApplicationSubmission.submitted_at <= current_end,
        )
        res_subs = await session.execute(stmt_subs)
        submissions = list(res_subs.scalars().all())

        applications_submitted = 0
        replies_received = 0
        interviews_scheduled = 0
        channel_counts: Dict[str, int] = {}
        remote_stats: Dict[str, Dict[str, int]] = {
            "remote": {"sent": 0, "replied": 0},
            "on_site": {"sent": 0, "replied": 0},
            "hybrid": {"sent": 0, "replied": 0},
        }

        # Query packages & opportunities for remote stats
        for sub in submissions:
            if sub.status == "submitted":
                applications_submitted += 1
                channel_counts[sub.channel] = channel_counts.get(sub.channel, 0) + 1

                has_reply = sub.external_status in REPLIES
                if has_reply:
                    replies_received += 1

                if sub.external_status in {"interview", "offer", "hired"}:
                    interviews_scheduled += 1

                # Check remote type
                pkg_res = await session.execute(
                    select(ApplicationPackage).where(ApplicationPackage.id == sub.package_id)
                )
                pkg = pkg_res.scalar_one_or_none()
                if pkg:
                    opp_res = await session.execute(
                        select(Opportunity).where(Opportunity.id == pkg.opportunity_id)
                    )
                    opp = opp_res.scalar_one_or_none()
                    if opp:
                        rtype = opp.remote_type if opp.remote_type in remote_stats else "on_site"
                        remote_stats[rtype]["sent"] += 1
                        if has_reply:
                            remote_stats[rtype]["replied"] += 1

        funnel = FunnelMetrics(
            postings_reviewed=postings_reviewed,
            opportunities_found=opportunities_found,
            applications_submitted=applications_submitted,
            replies_received=replies_received,
            interviews_scheduled=interviews_scheduled,
        )

        # 4. Generate Grounded Pattern Insights
        insights_fa, insights_en = cls._generate_pattern_insights(funnel, remote_stats)

        report = WeeklyDigestReport(
            seeker_id=seeker_id,
            report_start_date=start_date,
            report_end_date=current_end,
            funnel=funnel,
            insights_fa=insights_fa,
            insights_en=insights_en,
            channel_breakdown=channel_counts,
            remote_breakdown=remote_stats,
            generated_at=current_end,
        )

        logger.info(
            "Weekly digest report compiled",
            seeker_id=str(seeker_id),
            reviewed=funnel.postings_reviewed,
            submitted=funnel.applications_submitted,
            interviews=funnel.interviews_scheduled,
        )

        return report

    @classmethod
    def _generate_pattern_insights(
        cls,
        funnel: FunnelMetrics,
        remote_stats: Dict[str, Dict[str, int]],
    ) -> tuple[List[str], List[str]]:
        """Synthesize honest, actionable statistical insights."""
        fa_insights: List[str] = []
        en_insights: List[str] = []

        # Insight 1: Remote vs On-site reply rates
        remote_sent = remote_stats.get("remote", {}).get("sent", 0)
        remote_rep = remote_stats.get("remote", {}).get("replied", 0)
        onsite_sent = remote_stats.get("on_site", {}).get("sent", 0)
        onsite_rep = remote_stats.get("on_site", {}).get("replied", 0)

        if remote_sent >= 1 and onsite_sent >= 1:
            remote_rate = remote_rep / remote_sent
            onsite_rate = onsite_rep / onsite_sent
            if remote_rate > onsite_rate:
                fa_insights.append(
                    f"این هفته {remote_rep} تا از {remote_sent} درخواست دورکاری و {onsite_rep} تا از {onsite_sent} درخواست حضوری شما جواب گرفت."
                )
                en_insights.append(
                    f"This week {remote_rep} of {remote_sent} remote and {onsite_rep} of {onsite_sent} on-site applications got a reply."
                )
            elif onsite_rate > remote_rate:
                fa_insights.append(
                    f"این هفته {onsite_rep} تا از {onsite_sent} درخواست حضوری و {remote_rep} تا از {remote_sent} درخواست دورکاری شما جواب گرفت."
                )
                en_insights.append(
                    f"This week {onsite_rep} of {onsite_sent} on-site and {remote_rep} of {remote_sent} remote applications got a reply."
                )

        # Insight 2: Funnel health assessment
        if funnel.applications_submitted > 0 and funnel.interviews_scheduled > 0:
            fa_insights.append(f"{funnel.interview_rate_pct}٪ درخواست‌های شما به مصاحبه رسید.")
            en_insights.append(f"{funnel.interview_rate_pct}% of your applications led to an interview.")
        elif funnel.applications_submitted >= 3 and funnel.replies_received == 0:
            fa_insights.append("درخواست‌های این هفته هنوز جوابی نگرفته‌اند. اگر تا ۷ روز خبری نشود، جویا یک پیام پیگیری برایتان می‌نویسد.")
            en_insights.append("This week's applications have no reply yet. If you hear nothing for 7 days, Jooya writes a follow-up message for you.")

        if not fa_insights:
            fa_insights.append("درخواست‌های این هفته هنوز آن‌قدر نیست که بشود از آن نتیجه‌ای گرفت.")
            en_insights.append("There were too few applications this week to say more.")

        return fa_insights, en_insights

    @classmethod
    def format_markdown_digest(cls, report: WeeklyDigestReport, locale: str = "fa") -> str:
        """Render report as human-readable markdown message for chat channels."""
        is_fa = locale == "fa"
        f = report.funnel

        if is_fa:
            lines = [
                "📊 *گزارش هفتگی جویا*",
                f"از {jalali(report.report_start_date.astimezone(TEHRAN).date())} تا {jalali(report.report_end_date.astimezone(TEHRAN).date())}",
                "",
                "📈 *۷ روز گذشتهٔ شما:*",
                f"  🔍 آگهی‌های بررسی‌شده: *{f.postings_reviewed:,}*",
                f"  🎯 فرصت‌های مناسب شما: *{f.opportunities_found:,}* ({f.discovery_rate_pct}٪ آگهی‌ها)",
                f"  📨 درخواست‌های ارسال‌شده: *{f.applications_submitted:,}*",
                f"  💬 جواب کارفرمایان: *{f.replies_received:,}* ({f.response_rate_pct}٪ درخواست‌ها)",
                f"  🎉 مصاحبه‌ها: *{f.interviews_scheduled:,}*",
                "",
                "💡 *نکته‌های این هفته:*",
            ]
            for ins in report.insights_fa:
                lines.append(f"  • {ins}")

            lines.append("")
            lines.append("جست‌وجوی روزانه از شنبه صبح ادامه پیدا می‌کند.")
        else:
            lines = [
                "📊 *Your weekly Jooya report*",
                f"{report.report_start_date.strftime('%Y-%m-%d')} to {report.report_end_date.strftime('%Y-%m-%d')}",
                "",
                "📈 *Your last 7 days:*",
                f"  🔍 Postings checked: *{f.postings_reviewed:,}*",
                f"  🎯 Openings that fit you: *{f.opportunities_found:,}* ({f.discovery_rate_pct}% of postings)",
                f"  📨 Applications sent: *{f.applications_submitted:,}*",
                f"  💬 Answers from employers: *{f.replies_received:,}* ({f.response_rate_pct}% of applications)",
                f"  🎉 Interviews: *{f.interviews_scheduled:,}*",
                "",
                "💡 *This week’s notes:*",
            ]
            for ins in report.insights_en:
                lines.append(f"  • {ins}")

            lines.append("")
            lines.append("The daily search goes on from Saturday morning.")

        text = "\n".join(lines)
        return text.replace(",", "٬").translate(DIGITS) if is_fa else text


def last_friday(now: datetime) -> date:
    return now.date() - timedelta(days=(now.weekday() - 4) % 7)


async def send_weekly_report(
    session: AsyncSession, seeker_id: uuid.UUID, core: CoreClient, now: datetime
) -> bool:
    """Compile the week once, then tell the person through Core. ``jooya.report.sent`` is published
    only when Core has taken the message; until then the next run tries again."""
    seeker = await session.get(Seeker, seeker_id, with_for_update=True)
    if seeker is None or seeker.status != "active":
        return False
    week_end = last_friday(now)
    stmt = select(WeeklyReport).where(
        WeeklyReport.seeker_id == seeker.id, WeeklyReport.week_end == week_end
    )
    row = (await session.execute(stmt)).scalars().first()
    if row is None:
        compiled = await WeeklyDigestCompiler.compile_seeker_digest(session, seeker.id, now)
        row = WeeklyReport(seeker_id=seeker.id, week_end=week_end, report=compiled.to_dict())
        session.add(row)
        await session.commit()  # kept even if Core cannot be reached now
        seeker = await session.get(
            Seeker, seeker_id, with_for_update=True, populate_existing=True
        )
        if seeker is None:
            return False
        await session.refresh(row)
    if row.notified_at is not None:
        return False
    funnel = row.report["funnel"]
    await core.notify(
        user_id=seeker.user_id,
        kind="jooya.weekly_report",
        title={"fa": "گزارش هفتگی جویا", "en": "Your weekly Jooya report"},
        body={
            "fa": f"{funnel['opportunities_found']} فرصت جدید، {funnel['applications_submitted']} درخواست فرستاده‌شده و {funnel['replies_received']} جواب.",
            "en": f"{funnel['opportunities_found']} new openings, {funnel['applications_submitted']} applications sent, {funnel['replies_received']} replies.",
        },
        link=os.environ.get("JOOYA_WEB_URL", "http://localhost:3340").rstrip("/") + "/reports",
        key=f"jooya-report-{row.id}",
    )
    row.notified_at = utcnow()
    await emit_outbox_event(
        session,
        "jooya.report.sent",
        "report",
        str(row.id),
        {
            "report_id": str(row.id),
            "user_id": seeker.user_id,
            "period_start": row.report["report_start_date"],
            "period_end": row.report["report_end_date"],
            "funnel": {k: v for k, v in funnel.items() if not k.endswith("_pct")},
            "channel": "core_inbox",
        },
    )
    return True


async def run_weekly_digest(
    sessions: Callable[[], AsyncContextManager[AsyncSession]] = session_scope,
    core: Optional[CoreClient] = None,
    now: Optional[datetime] = None,
) -> int:
    """Compile and announce the week for every active seeker. Returns how many were told."""
    moment, client, told = now or utcnow(), core or get_core_client(), 0
    async with sessions() as session:
        ids = (await session.execute(select(Seeker.id).where(Seeker.status == "active"))).scalars().all()
    for seeker_id in ids:
        try:
            async with sessions() as session:
                told += await send_weekly_report(session, seeker_id, client, moment)
        except Exception as exc:
            logger.error("Weekly report not delivered", seeker_id=str(seeker_id), error=type(exc).__name__)
    logger.info("Friday weekly digest run completed", candidates=len(ids), delivered=told)
    return told


def main() -> None:
    check_environment()
    configure_logging(service_name="jooya-weekly-digest")
    asyncio.run(run_weekly_digest())


if __name__ == "__main__":
    main()
