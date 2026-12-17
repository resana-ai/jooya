import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from py_common.cloudevents import check_data
from py_common.db.session import Base, TimestampedModel
from sqlalchemy import JSON, Boolean, DateTime, String, Text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

# exactly what deploy/resana/product.yaml declares under events.publishes
PUBLISHED = frozenset(
    {
        "jooya.match.found",
        "jooya.application.prepared",
        "jooya.application.submitted",
        "jooya.report.sent",
    }
)


class OutboxEvent(TimestampedModel):
    """Transactional Outbox event record."""
    __tablename__ = "outbox_events"

    event_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    dispatched: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    dispatched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # it can never be sent; ``last_error`` says why
    set_aside_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class ProcessedEvent(Base):
    """Events already handled. ``last_error`` stays on one that was passed over, and ``open_event``
    holds a data request that could not be done yet and is tried again until it is."""
    __tablename__ = "processed_events"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    consumer_name: Mapped[str] = mapped_column(String(128), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    open_event: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON(none_as_null=True), nullable=True
    )
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


async def emit_outbox_event(
    session: AsyncSession,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    payload: Dict[str, Any],
) -> OutboxEvent:
    """Stage an event in the caller's transaction. Only the declared types, and never personal data."""
    if event_type not in PUBLISHED:
        raise ValueError(f"{event_type} is not declared in deploy/resana/product.yaml")
    check_data(payload)
    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload=json.dumps(payload),
        dispatched=False,
    )
    session.add(event)
    return event


async def is_event_processed(
    session: AsyncSession,
    event_id: str,
    consumer_name: str,
) -> bool:
    """Check if an event was already processed by this consumer."""
    result = await session.get(ProcessedEvent, (event_id, consumer_name))
    return result is not None


async def mark_event_processed(
    session: AsyncSession,
    event_id: str,
    consumer_name: str,
) -> None:
    """Record an event as processed for consumer idempotency."""
    record = ProcessedEvent(id=event_id, consumer_name=consumer_name)
    session.add(record)
