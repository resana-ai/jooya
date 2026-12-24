"""Only complete original text can be selected by the interactive free model."""

import json

import pytest
from jooya_agent.models.opportunity import Opportunity
from jooya_api.ai import AIUnavailable
from jooya_api.ai.reading import read_opening
from support import add_opportunity, add_seeker, bearer, rows

ME = "usr_quote"
ROUTE = "/ai/openai/free/v1/chat/completions"
BENEFIT = "The team supports flexible hours."
CONCERN = "شیفت آخر هفته الزامی است."
SECRET = "private@example.test"
POSTING = {
    "title": "Developer",
    "description": f"{BENEFIT}\nContact {SECRET}.\n{CONCERN}\n{BENEFIT}",
}


def opt_in(monkeypatch):
    monkeypatch.setenv("JOOYA_AI_QUOTES_MAX_TOKENS", "1800")


async def test_id_selection_uses_only_the_exact_safe_lines(api, db, core, monkeypatch):
    opt_in(monkeypatch)
    oid = await add_opportunity(db, await add_seeker(db, ME), raw_posting=POSTING)
    core.answer = '{"for":[2],"against":[3]}'
    response = await api.post(f"/v1/opportunities/{oid}/read", headers=bearer(ME))
    assert response.status_code == 200
    [sent] = core.called("POST", ROUTE)
    assert sent["max_tokens"] == 1800
    assert sent["messages"][1]["content"] == f"1: Developer\n2: {BENEFIT}\n3: {CONCERN}"
    assert SECRET not in json.dumps(sent)
    [saved] = await rows(db, Opportunity)
    assert saved.raw_posting == POSTING
    assert saved.evidence == response.json()["evidence"]
    assert [(e["side"], e["quote"]) for e in saved.evidence if e["by"] == "model"] == [
        ("for", BENEFIT),
        ("against", CONCERN),
    ]


@pytest.mark.parametrize(
    "answer",
    [
        '{"for":[2,2],"against":[]}',
        '{"for":[2],"against":[2]}',
        '{"for":[0],"against":[]}',
        '{"for":[-1],"against":[]}',
        '{"for":[4],"against":[]}',
        '{"for":[true],"against":[]}',
        '{"for":["2"],"against":[]}',
        '{"for":[2.0],"against":[]}',
        '{"for":[{"quote":"invented"}],"against":[]}',
        '{"for":[2],"against":[],"more":true}',
        '{"for":[],"for":[2],"against":[]}',
        '{"for":[2]}',
        '{"for":[2],"against":null}',
        '{"for":[2],"against":[]} suffix',
    ],
)
async def test_malformed_selection_rejects_the_whole_reply(api, core, monkeypatch, answer):
    opt_in(monkeypatch)
    core.answer = answer
    with pytest.raises(AIUnavailable):
        await read_opening(POSTING)
    assert len(core.called("POST", ROUTE)) == 1
    assert len(core.called("POST", "/ai/openai")) == 1


async def test_no_safe_candidates_or_partial_sentences_need_no_call(api, core, monkeypatch):
    opt_in(monkeypatch)
    assert await read_opening({"description": SECRET + "\n" + "x" * 6100}) == []
    assert core.called("POST", "/ai/openai") == []


async def test_late_reply_cannot_replace_newer_source(api, db, monkeypatch):
    from jooya_api.routes import opportunities

    oid = await add_opportunity(db, await add_seeker(db, ME), raw_posting=POSTING)
    changed = {"title": "Different job"}

    async def edit_while_waiting(posting):
        assert posting == POSTING
        async with db() as session:
            opp = await session.get(Opportunity, oid)
            opp.raw_posting = changed
            await session.commit()
        return [{"side": "for", "quote": BENEFIT, "about": "text", "by": "model"}]

    monkeypatch.setattr(opportunities, "read_opening", edit_while_waiting)
    result = await api.post(f"/v1/opportunities/{oid}/read", headers=bearer(ME))
    assert result.status_code == 409
    [saved] = await rows(db, Opportunity)
    assert saved.raw_posting == changed
    assert not saved.evidence


async def test_opt_in_only_touches_interactive_quotes(api, core, monkeypatch):
    from jooya_api.ai.reading import SYSTEM

    opt_in(monkeypatch)
    core.answer = json.dumps({"for": [{"quote": BENEFIT}], "against": []})
    meter = {}
    evidence = await read_opening(POSTING, meter=meter)
    assert meter["calls"] == 1
    assert next(r["quote"] for r in evidence if r["by"] == "model") == BENEFIT
    [asked] = core.called("POST", "/ai/openai/v1/chat/completions")
    assert asked["max_tokens"] == 700 and asked["messages"][0]["content"] == SYSTEM
    assert not core.called("POST", ROUTE)


def test_only_bounded_offsets_and_whole_sentences_are_eligible():
    from jooya_api.ai.reading import _spans

    text = "  " + BENEFIT + "   " + CONCERN + "  \n" + SECRET + "\n" + BENEFIT
    assert [text[a:b] for a, b in _spans(text)] == [BENEFIT, CONCERN]
    many = "\n".join(f"Line {i} is complete." for i in range(90))
    assert len(_spans(many)) == 48
    assert not _spans("x" * 5980 + ". " + BENEFIT)
