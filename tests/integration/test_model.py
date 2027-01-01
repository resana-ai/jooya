"""What a model may do: propose a letter and answer a question. Never decide, never send."""

import json

import pytest
from jooya_apply.models.package import ApplicationPackage
from support import add_opportunity, add_seeker, agent_bearer, bearer, job, rows

ME = "usr_model"
GOOD = (
    "با سلام و احترام،\nبرای موقعیت Senior Python Developer در digikala درخواست می‌دهم. "
    "با Python و FastAPI کار می‌کنم و مایلم در تیم شما از آن‌ها استفاده کنم.\n\nبا احترام"
)
GOOD_EN = (
    "Dear hiring team,\n\nI am applying for the Senior Python Developer position at digikala. "
    "I use Python and FastAPI and would be glad to discuss the position with you.\n\nKind regards"
)


@pytest.fixture
async def card(api, db):
    opp = await add_opportunity(db, await add_seeker(db, ME))
    body = (await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(ME))).json()
    return body["approval_card_id"]


async def draft(api, card, user=ME):
    return await api.post(f"/v1/approvals/{card}/draft", json={}, headers=bearer(user))


async def test_a_draft_is_only_a_proposal(api, db, core, card):
    [before] = await rows(db, ApplicationPackage)
    core.answer = GOOD
    got = await draft(api, card)
    assert (got.status_code, got.json()["letter"]) == (200, GOOD), got.text
    [after] = await rows(db, ApplicationPackage)
    assert after.cover_letter == before.cover_letter
    [asked] = core.called("POST", "/ai/openai")
    assert asked["model"] == "smart"
    assert core.called("POST", "/applications") == []


@pytest.mark.parametrize("finish", ["length", "content_filter", "tool_calls", "error", None])
async def test_incomplete_letter_never_becomes_a_proposal(api, db, core, card, finish):
    [before] = await rows(db, ApplicationPackage)
    core.answer = GOOD
    core.answer_finish = finish
    response = await draft(api, card)
    assert (response.status_code, response.json()["code"]) == (503, "ai-unavailable")
    assert "letter" not in response.json()
    [after] = await rows(db, ApplicationPackage)
    assert after.cover_letter == before.cover_letter
    assert len(core.called("POST", "/ai/openai")) == 1
    assert not core.called("POST", "/applications")


async def test_complete_looking_json_from_a_cutoff_cannot_fill_an_answer(api, db, core, card):
    core.answer = '{"1":"I work with Python."}'
    core.answer_finish = "length"
    response = await api.post(
        f"/v1/approvals/{card}/answers",
        json={"questions": ["Which tools?"], "language": "en"},
        headers=bearer(ME),
    )
    assert response.status_code == 200
    assert response.json()["model_answered"] is False
    [package] = await rows(db, ApplicationPackage)
    [answer] = package.answers
    assert answer["question"] == "Which tools?"
    assert answer["answer"] == "" and answer["by"] == "person" and not answer["send"]
    assert len(core.called("POST", "/ai/openai")) == 1
    assert not core.called("POST", "/applications")


async def test_a_draft_that_claims_more_is_refused(api, core, card):
    core.answer = GOOD.replace("کار می‌کنم", "ده سال کار کرده‌ام")
    got = await draft(api, card)
    assert (got.status_code, got.json()["code"]) == (422, "draft-refused")


@pytest.mark.parametrize(
    ("language", "word", "candidate"),
    [("en", "English", GOOD_EN + "\n[Your name]"), ("fa", "Persian", GOOD + "\n[نام شما]")],
)
async def test_plain_letter_asks_for_a_complete_ending_and_refuses_name_slots(
    api, db, core, card, language, word, candidate
):
    style = {"length": "short", "tone": "warm"}
    assert (await api.put("/v1/seekers/me/letters", json=style, headers=bearer(ME))).is_success
    [before] = await rows(db, ApplicationPackage)
    core.answer = candidate
    got = await api.post(
        f"/v1/approvals/{card}/draft", json={"language": language}, headers=bearer(ME)
    )
    assert (got.status_code, got.json()["code"]) == (422, "draft-refused")
    assert "letter" not in got.json()
    [asked] = core.called("POST", "/ai/openai")
    system, data = asked["messages"]
    instructions = system["content"]
    assert asked["model"] == "smart" and system["role"] == "system"
    assert word in instructions and "warm" in instructions and "35 to 70" in instructions
    assert "JOB title" in instructions and "detail from FACTS" in instructions
    assert "thank" in instructions.lower() and "signature" in instructions
    assert "Python" not in instructions and "Python" in data["content"]
    [after] = await rows(db, ApplicationPackage)
    assert after.cover_letter == before.cover_letter and not core.called("POST", "/applications")


