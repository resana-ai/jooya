import uuid
from datetime import date
from typing import Annotated, Any, Dict, List

from fastapi import APIRouter, Depends, Query, Response
from jooya_agent.models.weekly_report import WeeklyReport
from py_common.core_auth import Principal, require_person
from py_common.db.deps import Db
from py_common.db.session import count_of
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from jooya_api.services.seekers import require_seeker

router = APIRouter(prefix="/v1/reports", tags=["Weekly Reports"])


class WeeklyReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    week_end: date
    report: Dict[str, Any]


@router.get("/weekly", response_model=List[WeeklyReportResponse])
async def list_weekly_reports(
    person: Annotated[Principal, Depends(require_person("jooya.applications:read"))],
    session: Db,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=52)] = 4,
    offset: Annotated[int, Query(ge=0, le=1000)] = 0,
) -> Any:
    """The person's weekly reports, newest first. ``X-Total-Count`` says how many there are."""
    seeker = await require_seeker(session, person.sub)
    stmt = select(WeeklyReport).where(WeeklyReport.seeker_id == seeker.id)
    response.headers["X-Total-Count"] = str(await count_of(session, stmt))
    stmt = stmt.order_by(WeeklyReport.week_end.desc()).limit(limit).offset(offset)
    return (await session.execute(stmt)).scalars().all()
