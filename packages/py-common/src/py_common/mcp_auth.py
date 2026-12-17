"""Who is calling an MCP tool. Core's gateway asks the person before an outward tool of Jooya runs.

A tool never takes the person's id or a "the human agreed" flag as an argument: both come from Core.
"""

from typing import Optional

from fastapi import HTTPException
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from py_common.core_auth import Principal, check_scope, verify


async def caller(ctx: Context, scope: Optional[str]) -> Principal:
    """The same token and scope check as the REST route the tool mirrors. ``None``: only the token."""
    request = ctx.request_context.request
    header = request.headers.get("authorization", "") if request is not None else ""
    if request is None or not header.lower().startswith("bearer "):
        raise ToolError("unauthenticated: sign in with Resana first")
    try:
        principal = await verify(header[7:], request.headers.get("x-resana-org"))
        if scope is not None:
            check_scope(principal, scope)
    except HTTPException as exc:
        raise ToolError(f"{'forbidden' if exc.status_code == 403 else 'unauthenticated'}: {exc.detail}") from exc
    if principal.kind == "service":
        raise ToolError("forbidden: a service cannot act as a person")
    return principal
