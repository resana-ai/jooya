"""Jooya's MCP server, mounted at ``/mcp/`` (Streamable HTTP, stateless, JSON).

The tools declared in ``deploy/resana/product.yaml``: four written here and one per action of the pages,
see ``actions``. They sign in like the REST routes (same token, same scopes). None of them can send an
application, approve one or resume a paused profile: those need the person, in Jooya.
"""

import os
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from functools import partial
from typing import (
    Annotated,
    Any,
    AsyncIterator,
    Callable,
    Dict,
    Iterable,
    List,
    Literal,
    Optional,
    Tuple,
)

from fastapi import APIRouter, FastAPI
from jooya_agent.hunt.external import evaluate_posting
from jooya_agent.hunt.service import run_hunt
from jooya_agent.models.opportunity import Opportunity
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from jooya_apply.queue.purge import emergency_purge_seeker_queue
from jooya_chat.turns.stop_gate import LexicalStopGate
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from py_common.core_auth import Principal, issuer
from py_common.core_client import CoreError
from py_common.db.session import aware, count_of, session_scope, utcnow
from py_common.errors import JooyaException
from py_common.links import web_address
from py_common.mcp_auth import caller
from py_common.search import has_words
from py_common.waiting import once_each
from pydantic import AwareDatetime, Field
from sqlalchemy import Select, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.types import ASGIApp

from jooya_api.mcp.actions import ACTIONS, CLASSES, WRITTEN, authorized, in_toman, tools
from jooya_api.models.seeker import Seeker
from jooya_api.services.seekers import require_seeker

SCOPES = {name: scope for name, (_, _, scope) in WRITTEN.items()} | {a.name: a.scope for a in ACTIONS}
MAX_PAUSE = timedelta(days=90)
URL = re.compile(r"https?://\S+")
# Sending, approving and resuming are the person's own acts, whatever words an agent uses for them.
NEEDS_PERSON = re.compile(
    r"\b(send|submit|approve|apply|resume|unpause|autonomous)\b"
    r"|ارسال|بفرست|تأیید|تایید|از سر بگیر|ادامه بده|فعال شو|خودکار",
    re.IGNORECASE,
)
HUNT = re.compile(r"\b(find|search|hunt|look for)\b|پیدا|جست|بگرد|شکار", re.IGNORECASE)


def web_url(path: str) -> str:
    return os.environ.get("JOOYA_WEB_URL", "http://localhost:3340").rstrip("/") + path


@asynccontextmanager
async def work() -> AsyncIterator[AsyncSession]:
    """One transaction; refusals of the services become tool errors with the same machine name."""
    try:
        async with session_scope() as session:
            yield session
    except JooyaException as exc:
        raise ToolError(f"{exc.problem_type.rsplit('/', 1)[-1]}: {exc.detail}") from exc
    except CoreError as exc:
        raise ToolError("core-unavailable: Resana Core is unavailable. Try again later.") from exc


def actor(principal: Principal) -> str:
    return "user" if principal.is_human else "agent"


def _after(cursor: str) -> Tuple[datetime, uuid.UUID]:
    try:
        stamp, row_id = cursor.split("~")
        when = aware(datetime.fromisoformat(stamp))
        assert when is not None
        return when, uuid.UUID(row_id)
    except (ValueError, AssertionError) as exc:
        raise ToolError("invalid-cursor: use next_cursor from the previous page") from exc


def _page[*Columns](
    stmt: Select[*Columns], model: Any, cursor: Optional[str], limit: int
) -> Select[*Columns]:
    """Newest first; the cursor names the last row of the previous page."""
    if cursor:
        when, row_id = _after(cursor)
        stmt = stmt.where(
            or_(model.created_at < when, and_(model.created_at == when, model.id < row_id))
        )
    return stmt.order_by(model.created_at.desc(), model.id.desc()).limit(limit + 1)


async def _count(session: AsyncSession, stmt: Select[Any], limit: int, cursor: Optional[str]) -> Dict[str, Any]:
    """How many there are; the first page also says which of them it shows."""
    total = await count_of(session, stmt)
    return {"total": total} | ({} if cursor else {"shown": f"{min(limit, total)} of {total}"})


def _next(row: Any) -> str:
    when = aware(row.created_at)
    assert when is not None
    return f"{when.isoformat()}~{row.id}"


