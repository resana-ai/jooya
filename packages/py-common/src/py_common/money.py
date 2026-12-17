"""Monthly pay as an assistant sends it. People say toman, postings carry rials, and a model sometimes drops
the word "million" or mixes the two up. Such an amount is refused with what to send, never guessed."""

from typing import Any

LOWEST, HIGHEST = 1_000_000, 200_000_000  # toman a month; the page has no such limits
PAY = "Toman a month as a whole number, with every zero: 25 million toman is 25000000. Not rials."


def _number(toman: int, million: str, thousand: str, joint: str) -> str:
    millions, rest = divmod(toman, 1_000_000)
    thousands, ones = divmod(rest, 1_000)
    parts = [f"{millions:,} {million}"] * bool(millions) + [f"{thousands} {thousand}"] * bool(thousands)
    return joint.join(parts + [str(ones)] * bool(ones or not parts))


def in_words(toman: int) -> str:
    """25000000 is ``25 million toman a month (۲۵ میلیون تومان در ماه)``."""
    persian = _number(toman, "میلیون", "هزار", " و ").translate(str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬"))
    return f"{_number(toman, 'million', 'thousand', ' ')} toman a month ({persian} تومان در ماه)"


def plausible(toman: int) -> bool:
    return LOWEST <= toman <= HIGHEST


def whole_digits(value: Any) -> Any:
    """``"۲۵٬۰۰۰٬۰۰۰"`` as a number. Anything that is not only a number stays as it is and is refused."""
    if isinstance(value, str):
        digits = "".join(c for c in value if c not in " ,،٬_")
        return int(digits) if digits.isdecimal() else value
    return value


def rials(toman: int, page: str) -> int:
    if plausible(toman):
        return toman * 10
    raise ValueError(
        f"implausible-pay: {in_words(toman)} cannot be right, nothing changed. Send toman a month with every zero, "
        f"for example 25000000 for 25 million toman; if the amount was in rials, divide it by 10. If the person "
        f"really means {toman:,} toman, they can set it on {page}"
    )