async def test_manual_questions_never_use_quota_sources_or_ai(api, db, core, card, monkeypatch):
    from jooya_api.routes import approvals

    def forbidden(*args, **kwargs):
        pytest.fail("manual entry must not use personal sources, model quota or a model")

    for name in ("spend", "earlier_answers", "answers_with_model", "facts_of"):
        monkeypatch.setattr(approvals, name, forbidden)
    url = f"/v1/approvals/{card}/questions"
    body = {"questions": ["  Which   tools? ", "Which tools?", "سابقه کار؟"]}
    first = await api.post(url, json=body, headers=bearer(ME))
    assert first.status_code == 200
    assert first.json()["model_answered"] is False
    answers = first.json()["answers"]
    assert [a["question"] for a in answers] == ["Which tools?", "سابقه کار؟"]
    assert all(
        entry["answer"] == "" and entry["by"] == "person" and entry["send"] is False
        for entry in answers
    )
    replay = await api.post(url, json=body, headers=bearer(ME))
    assert replay.json() == first.json()
    [package] = await rows(db, ApplicationPackage)
    assert package.answers == answers
    assert not core.called("POST", "/ai/") and not core.called("POST", "/applications")


async def test_manual_questions_require_pending_personal_review(api, db, core, card):
    await add_seeker(db, "usr_elsewhere")
    url = f"/v1/approvals/{card}/questions"
    body = {"questions": ["Which tools?"]}
    for headers, code in (
        (agent_bearer(ME), 403),
        (bearer(ME, "jooya.applications:read"), 403),
        (bearer("usr_elsewhere"), 404),
    ):
        assert (await api.post(url, json=body, headers=headers)).status_code == code
    for invalid in ({"questions": ["   "]}, {"questions": ["x  "]}, {**body, "send": True}):
        assert (await api.post(url, json=invalid, headers=bearer(ME))).status_code == 422
    await api.post("/v1/emergency/stop", headers=bearer(ME))
    assert (await api.post(url, json=body, headers=bearer(ME))).status_code == 423
    [package] = await rows(db, ApplicationPackage)
    assert not package.answers and not core.called("POST", "/ai/")


async def test_disabled_api_does_not_spend_an_ai_attempt(api, core, card, monkeypatch):
    from jooya_api.routes import approvals

    def forbidden(*args, **kwargs):
        pytest.fail("disabled application AI cannot use a model or a quota slot")

    monkeypatch.setenv("JOOYA_AI_ENABLED", "false")
    for name in ("spend", "answers_with_model", "draft_with_model"):
        monkeypatch.setattr(approvals, name, forbidden)
    got = await draft(api, card)
    assert (got.status_code, got.json()["code"]) == (503, "ai-unavailable")
    for route in ("answers", "questions"):
        result = await api.post(
            f"/v1/approvals/{card}/{route}",
            json={"questions": ["Which tools?"]},
            headers=bearer(ME),
        )
        assert result.status_code == 200
        assert result.json()["model_answered"] is False
        [answer] = result.json()["answers"]
        assert not answer["answer"] and answer["by"] == "person" and not answer["send"]
    assert not core.called("POST", "/ai/") and not core.called("POST", "/applications")


