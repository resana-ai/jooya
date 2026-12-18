"""Jooya Agent Worker Service."""

from __future__ import annotations

import asyncio
from datetime import datetime

from py_common.db.session import session_scope
from py_common.environment import check_environment
from py_common.logging import configure_logging, get_logger
from py_common.tehran import TEHRAN
from py_common.waiting import remove_old

from jooya_agent.hunt.daily_hunt import run_daily_hunt
from jooya_agent.reporting.weekly_digest import run_weekly_digest

logger = get_logger("jooya_agent.main")
FRIDAY, REPORT_HOUR = 4, 10


async def run_agent_loop(poll_interval: int = 3600) -> None:
    """Every hour: the searches that are due and, on Friday from ten, the weekly report. Both remember
    what they did, so a restart repeats nothing."""
    logger.info("Jooya Agent worker loop started", poll_interval_seconds=poll_interval)
    while True:
        try:
            logger.info("Executing periodic opportunity hunt check...")
            await run_daily_hunt()
            local = datetime.now(TEHRAN)
            if local.weekday() == FRIDAY and local.hour >= REPORT_HOUR:
                await run_weekly_digest()
            async with session_scope() as session:
                await remove_old(session)
        except asyncio.CancelledError:
            logger.info("Jooya Agent worker received shutdown signal")
            break
        except Exception as exc:
            logger.error("Error during agent hunt cycle", error=type(exc).__name__)

        await asyncio.sleep(poll_interval)


def main() -> None:
    check_environment()
    configure_logging(service_name="jooya-agent")
    try:
        asyncio.run(run_agent_loop())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Jooya Agent stopped cleanly")


if __name__ == "__main__":
    main()
