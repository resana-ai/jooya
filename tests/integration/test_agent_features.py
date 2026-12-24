"""Several searches, the overnight list, the application kit, learned rules, follow-ups, trial runs and
the history of a run, against a stand-in Core."""

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
from jooya_agent.hunt import daily_hunt
from jooya_agent.hunt.daily_hunt import run_daily_hunt
from jooya_agent.models.hunt_run import HuntRun
from jooya_agent.models.opportunity import Opportunity
from jooya_api.ai import answers
from jooya_api.models.criteria import HuntCriteria
from jooya_api.models.rule import SeekerRule
from jooya_apply.followup.scheduler import FollowupScheduler
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.fact import UserFact
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from jooya_apply.service import send_submission
from py_common.db.session import session_scope
from support import add_opportunity, add_seeker, agent_bearer, approve, bearer, job, rows

ME, OTHER = "usr_me", "usr_other"
WEDNESDAY = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)  # 13:30 in Tehran


@pytest.fixture
def at(monkeypatch):
    """Sets the worker's clock."""

    def set_clock(when):
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return when.astimezone(tz)

        monkeypatch.setattr(daily_hunt, "datetime", Clock)

    return set_clock


def recent(**extra):
    return {"posted_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(), **extra}


async def dismiss(api, db, seeker, reason, count, **values):
    for n in range(count):
        extra = {k: v(n) if callable(v) else v for k, v in values.items()}
        opp = await add_opportunity(db, seeker, f"{reason}{n}", **extra)
        body = {"reason": reason}
        answer = await api.post(f"/v1/opportunities/{opp}/dismiss", json=body, headers=bearer(ME))
        assert answer.status_code == 200


# --- 1. several searches -----------------------------------------------------

SEARCH = {"name": "دورکاری", "target_roles": ["Data Engineer"], "hour": 21, "days": [2], "daily_limit": 1}


async def test_searches_run_at_their_own_time_with_their_own_limit(api, db, core, at):
    await add_seeker(db, ME)
    made = await api.post("/v1/searches", json=SEARCH, headers=bearer(ME))
    assert made.status_code == 201 and made.json()["is_main"] is False
    listed = (await api.get("/v1/searches", headers=bearer(ME))).json()
    assert [s["is_main"] for s in listed] == [True, False]
    core.jobs = [
        job("1", "Python Developer", "a", ["Python"]),
        job("2", "Data Engineer", "b", ["Python"]),
        job("3", "Data Engineer", "c", ["Python"]),
    ]

    at(WEDNESDAY)
    assert len(await run_daily_hunt(session_scope)) == 1  # only the main one is due by now
    assert await run_daily_hunt(session_scope) == []  # and it ran today
    at(WEDNESDAY + timedelta(hours=8))
    (stats,) = await run_daily_hunt(session_scope)
    assert stats["opportunities_found"] == 1  # two fit; one a day
    second = next(r for r in await rows(db, HuntRun) if r.search_name == "دورکاری")
    assert {"kind": "skipped", "rule": "limit", "count": 1, "limit": 1} in second.steps

    at(WEDNESDAY + timedelta(days=1))  # Thursday: no day of either search
    assert await run_daily_hunt(session_scope) == []


async def test_a_search_can_be_changed_switched_off_and_removed(api, db, core, at):
    await add_seeker(db, ME)
    main = (await api.get("/v1/searches", headers=bearer(ME))).json()[0]
    path = f"/v1/searches/{main['id']}"
    assert (await api.delete(path, headers=bearer(ME))).status_code == 409
    off = {"target_roles": ["Go Developer"], "is_active": False}
    assert (await api.put(path, json=off, headers=bearer(ME))).json()["is_active"] is False
    at(WEDNESDAY)
    assert await run_daily_hunt(session_scope) == []

    extra = (await api.post("/v1/searches", json=SEARCH, headers=bearer(ME))).json()
    core.jobs = [job("2", "Data Engineer", "b", ["Python"])]
    found = await api.post(f"/v1/opportunities/hunt?search_id={extra['id']}", headers=bearer(ME))
    assert found.json()["opportunities_found"] == 1
    await add_seeker(db, OTHER)
    path = f"/v1/searches/{extra['id']}"
    assert (await api.put(path, json=SEARCH, headers=bearer(OTHER))).status_code == 404
    assert (await api.delete(path, headers=bearer(OTHER))).status_code == 404
    assert (await api.delete(path, headers=bearer(ME))).status_code == 204
    assert len(await rows(db, Opportunity)) == 1  # what it found stays
    by_agent = await api.post("/v1/searches", json=SEARCH, headers=agent_bearer(ME))
    assert by_agent.status_code == 201  # the person's assistant may; they can delete it


async def test_a_sentence_becomes_a_search_the_person_checks(api, db, core):
    await add_seeker(db, ME)
    body = {"text": "شنبه‌ها ساعت ۹ برنامه‌نویسی دورکاری بالای ۶۰ میلیون پیدا کن"}
    assert (await api.post("/v1/searches/read", json=body, headers=bearer(ME))).status_code == 503
    core.answer = json.dumps(
        {
            "name": "دورکاری",
            "target_roles": ["برنامه‌نویس"],
            "cities": [],
            "hour": 9,
            "days": ["sat"],
            "remote_preference": "remote_only",
            "min_salary_toman": 60000000,
        }
    )
    draft = (await api.post("/v1/searches/read", json=body, headers=bearer(ME))).json()
    assert (draft["min_salary"], draft["hour"], draft["days"]) == (600_000_000, 9, [5])
    core.answer = core.answer.replace("60000000", "60")  # no pay is better than a wrong one
    draft = (await api.post("/v1/searches/read", json=body, headers=bearer(ME))).json()
    assert draft["min_salary"] is None and draft["hour"] == 9
    assert len(await rows(db, HuntCriteria)) == 1  # nothing was saved


# --- 2. the overnight list and 7. the history of a run ----------------------


async def test_the_night_brings_quoted_reasons_and_letters_that_wait(api, db, core, at):
    skills = ["Python", "FastAPI", "Docker"]  # with the title, 90: enough to prepare by itself
    await add_seeker(
        db, ME, autonomy_level="autonomous_within_limits", intake_state={"skills": skills}
    )
    text = "You build APIs in Python. Night shifts twice a month."
    core.jobs = [
        job("1", "Python Developer", "a", skills, description_fa=text)
    ]
    core.answer = json.dumps(
        {
            "for": [{"quote": "You build APIs in Python"}],
            "against": [{"quote": "Night shifts twice a month."}, {"quote": "Weekends are unpaid"}],
        }
    )
    at(WEDNESDAY)
    (stats,) = await run_daily_hunt(session_scope)
    assert stats["prepared"] == 1 and stats["status"] == "completed"

    night = (await api.get("/v1/opportunities/overnight", headers=bearer(ME))).json()
    (opening,) = night["openings"]
    assert opening["approval_card_id"]
    quotes = {(e["side"], e["quote"], e["by"]) for e in opening["evidence"]}
    assert ("against", "Night shifts twice a month.", "model") in quotes
    assert not any("Weekends" in (e["quote"] or "") for e in opening["evidence"])  # not in it
    run = night["runs"][0]
    assert run["model_calls"] == 1
    assert [s["kind"] for s in run["steps"]][-2:] == ["read", "prepared"]

    path = f"/v1/opportunities/hunts/{run['id']}"
    page = (await api.get(path, headers=bearer(ME))).json()
    assert page["can_undo"] is True and len(page["openings"]) == 1
    back = await api.post(f"{path}/undo", headers=bearer(ME))
    assert back.json()["status"] == "undone" and back.json()["openings"] == []
    assert [c.decision for c in await rows(db, ApprovalCard)] == ["rejected"]
    assert [s.status for s in await rows(db, ApplicationSubmission)] == ["cancelled"]
    assert core.called("POST", "/applications") == []
    assert (await api.post(f"{path}/undo", headers=bearer(ME))).status_code == 409
    found = await api.post("/v1/opportunities/hunt", headers=bearer(ME))
    assert found.json()["opportunities_found"] == 1  # a later search may bring it again


async def test_a_run_without_a_model_still_has_reasons(api, db, core, at):
    await add_seeker(db, ME)
    silent = {"salary_min": None, "salary_max": None}
    core.jobs = [job("1", "Python Developer", "a", ["Python", "Kafka"], **silent)]
    at(WEDNESDAY)
    (stats,) = await run_daily_hunt(session_scope)
    assert stats["status"] == "completed"
    night = (await api.get("/v1/opportunities/overnight", headers=bearer(ME))).json()
    (opening,) = night["openings"]
    against = [
        (e["about"], e["name"], e["quote"]) for e in opening["evidence"] if e["side"] == "against"
    ]
    assert against == [("skill", "Kafka", "Kafka"), ("no_pay", None, None)]
    read = await api.post(f"/v1/opportunities/{opening['id']}/read", headers=bearer(ME))
    assert read.status_code == 503


async def test_a_running_search_can_be_stopped_and_only_by_its_person(api, db):
    seeker = await add_seeker(db, ME)
    await add_seeker(db, OTHER)
    async with session_scope() as session:
        run = HuntRun(seeker_id=seeker, run_type="scheduled_daily", status="working")
        session.add(run)
    path = f"/v1/opportunities/hunts/{run.id}"
    for method, url in (("GET", path), ("POST", f"{path}/stop"), ("POST", f"{path}/undo")):
        assert (await api.request(method, url, headers=bearer(OTHER))).status_code == 404
    assert (await api.post(f"{path}/undo", headers=bearer(ME))).status_code == 409
    assert (await api.post(f"{path}/stop", headers=bearer(ME))).json()["status"] == "stopped"
    assert await daily_hunt.prepare_best(session_scope, seeker, run.id, [run.id]) == 0


# --- 3. the application kit --------------------------------------------------


async def prepared(api, db):
    seeker = await add_seeker(db, ME)
    async with session_scope() as session:
        session.add(
            UserFact(user_id=ME, category="skill", content="Python", source="user_explicit")
        )
    opp = await add_opportunity(db, seeker)
    card = (await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(ME))).json()
    return card["approval_card_id"]


