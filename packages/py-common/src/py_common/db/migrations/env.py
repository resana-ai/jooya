"""Alembic migration environment for Jooya: ``DATABASE_URL=… alembic upgrade head``."""

import asyncio
import os
import sys
from logging.config import fileConfig
from pathlib import Path

# In a checkout the apps sit next to this package; in an image they are installed.
current_path = Path(__file__).resolve()
for root in current_path.parents:
    if (root / "apps").is_dir():
        for src_dir in [*(root / "apps").glob("*/src"), root / "packages" / "py-common" / "src"]:
            if str(src_dir) not in sys.path:
                sys.path.insert(0, str(src_dir))
        break

import jooya_agent.models.hunt_run  # noqa: E402, F401
import jooya_agent.models.opportunity  # noqa: E402, F401
import jooya_agent.models.weekly_report  # noqa: E402, F401
import jooya_api.models.action_ledger  # noqa: E402, F401
import jooya_api.models.blocked_employer  # noqa: E402, F401
import jooya_api.models.criteria  # noqa: E402, F401
import jooya_api.models.offer_handover  # noqa: E402, F401
import jooya_api.models.resume  # noqa: E402, F401
import jooya_api.models.rule  # noqa: E402, F401
import jooya_api.models.seeker  # noqa: E402, F401
import jooya_apply.models.approval_card  # noqa: E402, F401
import jooya_apply.models.fact  # noqa: E402, F401
import jooya_apply.models.package  # noqa: E402, F401
import jooya_apply.models.submission  # noqa: E402, F401
import py_common.events.outbox  # noqa: E402, F401
import py_common.rates  # noqa: E402, F401
import py_common.waiting  # noqa: E402, F401
from alembic import context  # noqa: E402
from py_common.db.session import Base  # noqa: E402
from py_common.environment import check_environment  # noqa: E402
from sqlalchemy import pool  # noqa: E402
from sqlalchemy.engine import Connection  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def get_database_url() -> str:
    check_environment()
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = create_async_engine(get_database_url(), poolclass=pool.NullPool)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
