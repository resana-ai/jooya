import os
from typing import Any, Dict, Optional

import redis.asyncio as aioredis


class ValkeyClient:
    """Async client wrapper for Valkey / Redis."""

    def __init__(self, url: Optional[str] = None):
        self.url = url or os.environ.get("VALKEY_URL", "redis://localhost:6379/0")
        self._client: Optional[aioredis.Redis] = None

    async def connect(self) -> aioredis.Redis:
        if self._client is None:
            self._client = aioredis.from_url(
                self.url,
                encoding="utf-8",
                decode_responses=True,
            )
        return self._client

    async def disconnect(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def append_turn(self, user_id: str, message: Dict[str, Any]) -> str:
        """Append a message to the user's conversational turn stream."""
        client = await self.connect()
        stream_key = f"turn:stream:{user_id}"
        # Redis xadd takes field-value mapping
        return str(await client.xadd(stream_key, {"payload": str(message)}))

    async def set_idempotency_key(self, key: str, value: str, ttl_seconds: int = 86400) -> bool:
        """Store an idempotency key with TTL."""
        client = await self.connect()
        return bool(await client.set(f"idempotency:{key}", value, ex=ttl_seconds, nx=True))

    async def increment_daily_counter(self, seeker_id: str, date_str: str) -> int:
        """Increment daily submission counter for a seeker."""
        client = await self.connect()
        counter_key = f"submissions:{seeker_id}:{date_str}"
        count = await client.incr(counter_key)
        if count == 1:
            await client.expire(counter_key, 172800)  # 48 hours
        return count

    async def get_daily_count(self, seeker_id: str, date_str: str) -> int:
        """Get current count of daily submissions."""
        client = await self.connect()
        val = await client.get(f"submissions:{seeker_id}:{date_str}")
        return int(val) if val else 0