def _iso(value: Optional[datetime]) -> Optional[str]:
    when = aware(value)
    return when.isoformat() if when else None


def opportunity_view(opp: Opportunity) -> Dict[str, Any]:
    return {
        "opportunity_id": str(opp.id),
        "title": opp.title,
        "company_name": opp.company_name,
        "city": opp.city,
        "remote_type": opp.remote_type,
        **in_toman({"salary_floor": opp.salary_floor}),
        "match_score": opp.match_score,
        "strengths": opp.strengths,
        "gaps": opp.gaps,
        "status": opp.status,
        "url": web_address(opp.job_url),
        "found_at": _iso(opp.created_at),
    }


async def ask_jooya(
    ctx: Context,
    instruction: Annotated[
        str,
        Field(
            min_length=1,
            max_length=2000,
            description="What to do: search for jobs now, evaluate one job, or stop.",
        ),
    ],
    job_ref: Annotated[
        Optional[str],
        Field(max_length=1024, description="A Resana job id or the address of a job page."),
    ] = None,
) -> Dict[str, Any]:
    """Ask Jooya to search for jobs now, to evaluate one job (``job_ref``) against the person's profile, or
    to stop. Sending or approving an application and resuming a paused Jooya are answered with
    ``requires_human``: only the person can do them, in Jooya."""
    principal = await caller(ctx, SCOPES["ask_jooya"])
    if LexicalStopGate.is_stop_command(instruction):
        async with work() as session:
            seeker = await require_seeker(session, principal.sub)
            stopped = await emergency_purge_seeker_queue(
                session, seeker.id, actor=actor(principal), channel="mcp"
            )
            return {
                "status": "paused",
                "cancelled_queue_count": stopped.cancelled_submissions_count,
                "frozen_approvals_count": stopped.cancelled_cards_count,
            }
    if NEEDS_PERSON.search(URL.sub(" ", instruction)):
        return {
            "status": "requires_human",
            "detail": "Only the person can approve, send or resume, in Jooya.",
            "url": web_url("/approvals"),
        }

    found = URL.search(instruction)
    ref = job_ref or (found.group(0) if found else None)
    if ref:
        is_url = bool(URL.match(ref))
        async with work() as session:
            seeker = await require_seeker(session, principal.sub)
            result = await evaluate_posting(
                session, seeker, url=ref if is_url else None, job_id=None if is_url else ref
            )
            return {
                "status": "evaluated",
                "opportunity_id": str(result.opportunity.id) if result.opportunity else None,
                "title": result.posting["title"],
                "company_name": result.posting["company_name"],
                "match_score": result.match_score,
                "strengths": result.strengths,
                "gaps": result.gaps,
                "blocked_employer": result.blocked_employer,
                "channel": result.recommended_channel,
            }
    if HUNT.search(instruction):
        async with work() as session:
            seeker = await require_seeker(session, principal.sub)
            outcome = await run_hunt(session, seeker)
            return {
                "status": "hunted",
                "postings_evaluated": outcome.run.postings_evaluated,
                "new_opportunities": len(outcome.created),
                "shown": f"{min(20, len(outcome.matches))} of {len(outcome.matches)}",
                "opportunities": [opportunity_view(o) for o in outcome.matches[:20]],
            }
    raise ToolError(
        "unsupported-instruction: Jooya can search for jobs, evaluate one job (job_ref) or stop"
    )


