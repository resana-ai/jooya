from contextlib import asynccontextmanager

from fastapi import FastAPI
from py_common.db.deps import Db
from py_common.environment import check_environment
from py_common.errors import problem, setup_exception_handlers
from py_common.limits import BodyLimit
from py_common.logging import configure_logging, get_logger
from pydantic import BaseModel
from sqlalchemy import text

from jooya_chat.routes.chat import router as chat_router

check_environment()

configure_logging(service_name="jooya-chat")
logger = get_logger("jooya_chat.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Jooya Chat Gateway starting up...")
    yield
    logger.info("Jooya Chat Gateway shutting down...")


app = FastAPI(
    title="Jooya Chat Gateway",
    version="1.0.0",
    description="Webhook gateway for Telegram, Bale, and web chat",
    lifespan=lifespan,
)

setup_exception_handlers(app)
app.add_middleware(BodyLimit)
app.include_router(chat_router)


class HealthResponse(BaseModel):
    status: str
    service: str = "jooya-chat"
    version: str = "1.0.0"


@app.get("/livez", response_model=HealthResponse)
async def liveness():
    return HealthResponse(status="ok")


@app.get("/readyz", response_model=HealthResponse)
async def readiness(session: Db):
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        raise problem(503, "not-ready", "Not Ready", "The database is unreachable.") from exc
    return HealthResponse(status="ok")
