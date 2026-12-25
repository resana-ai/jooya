"""
Unit Tests — Telegram & Bale Mini App Authentication Handler — T078 [US8]

Tests:
  - Cryptographic HMAC-SHA256 signature verification for Telegram WebApps.
  - Cryptographic HMAC-SHA256 signature verification for Bale Mini Apps.
  - Rejection of tampered payloads and mismatched hashes.
  - Rejection of expired initData sessions (> 24 hours).
  - Endpoint integration on POST /v1/miniapp/session.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.parse

import pytest
from httpx import ASGITransport, AsyncClient
from jooya_api.main import app
from jooya_api.routes.miniapp import (
    MAX_AUTH_AGE_SECONDS,
    verify_bale_init_data,
    verify_telegram_init_data,
)

TELEGRAM_BOT_TOKEN = "111:telegram-test"
BALE_BOT_TOKEN = "222:bale-test"


def _generate_valid_init_data(
    bot_token: str,
    user_id: int = 123456,
    username: str = "farhad_dev",
    auth_date: int | None = None,
) -> str:
    """Helper to generate cryptographically authentic initData string."""
    date_val = auth_date if auth_date is not None else int(time.time())
    user_json = json.dumps({"id": user_id, "first_name": "Farhad", "username": username}, separators=(",", ":"))

    params = {
        "query_id": "AAHdF6IQAAAAAN0XohDslC_b",
        "user": user_json,
        "auth_date": str(date_val),
    }

    sorted_items = sorted(params.items(), key=lambda x: x[0])
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted_items)

    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    hash_val = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

    params["hash"] = hash_val
    return urllib.parse.urlencode(params)


class TestMiniAppInitDataVerification:
    def test_verify_valid_telegram_init_data(self):
        init_data = _generate_valid_init_data(TELEGRAM_BOT_TOKEN, user_id=98765, username="tech_seeker")
        is_valid, user_data, err = verify_telegram_init_data(init_data, bot_token=TELEGRAM_BOT_TOKEN)

        assert is_valid is True
        assert err is None
        assert user_data is not None
        assert user_data["id"] == 98765
        assert user_data["username"] == "tech_seeker"

    def test_verify_tampered_init_data_rejected(self):
        init_data = _generate_valid_init_data(TELEGRAM_BOT_TOKEN)
        # Tamper with the user string
        tampered = init_data.replace("Farhad", "Hacker")

        is_valid, user_data, err = verify_telegram_init_data(tampered, bot_token=TELEGRAM_BOT_TOKEN)
        assert is_valid is False
        assert "mismatch" in (err or "").lower()

    def test_verify_expired_init_data_rejected(self):
        old_time = int(time.time()) - (MAX_AUTH_AGE_SECONDS + 3600)  # 25 hours old
        init_data = _generate_valid_init_data(TELEGRAM_BOT_TOKEN, auth_date=old_time)

        is_valid, user_data, err = verify_telegram_init_data(init_data, bot_token=TELEGRAM_BOT_TOKEN)
        assert is_valid is False
        assert "expired" in (err or "").lower()

    def test_verify_bale_init_data(self):
        init_data = _generate_valid_init_data(BALE_BOT_TOKEN, user_id=555444, username="bale_user")
        is_valid, user_data, err = verify_bale_init_data(init_data, bot_token=BALE_BOT_TOKEN)

        assert is_valid is True
        assert user_data["id"] == 555444


async def _open_session(init_data: str, platform: str = "telegram"):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/v1/miniapp/session", json={"init_data": init_data, "platform": platform}
        )


class TestMiniAppEndpoint:
    @pytest.fixture(autouse=True)
    def bots(self, monkeypatch):
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TELEGRAM_BOT_TOKEN)
        monkeypatch.setenv("BALE_BOT_TOKEN", BALE_BOT_TOKEN)

    @pytest.mark.asyncio
    async def test_genuine_data_gets_no_session_without_a_linked_account(self):
        """A messenger account is not a Resana account: no token is made up for it."""
        init_data = _generate_valid_init_data(TELEGRAM_BOT_TOKEN, user_id=777888)
        res = await _open_session(init_data)
        assert res.status_code == 403
        assert res.json()["type"].endswith("/account-link-required")
        assert "access_token" not in res.text

    @pytest.mark.asyncio
    async def test_session_endpoint_tampered_raises_401(self):
        res = await _open_session("invalid=data&hash=fakehash")
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_data_signed_for_another_bot_is_401(self):
        res = await _open_session(_generate_valid_init_data(TELEGRAM_BOT_TOKEN), platform="bale")
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_unconfigured_bot_is_503(self, monkeypatch):
        """An empty bot token would let anybody sign."""
        monkeypatch.delenv("BALE_BOT_TOKEN")
        res = await _open_session(_generate_valid_init_data(""), platform="bale")
        assert res.status_code == 503