@pytest.mark.parametrize("interrupted", [False, True])
async def test_personal_delivery_cannot_switch_to_service_access(api, db, core, interrupted):
    import httpx
    from support import ALL_SCOPES

    card = await prepared(api, db)
    auth = bearer(ME, ALL_SCOPES + " core.apply:write", azp="jooya-web")
    path = f"/v1/approvals/{card}"
    code = (await api.get(f"{path}/summary", headers=auth)).json()["confirm"]
    original = core._answer
    keys = []

    def respond(request, endpoint):
        if endpoint == "/me/applications":
            assert request.headers["authorization"] == auth["Authorization"]
            assert "X-Resana-Org" not in request.headers
            keys.append(request.headers["idempotency-key"])
            if interrupted and len(keys) <= 3:
                return httpx.Response(503, json={"code": "CORE_UNAVAILABLE"})
            return httpx.Response(201, json={"application_id": "mapp_personal", "grant_id": "grant_personal"})
        return original(request, endpoint)

    core._answer = respond
    body = {
        "decision": "approved", "confirm": code, "expected_resume_id": "file_1",
        "edited_cover_letter": "Please review my application.",
    }
    decision = await api.post(f"{path}/decision", json=body, headers=auth)
    assert decision.status_code == 200
    assert not core.called("POST", "/grants")
    assert not core.called("POST", "/applications")
    submission_id = decision.json()["submission_id"]
    retry = f"/v1/submissions/{submission_id}/retry"
    review = {"expected_resume_id": "file_1"}
    if interrupted:
        assert decision.json()["status"] == "awaiting_user"
        assert decision.json()["status_reason"] == "review_delivery"
        await add_seeker(db, OTHER)
        other = bearer(OTHER, ALL_SCOPES + " core.apply:write", azp="jooya-web")
        assert (await api.post(retry, json=review, headers=other)).status_code == 404
        changed = await api.post(retry, json={"expected_resume_id": "file_other"}, headers=auth)
        assert changed.status_code == 409
        assert (await api.post(retry, json=review, headers=agent_bearer(ME))).status_code == 403
        decision = await api.post(retry, json=review, headers=auth)
    assert decision.json()["status"] == "submitted"
    assert decision.json()["external_id"] == "mapp_personal"
    assert (await api.post(retry, json=review, headers=auth)).status_code == 409
    assert len(set(keys)) == 1
    for sent in core.called("POST", "/me/applications"):
        assert sent == {"org_id": "org_digikala", "job_id": "mjob_digikala",
                        "expected_resume_id": "file_1", "note": "Please review my application."}


