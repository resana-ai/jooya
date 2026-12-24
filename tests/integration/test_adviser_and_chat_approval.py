"""The adviser, and the approval call a chat button outside Jooya uses, against a stand-in Core."""

import json
from datetime import datetime, timedelta, timezone

import pytest
from jooya_agent.hunt import daily_hunt
from jooya_agent.hunt.daily_hunt import run_daily_hunt
from jooya_agent.models.hunt_run import HuntRun
from jooya_api.models.criteria import HuntCriteria
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from py_common.db.session import session_scope, utcnow
from py_common.events.outbox import OutboxEvent
from sqlalchemy import update
from support import add_opportunity, add_seeker, agent_bearer, approve, bearer, job, rows

ME, OTHER = "usr_me", "usr_other"


async def waiting(api, db, **values):
    opp = await add_opportunity(db, await add_seeker(db, ME), **values)
    made = await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(ME))
    return made.json()["approval_card_id"]


async def summary(api, card, who=None):
    return await api.get(f"/v1/approvals/{card}/summary", headers=who or bearer(ME))


def yes(code):
    return {"decision": "approved", "confirm": code}


@pytest.mark.parametrize("resume", ["file_reviewed", None])
async def test_receipt_survives_lost_confirmation_without_a_second_send(api, db, core, resume):
    card = await waiting(api, db)
    await add_seeker(db, OTHER)
    shown = (await summary(api, card)).json()
    assert shown["submission_id"] is None
    path = f"/v1/approvals/{card}/decision"
    letter = "One carefully reviewed application."
    payload = {**yes(shown["confirm"]), "expected_resume_id": resume, "edited_cover_letter": letter}
    original = await api.post(path, json=payload, headers=bearer(ME))
    assert original.status_code == 200
    retry = await api.post(path, json=payload, headers=bearer(ME))
    assert retry.status_code == 409
    receipt = await summary(api, card)
    assert receipt.headers["cache-control"] == "no-store"
    assert receipt.json()["submission_id"] == original.json()["submission_id"]
    assert receipt.json()["status"] == "approved"
    assert (await summary(api, card, bearer(OTHER))).status_code == 404
    link = f"/v1/submissions/{receipt.json()['submission_id']}/package"
    found = (await api.get(link, headers=bearer(ME))).json()
    assert found["submission"]["external_id"] == original.json()["external_id"]
    assert found["package"]["resume_asset_id"] == resume
    assert found["text"] == letter
    assert (await api.get(link, headers=bearer(OTHER))).status_code == 404
    assert len(core.called("POST", "/grants")) == 1
    [sent] = core.called("POST", "/applications")
    assert sent["expected_resume_id"] == resume
    assert sent["note"] == letter


@pytest.mark.parametrize("offline", [True, False])
@pytest.mark.parametrize("reason", ["resume_changed", "already_applied", "consent_required"])
async def test_rejected_application_withdraws_unused_grant_even_after_an_outage(
    api, db, core, offline, reason
):
    from jooya_apply.queue.veto_worker import withdraw_unused_consents

    card = await waiting(api, db)
    code = (await summary(api, card)).json()["confirm"]
    core.refuse["/applications"] = (409, reason)
    if offline:
        core.refuse["/grants/"] = (503, "unavailable")
    response = await api.post(
        f"/v1/approvals/{card}/decision", headers=bearer(ME),
        json={**yes(code), "expected_resume_id": "file_cv"},
    )
    assert response.json()["status"] == "failed"
    assert response.json()["status_reason"] == reason
    assert core.called("DELETE", "/grants/grant_1")
    assert not core.applications
    core.refuse.clear()
    assert await withdraw_unused_consents() == int(offline)
    [record] = await rows(db, ApplicationSubmission)
    assert record.grant_id is None


async def test_the_summary_says_who_gets_what_and_its_code_works_once(api, db, core):
    card = await waiting(api, db)
    shown = (await summary(api, card)).json()
    assert shown["sends"] is True and shown["recipient"] == "digikala"
    assert shown["shares"] == ["profile.basic", "contact", "resume"]
    assert shown["review_url"].endswith(f"/approvals/{card}")
    assert "digikala" in shown["line"]["fa"] and shown["text"] not in shown["line"]["en"]

    path = f"/v1/approvals/{card}/decision"
    done = await api.post(path, json=yes(shown["confirm"]), headers=bearer(ME))
    assert done.status_code == 200 and done.json()["status"] == "submitted"
    [sent] = core.called("POST", "/applications")
    assert sent["note"] == shown["text"]  # exactly what was shown
    again = await api.post(path, json=yes(shown["confirm"]), headers=bearer(ME))
    assert again.status_code == 409 and again.json()["type"].endswith("already-decided")
    assert len(core.called("POST", "/applications")) == 1


async def test_a_yes_without_the_code_is_refused(api, db, core):
    card = await waiting(api, db)
    path = f"/v1/approvals/{card}/decision"
    got = await api.post(path, json={"decision": "approved"}, headers=bearer(ME))
    assert got.status_code == 409 and got.json()["type"].endswith("text-changed")
    assert core.called("POST", "/applications") == []
    no = await api.post(path, json={"decision": "rejected"}, headers=bearer(ME))
    assert no.status_code == 200


