"""Idempotent consumption of Core's and sibling products' events
(``python -m jooya_api.events.consumer``).

The event's id is recorded in the same transaction as its effect, so a redelivered event does
nothing. While Core, a sibling or the database is away the same event is tried again. One that can
never be handled is passed over with a record of why, so that it does not hold up everybody else. A
data request is never passed over: it stays open and is tried again every minute, with an alarm in
the log, until it is done."""

import asyncio
import os
import time
from typing import Any, AsyncContextManager, Callable, Dict, Optional

from py_common.cloudevents import loads, topic_of
from py_common.core_client import CoreClient, get_core_client
from py_common.db.session import session_scope
from py_common.environment import check_environment
from py_common.events.outbox import ProcessedEvent, is_event_processed, mark_event_processed
from py_common.logging import configure_logging, get_logger
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_api.events.handlers import HANDLERS
from jooya_api.events.refusals import lasting
from jooya_api.events.relay import pause, stop_on_signals

logger = get_logger("jooya_api.events.consumer")

CONSUMER = "jooya-api"
TOPICS = sorted({topic_of(t) for t in HANDLERS})
DATA_REQUESTS = {"core.dsr.requested", "core.user.deleted"}
AGAIN = 60.0


async def handle(
    event: Dict[str, Any],
    *,
    core: Optional[CoreClient] = None,
    sessions: Callable[[], AsyncContextManager[AsyncSession]] = session_scope,
) -> bool:
    """Apply one event. ``False`` when it is a repeat or not one of ours."""
    handler = HANDLERS.get(event["type"])
    if handler is None:
        return False
    try:
        async with sessions() as session:
            if await is_event_processed(session, event["id"], CONSUMER):
                return False
            await mark_event_processed(session, event["id"], CONSUMER)
            await session.flush()  # a second consumer waits here for the first one's commit
            await handler(session, core or get_core_client(), event)
    except IntegrityError:
        async with sessions() as session:
            if await is_event_processed(session, event["id"], CONSUMER):
                return False  # the other consumer won
        raise
    logger.info("Event processed", type=event["type"], event_id=event["id"])
    return True


async def passed_over(event: Dict[str, Any], exc: Exception) -> None:
    """Write down why, and keep a data request open."""
    is_open = event["type"] in DATA_REQUESTS
    said = "ALARM data request stays open" if is_open else "Event passed over"
    logger.error(said, type=event["type"], event_id=event["id"], error=repr(exc))
    async with session_scope() as session:
        if not await is_event_processed(session, event["id"], CONSUMER):
            session.add(
                ProcessedEvent(
                    id=event["id"],
                    consumer_name=CONSUMER,
                    open_event=event if is_open else None,
                    last_error=repr(exc),
                )
            )


async def take(event: Dict[str, Any]) -> bool:
    """Handle one event of the topic. Raises only when a service is away: then it comes again."""
    try:
        try:
            return await handle(event)
        except IntegrityError:  # may be a race with a request of the same person
            return await handle(event)
    except Exception as exc:
        if not lasting(exc):
            raise
        await passed_over(event, exc)
        return False


async def finish_open() -> int:
    """Try the open data requests again, each on its own."""
    mine = ProcessedEvent.consumer_name == CONSUMER, ProcessedEvent.open_event.is_not(None)
    async with session_scope() as session:
        stmt = select(ProcessedEvent.id).where(*mine).order_by(ProcessedEvent.processed_at)
        ids = (await session.execute(stmt)).scalars().all()
    done = 0
    for event_id in ids:
        try:
            async with session_scope() as session:
                stmt_one = select(ProcessedEvent).where(*mine, ProcessedEvent.id == event_id)
                found = await session.execute(stmt_one.with_for_update())
                row = found.scalar_one_or_none()
                if row is None or row.open_event is None:
                    continue
                event = row.open_event
                row.open_event, row.last_error = None, None
                await HANDLERS[event["type"]](session, get_core_client(), event)
        except Exception as exc:
            logger.error("ALARM data request is still open", event_id=event_id, error=repr(exc))
        else:
            done += 1
            logger.info("Data request is done", event_id=event_id)
    return done


async def run() -> None:
    bootstrap = os.environ.get("KAFKA_BOOTSTRAP", "")
    if not bootstrap:
        logger.warning("Consumer disabled: KAFKA_BOOTSTRAP is not set")
        return
    from aiokafka import AIOKafkaConsumer

    stop = stop_on_signals()
    consumer = AIOKafkaConsumer(
        *TOPICS,
        bootstrap_servers=bootstrap,
        group_id=CONSUMER,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    await consumer.start()
    logger.info("Consumer started", topics=TOPICS)
    due = 0.0
    try:
        while not stop.is_set():
            if time.monotonic() >= due:
                due = time.monotonic() + AGAIN
                await finish_open()
            batch = await consumer.getmany(timeout_ms=500, max_records=50)
            for partition, records in batch.items():
                for record in records:
                    try:
                        event = loads(record.value or b"")
                    except ValueError:
                        logger.error("Not a CloudEvent; skipped", topic=record.topic, offset=record.offset)
                    else:
                        while not stop.is_set():
                            try:
                                await take(event)
                                break
                            except Exception as exc:
                                logger.error(
                                    "Event failed; will retry",
                                    type=event["type"],
                                    event_id=event["id"],
                                    error=type(exc).__name__,
                                )
                                await pause(stop, 10)
                        if stop.is_set():
                            return
                    await consumer.commit({partition: record.offset + 1})
    finally:
        await consumer.stop()


if __name__ == "__main__":
    check_environment()
    configure_logging(service_name="jooya-consumer")
    asyncio.run(run())
