import uuid
from datetime import datetime
from typing import Annotated, Any, Optional

from fastapi import APIRouter, Depends, Path
from py_common.core_auth import Principal, require_person
from py_common.core_client import CoreClient, CoreError, get_core_client
from py_common.db.deps import Db
from py_common.errors import not_found, problem
from pydantic import BaseModel, ConfigDict

from jooya_api.services import resumes

router = APIRouter(prefix="/v1", tags=["Résumé"])

Reader = Annotated[Principal, Depends(require_person("jooya.settings:read"))]
Writer = Annotated[Principal, Depends(require_person("jooya.settings:write"))]
Core = Annotated[CoreClient, Depends(get_core_client)]
HandoffId = Annotated[str, Path(pattern=r"^hof_[0-9A-Za-z]{10,40}$")]


class ImportOffer(BaseModel):
    """A file another product sends. Nothing is kept until it is accepted."""

    name: str
    content_type: str
    size: int
    from_product: str


class ResumeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    content_type: str
    size: int
    from_product: str
    created_at: datetime


class ResumeFile(BaseModel):
    url: str


@router.get("/imports/{handoff_id}", response_model=ImportOffer)
async def see_import(handoff_id: HandoffId, person: Reader, session: Db, core: Core) -> Any:
    """What waits behind an import link, for the person it was sent to."""
    found = await resumes.offer(session, core, person.sub, handoff_id)
    return ImportOffer(
        name=found.name,
        content_type=found.content_type,
        size=len(found.data),
        from_product=found.from_product,
    )


@router.post("/imports/{handoff_id}/accept", response_model=ResumeResponse, status_code=201)
async def accept_import(handoff_id: HandoffId, person: Writer, session: Db, core: Core) -> Any:
    """Keep the file as the person's résumé, in the place of the one before it."""
    return await resumes.accept(session, core, person.sub, handoff_id)


@router.get("/resume", response_model=Optional[ResumeResponse])
async def see_resume(person: Reader, session: Db) -> Any:
    return await resumes.current(session, person.sub)


@router.get("/resume/file", response_model=ResumeFile)
async def resume_file(person: Reader, session: Db, core: Core) -> Any:
    """A link to the file that works for five minutes."""
    resume = await resumes.current(session, person.sub)
    if resume is None or resume.file_id is None:
        raise not_found("Résumé")
    await session.commit()  # hold no connection while Core answers
    try:
        return ResumeFile(url=await core.file_url(resume.file_id, download=True))
    except CoreError as exc:
        raise problem(
            503, "core-unavailable", "Resana Is Unavailable", "Resana did not answer. Try again."
        ) from exc


@router.delete("/resume", status_code=204)
async def remove_resume(
    person: Annotated[Principal, Depends(require_person("jooya.settings:write", human_only=True))],
    session: Db,
    core: Core,
) -> None:
    await resumes.remove(session, core, person.sub)
