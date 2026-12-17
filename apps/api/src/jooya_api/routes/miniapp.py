"""
Telegram & Bale Mini App Authentication Handler — T078 [US8]

Verifies Telegram WebApp `initData` and Bale Mini App cryptographic HMAC signatures
of a Mini App user.
Enforces:
  1. Cryptographic HMAC-SHA256 signature verification with bot secret token.
  2. Data freshness window (auth_date <= 86,400s / 24 hours).
  3. Constant-time comparison preventing timing attacks.
  4. No token of its own. Resana accounts are signed in by Core, and Core has no link from a messenger
     account to a Resana account, so a genuine Mini App user is told to sign in with Resana.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.parse
from typing import Any, Dict, Literal, Optional, Tuple

from fastapi import APIRouter
from py_common.errors import problem
from py_common.logging import get_logger
from pydantic import BaseModel, Field

logger = get_logger("jooya_api.routes.miniapp")

router = APIRouter(prefix="/v1/miniapp", tags=["Messenger Mini Apps"])

BOT_TOKENS = {"telegram": "TELEGRAM_BOT_TOKEN", "bale": "BALE_BOT_TOKEN"}  # environment variables

# Maximum permitted age for initData (24 hours)
MAX_AUTH_AGE_SECONDS = 86400


class MiniAppAuthRequest(BaseModel):
    init_data: str = Field(
        ..., max_length=8192, description="Raw initData string received from WebApp.initData"
    )
    platform: Literal["telegram", "bale"] = "telegram"


def verify_telegram_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = MAX_AUTH_AGE_SECONDS,
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    """
    Verify Telegram WebApp initData HMAC-SHA256 signature.
    Algorithm per Telegram Bot API documentation:
      1. Parse query string into key-value pairs.
      2. Extract 'hash' parameter.
      3. Sort remaining key-values alphabetically and join with '\n' -> data_check_string.
      4. secret_key = HMAC_SHA256(key=b"WebAppData", msg=bot_token.encode())
      5. check_hash = HMAC_SHA256(key=secret_key, msg=data_check_string.encode()).hexdigest()
      6. Compare check_hash with hash.
    """
    if not init_data:
        return False, None, "initData string is empty"

    try:
        parsed_params = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    except Exception:
        return False, None, "Malformed initData format"

    received_hash = parsed_params.pop("hash", None)
    if not received_hash:
        return False, None, "Missing 'hash' parameter in initData"

    # 1. Check timestamp freshness
    auth_date_str = parsed_params.get("auth_date")
    if not auth_date_str:
        return False, None, "Missing 'auth_date' in initData"

    try:
        auth_date = int(auth_date_str)
        now_ts = int(time.time())
        if auth_date - now_ts > 60:
            return False, None, "'auth_date' is in the future"
        if now_ts - auth_date > max_age_seconds:
            return False, None, f"initData is expired (auth_date: {auth_date}, current: {now_ts})"
    except ValueError:
        return False, None, "Invalid 'auth_date' format"

    # 2. Build data_check_string
    sorted_items = sorted(parsed_params.items(), key=lambda x: x[0])
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted_items)

    # 3. Compute secret key
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()

    # 4. Compute expected hash
    calculated_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

    # 5. Constant-time comparison
    if not hmac.compare_digest(calculated_hash, received_hash):
        return False, None, "HMAC signature mismatch"

    # Parse user payload if present
    user_info = None
    if "user" in parsed_params:
        try:
            user_info = json.loads(parsed_params["user"])
        except Exception:
            pass

    return True, user_info, None


def verify_bale_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = MAX_AUTH_AGE_SECONDS,
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    """
    Verify Bale Mini App initData using identical HMAC-SHA256 signature scheme
    keyed with the Bale bot token.
    """
    return verify_telegram_init_data(
        init_data=init_data,
        bot_token=bot_token,
        max_age_seconds=max_age_seconds,
    )


@router.post(
    "/session",
    status_code=204,
    responses={
        401: {"description": "The initData is forged or expired"},
        403: {"description": "The initData is genuine; sign in with Resana to continue"},
        503: {"description": "This messenger's bot is not configured"},
    },
)
async def authenticate_miniapp_session(req: MiniAppAuthRequest) -> None:
    """Check a Mini App user's initData. A messenger account proves nothing about a Resana account,
    so there is no session to hand out yet: the answer to genuine data is ``account-link-required``."""
    bot_token = os.environ.get(BOT_TOKENS[req.platform], "")
    if not bot_token:
        raise problem(
            503,
            "miniapp-unavailable",
            "Mini App Unavailable",
            f"The {req.platform} Mini App is not set up on this server.",
        )
    verify = verify_telegram_init_data if req.platform == "telegram" else verify_bale_init_data
    is_valid, _, err_reason = verify(req.init_data, bot_token)
    if not is_valid:
        logger.warning("MiniApp authentication failed", platform=req.platform, reason=err_reason)
        raise problem(
            401,
            "miniapp-signature",
            "MiniApp Authentication Failed",
            err_reason or "Cryptographic signature verification failed.",
        )
    raise problem(
        403,
        "account-link-required",
        "Sign In With Resana",
        "This messenger account is not linked to a Resana account. Sign in with Resana to continue.",
    )
