"""Jooya Browser Worker Service."""

from __future__ import annotations

from py_common.environment import check_environment
from py_common.logging import configure_logging, get_logger

logger = get_logger("jooya_browser.main")


def main() -> None:
    """There is no form automation to run yet: applications on external sites are assisted. The process
    says so and ends, instead of looking like a working queue."""
    check_environment()
    configure_logging(service_name="jooya-browser")
    logger.warning("Browser form automation is not available; external applications are assisted")


if __name__ == "__main__":
    main()