async def test_manual_answers_can_request_one_later_suggestion(api, core, card):
    url = f"/v1/approvals/{card}"
    body = {"questions": [f"Question {i}?" for i in range(10)]}
    first = await api.post(url + "/questions", json=body, headers=bearer(ME))
    before = first.json()["answers"]
    assert len(before) == 10
    extra = await api.post(
        url + "/questions", json={"questions": ["One too many?"]}, headers=bearer(ME)
    )
    assert extra.status_code == 422 and not core.called("POST", "/ai/")
    core.answer = '{"1":"Python"}'
    later = await api.post(
        url + "/answers",
        json={"questions": ["Question 0?"], "language": "en"},
        headers=bearer(ME),
    )
    revised = later.json()["answers"]
    assert revised[0] == {**before[0], "answer": "Python", "by": "model", "send": False}
    assert revised[1:] == before[1:]
    assert len(core.called("POST", "/ai/openai")) == 1
    replay = await api.post(url + "/questions", json=body, headers=bearer(ME))
    assert replay.json()["answers"] == revised
    assert len(core.called("POST", "/ai/openai")) == 1 and not core.called("POST", "/applications")


async def test_no_model_and_no_right(api, db, core, card):
    got = await draft(api, card)
    assert (got.status_code, got.json()["code"]) == (503, "ai-unavailable")
    await add_seeker(db, "usr_stranger")
    assert (await draft(api, card, "usr_stranger")).status_code == 404
    await api.post("/v1/emergency/stop", headers=bearer(ME))
    assert (await draft(api, card)).status_code == 423


async def test_a_free_question_goes_to_the_model_with_the_persons_own_data(api, core, card):
    core.answer = "یک نامه منتظر تأیید شماست."
    ask = {
        "message": "وضعیت درخواست‌هایم چیست؟ شماره‌ام ۰۹۱۲۱۲۳۴۵۶۷ است",
        "history": [{"role": "user", "content": "سلام"}, {"role": "assistant", "content": "سلام"}],
    }
    turn = (await api.post("/v1/chat/turns", json=ask, headers=bearer(ME))).json()
    assert (turn["reply_text"], turn["by_model"]) == (core.answer, True)
    [asked] = core.called("POST", "/ai/openai")
    system, *turns = [m["content"] for m in asked["messages"]]
    assert "letters waiting for approval: 1" in system and "digikala" in system
    assert len(turns) == 3 and "۰۹۱۲" not in turns[-1] and "PHONE_MASKED" in turns[-1]


async def test_without_a_model_the_chat_says_so(api, card):
    turn = (
        await api.post("/v1/chat/turns", json={"message": "چه خبر؟"}, headers=bearer(ME))
    ).json()
    assert turn["by_model"] is False and "/hunt" in turn["reply_text"]


async def test_the_chat_hunts_on_request(api, db, core):
    await add_seeker(db, ME)
    core.jobs = [job("mjob_9", "Python Developer", "دیوار", ["Python"])]
    turn = (await api.post("/v1/chat/turns", json={"message": "/hunt"}, headers=bearer(ME))).json()
    assert turn["summary_card"]["opportunities"][0]["company_name"] == "دیوار"
    core.refuse["/search"] = (503, "")
    turn = (
        await api.post("/v1/chat/turns", json={"message": "جستجو کن"}, headers=bearer(ME))
    ).json()
    assert (
        turn["summary_card"] is None and "جست‌وجوی شغل رسانا الان جواب نمی‌دهد" in turn["reply_text"]
    )
    await api.post("/v1/emergency/stop", headers=bearer(ME))
    turn = (await api.post("/v1/chat/turns", json={"message": "/hunt"}, headers=bearer(ME))).json()
    assert "/resume" in turn["reply_text"]


@pytest.mark.parametrize("failure", [0, 404, 429, 503])
async def test_letter_budget_is_opt_in_and_cannot_fallback(
    api, db, core, card, monkeypatch, failure
):
    route = "/ai/openai/free/v1/chat/completions"
    core.answer = json.dumps({"letter": GOOD})
    if failure:
        core.refuse[route] = (failure, "free_model_unavailable")
    monkeypatch.setenv("JOOYA_AI_LETTER_MAX_TOKENS", "4096")
    response = await draft(api, card)
    assert response.status_code == (503 if failure else 200)
    [request] = core.called("POST", route)
    assert request["max_tokens"] == 4096 and request["model"] == "fast"
    assert request["response_format"] == {"type": "json_object", "name": "jooya_letter"}
    assert "temperature" not in request
    assert len(core.called("POST", "/ai/openai")) == 1
    assert not core.called("POST", "/applications")
    [package] = await rows(db, ApplicationPackage)
    assert package.cover_letter != GOOD


