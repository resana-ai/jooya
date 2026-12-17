"""Outbox relay: publish committed events to Kafka in order, then mark them
(``python -m jooya_api.events.relay``).

An event is marked after the broker has it, so a crash in between sends it again with the same id;
consumers drop the repeat."""

import asyncio
import json
import os
import signal
from typing import Any, AsyncContextManager, Callable, Dict, List, Optional, Protocol, Set, Tuple

from py_common.cloudevents import make_event, topic_of
from py_common.db.session import aware, session_scope, utcnow
from py_common.environment import check_environment
from py_common.events.outbox import OutboxEvent
from py_common.logging import configure_logging, get_logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_api.events.refusals import lasting

logger = get_logger("jooya_api.events.relay")

SOURCE = "resana://jooya"
BATCH = 200
AWAY = 3  # so many different records in a row were not taken: it is the broker, not the records


class Producer(Protocol):
    async def send_and_wait(
        self, topic: str, value: bytes, key: bytes, headers: List[Tuple[str, bytes]]
    ) -> object: ...


def envelope(row: OutboxEvent) -> Dict[str, Any]:
    event = make_event(
        row.event_type,
        subject=f"{row.aggregate_type}/{row.aggregate_id}",
        data=json.loads(row.payload),
        source=SOURCE,
    )
    when = aware(row.created_at)
    assert when is not None
    return {**event, "id": f"evt_{row.id.hex}", "time": when.isoformat().replace("+00:00", "Z")}


async def relay_once(
    producer: Producer,
    sessions: Callable[[], AsyncContextManager[AsyncSession]] = session_scope,
    batch: int = BATCH,
) -> int:
    """An event that can never be sent is set aside. One that was not taken holds back only the later
    ones of its record. When the broker is away what was sent stays marked, and the error is raised."""
    sent = failed = 0
    held: Set[str] = set()
    away: Optional[Exception] = None
    async with sessions() as session:
        stmt = (
            select(OutboxEvent)
            .where(OutboxEvent.dispatched.is_(False), OutboxEvent.set_aside_at.is_(None))
            .order_by(OutboxEvent.created_at, OutboxEvent.id)
            .limit(batch)
            .with_for_update(skip_locked=True)
        )
        # If failed keys fill a whole page, the next unrelated record must still get a turn.
        for _ in range(AWAY):
            page = stmt.where(OutboxEvent.aggregate_id.not_in(held)) if held else stmt
            rows = (await session.scalars(page)).all()
            for row in rows:
                if row.aggregate_id in held:
                    continue
                try:
                    await producer.send_and_wait(
                        topic_of(row.event_type),
                        value=json.dumps(envelope(row), ensure_ascii=False).encode(),
                        key=row.aggregate_id.encode(),
                        headers=[("content-type", b"application/cloudevents+json")],
                    )
                except Exception as exc:
                    row.last_error = type(exc).__name__
                    if lasting(exc):
                        row.set_aside_at = utcnow()
                        logger.error("Event set aside", event_id=str(row.id), error=row.last_error)
                        continue
                    away = exc
                    held.add(row.aggregate_id)
                    failed += 1
                    if failed == AWAY:
                        break
                    continue
                row.dispatched, row.dispatched_at, row.last_error = True, utcnow(), None
                sent, failed = sent + 1, 0
            if sent or not failed or failed >= AWAY or len(rows) < batch:
                break
            await session.flush()
    if away is not None:
        raise away
    return sent


def stop_on_signals() -> asyncio.Event:
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    return stop


async def pause(stop: asyncio.Event, seconds: float) -> None:
    try:
        await asyncio.wait_for(stop.wait(), seconds)
    except TimeoutError:
        pass


async def run() -> None:
    bootstrap = os.environ.get("KAFKA_BOOTSTRAP", "")
    if not bootstrap:
        logger.warning("Relay disabled: KAFKA_BOOTSTRAP is not set; events stay in the outbox")
        return
    from aiokafka import AIOKafkaProducer

    stop = stop_on_signals()
    producer = AIOKafkaProducer(bootstrap_servers=bootstrap, enable_idempotence=True, acks="all")
    await producer.start()
    logger.info("Relay started")
    try:
        while not stop.is_set():
            try:
                sent = await relay_once(producer)
            except Exception as exc:
                logger.error("Relay failed; will retry", error=type(exc).__name__)
                await pause(stop, 5)
                continue
            if sent:
                logger.info("Events published", count=sent)
            else:
                await pause(stop, 0.5)
    finally:
        await producer.stop()


if __name__ == "__main__":
    check_environment()
    configure_logging(service_name="jooya-relay")
    asyncio.run(run())
