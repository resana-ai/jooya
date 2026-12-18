"""The person's résumé file. It arrives as a hand-off from another product through Core, and is kept
only after the person says so. It goes with letters the person sends themselves; on Resana the
employer sees the résumé of the person's Resana profile."""

import uuid
from dataclasses import dataclass
from email.message import Message
from typing import Optional

from jooya_apply.models.submission import ApplicationSubmission
from py_common.core_client import PRODUCT, CoreClient, CoreError, path_id
from py_common.errors import JooyaException, not_found, problem
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_api.models.resume import Resume

PURPOSE = "resume"
TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
MAX_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class Offer:
    """A file on its way to Jooya that nobody has accepted yet."""

    handoff_id: str
    from_product: str
    name: str
    content_type: str
    data: bytes


def _unavailable() -> JooyaException:
    return problem(503, "core-unavailable", "Resana Is Unavailable", "Resana did not answer. Try again.")


def _file_name(disposition: str) -> str:
    header = Message()
    header["Content-Disposition"] = disposition
    return (header.get_filename() or "resume").replace("/", "_").replace("\\", "_")[:255]


async def offer(session: AsyncSession, core: CoreClient, user_id: str, handoff_id: str) -> Offer:
    """The file behind a hand-off. One that is unknown, expired, used, meant for another product or
    for another person is the same 404, so the answer tells nobody that it exists."""
    used = select(Resume.id).where(Resume.handoff_id == handoff_id)
    if (await session.execute(used)).first():
        raise not_found("Import")
    try:
        handoff = await core.call("GET", f"/handoffs/{path_id('handoff_id', handoff_id)}")
        mine = (
            handoff["to_product"] == PRODUCT
            and handoff["purpose"] == PURPOSE
            and str(handoff["user_id"]).removeprefix("user:") == user_id
        )
        if not mine:
            raise not_found("Import")
        data, content_type, disposition = await core.download(handoff["file_url"], limit=MAX_BYTES)
    except CoreError as exc:
        if exc.status == 413:
            raise problem(413, "file-too-large", "File Too Large", "The file is over 10 MB.") from exc
        if exc.status in (404, 410, 451):
            raise not_found("Import") from exc
        if exc.status == 403:  # Core has not given Jooya core.handoffs:read
            raise problem(
                503, "imports-not-enabled", "Imports Are Not Enabled", "Jooya may not receive files yet."
            ) from exc
        raise _unavailable() from exc
    if content_type not in TYPES:
        raise problem(415, "file-type", "File Type Not Accepted", "A résumé is a PDF or Word file.")
    return Offer(handoff_id, str(handoff["from_product"]), _file_name(disposition), content_type, data)


async def current(session: AsyncSession, user_id: str) -> Optional[Resume]:
    stmt = select(Resume).where(Resume.user_id == user_id, Resume.current.is_(True))
    return (await session.execute(stmt.order_by(Resume.created_at.desc()))).scalars().first()


async def accept(session: AsyncSession, core: CoreClient, user_id: str, handoff_id: str) -> Resume:
    """Keep Jooya's own copy of the file in the place of the one before it."""
    found = await offer(session, core, user_id, handoff_id)
    try:
        stored = await core.store_file(
            name=found.name, content_type=found.content_type, data=found.data, purpose=PURPOSE
        )
    except CoreError as exc:
        raise _unavailable() from exc
    file_id = str(stored["file_id"])
    if stored.get("scan") == "infected":
        await core.delete_file(file_id)
        raise problem(422, "file-infected", "File Blocked", "The malware scanner blocked this file.")
    sent = await _sent(session, user_id)
    kept = await _kept(session, user_id)
    old = [r.file_id for r in kept if r.id not in sent]
    for resume in kept:  # a version that went out with an application stays as it was
        resume.current = False
        if resume.id not in sent:
            resume.file_id = None
    resume = Resume(
        user_id=user_id,
        handoff_id=handoff_id,
        from_product=found.from_product,
        name=found.name,
        content_type=found.content_type,
        size=len(found.data),
        file_id=file_id,
    )
    session.add(resume)
    try:
        await session.commit()
    except IntegrityError as exc:  # accepted twice at the same moment
        await session.rollback()
        await core.delete_file(file_id)
        raise not_found("Import") from exc
    await _delete_files(core, old)
    return resume


async def remove(session: AsyncSession, core: CoreClient, user_id: str) -> None:
    kept = await _kept(session, user_id)
    if not kept:
        raise not_found("Résumé")
    try:
        await _delete_files(core, [r.file_id for r in kept])
    except CoreError as exc:
        raise _unavailable() from exc
    for resume in kept:
        resume.current, resume.file_id = False, None
    await session.commit()


async def sent_with(session: AsyncSession, user_id: str, resume_id: uuid.UUID) -> Resume:
    """The version that went out with an application."""
    stmt = select(Resume).where(Resume.id == resume_id, Resume.user_id == user_id)
    found = (await session.execute(stmt)).scalars().first()
    if found is None or found.file_id is None:
        raise not_found("Résumé")
    return found


async def _sent(session: AsyncSession, user_id: str) -> set[uuid.UUID]:
    stmt = (
        select(ApplicationSubmission.resume_id)
        .join(Resume, Resume.id == ApplicationSubmission.resume_id)
        .where(Resume.user_id == user_id)
    )
    return {i for i in (await session.execute(stmt)).scalars() if i is not None}


async def _kept(session: AsyncSession, user_id: str) -> list[Resume]:
    stmt = select(Resume).where(Resume.user_id == user_id, Resume.file_id.is_not(None))
    return list((await session.execute(stmt)).scalars().all())


async def _delete_files(core: CoreClient, file_ids: list[Optional[str]]) -> None:
    for file_id in file_ids:
        if file_id:
            await core.delete_file(file_id)
