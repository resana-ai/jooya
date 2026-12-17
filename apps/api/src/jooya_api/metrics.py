"""Three numbers for Prometheus, read from the database by whoever answers ``/metrics``.

The relay and the consumer have no address of their own.
Alerts: deploy/helm/jooya/templates/prometheusrule.yaml.
"""

from py_common.db.session import aware, utcnow
from py_common.events.outbox import OutboxEvent, ProcessedEvent
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


def text(data_requests: int, entries: int, oldest: float) -> str:
    return (
        "# HELP jooya_refused Refused: set aside or still open; see docs/runbooks/event-relay.md\n"
        "# TYPE jooya_refused gauge\n"
        f'jooya_refused{{kind="data_request"}} {data_requests}\n'
        f'jooya_refused{{kind="entry"}} {entries}\n'
        "# HELP jooya_outbox_oldest_waiting_seconds Age of the oldest row that still waits\n"
        "# TYPE jooya_outbox_oldest_waiting_seconds gauge\n"
        f"jooya_outbox_oldest_waiting_seconds {oldest:.0f}\n"
    )


async def numbers(session: AsyncSession) -> str:
    count = select(func.count())
    open_requests = await session.scalar(count.where(ProcessedEvent.open_event.is_not(None)))
    aside = await session.scalar(count.where(OutboxEvent.set_aside_at.is_not(None)))
    passed_over = await session.scalar(
        count.where(ProcessedEvent.last_error.is_not(None), ProcessedEvent.open_event.is_(None))
    )
    oldest = select(func.min(OutboxEvent.created_at)).where(
        OutboxEvent.dispatched.is_(False), OutboxEvent.set_aside_at.is_(None)
    )
    first = aware(await session.scalar(oldest))
    age = (utcnow() - first).total_seconds() if first else 0
    return text(open_requests or 0, (aside or 0) + (passed_over or 0), age)
