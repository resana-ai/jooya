import json

import pytest
from py_common.db.session import Base
from py_common.events.outbox import (
    emit_outbox_event,
    is_event_processed,
    mark_event_processed,
)
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest.fixture
async def async_session():
    # Use SQLite in-memory for testing outbox models
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_emit_outbox_event(async_session):
    event = await emit_outbox_event(
        session=async_session,
        event_type="jooya.application.submitted",
        aggregate_type="Application",
        aggregate_id="app_123",
        payload={"candidate_id": "cand_456", "status": "submitted"},
    )
    await async_session.commit()

    assert event.id is not None
    assert event.event_type == "jooya.application.submitted"
    assert event.aggregate_id == "app_123"
    assert event.dispatched is False
    assert json.loads(event.payload)["candidate_id"] == "cand_456"


@pytest.mark.asyncio
async def test_processed_event_idempotency(async_session):
    event_id = "evt_abc_789"
    consumer = "jooya-apply-worker"

    # Initially not processed
    processed = await is_event_processed(async_session, event_id, consumer)
    assert processed is False

    # Mark as processed
    await mark_event_processed(async_session, event_id, consumer)
    await async_session.commit()

    # Now should be processed
    processed_after = await is_event_processed(async_session, event_id, consumer)
    assert processed_after is True


@pytest.mark.asyncio
async def test_undeclared_types_and_personal_data_are_refused(async_session):
    with pytest.raises(ValueError, match="not declared"):
        await emit_outbox_event(async_session, "jooya.job.applied", "application", "a1", {})
    with pytest.raises(ValueError, match="personal field"):
        await emit_outbox_event(
            async_session, "jooya.application.submitted", "application", "a1", {"email": "a@b.ir"}
        )
