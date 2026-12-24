"""Pause against send on a real PostgreSQL, where the row lock exists.

Needs ``JOOYA_TEST_DATABASE_URL`` (postgresql+asyncpg://…, migrated; the tables are emptied before
each test). With it set, the other tests that use the ``db`` fixture run on PostgreSQL too."""

import asyncio
import os

import httpx
import pytest
from jooya_agent.models.opportunity import Opportunity
from jooya_api.events.relay import relay_once
from jooya_api.models.seeker import Seeker
from jooya_api.services.privacy import erase
from jooya_apply.models.submission import ApplicationSubmission
from jooya_apply.queue.purge import emergency_purge_seeker_queue
from jooya_apply.queue.veto_worker import run_release_tick
from jooya_apply.service import decide, prepare_application, send_submission
from py_common.core_client import CoreClient
from py_common.db.session import Base, session_scope
from sqlalchemy import text
from support import add_opportunity, add_seeker, rows

URL = os.environ.get("JOOYA_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="JOOYA_TEST_DATABASE_URL is not set")
ME = "usr_race"


async def queued(db):
    seeker_id = await add_seeker(db, ME)
    opp_id = await add_opportunity(db, seeker_id)
    async with session_scope() as session:
        seeker = await session.get(Seeker, seeker_id)
        opp = await session.get(Opportunity, opp_id)
        card, _ = await prepare_application(session, seeker, opp)
        _, submission = await decide(session, seeker, card.id, approve=True, decided_by=ME)
    return seeker_id, submission.id


def slow_core(core, reached, go_on):
    async def answer(request):
        if request.url.path.endswith("/applications"):
            reached.set()
            await go_on.wait()
        return core(request)

    return CoreClient(httpx.MockTransport(answer))


async def pause(seeker_id):
    async with session_scope() as session:
        return await emergency_purge_seeker_queue(session, seeker_id)


async def send(submission_id, client=None):
    async with session_scope() as session:
        return await send_submission(session, submission_id, core=client)


async def test_a_pause_first_means_nothing_is_sent(db, core):
    seeker_id, submission_id = await queued(db)
    async with session_scope() as session:
        await emergency_purge_seeker_queue(session, seeker_id)
        sending = asyncio.create_task(send(submission_id))
        await asyncio.sleep(0.3)
        assert not sending.done()  # waits for the pause to commit
    assert (await sending).status == "cancelled"
    assert core.calls == []


async def test_a_pause_during_sending_waits_and_tells_the_truth(db, core):
    seeker_id, submission_id = await queued(db)
    reached, go_on = asyncio.Event(), asyncio.Event()
    sending = asyncio.create_task(send(submission_id, slow_core(core, reached, go_on)))
    await reached.wait()
    pausing = asyncio.create_task(pause(seeker_id))
    await asyncio.sleep(0.3)
    assert not pausing.done()
    go_on.set()
    assert (await sending).status == "submitted"
    assert (await pausing).cancelled_submissions_count == 0
    assert [s.status for s in await rows(db, ApplicationSubmission)] == ["submitted"]


async def test_two_workers_send_once(db, core):
    await queued(db)
    stats = await asyncio.gather(run_release_tick(), run_release_tick())
    assert sum(s["dispatched"] for s in stats) >= 1
    assert len(core.called("POST", "/applications")) == 1


async def test_erasure_deletes_every_row(db, core):
    await queued(db)
    async with session_scope() as session:
        await erase(session, ME, CoreClient())
    for table in Base.metadata.sorted_tables:
        async with db() as session:
            count = await session.scalar(text(f"SELECT count(*) FROM {table.name}"))
            assert count == 0, table.name


async def test_two_relays_do_not_publish_twice(db, core):
    await queued(db)
    sent = []

    class Broker:
        async def send_and_wait(self, topic, value, key, headers):
            await asyncio.sleep(0.1)
            sent.append(value)

    counts = await asyncio.gather(relay_once(Broker()), relay_once(Broker()))
    assert sum(counts) == len(sent) == 1
