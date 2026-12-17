"""Other Resana products, found through Core's registry. A product that is not registered, does not
answer or does not know the thing asked for gives ``None``: the page then leaves its part out."""

import time
from dataclasses import dataclass
from typing import Any

import httpx

from py_common.core_client import CoreClient, CoreError, get_core_client, path_id
from py_common.logging import get_logger

logger = get_logger("py_common.siblings")

KEPT_SECONDS = 300


@dataclass(frozen=True)
class Sibling:
    id: str
    web: str
    api: str


class Siblings:
    def __init__(self, core: CoreClient | None = None, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._core = core
        self._http = httpx.AsyncClient(
            transport=transport, timeout=4, follow_redirects=True, headers={"User-Agent": "jooya-api"}
        )
        self._known: dict[str, tuple[float, Sibling | None]] = {}

    async def find(self, product: str) -> Sibling | None:
        kept = self._known.get(product)
        if kept and time.monotonic() - kept[0] < KEPT_SECONDS:
            return kept[1]
        try:
            found = await (self._core or get_core_client()).call("GET", f"/products/{path_id('product', product)}")
        except CoreError as exc:
            if exc.status != 404:
                return None  # ask again next time
            found = {}
        web = str(found.get("public_url") or "").rstrip("/")
        # the registry names the MCP address, which is served by the product's API
        api = str((found.get("mcp") or {}).get("url") or "").rstrip("/").removesuffix("/mcp")
        sibling = Sibling(product, web, api) if web and api else None
        self._known[product] = (time.monotonic(), sibling)
        return sibling

    async def read(self, product: str, path: str, **params: str) -> dict[str, Any] | None:
        """One public read of the product's API, without a person's token and without personal data.
        ``{}`` if it does not know the thing, ``None`` if it gave no answer."""
        sibling = await self.find(product)
        if sibling is None:
            return None
        try:
            response = await self._http.get(sibling.api + path, params=params)
            if response.status_code == 404:
                return {}
            body = response.json() if response.is_success else None
        except (httpx.HTTPError, ValueError):
            logger.warning("Product did not answer", product=product)
            return None
        return body if isinstance(body, dict) else None


_siblings: Siblings | None = None


def get_siblings() -> Siblings:
    global _siblings
    if _siblings is None:
        _siblings = Siblings()
    return _siblings
