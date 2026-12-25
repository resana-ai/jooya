from datetime import date

import pytest
from jooya_agent.hunt.rules import clean_rule, matches
from jooya_agent.matching.evidence import find_evidence, is_quote
from py_common.errors import JooyaException
from py_common.tehran import jalali

POSTING = {
    "title": "برنامه‌نویس پایتون",
    "description": "با پایتون سرویس می‌نویسید. ماهی دو بار شیفت شب دارید.",
    "requirements": ["پایتون", "داکر"],
    "company_name": "شرکت آلفا",
    "city": "تهران",
    "remote_type": "on_site",
    "salary_amount": 400,
    "salary_max": 600,
    "match": {"title": True, "matched": ["پایتون"], "missing": ["داکر"]},
}


def test_every_reason_carries_the_postings_own_words():
    found = {(e["side"], e["name"]): e["quote"] for e in find_evidence(POSTING)}
    assert found[("for", "پایتون")] == "با پایتون سرویس می‌نویسید."
    assert found[("against", "داکر")] == "داکر"
    silent = find_evidence({"title": "x", "match": {}})
    assert [(e["about"], e["quote"]) for e in silent] == [("no_pay", None), ("no_skills", None)]


@pytest.mark.parametrize(
    ("quote", "there"),
    [
        ("ماهی دو بار شیفت شب", True),
        ("«ماهی دو بار  شیفت شب دارید»", True),
        ("ماهی سه بار شیفت شب", False),
        ("شب", False),  # too short to say anything
    ],
)
def test_a_quote_must_stand_in_the_posting(quote, there):
    assert is_quote(POSTING, quote) is there


@pytest.mark.parametrize(
    ("kind", "value", "hit"),
    [
        ("no_pay", "", False),
        ("pay_below", "601", True),
        ("pay_below", "600", False),
        ("title_has", "پایتون", True),
        ("title_has", "پای", False),
        ("text_has", "شیفت شب", True),
        ("company", "آلفا", True),
        ("city", "تهران", True),
        ("mode", "on_site", True),
        ("mode", "remote", False),
    ],
)
def test_rules_match_what_they_say(kind, value, hit):
    assert matches(kind, value, POSTING) is hit
    unknown = {"title": "", "company_name": ""}
    assert matches(kind, value, unknown) is (kind == "no_pay")


@pytest.mark.parametrize(
    ("kind", "value"), [("pay_below", "x"), ("mode", ""), ("company", " "), ("magic", "xx")]
)
def test_a_rule_that_means_nothing_is_refused(kind, value):
    with pytest.raises(JooyaException):
        clean_rule(kind, value)


def test_persian_dates():
    assert jalali(date(2026, 12, 23)) == "۱۴۰۵/۱۰/۰۲"
    assert jalali(date(2027, 3, 21)) == "۱۴۰۶/۰۱/۰۱"
    assert jalali(date(2025, 3, 20)) == "۱۴۰۳/۱۲/۳۰"