async def test_answers_are_approved_one_by_one_and_only_those_are_sent(api, db, core):
    card = await prepared(api, db)
    core.answer = json.dumps({"1": "I work with Python.", "2": "I have 12 years of Rust."})
    asked = {"questions": ["Which tools?", "How long?"], "language": "en"}
    path = f"/v1/approvals/{card}"
    got = (await api.post(f"{path}/answers", json=asked, headers=bearer(ME))).json()
    first, second = got["answers"]
    assert (first["answer"], first["by"]) == ("I work with Python.", "model")
    assert second["answer"] == ""  # it claimed something nobody stated
    assert not first["send"]

    letter = "Hello, I would like to work with you."
    chosen = {first["id"]: "I work with Python every day."}
    done = await approve(api, card, ME, edited_cover_letter=letter, answers=chosen)
    assert done.json()["status"] == "submitted"
    (sent,) = core.called("POST", "/applications")
    assert sent["note"] == (
        "Hello, I would like to work with you.\n\nWhich tools?\nI work with Python every day."
    )
    page = f"/v1/submissions/{done.json()['submission_id']}/package"
    assert (await api.get(page, headers=bearer(ME))).json()["text"] == sent["note"]


async def test_questions_are_stored_before_the_model_answers(api, db, core, monkeypatch):
    card = await prepared(api, db)
    path = f"/v1/approvals/{card}/answers"
    asked = {"questions": ["Which tools?", "When can you start?"], "language": "en"}
    begun, silence = asyncio.Event(), asyncio.Event()

    async def model(*args, **options):
        begun.set()
        await silence.wait()
        raise answers.AIUnavailable

    async def kept():
        return [(a["question"], a["answer"], a["by"]) for a in (await rows(db, ApplicationPackage))[0].answers]

    empty = [("Which tools?", "", "person"), ("When can you start?", "", "person")]
    with monkeypatch.context() as patch:
        patch.setattr(answers, "chat_json", model)
        waits = asyncio.create_task(api.post(path, json=asked, headers=bearer(ME)))
        await asyncio.wait_for(begun.wait(), 5)
        assert await kept() == empty  # while the model is silent
        silence.set()
        got = (await waits).json()
    assert got["model_answered"] is False and await kept() == empty  # and after it failed

    core.answer = json.dumps({"1": "I work with Python.", "2": ""})
    got = (await api.post(path, json=asked, headers=bearer(ME))).json()  # started again: nothing twice
    assert got["model_answered"] is True
    assert await kept() == [("Which tools?", "I work with Python.", "model"), empty[1]]