async def list_jooya_applications(
    ctx: Context,
    status: Annotated[
        Optional[
            List[
                Literal[
                    "draft",
                    "queued",
                    "veto_window",
                    "awaiting_user",
                    "submitted",
                    "cancelled",
                    "failed",
                ]
            ]
        ],
        Field(description="Only these statuses."),
    ] = None,
    since: Annotated[
        Optional[AwareDatetime], Field(description="Only applications prepared after this time.")
    ] = None,
    channel: Optional[Literal["resana_apply", "assisted"]] = None,
    q: Annotated[
        Optional[str], Field(max_length=120, description="Words of the title, employer or city")
    ] = None,
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
    cursor: Annotated[Optional[str], Field(max_length=120)] = None,
) -> Dict[str, Any]:
    """The person's prepared and sent applications, newest first."""
    principal = await caller(ctx, SCOPES["list_jooya_applications"])
    async with work() as session:
        seeker = await require_seeker(session, principal.sub)
        stmt: Any = (
            select(ApplicationSubmission, Opportunity)
            .join(ApplicationPackage, ApplicationPackage.id == ApplicationSubmission.package_id)
            .join(Opportunity, Opportunity.id == ApplicationPackage.opportunity_id)
            .where(ApplicationSubmission.seeker_id == seeker.id)
        )
        if status:
            stmt = stmt.where(ApplicationSubmission.status.in_(status))
        if since:
            stmt = stmt.where(ApplicationSubmission.created_at >= since)
        if channel:
            stmt = stmt.where(ApplicationSubmission.channel == channel)
        if q and q.strip():
            stmt = stmt.where(has_words(Opportunity.search_text, q))
        rows = (
            await session.execute(_page(stmt, ApplicationSubmission, cursor, limit))
        ).all()
        return {
            **await _count(session, stmt, limit, cursor),
            "applications": [
                {
                    "application_id": str(sub.id),
                    "opportunity_id": str(opp.id),
                    "title": opp.title,
                    "company_name": opp.company_name,
                    "channel": sub.channel,
                    "status": sub.status,
                    "status_reason": sub.status_reason,
                    "employer_status": sub.external_status,
                    "created_at": _iso(sub.created_at),
                    "submitted_at": _iso(sub.submitted_at),
                }
                for sub, opp in rows[:limit]
            ],
            "next_cursor": _next(rows[limit - 1][0]) if len(rows) > limit else None,
        }


async def list_jooya_opportunities(
    ctx: Context,
    status: Annotated[
        Optional[
            List[
                Literal[
                    "discovered",
                    "saved",
                    "preparing",
                    "submitted",
                    "interview",
                    "rejected",
                    "dismissed",
                    "closed",
                ]
            ]
        ],
        Field(description="Only these statuses."),
    ] = None,
    min_score: Annotated[Optional[int], Field(ge=0, le=100)] = None,
    q: Annotated[
        Optional[str], Field(max_length=120, description="Words of the title, employer or city")
    ] = None,
    since: Annotated[
        Optional[AwareDatetime], Field(description="Found after this time. Default: the last 7 days.")
    ] = None,
    limit: Annotated[int, Field(ge=1, le=20)] = 10,
    cursor: Annotated[Optional[str], Field(max_length=120)] = None,
) -> Dict[str, Any]:
    """Openings Jooya matched to the person, newest first, with the reasons for each score. Without ``since``
    only those of the last 7 days; an earlier ``since`` reaches the older ones."""
    principal = await caller(ctx, SCOPES["list_jooya_opportunities"])
    async with work() as session:
        seeker = await require_seeker(session, principal.sub)
        found_after = since or utcnow() - timedelta(days=7)
        stmt: Select[Any] = select(Opportunity).where(
            Opportunity.seeker_id == seeker.id, Opportunity.created_at >= found_after
        )
        if status:
            stmt = stmt.where(Opportunity.status.in_(status))
        if min_score is not None:
            stmt = stmt.where(Opportunity.match_score >= min_score)
        if q and q.strip():
            stmt = stmt.where(has_words(Opportunity.search_text, q))
        rows = (await session.execute(_page(stmt, Opportunity, cursor, limit))).scalars().all()
        return {
            "found_after": _iso(found_after),
            **await _count(session, stmt, limit, cursor),
            "opportunities": [opportunity_view(o) for o in rows[:limit]],
            "next_cursor": _next(rows[limit - 1]) if len(rows) > limit else None,
        }


async def search_records(
    ctx: Context,
    q: Annotated[str, Field(min_length=2, max_length=80)],
    limit: Annotated[int, Field(ge=1, le=20)] = 6,
    cursor: Annotated[Optional[str], Field(max_length=120)] = None,
) -> Dict[str, Any]:
    """Find my matches by job title, company and city across all dates. No letters or application data."""
    principal = await caller(ctx, SCOPES["search_records"])
    if not principal.is_human and not principal.assistant:
        raise ToolError("forbidden: private workspace search")
    if not any(c.isalnum() for c in q):
        return {"total": 0, "items": []}
    async with work() as session:
        query = (
            select(Opportunity.id, Opportunity.title, Opportunity.company_name, Opportunity.created_at)
            .join(Seeker, Seeker.id == Opportunity.seeker_id)
            .where(Seeker.user_id == principal.sub, has_words(Opportunity.search_text, q))
        )
        total = await count_of(session, query)
        rows = (await session.execute(_page(query, Opportunity, cursor, limit))).all()
        return {
            "total": total,
            **({"next_cursor": _next(rows[limit - 1])} if len(rows) > limit else {}),
            "items": [
                {
                    "id": str(row.id),
                    "kind": "opportunity",
                    "title": row.title[:160],
                    "note": (row.company_name or "")[:160],
                    "url": web_url(f"/opportunities/{row.id}"),
                }
                for row in rows[:limit]
            ],
        }


