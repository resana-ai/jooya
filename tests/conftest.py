import os
from types import SimpleNamespace

import anyio
import pytest
from httpx import ASGITransport, AsyncClient, MockTransport
from py_common import core_auth, core_client
from py_common.db import session as db_session
from py_common.db.session import Base
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from support import ISSUER, KEY, FakeCore


@pytest.fixture(autouse=True)
def core(monkeypatch):
    """Every test signs in with tokens of our own key and talks to a Core of its own."""
    fake = FakeCore()
    monkeypatch.setenv("CORE_ISSUER", ISSUER)
    monkeypatch.setenv("CORE_API_URL", ISSUER)
    monkeypatch.setenv("CORE_CLIENT_ID", "jooya-api")
    monkeypatch.setenv("CORE_CLIENT_SECRET", "test")
    monkeypatch.setattr(core_auth, "signing_key", lambda token: KEY.public_key())

    async def no_wait(seconds):
        return None

    monkeypatch.setattr(core_client, "anyio", SimpleNamespace(sleep=no_wait, Lock=anyio.Lock))
    real_init = core_client.CoreClient.__init__

    def init(self, transport=None):
        real_init(self, transport or MockTransport(fake))

    monkeypatch.setattr(core_client.CoreClient, "__init__", init)
    monkeypatch.setattr(core_client, "_client", None)
    yield fake


@pytest.fixture
async def db(monkeypatch):
    """An empty database behind every session the code opens itself: routes, workers and MCP tools."""
    # Register every model before sorting the foreign keys, including in a single-file run.
    from jooya_api.main import app  # noqa: F401

    url = os.environ.get("JOOYA_TEST_DATABASE_URL", "")  # PostgreSQL, migrated; it is emptied
    monkeypatch.setenv("JOOYA_SEARCHES_AT_ONCE", "8" if url else "1")  # SQLite has one connection
    engine = create_async_engine(url or "sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        if url:
            names = ", ".join(t.name for t in Base.metadata.sorted_tables)
            await conn.execute(text(f"TRUNCATE {names} CASCADE"))
        else:
            await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(db_session, "get_sessionmaker", lambda: maker)
    yield maker
    await engine.dispose()


@pytest.fixture
async def api(db):
    from jooya_api.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
