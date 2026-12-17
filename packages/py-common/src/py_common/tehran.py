"""Resana's people live by Tehran's clock and the Persian calendar."""

from datetime import date, datetime, timedelta, timezone

TEHRAN = timezone(timedelta(hours=3, minutes=30))  # no daylight saving since 1401
DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def midnight(now: datetime) -> datetime:
    """When the day of ``now`` began in Tehran."""
    return now.astimezone(TEHRAN).replace(hour=0, minute=0, second=0, microsecond=0)


def jalali(day: date) -> str:
    """``1405/10/02`` in Persian digits."""
    before = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    leap = day.year + 1 if day.month > 2 else day.year
    days = 355666 + 365 * day.year + (leap + 3) // 4 - (leap + 99) // 100 + (leap + 399) // 400
    days += day.day + before[day.month - 1]
    year = -1595 + 33 * (days // 12053)
    days %= 12053
    year += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        year += (days - 1) // 365
        days = (days - 1) % 365
    month, of_month = (1 + days // 31, 1 + days % 31) if days < 186 else (
        7 + (days - 186) // 30,
        1 + (days - 186) % 30,
    )
    return f"{year}/{month:02}/{of_month:02}".translate(DIGITS)