async def test_the_yes_belongs_to_one_text(api, db, core):
    card = await prepared(api, db)
    await approve(api, card, ME, cancel_window_hours=2)
    package_id = (await rows(db, ApplicationPackage))[0].id
    submission_id = (await rows(db, ApplicationSubmission))[0].id
    async with session_scope() as session:
        package = await session.get(ApplicationPackage, package_id)
        package.cover_letter += " And one more thing."
        submission = await session.get(ApplicationSubmission, submission_id)
        submission.veto_until = datetime.now(timezone.utc) - timedelta(minutes=1)
    async with session_scope() as session:
        sent = await send_submission(session, submission_id)
        assert (sent.status, sent.status_reason) == ("cancelled", "text_changed_after_approval")
    assert core.called("POST", "/applications") == []


async def test_a_question_is_remembered_and_a_long_kit_is_refused(api, db, core):
    card = await prepared(api, db)
    path = f"/v1/approvals/{card}"
    asked = {"questions": ["When can you start?"]}
    got = (await api.post(f"{path}/answers", json=asked, headers=bearer(ME))).json()
    assert got["model_answered"] is False
    (row,) = got["answers"]
    answer = {row["id"]: "On Monday, at once."}
    refused = await approve(api, card, ME, edited_cover_letter="x" * 1990, answers=answer)
    assert refused.status_code == 422 and core.called("POST", "/applications") == []
    refused = await approve(api, card, ME, answers={"nope": "yes"})
    assert refused.status_code == 409
    assert (await approve(api, card, ME, answers={row["id"]: "On Monday."})).status_code == 200

    seeker = (await rows(db, Opportunity))[0].seeker_id
    other = await add_opportunity(db, seeker, "snapp")
    card = (await api.post(f"/v1/opportunities/{other}/prepare", headers=bearer(ME))).json()
    path = f"/v1/approvals/{card['approval_card_id']}/answers"
    (row,) = (await api.post(path, json=asked, headers=bearer(ME))).json()["answers"]
    assert (row["answer"], row["by"], row["send"]) == ("On Monday.", "before", False)
    assert (await api.delete(f"{path}/{row['id']}", headers=bearer(ME))).status_code == 204
    assert (await api.delete(f"{path}/{row['id']}", headers=bearer(ME))).status_code == 404


