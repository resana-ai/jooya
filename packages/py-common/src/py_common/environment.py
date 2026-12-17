"""Refuses to start in production with settings that only belong on a developer's machine.

``ENVIRONMENT`` is ``production`` in the images; ``compose.yaml`` and ``.env.example`` set
``development``. The names of bad settings are printed, never their values.
"""

import os
import sys
from typing import List, Mapping
from urllib.parse import urlsplit

DEVELOPMENT = {"development", "test"}
WEAK = {"", "jooya", "postgres", "password", "changeme", "secret"}


def _public(url: str) -> bool:
    parts = urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and host not in ("localhost", "127.0.0.1") and not host.endswith(".localhost")


def unsafe_settings(env: Mapping[str, str]) -> List[str]:
    """What is wrong, one line each. Empty outside production."""
    if env.get("ENVIRONMENT", "development") in DEVELOPMENT:
        return []
    found = []
    try:
        password = urlsplit(env.get("DATABASE_URL", "")).password or ""
    except ValueError:
        password = ""
    if password.lower() in WEAK:
        found.append("DATABASE_URL has no password or a default one")
    secret = env.get("CORE_CLIENT_SECRET", "")
    if len(secret) < 16 or secret.lower() in WEAK or secret.endswith("-dev-secret"):
        found.append("CORE_CLIENT_SECRET is empty, too short or a development secret")
    if not env.get("CORE_API_URL"):
        found.append("CORE_API_URL is not set")
    if not env.get("KAFKA_BOOTSTRAP"):  # a withdrawn consent arrives only as an event
        found.append("KAFKA_BOOTSTRAP is not set")
    for name in ("CORE_ISSUER", "JOOYA_WEB_URL", "JOOYA_API_URL"):
        if not _public(env.get(name, "")):
            found.append(f"{name} is not a public https address")
    if "localhost" in env.get("CORS_ORIGINS", "localhost"):
        found.append("CORS_ORIGINS is not set or allows localhost")
    return found


def check_environment() -> None:
    """Called first by every process."""
    found = unsafe_settings(os.environ)
    if found:
        print("Jooya does not start in production:", *(f"- {line}" for line in found), sep="\n", file=sys.stderr)
        raise SystemExit(1)
