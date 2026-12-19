"""One pass of the sending worker, for the Helm CronJob (K8S-001)."""

from __future__ import annotations

import asyncio
from typing import Dict

from py_common.environment import check_environment
from py_common.logging import configure_logging, get_logger

from jooya_apply.queue.veto_worker import run_worker_tick

logger = get_logger("jooya_apply.queue.veto_release_job")


async def run_veto_release_job() -> Dict[str, int]:
    """Send what is due once and report the counts."""
    stats = await run_worker_tick()
    logger.info("Scheduled release tick completed", **stats)
    return stats


def main() -> None:
    check_environment()
    configure_logging(service_name="jooya-veto-release")
    asyncio.run(run_veto_release_job())


if __name__ == "__main__":
    main()