# --- 4. learned rules and 6. the trial run -----------------------------------


async def test_decisions_become_a_proposal_and_work_only_after_a_yes(api, db, core):
    seeker = await add_seeker(db, ME)
    await dismiss(api, db, seeker, "low_salary", 2)
    assert (await api.get("/v1/rules", headers=bearer(ME))).json() == []
    await dismiss(api, db, seeker, "low_salary", 1, cluster_key="clk_x", company_name="x")
    (rule,) = (await api.get("/v1/rules", headers=bearer(ME))).json()
    assert (rule["kind"], rule["origin"], rule["status"]) == ("no_pay", "learned", "proposed")
    assert len(rule["because"]) == 3

    silent = {"salary_min": None, "salary_max": None}
    core.jobs = [
        job("1", "Python Developer", "a", ["Python"], **silent),
        job("2", "Python Developer", "b", ["Python"]),
    ]
    found = (await api.post("/v1/opportunities/hunt", headers=bearer(ME))).json()
    assert found["opportunities_found"] == 2  # a proposal has no effect
    path, yes = f"/v1/rules/{rule['id']}", {"status": "active"}
    assert (await api.put(path, json=yes, headers=bearer(ME))).status_code == 200
    core.jobs = [job("3", "Python Developer", "c", ["Python"], **silent)]
    found = (await api.post("/v1/opportunities/hunt", headers=bearer(ME))).json()
    assert found["opportunities_found"] == 0
    steps = (await api.get("/v1/opportunities/hunts", headers=bearer(ME))).json()[0]["steps"]
    assert any(s["rule"] == "own_no_pay" and s["count"] == 1 for s in steps)

    assert (await api.delete(path, headers=bearer(ME))).status_code == 204
    await dismiss(api, db, seeker, "low_salary", 1, cluster_key="clk_y", company_name="y")
    assert (await api.get("/v1/rules", headers=bearer(ME))).json() == []  # removed is removed


