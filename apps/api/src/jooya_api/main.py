import json
import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, List

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from jooya_chat.routes.chat import router as chat_router
from py_common.db.deps import Db
from py_common.environment import check_environment
from py_common.errors import problem, setup_exception_handlers
from py_common.limits import BodyLimit
from py_common.logging import configure_logging, get_logger
from pydantic import BaseModel
from sqlalchemy import text

from jooya_api import metrics
from jooya_api.mcp import build_mcp, metadata
from jooya_api.routes.account import router as account_router
from jooya_api.routes.advice import router as advice_router
from jooya_api.routes.approvals import router as approvals_router
from jooya_api.routes.emergency import router as emergency_router
from jooya_api.routes.miniapp import router as miniapp_router
from jooya_api.routes.offers import router as offers_router
from jooya_api.routes.opportunities import router as opp_router
from jooya_api.routes.reports import router as reports_router
from jooya_api.routes.resume import router as resume_router
from jooya_api.routes.rules import router as rules_router
from jooya_api.routes.seeker import router as seeker_router

check_environment()

configure_logging(service_name="jooya-api")
logger = get_logger("jooya_api.main")

ROUTERS = (
    account_router,
    advice_router,
    seeker_router,
    resume_router,
    opp_router,
    offers_router,
    rules_router,
    approvals_router,
    emergency_router,
    reports_router,
    chat_router,
    miniapp_router,
)


class HealthResponse(BaseModel):
    status: str
    service: str = "jooya-api"
    version: str = "1.0.0"


def cors_origins() -> List[str]:
    """``CORS_ORIGINS`` as a JSON list or separated by commas. Never ``*``: requests carry tokens."""
    raw = os.environ.get("CORS_ORIGINS", "http://localhost:3340").strip()
    values: List[str] = json.loads(raw) if raw.startswith("[") else raw.split(",")
    return [v.strip().rstrip("/") for v in values if v.strip() not in ("", "*")]


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info("Jooya API starting up...")
        async with mcp_server.session_manager.run():
            yield
        logger.info("Jooya API shutting down...")

    app = FastAPI(
        title="Jooya API",
        version="1.0.0",
        description="Jooya Personal Job Agent REST and MCP Services",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    setup_exception_handlers(app)
    app.add_middleware(BodyLimit)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Resana-Org"],
    )
    for router in (*ROUTERS, metadata):
        app.include_router(router)
    mcp_server, mcp_app = build_mcp(app, ROUTERS)

    @app.get("/livez", response_model=HealthResponse, tags=["Observability"])
    async def liveness() -> Any:
        """Kubernetes liveness probe."""
        return HealthResponse(status="ok")

    @app.get("/readyz", response_model=HealthResponse, tags=["Observability"])
    async def readiness(session: Db) -> Any:
        """Kubernetes readiness probe: the database answers."""
        try:
            await session.execute(text("SELECT 1"))
        except Exception as exc:
            logger.error("Database unreachable", error=type(exc).__name__)
            raise problem(503, "not-ready", "Not Ready", "The database is unreachable.") from exc
        return HealthResponse(status="ok")

    @app.get("/metrics", include_in_schema=False)
    async def prometheus(session: Db) -> PlainTextResponse:
        """Numbers only. The public route does not lead here, see the chart's ``httproute.yaml``."""
        found = await metrics.numbers(session)
        return PlainTextResponse(found, media_type="text/plain; version=0.0.4")

    @app.get("/v1/health", response_model=HealthResponse, tags=["Observability"])
    async def api_health() -> Any:
        """API healthcheck."""
        return HealthResponse(status="healthy")

    app.mount("/mcp", mcp_app)
    return app


app = create_app()
