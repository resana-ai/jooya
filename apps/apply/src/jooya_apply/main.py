"""Jooya Apply Worker Service."""

from __future__ import annotations

import asyncio

from py_common.environment import check_environment
from py_common.logging import configure_logging, get_logger

from jooya_apply.queue.veto_worker import release_worker

logger = get_logger("jooya_apply.main")


def main() -> None:
    check_environment()
    configure_logging(service_name="jooya-apply")
    logger.info("Jooya Apply worker service starting...")
    try:
        asyncio.run(release_worker())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Jooya Apply stopped cleanly")


if __name__ == "__main__":
    main()