async def test_other_habits_and_an_agents_choices(api, db):
    seeker = await add_seeker(db, ME)
    await dismiss(api, db, seeker, "wrong_place", 3, city="کرج")
    await dismiss(api, db, seeker, "wrong_role", 3, title=lambda n: f"Python Support {n}")
    await dismiss(api, db, seeker, "employer", 2, company_name="آلفا")
    listed = (await api.get("/v1/rules", headers=bearer(ME))).json()
    assert {(r["kind"], r["value"]) for r in listed} == {
        ("city", "کرج"),
        ("title_has", "support"),
        ("company", "آلفا"),
    }

    other = await add_seeker(db, OTHER)
    for n in range(3):
        opp = await add_opportunity(db, other, f"z{n}")
        body = {"reason": "low_salary"}
        path = f"/v1/opportunities/{opp}/dismiss"
        assert (await api.post(path, json=body, headers=agent_bearer(OTHER))).status_code == 200
    assert (await api.get("/v1/rules", headers=bearer(OTHER))).json() == []


async def test_rules_are_written_changed_and_read_from_a_sentence(api, db, core):
    await add_seeker(db, ME)
    await add_seeker(db, OTHER)
    add = {"kind": "text_has", "value": "شیفت شب"}
    rule = (await api.post("/v1/rules", json=add, headers=bearer(ME))).json()
    assert rule["status"] == "active"
    assert (await api.post("/v1/rules", json=add, headers=bearer(ME))).json()["id"] == rule["id"]
    wrong = {"kind": "mode", "value": "moon"}
    assert (await api.post("/v1/rules", json=wrong, headers=bearer(ME))).status_code == 422
    path = f"/v1/rules/{rule['id']}"
    changed = await api.put(path, json={"value": "شب‌کاری"}, headers=bearer(ME))
    assert changed.json()["value"] == "شب‌کاری"
    assert (await api.put(path, json={"status": "off"}, headers=bearer(OTHER))).status_code == 404
    assert (await api.delete(path, headers=bearer(ME))).status_code == 204
    assert await rows(db, SeekerRule) == []

    core.answer = '{"kind": "pay_below", "value": "40000000"}'
    say = {"text": "زیر ۴۰ میلیون نشان نده"}
    said = await api.post("/v1/rules/read", json=say, headers=bearer(ME))
    assert said.json() == {"kind": "pay_below", "value": "400000000"}
    core.answer = '{"kind": "pay_below", "value": "40"}'  # the model dropped the million
    assert (await api.post("/v1/rules/read", json=say, headers=bearer(ME))).status_code == 422
    core.answer = '{"kind": "none", "value": ""}'
    assert (await api.post("/v1/rules/read", json=say, headers=bearer(ME))).status_code == 422


async def test_a_trial_uses_last_weeks_openings_and_saves_nothing(api, db, core):
    await add_seeker(db, ME)
    old = (datetime.now(timezone.utc) - timedelta(days=9)).isoformat()
    core.jobs = [
        job("1", "Python Developer", "a", ["Python"], **recent(salary_min=None, salary_max=None)),
        job("2", "Python Developer", "b", ["Python"], **recent()),
        job("3", "Python Developer", "c", ["Python"], posted_at=old),
    ]
    body = {"rule": {"kind": "no_pay"}}
    trial = (await api.post("/v1/rules/trial", json=body, headers=bearer(ME))).json()
    assert (trial["looked"], trial["kept_count"], trial["left_out_count"]) == (2, 1, 1)
    assert trial["left_out"][0]["company_name"] == "a"
    search = {"target_roles": ["Python Developer"], "min_salary": 10**12}
    trial = (await api.post("/v1/searches/trial", json=search, headers=bearer(ME))).json()
    assert trial["kept_count"] == 1  # the one without pay is not "too low"
    for model in (Opportunity, HuntRun, SeekerRule):
        assert await rows(db, model) == []
    assert len(await rows(db, HuntCriteria)) == 1
    assert core.called("POST", "/applications") == []


# --- 5. follow-ups -----------------------------------------------------------


