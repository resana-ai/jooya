"""Limits per person, work that runs twice, and no connection held while something else answers."""

from datetime import datetime, timezone

import pytest
from jooya_agent.hunt import daily_hunt
from jooya_agent.hunt.external import evaluate_posting
from jooya_agent.hunt.retrieval import JobRetrievalAdapter
from jooya_agent.hunt.service import run_hunt
from jooya_agent.models.hunt_run import HuntRun
from jooya_api.models.seeker import Seeker
from py_common import rates
from py_common.db.session import session_scope
from py_common.errors import JooyaException
from py_common.rates import RateWindow
from support import add_seeker, bearer, job, rows

ME, OTHER = "usr_me", "usr_other"
HUNT = "/v1/opportunities/hunt"


async def test_the_limit_is_each_persons_own_and_ends_with_the_hour(api, db, core, monkeypatch):
    monkeypatch.setenv("JOOYA_SEARCH_PER_HOUR", "2")
    await add_seeker(db, ME)
    await add_seeker(db, OTHER)
    asked = [(await api.post(HUNT, headers=bearer(ME))).status_code for _ in range(3)]
    assert asked == [200, 200, 429]
    refused = await api.post(HUNT, headers=bearer(ME))
    assert refused.json()["type"].endswith("too-many-requests")
    assert (await api.post(HUNT, headers=bearer(OTHER))).status_code == 200

    now = rates.now_hour()
    monkeypatch.setattr(rates, "now_hour", lambda: now + 1)
    async with session_scope() as session:
        await rates.spend(session, ME, "search")
    assert [r.count for r in await rows(db, RateWindow) if r.user_id == ME] == [1]


async def test_a_search_that_failed_counts_too(api, db, core, monkeypatch):
    monkeypatch.setenv("JOOYA_SEARCH_PER_HOUR", "1")
    await add_seeker(db, ME)
    core.refuse["/search/jobs"] = (503, "down")
    assert (await api.post(HUNT, headers=bearer(ME))).status_code == 503
    assert (await api.post(HUNT, headers=bearer(ME))).status_code == 429


async def test_the_chat_says_so_and_keeps_listening(api, db, core, monkeypatch):
    monkeypatch.setenv("JOOYA_AI_PER_HOUR", "1")
    monkeypatch.setenv("JOOYA_SEARCH_PER_HOUR", "1")
    await add_seeker(db, ME)
    core.answer = "Two applications are waiting."

    async def say(message):
        body = {"message": message, "locale": "en"}
        return (await api.post("/v1/chat/turns", json=body, headers=bearer(ME))).json()["reply_text"]

    assert await say("What is waiting?") == "Two applications are waiting."
    assert "in the last hour" in await say("And now?")
    await say("/hunt")
    assert "in the last hour" in await say("/hunt")


async def test_a_second_worker_leaves_a_search_that_was_done(db, core):
    core.jobs = [job("1", "Python Developer", "a", ["Python", "FastAPI"])]
    seeker_id = await add_seeker(db, ME)
    async with session_scope() as session:
        when = datetime(2026, 12, 23, 10, tzinfo=timezone.utc)
        [(_, search)] = await daily_hunt.due_searches(session, when)
    for expected in ("completed", "skipped"):
        done = await daily_hunt.hunt_for(session_scope, seeker_id, search, JobRetrievalAdapter())
        assert done["status"] == expected
    assert len(await rows(db, HuntRun)) == 1


@pytest.mark.parametrize("work", ["search", "page"])
async def test_no_connection_is_held_while_core_answers(db, core, work):
    core.jobs = [job("1", "Python Developer", "a", ["Python"])]
    seeker_id = await add_seeker(db, ME)
    held = []

    class Watched(JobRetrievalAdapter):
        async def fetch_candidate_postings(self, *args, **kwargs):
            held.append(session.in_transaction())
            return await super().fetch_candidate_postings(*args, **kwargs)

        async def fetch_job(self, *args, **kwargs):
            held.append(session.in_transaction())
            return await super().fetch_job(*args, **kwargs)

    async with session_scope() as session:
        seeker = await session.get(Seeker, seeker_id)
        if work == "search":
            await run_hunt(session, seeker, adapter=Watched())
        else:
            await evaluate_posting(session, seeker, job_id="1", adapter=Watched())
    assert held == [False]


async def test_spend_refuses_above_the_limit(db, monkeypatch):
    monkeypatch.setenv("JOOYA_PAGE_PER_HOUR", "1")
    async with session_scope() as session:
        await rates.spend(session, ME, "page")
        with pytest.raises(JooyaException) as refused:
            await rates.spend(session, ME, "page")
    assert refused.value.status_code == 429