@pytest.mark.parametrize("change", ["letter", "recipient"])
async def test_a_yes_to_something_else_counts_for_nothing(api, db, core, change):
    card = await waiting(api, db)
    code = (await summary(api, card)).json()["confirm"]
    async with session_scope() as session:
        if change == "letter":
            await session.execute(update(ApplicationPackage).values(cover_letter="Another text"))
        else:
            await session.execute(update(ApplicationSubmission).values(recipient="hr@else.test"))
    got = await api.post(f"/v1/approvals/{card}/decision", json=yes(code), headers=bearer(ME))
    assert got.status_code == 409 and got.json()["type"].endswith("text-changed")
    assert [c.decision for c in await rows(db, ApprovalCard)] == ["pending"]
    assert core.called("POST", "/applications") == []


async def test_only_the_person_reads_and_decides(api, db, core):
    card = await waiting(api, db)
    await add_seeker(db, OTHER)
    code = (await summary(api, card)).json()["confirm"]
    assert (await summary(api, card, bearer(OTHER))).status_code == 404
    path = f"/v1/approvals/{card}/decision"
    assert (await api.post(path, json=yes(code), headers=bearer(OTHER))).status_code == 404
    assert (await api.post(path, json=yes(code), headers=agent_bearer(ME))).status_code == 403


async def test_a_job_elsewhere_is_said_to_be_sent_by_the_person(api, db, core):
    card = await waiting(api, db, source="url_paste", org_id=None, job_url="https://jobs.test/1")
    shown = (await summary(api, card)).json()
    assert shown["sends"] is False and shown["shares"] == []
    assert "yourself" in shown["line"]["en"]


# --- a match found while the person is away ----------------------------------


async def test_a_scheduled_match_is_announced_once_with_ids_only(api, db, core, monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(daily_hunt, "datetime", Clock)
    await add_seeker(db, ME)
    core.jobs = [job("1", "Python Developer", "a", ["Python", "FastAPI"])]
    await run_daily_hunt(session_scope)
    await run_daily_hunt(session_scope)
    found = [e for e in await rows(db, OutboxEvent) if e.event_type == "jooya.match.found"]
    [data] = [json.loads(e.payload) for e in found]
    assert set(data) == {"opportunity_id", "user_id", "search_run_id"} and data["user_id"] == ME


async def test_a_search_the_person_starts_announces_nothing(api, db, core):
    await add_seeker(db, ME)
    core.jobs = [job("1", "Python Developer", "a", ["Python", "FastAPI"])]
    done = await api.post("/v1/opportunities/hunt", headers=bearer(ME))
    assert done.json()["opportunities_found"] == 1
    assert "jooya.match.found" not in {e.event_type for e in await rows(db, OutboxEvent)}


# --- the adviser -------------------------------------------------------------


async def advice(api, query=""):
    return (await api.get(f"/v1/advice{query}", headers=bearer(ME))).json()


async def test_advice_follows_an_application_and_stays_hidden(api, db, core):
    card = await waiting(api, db)
    await approve(api, card, ME)
    assert "followup" not in {a["kind"] for a in await advice(api)}
    async with session_scope() as session:
        when = utcnow() - timedelta(days=9)
        await session.execute(update(ApplicationSubmission).values(submitted_at=when))
    first = (await advice(api))[0]
    assert (first["kind"], first["count"], first["company"]) == ("followup", 9, "digikala")
    assert await advice(api, f"?submission_id={first['target_id']}") == [first]

    hidden = await api.post("/v1/advice/hide", json={"key": first["key"]}, headers=bearer(ME))
    assert hidden.status_code == 204
    assert first["key"] not in {a["key"] for a in await advice(api)}

    starts = (utcnow() + timedelta(days=2)).isoformat()
    step = {"kind": "interview", "state": "scheduled", "at": starts, "source": "kadr"}
    async with session_scope() as session:
        await session.execute(update(ApplicationSubmission).values(next_step=step))
    assert (await advice(api))[0]["kind"] == "interview"


async def test_advice_on_a_search_that_finds_nothing_names_the_wish_behind_it(api, db, core):
    seeker = await add_seeker(db, ME)
    [search] = await rows(db, HuntCriteria)
    async with session_scope() as session:
        for _ in range(3):
            steps = [{"kind": "skipped", "rule": "pay", "count": 4}]
            steps += [{"kind": "skipped", "rule": "city", "count": 1}]
            session.add(HuntRun(seeker_id=seeker, criteria_id=search.id, steps=steps))
    [found] = [a for a in await advice(api) if a["kind"] == "empty_search"]
    assert (found["detail"], found["count"]) == ("pay", 12)


async def test_advice_on_an_opening_and_none_for_a_stranger(api, db, core):
    opp = await add_opportunity(
        db,
        await add_seeker(db, ME),
        evidence=[
            {"side": "for", "about": "skill", "name": "Python", "quote": "Python APIs", "by": "rule"},
            {"side": "against", "about": "no_pay", "name": None, "quote": None, "by": "rule"},
        ],
        raw_posting={"match": {"title": True, "matched": ["Python"], "missing": ["Kafka"]}},
    )
    found = await advice(api, f"?opportunity_id={opp}")
    assert [a["kind"] for a in found] == ["missing", "ask_pay", "prepare"]
    assert (found[0]["detail"], found[2]["detail"]) == ("Kafka", "Python APIs")
    await add_seeker(db, OTHER)
    theirs = await api.get(f"/v1/advice?opportunity_id={opp}", headers=bearer(OTHER))
    assert theirs.status_code == 404
