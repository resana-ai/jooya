"""Addresses that came from outside, before they are stored or shown."""

from typing import Any, Optional
from urllib.parse import urlsplit

LONGEST = 1024


def web_address(value: Any) -> Optional[str]:
    """The address if it is a complete http or https one with a host, otherwise None. Never a repaired or
    shortened one: that would lead somewhere else."""
    if not isinstance(value, str) or len(address := value.strip()) > LONGEST:
        return None
    if any(c.isspace() or not c.isprintable() for c in address):
        return None
    try:
        parts = urlsplit(address)
        host = parts.hostname
    except ValueError:
        return None
    return address if parts.scheme in ("http", "https") and host else None
