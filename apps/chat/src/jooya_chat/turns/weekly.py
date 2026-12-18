"""Read only the five reviewed counts in the person's latest saved report."""

from uuid import UUID

from jooya_agent.models.weekly_report import WeeklyReport
from py_common.tehran import DIGITS, jalali
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

LABELS = (
    ("postings_reviewed", "Postings reviewed", "آگهی‌های بررسی‌شده"),
    ("opportunities_found", "Opportunities", "فرصت‌ها"),
    ("applications_submitted", "Applications sent", "درخواست‌های ارسالی"),
    ("replies_received", "Replies", "پاسخ‌ها"),
    ("interviews_scheduled", "Interviews", "مصاحبه‌ها"),
)


async def weekly_text(session: AsyncSession, seeker_id: UUID, locale: str) -> str:
    """Use the report page's snapshot. Never generate or send a report while reading it."""
    saved = await session.scalar(
        select(WeeklyReport)
        .where(WeeklyReport.seeker_id == seeker_id)
        .order_by(WeeklyReport.week_end.desc())
        .limit(1)
    )
    fa = locale == "fa"
    if saved is None:
        return "هنوز گزارش هفتگی ذخیره‌شده‌ای ندارید." if fa else "You have no saved weekly reports yet."

    data = saved.report
    owned = isinstance(data, dict) and data.get("seeker_id") == str(seeker_id)
    counts = data.get("funnel") if owned else None
    if not isinstance(counts, dict) or any(
        type(counts.get(field)) is not int or counts[field] < 0 for field, _, _ in LABELS
    ):
        return (
            "نتوانستم آمار آخرین گزارش هفتگی را تأیید کنم. صفحهٔ گزارش‌ها را بررسی کنید."
            if fa else "I could not verify the latest weekly totals. Check the Reports page."
        )

    lines = [
        f"گزارش هفتگی {jalali(saved.week_end)}" if fa
        else f"Weekly report dated {saved.week_end.isoformat()}"
    ]
    for field, english, persian in LABELS:
        count = str(counts[field])
        lines.append(f"{persian} · {count.translate(DIGITS)}" if fa else f"{english} · {count}")
    return "\n".join(lines)
