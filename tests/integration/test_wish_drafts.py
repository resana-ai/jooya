"""Draft a search or an exclusion with a controlled model, never persist it implicitly."""

import json

import pytest
from jooya_agent.hunt.rules import clean_rule
from jooya_api.ai.wishes import _whole
from jooya_api.models.criteria import HuntCriteria
from jooya_api.models.rule import SeekerRule
from py_common.errors import JooyaException
from support import add_seeker, bearer, rows

OWNER = "usr_wish"
AI = "/ai/openai/v1/chat/completions"


@pytest.mark.parametrize("route", ["rules", "searches"])
async def test_invalid_sentences_cost_nothing(api, db, core, route):
    await add_seeker(db, OWNER)
    for sentence in ("", "   \t  \n ", "   work   ", "ش" * 501):
        response = await api.post(
            f"/v1/{route}/read", json={"text": sentence}, headers=bearer(OWNER)
        )
        assert response.status_code == 422
    assert core.called("POST", AI) == []


@pytest.mark.parametrize(
    "value",
    [
        "25", "25,0,0000", "25_000_000.5", "-25000000", "25M–3000000", "25 million",
        "25000000 USD", "1e7000000", 25_000_000.5, float("inf"), -25_000_000, True,
        "۷" * 5000, ["25000000"], {"toman": 25000000},
    ],
)
def test_no_digit_reassembly_or_unstated_currency(value):
    assert _whole(value) == 0


@pytest.mark.parametrize("value", ["25,000,000", "۲۵٬۰۰۰٬۰۰۰", "٢٥٠٠٠٠٠٠", 25_000_000])
def test_explicit_whole_toman(value):
    assert _whole(value) == 25_000_000


def test_numeric_symbols_are_not_decimal_pay():
    with pytest.raises(JooyaException):
        clean_rule("pay_below", "²")


async def test_review_never_creates_a_rule_or_starts_a_search(api, db, core):
    await add_seeker(db, OWNER)
    headers = bearer(OWNER)
    rule = {"text": "پیشنهادهای زیر ۲۵ میلیون را کنار بگذار"}
    search = {"text": "Show remote Python jobs over 25 million toman on Fridays."}
    core.answer = json.dumps({"kind": "pay_below", "value": "۲۵٬۰۰۰٬۰۰۰"})
    proposed = await api.post("/v1/rules/read", json=rule, headers=headers)
    assert proposed.status_code == 200
    assert proposed.json() == {"kind": "pay_below", "value": "250000000"}

    core.answer = json.dumps(
        {
            "name": "Python roles", "target_roles": ["Python"], "remote_preference": "remote_only",
            "days": ["fri"], "min_salary_toman": "25,000,000",
        }
    )
    draft = await api.post("/v1/searches/read", json=search, headers=headers)
    assert draft.status_code == 200
    assert draft.json() == {
        "name": "Python roles", "target_roles": ["Python"], "remote_preference": "remote_only",
        "cities": [], "days": [4], "hour": 8, "min_salary": 250_000_000,
    }

    core.answer = json.dumps({"kind": "pay_below", "value": "-25000000"})
    assert (await api.post("/v1/rules/read", json=rule, headers=headers)).status_code == 422
    core.answer = json.dumps({"target_roles": [False, {"role": "plumber"}]})
    assert (await api.post("/v1/searches/read", json=search, headers=headers)).status_code == 422
    core.answer = json.dumps({"target_roles": ["Python"], "hour": True, "min_salary_toman": "25000.00"})
    response = await api.post("/v1/searches/read", json=search, headers=headers)
    assert response.status_code == 200
    assert response.json()["hour"] == 8 and response.json()["min_salary"] is None
    assert not await rows(db, SeekerRule)
    assert len(await rows(db, HuntCriteria)) == 1  # Only the original default search.