@pytest.mark.parametrize("language", ["fa", "en"])
@pytest.mark.parametrize("scheduled", [False, True])
async def test_followup_uses_saved_language_and_only_confirmed_facts(
    api, db, core, language, scheduled
):
    me = bearer(ME)
    owner = await add_seeker(db, ME, followup_days=3)
    opp = await add_opportunity(db, owner, source="external_forwarded")
    card = (await api.post(f"/v1/opportunities/{opp}/prepare", headers=me)).json()
    submission = (await approve(api, card["approval_card_id"], ME)).json()["submission_id"]
    path = f"/v1/submissions/{submission}"
    sent = await api.post(f"{path}/mark-sent", json={"with_resume": False}, headers=me)
    assert sent.json()["status"] == "submitted"
    assert (await api.get(f"{path}/package", headers=me)).json()["resume"] is None
    settings = "/v1/seekers/me/letters"
    assert (await api.put(settings, json={"language": language}, headers=me)).is_success
    if scheduled:
        async with session_scope() as session:
            later = datetime.now(timezone.utc) + timedelta(days=4)
            assert await FollowupScheduler.draft_due_followups(session, later) == 1
    else:
        assert (await api.post(f"{path}/followup", headers=me)).is_success
    pending = "/v1/approvals/pending"
    (draft,) = (await api.get(pending, headers=me)).json()
    assert draft["kind"] == "followup" and draft["decision"] == "pending"
    text = draft["edited_payload"]
    assert "Senior Python Developer" in text and "digikala" in text
    if language == "fa":
        assert "درخواست" in text and "رزومه" not in text
    else:
        assert "my application" in text and "résumé" not in text
    other = "en" if language == "fa" else "fa"
    assert (await api.put(settings, json={"language": other}, headers=me)).is_success
    assert (await api.post(f"{path}/followup", headers=me)).status_code == 409
    (same,) = (await api.get(pending, headers=me)).json()
    assert same["id"] == draft["id"] and same["edited_payload"] == text
    assert not core.called("POST", "/applications") and not core.called("POST", "/grants")


async def test_follow_ups_keep_to_the_chosen_days_and_wait_for_a_yes(api, db, core):
    card = await prepared(api, db)
    done = await approve(api, card, ME)
    later = datetime.now(timezone.utc) + timedelta(days=4)
    async with session_scope() as session:
        assert await FollowupScheduler.draft_due_followups(session, later) == 0
    limits = {"autonomy_level": "act_with_approval", "followup_days": 3}
    saved = await api.put("/v1/seekers/me/autonomy", json=limits, headers=bearer(ME))
    assert saved.json()["followup_days"] == 3
    async with session_scope() as session:
        assert await FollowupScheduler.draft_due_followups(session, later) == 1
        assert await FollowupScheduler.draft_due_followups(session, later) == 0

    path = f"/v1/submissions/{done.json()['submission_id']}"
    package = (await api.get(f"{path}/package", headers=bearer(ME))).json()
    assert package["followup_card_id"] and package["followup_text"] is None
    sent = f"{path}/followup/mark-sent"
    assert (await api.post(sent, headers=bearer(ME))).status_code == 409
    said = await approve(api, package["followup_card_id"], ME, edited_cover_letter="Any news?")
    assert said.status_code == 200
    package = (await api.get(f"{path}/package", headers=bearer(ME))).json()
    assert package["followup_text"] == "Any news?"
    assert (await api.post(sent, headers=agent_bearer(ME))).status_code == 403
    assert (await api.post(sent, headers=bearer(ME))).json()["followup_status"] == "sent"
    assert (await api.post(f"{path}/followup", headers=bearer(ME))).status_code == 409  # one only


async def test_a_follow_up_can_be_asked_for_and_switched_off(api, db, core):
    card = await prepared(api, db)
    done = await approve(api, card, ME)
    limits = {"autonomy_level": "act_with_approval", "followup_days": 0}
    await api.put("/v1/seekers/me/autonomy", json=limits, headers=bearer(ME))
    async with session_scope() as session:
        later = datetime.now(timezone.utc) + timedelta(days=40)
        assert await FollowupScheduler.draft_due_followups(session, later) == 0
    path = f"/v1/submissions/{done.json()['submission_id']}/followup"
    asked = (await api.post(path, headers=bearer(ME))).json()
    assert asked["kind"] == "followup" and asked["decision"] == "pending"
