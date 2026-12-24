"""Events in and out: idempotent handlers, real export and erasure, and the outbox relay."""

import json

import pytest
from jooya_agent.models.opportunity import Opportunity
from jooya_agent.models.weekly_report import WeeklyReport
from jooya_agent.reporting.weekly_digest import run_weekly_digest
from jooya_api.events import consumer, relay
from jooya_api.events.consumer import handle
from jooya_api.events.relay import relay_once
from jooya_api.models.seeker import Seeker
from jooya_api.services.privacy import BY_SEEKER
from jooya_apply.models.fact import UserFact
from jooya_apply.models.submission import ApplicationSubmission
from py_common.cloudevents import FORBIDDEN
from py_common.core_client import CoreError
from py_common.events.outbox import OutboxEvent, ProcessedEvent
from sqlalchemy import update
from support import add_opportunity, add_seeker, approve, bearer, rows

ME, OTHER = "usr_me", "usr_other"


def event(type_, data, id_="evt_1"):
    return {"specversion": "1.0", "id": id_, "type": type_, "source": "resana://core", "data": data}


async def prepared(api, db, user=ME, name="digikala"):
    seekers = {s.user_id: s.id for s in await rows(db, Seeker)}
    seeker_id = seekers.get(user) or await add_seeker(db, user)
    opp = await add_opportunity(db, seeker_id, name)
    answer = await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(user))
    assert answer.status_code == 200, answer.text
    return answer.json()["approval_card_id"]


async def statuses(db):
    return [s.status for s in await rows(db, ApplicationSubmission)]


def dsr(kind, user=ME, products=("jooya",)):
    subject = {"emails": ["a@example.com"], "phones": []}
    if user:
        subject["user_id"] = user
    data = {"kind": kind, "dsr_id": "dsr_1", "subject": subject, "products": list(products)}
    return event("core.dsr.requested", data)


@pytest.mark.parametrize("kind", ["access", "delete"])
@pytest.mark.parametrize("identifier", [None, 123])
async def test_incomplete_request_id_does_no_work(api, db, core, kind, identifier):
    await prepared(api, db)
    request = dsr(kind)
    request["data"]["dsr_id"] = identifier
    with pytest.raises(CoreError, match="dsr_id"):
        await handle(request)
    assert not core.called("POST", "/files/direct")
    assert not core.called("POST", "/dsr/")
    assert len(await rows(db, Seeker)) == 1
    assert await rows(db, ProcessedEvent) == []


async def test_dsr_explicitly_addressed_to_no_products(db, core):
    await add_seeker(db, ME)
    await handle(dsr("delete", products=()))
    assert not core.called("POST", "/dsr/")
    assert len(await rows(db, Seeker)) == 1


async def test_dsr_access_exports_only_the_person(api, db, core):
    await prepared(api, db)
    await prepared(api, db, OTHER, "divar")
    assert await handle(dsr("access")) is True
    [upload] = core.called("POST", "/files/direct")
    assert b"digikala" in upload and b"dsr_export" in upload
    assert b"divar" not in upload and OTHER.encode() not in upload
    [result] = core.called("POST", "/dsr/dsr_1/result")
    assert (result["status"], result["export_file_id"]) == ("completed", "file_1")
    assert result["summary"]["application_submissions"] == 1


async def test_dsr_delete_erases_the_person_and_nobody_else(api, db, core):
    await prepared(api, db)
    await prepared(api, db, OTHER, "divar")
    assert await handle(dsr("delete")) is True
    [other] = await rows(db, Seeker)
    assert other.user_id == OTHER
    for model in BY_SEEKER:
        assert {r.seeker_id for r in await rows(db, model)} <= {other.id}, model
    assert {f.user_id for f in await rows(db, UserFact)} == {OTHER}
    assert all(ME not in e.payload for e in await rows(db, OutboxEvent))
    [result] = core.called("POST", "/dsr/dsr_1/result")
    assert result["summary"]["erased"]["seekers"] == 1
    assert await statuses(db) == ["draft"]


async def test_dsr_without_an_account_or_for_other_products(db, core):
    await add_seeker(db, ME)
    assert await handle(dsr("delete", user=None)) is True
    assert core.called("POST", "/dsr/")[0]["summary"] == {"erased": {}}
    await handle({**dsr("delete", products=("vitrin",)), "id": "evt_2"})
    assert len(core.called("POST", "/dsr/")) == 1
    assert len(await rows(db, Seeker)) == 1


async def test_a_failed_dsr_is_not_marked_done(api, db, core):
    await prepared(api, db)
    core.refuse["/dsr/"] = (503, "")
    with pytest.raises(Exception, match="refused"):
        await handle(dsr("delete"))
    assert await rows(db, ProcessedEvent) == []
    assert len(await rows(db, Seeker)) == 1  # rolled back, so the retry does all of it
    core.refuse.clear()
    assert await handle(dsr("delete")) is True
    assert await rows(db, Seeker) == []