@pytest.mark.parametrize("budget", ["0", "-1200", "02000", "1500", "4097", "1.8", "yes", "1" * 100])
async def test_invalid_reasoning_budget_does_not_request_a_model(
    api, core, card, monkeypatch, budget
):
    monkeypatch.setenv("JOOYA_AI_LETTER_MAX_TOKENS", budget)
    assert (await draft(api, card)).status_code == 503
    assert core.called("POST", "/ai/openai") == []


async def test_reasoning_caps_are_separate_and_do_not_touch_automatic_hunts_or_answers(
    api, core, card, monkeypatch
):
    from jooya_api.ai.reading import read_opening

    fast = "/ai/openai/free/v1/chat/completions"
    ordinary = "/ai/openai/v1/chat/completions"
    for kind, cap in (("SEARCH", 1900), ("QUOTES", 2000), ("RULE", 1600)):
        monkeypatch.setenv(f"JOOYA_AI_{kind}_MAX_TOKENS", str(cap))
    core.answer = '{"kind":"city","value":"Tehran"}'
    assert (
        await api.post("/v1/rules/read", json={"text": "Leave out Tehran"}, headers=bearer(ME))
    ).status_code == 200
    core.answer = '{"target_roles":["Developer"]}'
    await api.post("/v1/searches/read", json={"text": "Developer roles"}, headers=bearer(ME))
    core.answer = '{"for": [], "against": []}'
    posting = {"title": "Developer", "description": "Flexible hours"}
    await read_opening(posting)
    await read_opening(posting, meter={})
    core.answer = '{"1":"I work with Python."}'
    await api.post(
        f"/v1/approvals/{card}/answers",
        json={"questions": ["Which tools?"], "language": "en"},
        headers=bearer(ME),
    )
    assert [row["max_tokens"] for row in core.called("POST", fast)] == [1600, 1900, 2000]
    assert [row["max_tokens"] for row in core.called("POST", ordinary)] == [700, 1500]


@pytest.mark.parametrize("language,word", [("en", "English"), ("fa", "Persian")])
async def test_compact_free_letter_preserves_the_fact_check(
    api, db, core, card, monkeypatch, language, word
):
    from jooya_api.ai.letter import FREE_SYSTEM

    monkeypatch.setenv("JOOYA_AI_LETTER_MAX_TOKENS", "2100")
    core.answer = json.dumps(
        {
            "letter": (
                GOOD + " من ۲۷ سال سابقه دارم."
                if language == "fa"
                else GOOD_EN + " I have 27 years of experience."
            )
        }
    )
    [before] = await rows(db, ApplicationPackage)
    response = await api.post(
        f"/v1/approvals/{card}/draft", json={"language": language}, headers=bearer(ME)
    )
    assert (response.status_code, response.json()["code"]) == (422, "draft-refused")
    [request] = core.called("POST", "/ai/openai/free/v1/chat/completions")
    system = request["messages"][0]["content"]
    assert system == FREE_SYSTEM.format(language=word, tone="plain", words="130")
    assert "up to 130" in system and "no minimum" in system
    assert "Keep each number and unit together" in system
    assert "Python" not in system and "27" not in system
    assert len(core.called("POST", "/ai/openai")) == 1
    [after] = await rows(db, ApplicationPackage)
    assert after.cover_letter == before.cover_letter and not core.called("POST", "/applications")


