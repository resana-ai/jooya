"""Refused for good, or only away: what the relay and the consumer do, with the real client."""

import json
from datetime import timedelta

import pytest
from jooya_api.events import consumer
from jooya_api.events.consumer import finish_open, take
from jooya_api.events.relay import relay_once
from jooya_api.models.seeker import Seeker
from py_common.core_client import CoreError
from py_common.db.session import utcnow
from py_common.events.outbox import OutboxEvent, ProcessedEvent
from support import add_seeker, rows


class MessageSizeTooLargeError(Exception):
    """Kafka's own answer has this name."""


class Broker:
    def __init__(self, away=False, bad=None):
        self.sent, self.asked, self.away, self.bad = [], 0, away, bad or {}

    async def send_and_wait(self, topic, value, key, headers):
        self.asked += 1
        name = f"{key.decode()}{json.loads(value)['data']['n']}"
        if self.away:
            raise ConnectionError("broker is away")
        if name in self.bad:
            raise self.bad[name]
        self.sent.append(name)


async def write(db, *names, payload=None):
    """``a1`` is the first event about record ``a``."""
    async with db() as session:
        for place, name in enumerate(names):
            session.add(
                OutboxEvent(
                    event_type="jooya.match.found",
                    aggregate_type="match",
                    aggregate_id=name[0],
                    payload=payload or json.dumps({"n": int(name[1])}),
                    created_at=utcnow() - timedelta(seconds=100 - place),
                )
            )
        await session.commit()


async def aside(db):
    return {e.aggregate_id: e.last_error for e in await rows(db, OutboxEvent) if e.set_aside_at}


async def test_one_failed_record_cannot_occupy_every_batch(db):
    await write(db, "a1", "a2", "a3", "b1")
    broker = Broker(bad={"a1": ConnectionError()})
    with pytest.raises(ConnectionError):
        await relay_once(broker, batch=2)
    assert broker.sent == ["b1"]
    broker.bad.clear()
    assert await relay_once(broker) == 3
    assert broker.sent == ["b1", "a1", "a2", "a3"]


async def test_an_event_that_can_never_be_sent_is_set_aside_and_the_rest_goes_on(db):
    await write(db, "x1", payload="{broken")
    await write(db, "a1", "a2", "b1", "a3")
    broker = Broker(bad={"a1": MessageSizeTooLargeError()})
    assert await relay_once(broker) == 3
    assert broker.sent == ["a2", "b1", "a3"]
    assert await aside(db) == {"x": "JSONDecodeError", "a": "MessageSizeTooLargeError"}
    asked = broker.asked
    assert await relay_once(broker) == 0 and broker.asked == asked  # not tried for ever


async def test_one_that_is_not_taken_holds_back_only_its_own_record(db):
    await write(db, "a1", "a2", "b1", "c1", "b2")
    broker = Broker(bad={"a1": ConnectionError()})
    with pytest.raises(ConnectionError):
        await relay_once(broker)
    assert broker.sent == ["b1", "c1", "b2"]
    broker.bad.clear()
    assert await relay_once(broker) == 2  # what was sent before is not sent again
    assert broker.sent[3:] == ["a1", "a2"]


async def test_a_broker_that_is_away_loses_nothing(db):
    names = ["a1", "b1", "c1", "d1", "e1", "f1"]
    await write(db, *names)
    broker = Broker(away=True)
    with pytest.raises(ConnectionError):
        await relay_once(broker)
    assert broker.asked == 3  # it does not wait for a dead broker once per event
    assert await aside(db) == {}
    broker.away = False
    assert await relay_once(broker) == 6
    assert broker.sent == names


def asked_to_delete(user, dsr_id, kind="delete"):
    data = {"kind": kind, "dsr_id": dsr_id, "subject": {"user_id": user}, "products": ["jooya"]}
    return {"specversion": "1.0", "id": f"evt_{dsr_id}", "type": "core.dsr.requested", "data": data}


async def people(db):
    return sorted(s.user_id for s in await rows(db, Seeker))


@pytest.fixture
def alarms(monkeypatch):
    said = []
    monkeypatch.setattr(consumer.logger, "error", lambda text, **more: said.append(text))
    return said


@pytest.mark.parametrize("status", [403, 404, 422])
async def test_a_refused_deletion_stays_open_and_others_go_on(db, core, status, alarms):
    await add_seeker(db, "usr_a")
    await add_seeker(db, "usr_b")
    core.refuse["/dsr/one"] = (status, "refused")
    assert not await take(asked_to_delete("usr_a", "one"))  # returns, so that the offset moves on
    assert await take(asked_to_delete("usr_b", "two"))
    assert await people(db) == ["usr_a"]
    assert await finish_open() == 0
    assert [text.startswith("ALARM") for text in alarms] == [True, True]  # and in every round
    core.refuse.clear()
    assert await finish_open() == 1
    assert await people(db) == [] and await finish_open() == 0
    assert not await take(asked_to_delete("usr_a", "one"))  # a repeat does nothing
    assert len(core.called("POST", "/dsr/one/result")) == 3


@pytest.mark.parametrize("path, status", [("/dsr/", 503), ("/dsr/", 429), ("/dsr/", 401)])
async def test_while_core_is_away_the_same_event_comes_again(db, core, path, status):
    await add_seeker(db, "usr_a")
    core.refuse[path] = (status, "")
    with pytest.raises(CoreError):
        await take(asked_to_delete("usr_a", "one"))
    assert await rows(db, ProcessedEvent) == []
    core.refuse.clear()
    assert await take(asked_to_delete("usr_a", "one"))
    assert await people(db) == []


async def test_a_malformed_event_is_passed_over_but_a_deletion_stays_open(db, core, alarms):
    broken = {"specversion": "1.0", "id": "evt_x", "type": "jaryan.alert.matched", "data": {}}
    assert not await take(broken)
    assert not await take(asked_to_delete("usr_a", "one", kind="forget"))
    kept = {row.id: row for row in await rows(db, ProcessedEvent)}
    assert kept["evt_x"].open_event is None and "user_id" in kept["evt_x"].last_error
    assert kept["evt_one"].open_event["data"]["kind"] == "forget"
    assert alarms == ["Event passed over", "ALARM data request stays open"]


async def numbers(api):
    answer = await api.get("/metrics")
    assert answer.status_code == 200 and answer.headers["content-type"].startswith("text/plain")
    lines = [line for line in answer.text.splitlines() if not line.startswith("#")]
    return [int(line.rsplit(" ", 1)[1]) for line in lines]  # data requests, entries, oldest


async def test_the_numbers_behind_the_alerts(api, db, core, alarms):
    assert await numbers(api) == [0, 0, 0]
    await write(db, "a1")
    [requests, entries, oldest] = await numbers(api)
    assert (requests, entries) == (0, 0) and 99 <= oldest < 130
    await relay_once(Broker(bad={"a1": MessageSizeTooLargeError()}))
    await take({"specversion": "1.0", "id": "evt_x", "type": "jaryan.alert.matched", "data": {}})
    assert await numbers(api) == [0, 2, 0]
    core.refuse["/dsr/"] = (404, "")
    await take(asked_to_delete("usr_a", "one"))
    assert await numbers(api) == [1, 2, 0]