async def test_incomplete_erasure_subject_keeps_person_and_allows_correction(db, core):
    await add_seeker(db, ME)
    for bad in (None, False, 123, "", "user:", "  "):
        malformed = event("core.user.deleted", {"user_id": bad, "org_ids": []})
        with pytest.raises((ValueError, CoreError), match="user_id"):
            await handle(malformed)
        request = dsr("access")
        request["data"]["subject"]["user_id"] = bad
        with pytest.raises((ValueError, CoreError), match="user_id"):
            await handle(request)
    assert await rows(db, ProcessedEvent) == []
    assert not core.called("POST", "/files/direct")
    assert not core.called("POST", "/dsr/")
    assert len(await rows(db, Seeker)) == 1
    malformed["data"]["user_id"] = "user:" + ME
    assert await handle(malformed) is True
    assert await rows(db, Seeker) == []


async def test_user_deleted_erases_once(api, db, core):
    await prepared(api, db)
    gone = event("core.user.deleted", {"user_id": ME, "org_ids": []})
    assert await handle(gone) is True
    assert await rows(db, Seeker) == [] and await rows(db, OutboxEvent) == []
    await add_seeker(db, ME)  # signed up again; the redelivered event must not touch it
    assert await handle(gone) is False
    assert len(await rows(db, Seeker)) == 1


async def test_job_closed_stops_the_application(api, db, core):
    await prepared(api, db)
    closed = {"job_id": "mjob_digikala", "external_id": "jy_digikala", "product": "jaryan"}
    assert await handle(event("core.job.closed", closed)) is True
    assert await statuses(db) == ["cancelled"]
    assert [o.status for o in await rows(db, Opportunity)] == ["closed"]


async def test_jaryan_job_closed_matches_its_own_id(api, db, core):
    await prepared(api, db)
    await handle(event("jaryan.job.closed", {"job_id": "jy_nothing"}, "evt_0"))
    assert await statuses(db) == ["draft"]
    await handle(event("jaryan.job.closed", {"job_id": "jy_digikala"}))
    assert await statuses(db) == ["cancelled"]


async def test_consent_revoked_stops_what_waits(api, db, core):
    card = await prepared(api, db)
    core.refuse["/applications"] = (503, "")
    await approve(api, card, ME)
    assert await statuses(db) == ["queued"]
    await handle(event("core.consent.revoked", {"grant_id": "grant_1", "profile_id": "p"}))
    assert await statuses(db) == ["cancelled"]


async def test_unknown_events_are_left_alone(db):
    assert await handle(event("core.invoice.paid", {})) is False
    assert await rows(db, ProcessedEvent) == []


class Broker:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    async def send_and_wait(self, topic, value, key, headers):
        if self.fail:
            raise ConnectionError
        self.sent.append((topic, json.loads(value), key))


async def test_relay_publishes_in_order_and_once(api, db, core):
    card = await prepared(api, db)
    await approve(api, card, ME)
    with pytest.raises(ConnectionError):
        await relay_once(Broker(fail=True))
    broker = Broker()
    assert await relay_once(broker) == 2
    assert await relay_once(broker) == 0
    [(topic, first, key), (_, second, _)] = broker.sent
    assert topic == "jooya.application"
    assert first["type"] == "jooya.application.prepared"
    assert second["type"] == "jooya.application.submitted"
    assert first["source"] == "resana://jooya" and first["specversion"] == "1.0"
    assert key.decode() == second["data"]["application_id"]
    assert second["data"]["mode"] == "approved" and second["data"]["approval_id"] == card
    assert not FORBIDDEN & set(second["data"])


async def test_processes_end_quietly_without_kafka(monkeypatch):
    monkeypatch.delenv("KAFKA_BOOTSTRAP", raising=False)
    await relay.run()
    await consumer.run()


async def test_weekly_report_is_stored_told_once_and_announced(api, db, core):
    await prepared(api, db)
    core.refuse["/notifications"] = (503, "")
    assert await run_weekly_digest() == 0
    [report] = await rows(db, WeeklyReport)  # kept, and tried again
    assert report.notified_at is None
    core.refuse.clear()
    assert await run_weekly_digest() == 1
    assert await run_weekly_digest() == 0
    [sent] = [e for e in await rows(db, OutboxEvent) if e.event_type == "jooya.report.sent"]
    assert json.loads(sent.payload)["report_id"] == str(report.id)
    told = core.called("POST", "/notifications")[-1]
    assert told["user_ids"] == [ME]

    listed = await api.get("/v1/reports/weekly", headers=bearer(ME))
    assert [r["id"] for r in listed.json()] == [str(report.id)]
    assert listed.json()[0]["report"]["funnel"]["applications_submitted"] == 0
    await add_seeker(db, OTHER)
    assert (await api.get("/v1/reports/weekly", headers=bearer(OTHER))).json() == []


async def test_a_paused_person_gets_no_weekly_report(db, core):
    await add_seeker(db, ME)
    async with db() as session:
        await session.execute(update(Seeker).values(status="paused"))
        await session.commit()
    assert await run_weekly_digest() == 0
    assert core.calls == []