@pytest.mark.parametrize(
    ("language", "text"),
    [
        ("fa", GOOD),
        ("en", GOOD_EN),
        (
            "en",
            "Dear team,\n\nI work with Python and FastAPI. May we discuss the Python role?\n\nThank you.",
        ),
        (
            "fa",
            "سلام،\n\nبا پایتون و FastAPI کار می‌کنم. خوشحال می‌شوم دربارهٔ کار با پایتون در تیمتان گفت‌وگو کنیم.\n\nبا احترام",
        ),
    ],
)
async def test_only_a_complete_free_letter_in_the_chosen_language_is_returned(
    api, db, core, card, monkeypatch, language, text
):
    monkeypatch.setenv("JOOYA_AI_LETTER_MAX_TOKENS", "3200")
    (before,) = await rows(db, ApplicationPackage)
    core.answer = json.dumps({"letter": text}, ensure_ascii=False)
    response = await api.post(
        f"/v1/approvals/{card}/draft", json={"language": language}, headers=bearer(ME)
    )
    assert response.status_code == 200 and response.json() == {"letter": text}
    (after,) = await rows(db, ApplicationPackage)
    assert before.cover_letter == after.cover_letter
    assert not core.called("POST", "/applications")


@pytest.mark.parametrize(
    ("language", "text"),
    [
        ("en", GOOD_EN + " My stated facts are Python and FastAPI."),
        (
            "en",
            GOOD_EN
            + " I use Python and FastAPI and would be glad to discuss the position with you!",
        ),
        (
            "en",
            "Dear team,\n\nI work with Python and FastAPI. I work with Python and FastAPI!\n\nThank you.",
        ),
        ("fa", GOOD + " بر اساس اطلاعات ارائه‌شده با پایتون کار می‌کنم."),
        ("fa", GOOD + "\n\nبا Python و FastAPI کار می‌کنم و مایلم در تیم شما از آن‌ها استفاده کنم!"),
    ],
)
async def test_free_letter_declines_meta_commentary_or_a_repeated_sentence(
    api, db, core, card, monkeypatch, language, text
):
    monkeypatch.setenv("JOOYA_AI_LETTER_MAX_TOKENS", "3200")
    (before,) = await rows(db, ApplicationPackage)
    core.answer = json.dumps({"letter": text}, ensure_ascii=False)
    result = await api.post(
        f"/v1/approvals/{card}/draft", json={"language": language}, headers=bearer(ME)
    )
    assert result.status_code == 503
    assert "letter" not in result.json()
    (after,) = await rows(db, ApplicationPackage)
    assert after.cover_letter == before.cover_letter
    assert len(core.called("POST", "/ai/openai")) == 1
    assert not core.called("POST", "/applications")


@pytest.mark.parametrize(
    ("answer", "finish"),
    [
        (GOOD, "stop"),
        ('{"letter":' + json.dumps(GOOD) + ',"letter":"another"}', "stop"),
        (json.dumps({"letter": GOOD, "submit": True}), "stop"),
        (json.dumps({"letter": [GOOD]}), "stop"),
        (json.dumps({"letter": {"letter": GOOD}}), "stop"),
        (json.dumps({"letter": GOOD_EN}), "stop"),
        (json.dumps({"letter": GOOD}) + " extra", "stop"),
        (json.dumps({"letter": GOOD + "\x00"}), "stop"),
        (json.dumps({"letter": GOOD + "\ud800"}), "stop"),
        (json.dumps({"letter": GOOD}), "length"),
    ],
)
async def test_bad_structured_draft_is_never_retried_or_used(
    api, db, core, card, monkeypatch, answer, finish
):
    monkeypatch.setenv("JOOYA_AI_LETTER_MAX_TOKENS", "3200")
    (before,) = await rows(db, ApplicationPackage)
    core.answer, core.answer_finish = answer, finish
    response = await draft(api, card)
    assert (response.status_code, response.json()["code"]) == (503, "ai-unavailable")
    assert "letter" not in response.json()
    (after,) = await rows(db, ApplicationPackage)
    assert before.cover_letter == after.cover_letter
    assert len(core.called("POST", "/ai/openai")) == 1
    assert not core.called("POST", "/applications")


