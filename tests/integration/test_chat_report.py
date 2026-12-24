"""Retrieval of a saved report in chat must not trigger generation or another delivery."""

from datetime import timedelta

import pytest
from jooya_agent.models.hunt_run import HuntRun
from jooya_agent.models.weekly_report import WeeklyReport
from jooya_agent.reporting.weekly_digest import WeeklyDigestCompiler, last_friday
from jooya_api.models.seeker import Seeker
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from py_common.db.session import utcnow
from py_common.rates import RateWindow
from py_common.tehran import jalali
from support import add_opportunity, add_seeker, agent_bearer, bearer, rows

ME, OTHER = "usr_editor", "usr_tutor"
ROUTE = "/v1/chat/turns"
READ = "jooya.applications:read"
CHAT = "jooya.chat:write"


async def scenario(db):
    """Three in-period opportunities, two submissions, one interview, and unrelated rows."""
    owner = await add_seeker(db, ME, status="paused")
    other = await add_seeker(db, OTHER)
    role = await add_opportunity(db, owner)
    second = await add_opportunity(db, owner, name="print")
    await add_opportunity(db, owner, name="school")
    await add_opportunity(db, other, name="other")
    now = utcnow() + timedelta(minutes=1)
    old = now - timedelta(days=8)
    await add_opportunity(db, owner, name="old", created_at=old)
    friday = last_friday(now)
    async with db() as session:
        for seeker, created, count in [(owner, now, 12), (owner, old, 21), (other, now, 74)]:
            session.add(HuntRun(seeker_id=seeker, postings_evaluated=count, created_at=created))
        for opening, state in [(role, "interview"), (second, None)]:
            package = ApplicationPackage(seeker_id=owner, opportunity_id=opening, cover_letter="")
            session.add(package)
            await session.flush()
            session.add(ApplicationSubmission(
                package_id=package.id, seeker_id=owner, channel="assisted",
                status="submitted", submitted_at=now, external_status=state,
            ))
        await session.flush()
        for user, end in [(owner, now), (owner, old), (other, now)]:
            digest = await WeeklyDigestCompiler.compile_seeker_digest(session, user, end)
            session.add(WeeklyReport(seeker_id=user, week_end=last_friday(end), report=digest.to_dict()))
        await session.commit()
    return friday, owner


@pytest.mark.parametrize(("message", "lang"), [
    ("/report", "en"),
    ("Latest weekly report?", "en"),
    ("آخرین گزارش هفتگی", "fa"),
    ("/report", "fa"),
])
async def test_chat_matches_latest_private_report_without_counting_again(
    api, db, core, monkeypatch, message, lang
):
    monkeypatch.setenv("JOOYA_AI_ENABLED", "false")
    friday, owner = await scenario(db)
    latest = await api.get("/v1/reports/weekly", params={"limit": 1}, headers=bearer(ME, READ))
    [visible] = latest.json()
    assert visible["week_end"] == friday.isoformat()
    funnel = visible["report"]["funnel"]
    assert [funnel[key] for key in (
        "postings_reviewed", "opportunities_found", "applications_submitted",
        "replies_received", "interviews_scheduled",
    )] == [12, 3, 2, 1, 1]
    # A new opening must not change a saved week's figures.
    await add_opportunity(db, owner, name="post_report")
    response = await api.post(ROUTE, headers=bearer(ME, CHAT + " " + READ),
                              json={"message": message, "locale": lang})
    assert response.status_code == 200
    reply = response.json()
    assert reply["is_complete"] and not reply["by_model"]
    assert reply["summary_card"] is None and reply["state"] == {"source": "weekly_report"}
    expected = (
        [f"گزارش هفتگی {jalali(friday)}", "آگهی‌های بررسی‌شده · ۱۲", "فرصت‌ها · ۳", "درخواست‌های ارسالی · ۲", "پاسخ‌ها · ۱", "مصاحبه‌ها · ۱"]
        if lang == "fa"
        else [f"Weekly report dated {friday.isoformat()}", "Postings reviewed · 12", "Opportunities · 3",
              "Applications sent · 2", "Replies · 1", "Interviews · 1"]
    )
    assert reply["reply_text"].splitlines() == expected
    assert len(await rows(db, WeeklyReport)) == 3
    assert all(item.notified_at is None for item in await rows(db, WeeklyReport))
    assert next(person.status for person in await rows(db, Seeker) if person.id == owner) == "paused"
    assert not await rows(db, RateWindow)
    assert not core.called("POST", "/ai/openai/v1/chat/completions")


async def test_voice_transcript_uses_the_same_saved_totals_and_only_transcription_cost(api, db, core):
    await scenario(db)
    core.transcript = "آخرین گزارش هفتگی"
    response = await api.post(
        "/v1/chat/voice",
        files={"file": ("sample.ogg", b"OggS test", "audio/ogg")},
        headers=bearer(ME, CHAT + " " + READ),
    )
    assert response.status_code == 200
    reply = response.json()
    assert reply["transcript"] == core.transcript
    assert not reply["by_model"] and "درخواست‌های ارسالی · ۲" in reply["reply_text"]
    [used] = await rows(db, RateWindow)
    assert used.count == 1
    assert not core.called("POST", "/ai/openai/v1/chat/completions")


@pytest.mark.parametrize("scope", [CHAT, READ, "agent"])
async def test_report_requires_both_scopes_and_human(api, db, scope):
    await scenario(db)
    who = agent_bearer(ME) if scope == "agent" else bearer(ME, scope)
    response = await api.post(ROUTE, headers=who, json={"message": "/report"})
    assert response.status_code == 403
    assert not await rows(db, RateWindow)


@pytest.mark.parametrize("broken", ["missing", "other", "boolean", "negative", "incomplete"])
async def test_report_never_guesses_or_reveals_an_unverified_value(api, db, broken):
    owner = await add_seeker(db, ME)
    if broken != "missing":
        funnel = dict(postings_reviewed=99, opportunities_found=3,
                      applications_submitted=2, replies_received=1, interviews_scheduled=0)
        if broken == "incomplete":
            del funnel["interviews_scheduled"]
        if broken == "boolean":
            funnel["applications_submitted"] = False
        if broken == "negative":
            funnel["opportunities_found"] = -1
        async with db() as session:
            body = {"seeker_id": OTHER if broken == "other" else str(owner), "funnel": funnel}
            session.add(WeeklyReport(seeker_id=owner, week_end=utcnow().date(), report=body))
            await session.commit()
    reply = await api.post(ROUTE, headers=bearer(ME), json={"message": "/report", "locale": "en"})
    assert reply.status_code == 200
    assert reply.json()["reply_text"] == (
        "You have no saved weekly reports yet." if broken == "missing"
        else "I could not verify the latest weekly totals. Check the Reports page."
    )
    assert not reply.json()["by_model"]
    assert not await rows(db, RateWindow)


@pytest.mark.parametrize("message", ["latest weekly report and openings", "/report tomorrow"])
async def test_a_mixed_request_follows_the_existing_free_question_path(api, db, monkeypatch, message):
    from jooya_chat.routes import chat

    await add_seeker(db, ME)
    calls = []

    async def answer(data, question, history, locale):
        calls.append(question)
        return "Which one?"

    monkeypatch.setattr(chat, "answer", answer)
    response = await api.post(ROUTE, headers=bearer(ME), json={"message": message, "locale": "en"})
    assert response.status_code == 200
    assert response.json()["by_model"]
    assert response.json()["reply_text"] == "Which one?"
    assert calls == [message]