async def pause_jooya(
    ctx: Context,
    scope: Annotated[
        Literal["outward", "all"],
        Field(description="'outward' stops applications only; 'all' also stops the job search."),
    ] = "all",
    until: Annotated[
        Optional[AwareDatetime],
        Field(description="When the pause ends by itself, at most 90 days away. Empty: no end."),
    ] = None,
    reason: Annotated[Optional[str], Field(max_length=200)] = None,
) -> Dict[str, Any]:
    """Safety brake: cancel every application that has not gone out, close the waiting approvals and
    pause Jooya. An existing pause is only widened or lengthened. Only the person can resume."""
    principal = await caller(ctx, SCOPES["pause_jooya"])
    now = utcnow()
    if until is not None and not now < until <= now + MAX_PAUSE:
        raise ToolError("invalid-until: must be in the future and at most 90 days away")
    async with work() as session:
        seeker = await require_seeker(session, principal.sub)
        result = await emergency_purge_seeker_queue(
            session,
            seeker.id,
            scope=scope,
            until=until,
            actor=actor(principal),
            channel="mcp",
            reason=reason,
        )
        return {
            "paused": result.status == "paused",
            "scope": result.scope,
            "until": _iso(result.until),
            "cancelled_queue_count": result.cancelled_submissions_count,
            "frozen_approvals_count": result.cancelled_cards_count,
        }


def build_mcp(api: FastAPI, routers: Iterable[APIRouter]) -> Tuple[MCPServer[Any], ASGIApp]:
    server: MCPServer[Any] = MCPServer(
        "jooya",
        instructions=(
            "Jooya finds jobs for the person, prepares each application and waits for their approval. "
            "Everything on its pages can be asked for here. Nothing here can send or approve an "
            "application: such tools answer with a link where the person presses the button. A long list comes "
            "in parts: `shown` says which rows an answer holds, and `more` how to get the others."
        ),
    )
    own: List[Callable[..., Any]] = [
        ask_jooya, list_jooya_applications, list_jooya_opportunities, pause_jooya, search_records,
    ]
    actions_by_name = {a.name: a for a in ACTIONS}
    for tool in (*own, *tools(api, routers)):
        name = tool.__name__
        # A retry must still satisfy the tool's current scope before looking up its stored answer.
        writes = CLASSES[name] != "read"
        # Discovery is cached across callers. Publish scope requirements, never a
        # caller-specific tool list. Core intersects them with each delegated token.
        if writes:
            check = (
                partial(authorized, action=actions_by_name[name])
                if name in actions_by_name else partial(caller, scope=SCOPES[name])
            )
            tool = once_each(name, tool, check)
        server.add_tool(
            tool,
            meta={"ai.resana/scope": SCOPES[name], "ai.resana/subject-only": True},
        )
    hosts = os.environ.get("MCP_ALLOWED_HOSTS", "localhost:*,127.0.0.1:*,api:*")
    app = server.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=[h.strip() for h in hosts.split(",") if h.strip()]
        ),
    )
    return server, app


metadata = APIRouter(include_in_schema=False)


@metadata.get("/.well-known/oauth-protected-resource")
@metadata.get("/.well-known/oauth-protected-resource/mcp")
async def protected_resource() -> Dict[str, Any]:
    """RFC 9728: a client without a token learns that Resana Core issues them."""
    base = os.environ.get("JOOYA_API_URL", "http://localhost:9340").rstrip("/")
    return {
        "resource": f"{base}/mcp/",
        "authorization_servers": [issuer()],
        "scopes_supported": sorted(set(SCOPES.values())),
        "bearer_methods_supported": ["header"],
        "resource_name": "Jooya",
    }