@pytest.mark.parametrize(
    ("draft_text", "expected"),
    [
        (GOOD_EN, GOOD_EN.replace("Kind regards", "I can start in May.\n\nKind regards")),
        (
            " ".join(GOOD_EN.splitlines()),
            " ".join(GOOD_EN.splitlines()) + "\n\nI can start in May.",
        ),
        (
            GOOD_EN.replace("\n\n", "\n"),
            GOOD_EN.replace("\n\n", "\n").replace(
                "\nKind regards", "\n\nI can start in May.\n\nKind regards"
            ),
        ),
    ],
)
async def test_closing_never_comes_before_the_greeting(api, core, card, draft_text, expected):
    style = {
        "language": "en",
        "tone": "formal",
        "length": "short",
        "closing": "I can start in May.",
    }
    assert (await api.put("/v1/seekers/me/letters", json=style, headers=bearer(ME))).is_success
    core.answer = draft_text
    got = await draft(api, card)
    assert got.json() == {"letter": expected}
    assert not core.called("POST", "/applications")


@pytest.mark.parametrize("changed", ["letter", "fact", "posting", "language", "pause"])
async def test_late_proposal_cannot_displace_newer_input(api, db, core, card, monkeypatch, changed):
    from jooya_agent.models.opportunity import Opportunity
    from jooya_api.routes import approvals
    from jooya_apply.models.fact import UserFact

    (before,) = await rows(db, ApplicationPackage)

    async def change_during_request(opp, facts, language, style):
        if changed == "pause":
            assert (await api.post("/v1/emergency/stop", headers=bearer(ME))).is_success
        elif changed == "language":
            response = await api.put(
                "/v1/seekers/me/letters", json={"language": "en"}, headers=bearer(ME)
            )
            assert response.is_success
        else:
            async with db() as session:
                if changed == "letter":
                    package = await session.get(ApplicationPackage, before.id)
                    package.cover_letter = GOOD_EN
                elif changed == "posting":
                    posting = await session.get(Opportunity, opp.id)
                    posting.title = "New role"
                else:
                    fact = await session.get(UserFact, facts[0].id)
                    fact.content = "Changed skill"
                await session.commit()
        return GOOD

    monkeypatch.setattr(approvals, "draft_with_model", change_during_request)
    got = await draft(api, card)
    assert got.status_code == (423 if changed == "pause" else 409)
    assert "letter" not in got.json()
    (after,) = await rows(db, ApplicationPackage)
    assert after.cover_letter == (GOOD_EN if changed == "letter" else before.cover_letter)
    assert not core.called("POST", "/applications")


@pytest.mark.parametrize("changed", ["fact", "recreated", "manual", "posting", "pause"])
async def test_late_screening_response_keeps_current_question_and_excludes_stale_answer(
    api, db, core, card, monkeypatch, changed
):
    from jooya_agent.models.opportunity import Opportunity
    from jooya_api.routes import approvals
    from jooya_apply.models.fact import UserFact

    (before,) = await rows(db, ApplicationPackage)
    question = "Which tools do you use?"
    manual = "My own answer."

    async def change_while_waiting(opp, facts, questions, language):
        assert questions == [question]
        if changed == "pause":
            assert (await api.post("/v1/emergency/stop", headers=bearer(ME))).is_success
        else:
            async with db() as session:
                row = await session.get(ApplicationPackage, before.id)
                (item,) = row.answers
                if changed == "recreated":
                    row.answers = [{**item, "id": "new-item"}]
                elif changed == "manual":
                    row.answers = [{**item, "answer": manual}]
                elif changed == "posting":
                    posting = await session.get(Opportunity, opp.id)
                    posting.company_name = "New employer"
                else:
                    await session.delete(await session.get(UserFact, facts[0].id))
                await session.commit()
        return {question: "I use Python."}

    monkeypatch.setattr(approvals, "answers_with_model", change_while_waiting)
    result = await api.post(
        f"/v1/approvals/{card}/answers",
        json={"language": "en", "questions": [question]},
        headers=bearer(ME),
    )
    assert result.status_code == (423 if changed == "pause" else 200)
    (after,) = await rows(db, ApplicationPackage)
    (answer,) = after.answers
    assert answer["question"] == question
    assert answer["answer"] == (manual if changed == "manual" else "")
    assert answer["by"] == "person" and not answer["send"]
    if changed in {"posting", "fact", "recreated"}:
        assert result.json()["model_answered"] is False
    assert not core.called("POST", "/applications")
